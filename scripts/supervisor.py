#!/usr/bin/env python3
"""Run one scoped coding-agent task with durable leases, cancellation and recovery.

No inferred approval, self-merge, or claim that estimated dollars are a provider cap.
The execution host must still enforce filesystem/network sandbox boundaries.
"""
import argparse
import hashlib
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import time
import threading
from decimal import Decimal, InvalidOperation, ROUND_UP
from pathlib import Path

try:
    from scripts import agents, efficiency, harness, lifecycle, sandbox
except ModuleNotFoundError:
    import agents, efficiency, harness, lifecycle, sandbox

ROOT = Path(__file__).resolve().parents[1]
class SupervisorError(ValueError): pass
MAX_OUTPUT_BYTES = 5_000_000

def _nonnegative(mapping, *keys):
    for key in keys:
        value = mapping.get(key) if isinstance(mapping, dict) else None
        if type(value) is int and value >= 0:
            return value
    return 0


def _usd_cents(value):
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        try:
            amount = Decimal(str(value))
            if amount.is_finite() and 0 <= amount <= 100000:
                return int((amount * 100).to_integral_value(rounding=ROUND_UP))
        except (InvalidOperation, ValueError, OverflowError):
            pass
    return None


def usage_from_output(path, runtime, usage_file=None):
    """Normalize native CLI usage without inventing missing fields or losing long sessions."""
    raw = ""
    stdout_available = path.is_file() and path.stat().st_size <= MAX_OUTPUT_BYTES
    if stdout_available:
        try:
            raw = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            stdout_available = False
    if not stdout_available and (runtime != "hermes" or usage_file is None):
        return {"provider_cost_cents": None}
    events = []
    # Claude Code's --output-format json may be a pretty-printed single object.
    if runtime == "claude":
        try:
            document = json.loads(raw)
        except ValueError:
            document = None
        if isinstance(document, dict):
            events = [document]
    if not events:
        for line in raw.splitlines():
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                events.append(value)

    result = {"provider_cost_cents": None}
    if runtime == "codex":
        turns = [x.get("usage", {}) for x in events
                 if x.get("type") == "turn.completed" and isinstance(x.get("usage"), dict)]
        if turns:
            input_tokens = sum(_nonnegative(x, "input_tokens") for x in turns)
            output_tokens = sum(_nonnegative(x, "output_tokens") for x in turns)
            cache_read = sum(_nonnegative(x, "cached_input_tokens", "cache_read_input_tokens") for x in turns)
            reasoning = sum(_nonnegative(x, "reasoning_output_tokens") for x in turns)
            result.update(provider="openai", model="unknown", turns=len(turns),
                          tokens={"input": input_tokens, "output": output_tokens,
                                  "total": input_tokens + output_tokens, "cache_read": cache_read,
                                  "cache_write": 0, "reasoning": reasoning},
                          usage_source="codex-turn-completed",
                          usage_coverage="codex-cli-reported")
        result["tool_calls"] = sum(
            1 for x in events if x.get("type") == "item.started" and
            isinstance(x.get("item"), dict) and
            x["item"].get("type") in ("mcp_tool_call", "command_execution", "tool_call"))
        return result

    if runtime == "hermes":
        found = next((x for x in reversed(events) if x.get("type") == "result"), None)
        if usage_file is not None:
            try:
                usage_path = Path(usage_file)
                if usage_path.is_file() and usage_path.stat().st_size <= 1_000_000:
                    report = json.loads(usage_path.read_text(encoding="utf-8"))
                else:
                    report = None
            except (OSError, UnicodeError, ValueError):
                report = None
            if isinstance(report, dict) and (
                "input_tokens" in report or "output_tokens" in report
            ):
                auxiliary = report.get("auxiliary")
                if not isinstance(auxiliary, dict):
                    auxiliary = {}
                total = report.get("total_including_auxiliary")
                if not isinstance(total, dict):
                    total = {}
                input_tokens = _nonnegative(report, "input_tokens") + _nonnegative(auxiliary, "input_tokens")
                output_tokens = _nonnegative(report, "output_tokens") + _nonnegative(auxiliary, "output_tokens")
                cache_read = _nonnegative(report, "cache_read_tokens") + _nonnegative(auxiliary, "cache_read_tokens")
                cache_write = _nonnegative(report, "cache_write_tokens") + _nonnegative(auxiliary, "cache_write_tokens")
                reasoning = _nonnegative(report, "reasoning_tokens") + _nonnegative(auxiliary, "reasoning_tokens")
                cost = total.get("estimated_cost_usd", report.get("estimated_cost_usd"))
                result.update(
                    provider=report.get("provider") or (found.get("provider") if isinstance(found, dict) else None) or "unknown",
                    model=report.get("model") or (found.get("model") if isinstance(found, dict) else None) or "unknown",
                    tokens={"input": input_tokens, "output": output_tokens,
                            "total": input_tokens + output_tokens, "cache_read": cache_read,
                            "cache_write": cache_write, "reasoning": reasoning},
                    estimated_cost_cents=_usd_cents(cost),
                    usage_source="hermes-usage-file",
                    usage_coverage="main-plus-auxiliary" if "total_including_auxiliary" in report else "main-loop-only",
                    tool_calls=sum(x.get("type") == "tool_use" for x in events),
                    turns=_nonnegative(found, "num_turns") if isinstance(found, dict) else 0
                )
                if "api_calls" in total:
                    result["api_calls"] = _nonnegative(total, "api_calls")
                elif "api_calls" in report or "api_calls" in auxiliary:
                    result["api_calls"] = _nonnegative(report, "api_calls") + _nonnegative(auxiliary, "api_calls")
                return result
        if not isinstance(found, dict):
            return result
        token_data = found.get("tokens", {})
        if isinstance(token_data, dict):
            output_tokens = _nonnegative(token_data, "output")
            total_tokens = _nonnegative(token_data, "total")
            cache_read = _nonnegative(token_data, "cache_read")
            cache_write = _nonnegative(token_data, "cache_write")
            base_input = _nonnegative(token_data, "input")
            input_tokens = max(0, total_tokens - output_tokens) if total_tokens else base_input + cache_read + cache_write
            result["tokens"] = {
                "input": input_tokens, "output": output_tokens,
                "total": input_tokens + output_tokens, "cache_read": cache_read,
                "cache_write": cache_write, "reasoning": _nonnegative(token_data, "reasoning")
            }
            result["usage_source"] = "hermes-result"
            result["usage_coverage"] = "main-loop-only"
        result["provider"] = found.get("provider") or next(
            (x.get("provider") for x in events if x.get("type") == "system" and x.get("provider")), "unknown")
        result["model"] = found.get("model") or next(
            (x.get("model") for x in events if x.get("type") == "system" and x.get("model")), "unknown")
        result["turns"] = _nonnegative(found, "num_turns")
        result["tool_calls"] = sum(x.get("type") == "tool_use" for x in events)
        result["estimated_cost_cents"] = _usd_cents(found.get("estimated_cost_usd"))
        return result

    if runtime == "claude":
        found = next((x for x in reversed(events)
                      if isinstance(x.get("usage"), dict) or "total_cost_usd" in x or "cost_usd" in x), None)
        if not isinstance(found, dict):
            return result
        usage = found.get("usage", {})
        if not isinstance(usage, dict):
            usage = {}
        model_usage = found.get("modelUsage", {})
        if not isinstance(model_usage, dict):
            model_usage = {}
        base_input = _nonnegative(usage, "input_tokens")
        cache_read = _nonnegative(usage, "cache_read_input_tokens")
        cache_write = _nonnegative(usage, "cache_creation_input_tokens", "cache_write_input_tokens")
        output_tokens = _nonnegative(usage, "output_tokens")
        reasoning = _nonnegative(usage, "reasoning_tokens")
        if not any((base_input, cache_read, cache_write, output_tokens)) and model_usage:
            for stats in model_usage.values():
                if isinstance(stats, dict):
                    base_input += _nonnegative(stats, "inputTokens", "input_tokens")
                    cache_read += _nonnegative(stats, "cacheReadInputTokens", "cache_read_input_tokens")
                    cache_write += _nonnegative(stats, "cacheCreationInputTokens", "cache_creation_input_tokens")
                    output_tokens += _nonnegative(stats, "outputTokens", "output_tokens")
        input_tokens = base_input + cache_read + cache_write
        if input_tokens or output_tokens:
            result["tokens"] = {
                "input": input_tokens, "output": output_tokens,
                "total": input_tokens + output_tokens, "cache_read": cache_read,
                "cache_write": cache_write, "reasoning": reasoning
            }
            result["usage_source"] = "claude-result-usage"
            result["usage_coverage"] = "claude-cli-session"
        result["provider"] = "anthropic"
        result["model"] = found.get("model") or (next(iter(model_usage)) if model_usage else "unknown")
        result["turns"] = _nonnegative(found, "num_turns")
        result["provider_cost_cents"] = _usd_cents(found.get("total_cost_usd", found.get("cost_usd")))
        return result
    return result

def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS attempts(
      task TEXT NOT NULL, revision INTEGER NOT NULL, harness TEXT NOT NULL,
      actor TEXT NOT NULL, worker_pid INTEGER NOT NULL, agent_pid INTEGER NOT NULL DEFAULT 0,
      heartbeat REAL NOT NULL, status TEXT NOT NULL, result_json TEXT,
      PRIMARY KEY(task,revision))""")

def claim(db, task_id, actor, expected, reserve_cents, runtime):
    """Atomically claim the task AND create its recoverable attempt."""
    init(db)
    db.execute("BEGIN IMMEDIATE")
    try:
        row=db.execute("SELECT * FROM tasks WHERE id=?",(task_id,)).fetchone()
        if row is None or row["rev"]!=expected or row["state"]!="ready":
            raise SupervisorError("task claim lost to another worker")
        if type(reserve_cents)!=int or reserve_cents<=0 or reserve_cents>row["budget"]-row["spent"]:
            raise SupervisorError("invalid or exhausted task budget")
        revision=expected+1
        db.execute("UPDATE tasks SET state='running',rev=?,spent=?,executor=? WHERE id=?",
                   (revision,row["spent"]+reserve_cents,actor,task_id))
        db.execute("INSERT INTO events(task,revision,action,actor,details) VALUES(?,?,?,?,?)",
                   (task_id,revision,"start",actor,json.dumps({"cost_cents":reserve_cents,"head_sha":None})))
        db.execute("INSERT INTO attempts(task,revision,harness,actor,worker_pid,heartbeat,status)"
                   " VALUES(?,?,?,?,?,?,?)",
                   (task_id,revision,runtime,actor,os.getpid(),time.time(),"running"))
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    return revision


def feed_prompt(process, prompt):
    """Use a daemon writer so a child that never reads stdin cannot freeze monitoring."""
    result={"done":False,"error":None}
    def writer():
        try:
            process.stdin.write(prompt.encode("utf-8"))
            process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError) as exc:
            result["error"]=type(exc).__name__
        finally:
            try:process.stdin.close()
            except (OSError,ValueError):pass
            result["done"]=True
    thread=threading.Thread(target=writer,daemon=True,name="openass-stdin-writer")
    thread.start()
    return thread,result


def alive(pid):
    if type(pid)!=int or pid <= 0: return False
    try:
        os.kill(pid,0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True

def previous(db, task):
    row=db.execute("SELECT * FROM attempts WHERE task=? ORDER BY revision DESC LIMIT 1",(task,)).fetchone()
    return dict(row) if row else None

def heartbeat(db,task,rev,agent_pid=None):
    if agent_pid is None:
        db.execute("UPDATE attempts SET heartbeat=? WHERE task=? AND revision=? AND status='running'",
                   (time.time(),task,rev))
    else:
        db.execute("UPDATE attempts SET heartbeat=?, agent_pid=? WHERE task=? AND revision=? AND status='running'",
                   (time.time(),agent_pid,task,rev))

def finish(db,task,rev,status,report):
    db.execute("UPDATE attempts SET status=?,result_json=?,heartbeat=? WHERE task=? AND revision=?",
               (status,json.dumps(report,sort_keys=True),time.time(),task,rev))

def safe_branch(root):
    result=subprocess.run(["git","branch","--show-current"],cwd=root,text=True,
                          capture_output=True,timeout=10,check=False)
    if result.returncode or not result.stdout.strip():
        raise SupervisorError("execution requires a named local Git branch")
    name=result.stdout.strip()
    if name in ("main","master"):
        raise SupervisorError("refusing writable agent execution on the default branch")
    dirty=subprocess.run(["git","status","--porcelain"],cwd=root,text=True,
                         capture_output=True,timeout=10,check=False)
    if dirty.returncode or dirty.stdout.strip():
        raise SupervisorError("refusing to execute over uncommitted project changes")
    return name

def terminate(process):
    if process.poll() is not None:return
    try:
        if os.name!="nt":os.killpg(process.pid,signal.SIGTERM)
        else:process.terminate()
        process.wait(timeout=5)
    except (ProcessLookupError,subprocess.TimeoutExpired):
        if process.poll() is None:
            if os.name!="nt":os.killpg(process.pid,signal.SIGKILL)
            else:process.kill()
            process.wait(timeout=5)

def run(db,task_id,runtime,role,actor,root=ROOT,timeout=900,reserve_cents=0,
        execute=False,ack_unmetered=False,include_skills=(),
        popen=subprocess.Popen,sleep=time.sleep,clock=time.monotonic,
        backend="local",container_image=None,context_budget_tokens=None,
        context_reserve_tokens=0,tokenizer="heuristic",model=None):
    init(db)
    snapshot=lifecycle.show(db,task_id)
    if snapshot["state"]!="ready":raise SupervisorError("task must be ready")
    if role not in ("engineer","designer","writer"):
        raise SupervisorError("executor must be an implementation role")
    role_plan=agents.plan(role,root=root)
    if role_plan["mode"]!="write-branch":raise SupervisorError("role must be branch-write")
    cmd=harness.command(runtime,"write-branch",budget_cents=reserve_cents)
    if backend not in ("local","container"):
        raise SupervisorError("unsupported execution backend")
    if backend=="container":
        cmd=sandbox.wrap(cmd,root,container_image)
    if type(timeout)!=int or not 1<=timeout<=3600:raise SupervisorError("invalid timeout")
    if type(reserve_cents)!=int or reserve_cents<=0:
        raise SupervisorError("reserve-cents must be positive")
    if reserve_cents>snapshot["budget"]-snapshot["spent"]:
        raise SupervisorError("insufficient reserved task budget")
    prompt=harness.make_prompt(role,root=root,include_skills=include_skills)
    # Acceptance criteria are part of the actual handoff and therefore belong
    # in its digest and token estimate.
    prompt += "\n\nACCEPTED ISSUE #"+str(snapshot["issue"])+":\n"+snapshot["criteria"]
    measured_context=efficiency.measure_prompt_budget(
        prompt,context_budget_tokens,context_reserve_tokens,tokenizer,model)
    context_bundle_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    estimated_context_tokens=measured_context["measurement"]["tokens"]
    context_measurement=dict(measured_context["measurement"])
    context_measurement["scope"]=(
        "Open ASS handoff plus accepted issue criteria; excludes provider system prompts, "
        "tool schemas and other harness context")
    if not execute:
        return {"status":"dry-run","task":task_id,"harness":runtime,"role":role,
                "argv":cmd,"reserve_cents":reserve_cents,
                "context_bundle_sha256":context_bundle_sha256,
                "estimated_context_tokens":estimated_context_tokens,
                "context_measurement":context_measurement,
                "context_budget":measured_context["budget"],
                "note":"No inference or task-state mutation. A configured context budget is enforced before execution."}
    if measured_context["budget"] is not None and not measured_context["budget"]["within_budget"]:
        raise SupervisorError(
            "context budget exceeded before inference: measured "
            +str(measured_context["budget"]["measured_tokens"])+" tokens, usable "
            +str(measured_context["budget"]["usable_tokens"]))
    if not ack_unmetered:
        raise SupervisorError("runtime has no proven hard dollar cap; pass --ack-unmetered to authorize")
    usage_relative=None
    expected_revision=snapshot["rev"]+1
    if runtime=="hermes":
        if Path(task_id).name!=task_id or task_id in ("",".","..") or "\\" in task_id or "\x00" in task_id:
            raise SupervisorError("unsafe task identifier for Hermes usage artifact")
        usage_relative=Path(".openass")/"runs"/f"{task_id}-{expected_revision}.usage.json"
        cmd=harness.command(runtime,"write-branch",budget_cents=reserve_cents,
                            usage_file=usage_relative.as_posix())
        if backend=="container":
            cmd=sandbox.wrap(cmd,root,container_image)
    safe_branch(root)
    if not shutil_which(cmd[0]):raise SupervisorError("agent CLI missing: "+cmd[0])
    directory=root/".openass"/"runs"
    if directory.is_symlink() or not directory.resolve().is_relative_to(root.resolve()):
        raise SupervisorError("unsafe runtime artifact directory")
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    directory.chmod(0o700)
    usage_path=(root/usage_relative) if usage_relative is not None else None
    if usage_path is not None:
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0)
        fd=os.open(usage_path,flags,0o600)
        os.close(fd)
    try:
        rev=claim(db,task_id,actor,snapshot["rev"],reserve_cents,runtime)
    except BaseException:
        if usage_path is not None:
            usage_path.unlink(missing_ok=True)
        raise
    if rev!=expected_revision:
        raise SupervisorError("task revision changed before usage artifact allocation")
    prefix=f"{task_id}-{rev}"
    result={"task":task_id,"attempt_revision":rev,"harness":runtime,"role":role,
            "budget_reservation_cents":reserve_cents,
            "context_bundle_sha256":context_bundle_sha256,
            "estimated_context_tokens":estimated_context_tokens,
            "context_measurement":context_measurement,
            "context_budget":measured_context["budget"],
            "provider_reported_cost_cents":None,
            "note":"Reservation is NOT measured spend; host must set actual provider billing limits."}
    process=None
    writer=None
    fed=None
    status="failed"
    started=clock()
    deadline=started+timeout
    try:
        outpath=directory/(prefix+".stdout")
        errpath=directory/(prefix+".stderr")
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0)
        with os.fdopen(os.open(outpath,flags,0o600),"wb") as stdout, os.fdopen(os.open(errpath,flags,0o600),"wb") as stderr:
            process=popen(cmd,stdin=subprocess.PIPE,stdout=stdout,stderr=stderr,cwd=root,
                          start_new_session=(os.name!="nt"))
            heartbeat(db,task_id,rev,process.pid)
            writer,fed=feed_prompt(process,prompt)
            while process.poll() is None:
                if lifecycle.show(db,task_id)["state"]=="cancelled":
                    status="cancelled"
                    terminate(process)
                    break
                if outpath.stat().st_size>MAX_OUTPUT_BYTES or errpath.stat().st_size>MAX_OUTPUT_BYTES:
                    status="output-limit"
                    terminate(process)
                    break
                if clock()>deadline:
                    status="timeout"
                    terminate(process)
                    break
                heartbeat(db,task_id,rev)
                sleep(0.25)
            code=process.wait()
            result["duration_ms"]=max(0,int((clock()-started)*1000))
            if writer is not None:
                writer.join(timeout=1)
        result.update(exit_code=code,stdout_sha256=digest(outpath),stderr_sha256=digest(errpath))
        if status=="failed" and fed is not None and (not fed["done"] or fed["error"]):
            status="stdin-failure"
        if outpath.stat().st_size>MAX_OUTPUT_BYTES or errpath.stat().st_size>MAX_OUTPUT_BYTES:
            status="output-limit"
        usage=usage_from_output(outpath,runtime,usage_path)
        result.update(usage)
        if usage_path is not None and usage_path.is_file():
            result["usage_file_sha256"]=digest(usage_path)
        result["provider_reported_cost_cents"]=usage.get("provider_cost_cents")
        if status=="failed" and code==0:
            status="verifying"
        if (result["provider_reported_cost_cents"] is not None
                and result["provider_reported_cost_cents"]>reserve_cents):
            status="budget-overrun"
        result["status"]=status
    except BaseException as exc:
        if process is not None and process.poll() is None:
            terminate(process)
        result.update(status="failed",failure=type(exc).__name__)
        raise
    finally:
        actual=lifecycle.show(db,task_id)
        if actual["state"]=="running":
            lifecycle.transition(db,task_id,"verify" if status=="verifying" else "fail",
                                 actor,actual["rev"])
        finish(db,task_id,rev,status,result)
    return result

def shutil_which(binary):
    import shutil
    return shutil.which(binary)

def recover(db,task_id,actor,stale_seconds=120,now=None,process_alive=alive):
    init(db)
    if type(stale_seconds)!=int or stale_seconds<30:
        raise SupervisorError("stale threshold must be >=30 seconds")
    row=lifecycle.show(db,task_id)
    if row["state"]!="running":raise SupervisorError("recovery only applies to running tasks")
    attempt=previous(db,task_id)
    if attempt is None:raise SupervisorError("run lease missing; manual reconciliation required")
    now=time.time() if now is None else now
    if now-attempt["heartbeat"]<stale_seconds:raise SupervisorError("worker heartbeat is not stale")
    if process_alive(attempt["worker_pid"]) or process_alive(attempt["agent_pid"]):
        raise SupervisorError("worker or agent process still alive; refusing duplicate execution")
    result=lifecycle.transition(db,task_id,"fail",actor,row["rev"])
    finish(db,task_id,attempt["revision"],"interrupted",{"status":"interrupted","recovered":True})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,default=lifecycle.DEFAULT_DB)
    sub=p.add_subparsers(dest="action",required=True)
    a=sub.add_parser("run")
    a.add_argument("task")
    a.add_argument("--harness",choices=tuple(harness.HARNESSES),required=True)
    a.add_argument("--role",choices=("engineer","designer","writer"),default="engineer")
    a.add_argument("--actor",required=True)
    a.add_argument("--timeout",type=int,default=900)
    a.add_argument("--reserve-cents",type=int,required=True)
    a.add_argument("--include-skill",action="append",default=[])
    a.add_argument("--context-budget-tokens",type=int)
    a.add_argument("--context-reserve-tokens",type=int,default=0)
    a.add_argument("--tokenizer",choices=("heuristic","tiktoken"),default="heuristic")
    a.add_argument("--model")
    a.add_argument("--execute",action="store_true")
    a.add_argument("--ack-unmetered",action="store_true")
    a.add_argument("--backend",choices=("local","container"),default="local")
    a.add_argument("--container-image")
    r=sub.add_parser("recover")
    r.add_argument("task");r.add_argument("--actor",required=True)
    r.add_argument("--stale-seconds",type=int,default=120)
    args=p.parse_args()
    try:
        with lifecycle.connect(args.db) as db:
            if args.action=="run":
                result=run(db,args.task,args.harness,args.role,args.actor,
                           timeout=args.timeout,reserve_cents=args.reserve_cents,
                           execute=args.execute,ack_unmetered=args.ack_unmetered,
                           include_skills=args.include_skill,
                           backend=args.backend,container_image=args.container_image,
                           context_budget_tokens=args.context_budget_tokens,
                           context_reserve_tokens=args.context_reserve_tokens,
                           tokenizer=args.tokenizer,model=args.model)
            else:result=recover(db,args.task,args.actor,args.stale_seconds)
        print(json.dumps(result,indent=2))
    except (SupervisorError,lifecycle.LifecycleError,agents.AgentError,
            harness.HarnessError,sandbox.SandboxError,sqlite3.Error,ValueError,OSError) as exc:
        print("supervisor: "+str(exc),file=sys.stderr)
        raise SystemExit(1)

if __name__=="__main__":main()
