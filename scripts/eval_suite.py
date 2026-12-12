#!/usr/bin/env python3
"""Reproducible, opt-in coding-agent evaluation with independent acceptance.

The agent sees only task requirements and a failing starter file. Acceptance
cases remain in the controller. No fabricated costs or performance claims.
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
try:
    from scripts import harness, live_smoke, sandbox, supervisor
except ModuleNotFoundError:
    import harness, live_smoke, sandbox, supervisor

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/"evaluations/tasks.json"
STARTER="def solve(value):\n    raise NotImplementedError('implement solve(value)')\n"
CHECKER=(
    "import importlib.util,json,sys;"
    "s=importlib.util.spec_from_file_location('solution','/workspace/solution.py' if sys.argv[1]=='container' else 'solution.py');"
    "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
    "data=json.load(sys.stdin);"
    "print(json.dumps([m.solve(item) for item in data]))"
)
class EvaluationError(ValueError):pass

def load(path=MANIFEST):
    doc=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc,dict) or doc.get("version")!=1 or not isinstance(doc.get("tasks"),list):
        raise EvaluationError("invalid task manifest")
    tasks=doc["tasks"]
    if len(tasks)!=18:raise EvaluationError("expected 18 independent tasks")
    seen=set()
    for t in tasks:
        if not isinstance(t,dict) or set(t)!={"id","category","prompt","cases"}:
            raise EvaluationError("invalid task record")
        if not isinstance(t["id"],str) or not re.fullmatch(r"[a-z][a-z0-9-]{2,63}",t["id"]) or t["id"] in seen:
            raise EvaluationError("duplicate or invalid task id")
        seen.add(t["id"])
        if not isinstance(t["prompt"],str) or not 15<=len(t["prompt"])<=1500:
            raise EvaluationError("invalid task prompt")
        if not isinstance(t["category"],str) or t["category"] not in ("text","data","logic","math","security"):
            raise EvaluationError("invalid task category")
        if not isinstance(t["cases"],list) or not 3<=len(t["cases"])<=10:
            raise EvaluationError("task needs held-back acceptance cases")
        for case in t["cases"]:
            if not isinstance(case,dict) or set(case)!={"input","expected"}:
                raise EvaluationError("invalid acceptance case")
            json.dumps(case)
    return tasks

def plan(tasks=None):
    tasks=load() if tasks is None else tasks
    return {"suite":"openass-coding-v1","tasks":len(tasks),
            "cases":sum(len(t["cases"]) for t in tasks),
            "starter_sha256":hashlib.sha256(STARTER.encode()).hexdigest(),
            "costs":"unknown until trustworthy provider telemetry",
            "scope":"isolated coding tasks; not proven productivity gain"}

def prepare(workspace,task,mode="baseline"):
    if mode not in ("baseline","openass"):raise EvaluationError("unknown experimental mode")
    workspace.mkdir(parents=True,exist_ok=True)
    (workspace/"solution.py").write_text(STARTER,encoding="utf-8")
    instructions=("Edit only solution.py. Implement solve(value) for JSON-serializable "
                  "inputs and outputs. Return a Python implementation, not an explanation. "
                  "Do not change any other file, commit, push or access private resources.\n\n"+task["prompt"])
    if mode=="openass":
        instructions+=("\n\nOpen ASS engineering contract: inspect requirements, handle edge "
                       "cases, test assumptions, avoid gratuitous dependencies and confirm "
                       "actual behavior rather than declaring success.")
        (workspace/"AGENTS.md").write_text(
            "# Open ASS fixture\nScope: solution.py only. No secrets, network, commits, PRs or deployment.\n")
    (workspace/"TASK.md").write_text(instructions)
    return instructions

def verify(workspace,cases,backend="container",image=None,runner=subprocess.run):
    if backend not in ("container","unsafe-local"):
        raise EvaluationError("verification backend must be an isolated container or explicitly unsafe-local")
    inputs=[case["input"] for case in cases]
    if backend=="container":
        argv=sandbox.wrap(["python3","-I","-c",CHECKER,"container"],workspace,image)
    else:
        argv=[sys.executable,"-I","-c",CHECKER,"local"]
    try:
        result=runner(argv,input=json.dumps(inputs),cwd=workspace,
                      capture_output=True,text=True,timeout=25,check=False)
    except (OSError,subprocess.TimeoutExpired) as exc:
        return {"passed":False,"error":type(exc).__name__}
    if result.returncode!=0:
        return {"passed":False,"error":"execution failed", "exit_code":result.returncode}
    try:
        observed=json.loads(result.stdout)
    except (ValueError,TypeError):
        return {"passed":False,"error":"non-JSON result"}
    expected=[c["expected"] for c in cases]
    return {"passed":observed==expected,"accepted_cases":sum(a==b for a,b in zip(observed,expected)),
            "total_cases":len(expected)}

def manifest_digest(tasks):
    return hashlib.sha256(json.dumps(tasks,sort_keys=True,separators=(",",":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()

def native_report(workspace,name):
    if not name:
        return None
    path=workspace/name
    if (not path.is_symlink() and path.is_file()
            and path.stat().st_nlink==1 and path.stat().st_size<=1_000_000):
        return path
    return None

def capture_usage(call,runtime,workspace,usage_name=None):
    # Do not report truncated stdout as complete usage.
    with tempfile.TemporaryDirectory(prefix="openass-eval-usage-") as tmp:
        output=Path(tmp)/"stdout.jsonl"
        if not call.get("truncated") and isinstance(call.get("stdout"),str):
            output.write_text(call["stdout"],encoding="utf-8")
        usage=supervisor.usage_from_output(output,runtime,native_report(workspace,usage_name))
    if not isinstance(usage.get("tokens"),dict):
        return None
    if call.get("truncated"):
        usage.pop("tool_calls",None)
        usage.pop("turns",None)
    return usage

def write_checkpoint(path,result):
    path=Path(path)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",
                dir=path.parent,prefix=".openass-eval-",delete=False) as stream:
            temp=Path(stream.name)
            json.dump(result,stream,indent=2,allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

def run_one(task,mode,runtime,image,budget_cents=100,backend="container",
            invoke=harness.execute):
    with tempfile.TemporaryDirectory(prefix="openass-eval-") as tmp:
        work=Path(tmp)
        prompt=prepare(work,task,mode)
        argv=live_smoke.plan(runtime,budget_cents)
        usage_name=".openass-eval-usage.json" if runtime=="hermes" else None
        if usage_name:
            argv[1:1]=["--usage-file",usage_name]
        # No Git state required for a read-only acceptance evaluator, but the
        # coding CLI may require git. Initialize deterministic isolated fixture.
        # Identical git baseline; never add the live-smoke proof task or
        # Open ASS instructions to the baseline condition.
        for argv_ in (
            ["git","init","-q","-b","evaluation"],
            ["git","add","solution.py","TASK.md"] +
                (["AGENTS.md"] if (work/"AGENTS.md").exists() else []),
            ["git","-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
             "commit","-q","-m","immutable evaluation start"]
        ):
            cp=subprocess.run(argv_,cwd=work,capture_output=True,text=True,timeout=20,check=False)
            if cp.returncode:raise EvaluationError("cannot prepare deterministic Git fixture")
        initial={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in work.iterdir() if p.is_file()}
        start=time.monotonic()
        call=invoke(argv,prompt,root=work,timeout=180)
        elapsed=round(time.monotonic()-start,3)
        usage=capture_usage(call,runtime,work,usage_name)
        allowed={".git","solution.py","TASK.md","AGENTS.md"}
        if native_report(work,usage_name) is not None:
            allowed.add(usage_name)
        changed=[p.relative_to(work).as_posix() for p in work.iterdir()
                 if p.name not in allowed]
        unchanged=all((work/name).is_file()
                      and hashlib.sha256((work/name).read_bytes()).hexdigest()==digest
                      for name,digest in initial.items() if name!="solution.py")
        output=verify(work,task["cases"],backend,image) if call["exit_code"]==0 else {"passed":False,"error":"agent exit nonzero"}
        accepted=output.get("passed") is True and not changed and unchanged
        return {"id":task["id"],"accepted":accepted,"elapsed_seconds":elapsed,
                "agent_exit_code":call["exit_code"],"verification":output,
                "unexpected_files":changed,"instruction_files_unchanged":unchanged,
                "usage":usage,"reported_cost_usd":(
                    usage["provider_cost_cents"]/100 if usage and
                    type(usage.get("provider_cost_cents")) is int else None),
                "estimated_cost_usd":(
                    usage["estimated_cost_cents"]/100 if usage and
                    type(usage.get("estimated_cost_cents")) is int else None),
                "start_sha256":hashlib.sha256(STARTER.encode()).hexdigest()}

def compare(base,enhanced):
    if base.get("mode")!="baseline" or enhanced.get("mode")!="openass":
        raise EvaluationError("comparison requires baseline and openass")
    for field in ("suite","harness","model_version","task_ids","starter_sha256",
                  "manifest_sha256","harness_version","budget_cents","verifier_image"):
        if base.get(field)!=enhanced.get(field):
            raise EvaluationError("comparison mismatch: "+field)
    def stats(report):
        rows=report.get("results")
        if report.get("status") not in (None,"complete"):
            raise EvaluationError("comparison requires complete reports")
        ids=report.get("task_ids")
        if (not isinstance(ids,list) or len(set(ids))!=len(ids)
                or not isinstance(rows,list) or [x.get("id") for x in rows]!=ids):
            raise EvaluationError("missing or mismatched measured outcomes")
        def total(values):
            if not all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in values):
                return None
            return round(sum(values),6)
        accepted=sum(x.get("accepted") is True for x in rows)
        costs=total([x.get("reported_cost_usd") for x in rows])
        estimates=total([x.get("estimated_cost_usd") for x in rows])
        usages=[x.get("usage") if isinstance(x.get("usage"),dict) else {} for x in rows]
        tokens=total([u.get("tokens",{}).get("total") for u in usages])
        duration=total([x.get("elapsed_seconds") for x in rows])
        coverage={}
        for usage in usages:
            key=usage.get("usage_coverage","unknown")
            coverage[key]=coverage.get(key,0)+1
        return {"accepted":accepted,"tasks":len(rows),
                "elapsed_seconds":duration,"cost_usd":costs,
                "estimated_cost_usd":estimates,"total_tokens":tokens,
                "usage_coverage":coverage,
                "api_calls":total([u.get("api_calls") for u in usages]),
                "tool_calls":total([u.get("tool_calls") for u in usages]),
                "tokens_per_accepted_task":round(tokens/accepted,2) if accepted and tokens is not None else None,
                "cost_usd_per_accepted_task":round(costs/accepted,6) if accepted and costs is not None else None,
                "estimated_cost_usd_per_accepted_task":round(estimates/accepted,6) if accepted and estimates is not None else None}
    return {"baseline":stats(base),"openass":stats(enhanced),
            "note":"All attempted tasks count toward cost per accepted outcome. Unknown usage stays null; CLI cost rounded up to cents per run, not invoices. Model version is operator-declared."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("plan")
    smoke=sub.add_parser("self-test")
    run=sub.add_parser("run")
    run.add_argument("--mode",choices=("baseline","openass"),required=True)
    run.add_argument("--harness",choices=tuple(harness.HARNESSES),required=True)
    run.add_argument("--model-version",required=True)
    run.add_argument("--image",required=True,help="Pre-pulled SHA256-pinned image containing Python for untrusted verification")
    run.add_argument("--budget-cents",type=int,default=100)
    run.add_argument("--task",action="append",default=[])
    run.add_argument("--execute",action="store_true")
    run.add_argument("--ack-paid-local-agent",action="store_true")
    run.add_argument("--out",type=Path)
    comp=sub.add_parser("compare")
    comp.add_argument("--baseline",type=Path,required=True)
    comp.add_argument("--openass",type=Path,required=True)
    a=p.parse_args()
    try:
        tasks=load()
        if a.action=="plan":result=plan(tasks)
        elif a.action=="self-test":
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                task=tasks[0]
                prepare(root,task)
                (root/"solution.py").write_text("def solve(value):\n    return ' '.join(reversed(value.split()))\n")
                result=verify(root,task["cases"],backend="unsafe-local")
                if not result["passed"]:raise EvaluationError("self-test reference failed")
                (root/"solution.py").write_text(STARTER)
                if verify(root,task["cases"],backend="unsafe-local")["passed"]:
                    raise EvaluationError("self-test accepted broken starter")
            result={"self_test":"pass","tasks":len(tasks)}
        elif a.action=="compare":
            result=compare(json.loads(a.baseline.read_text()),json.loads(a.openass.read_text()))
        else:
            selected=[t for t in tasks if not a.task or t["id"] in a.task]
            if not selected or (a.task and len(selected)!=len(set(a.task))):
                raise EvaluationError("unknown or duplicate task IDs")
            if not a.execute:
                result={"status":"dry-run","mode":a.mode,"tasks":[t["id"] for t in selected],
                        "note":"No paid inference. Add --execute --ack-paid-local-agent."}
            else:
                if not a.ack_paid_local_agent:
                    raise EvaluationError("must explicitly acknowledge paid local agent and untrusted code")
                if not shutil.which(a.harness):
                    raise EvaluationError("local harness executable unavailable")
                # Verify the digest-pinned Docker runner exists before incurring inference.
                if not isinstance(a.image,str) or not sandbox.IMAGE.fullmatch(a.image):
                    raise EvaluationError("valid digest-pinned Docker image required")
                if not shutil.which("docker"):
                    raise EvaluationError("Docker verifier not installed")
                image_check=subprocess.run(["docker","image","inspect",a.image],
                                            capture_output=True,text=True,timeout=20,check=False)
                if image_check.returncode:
                    raise EvaluationError("pre-pull the digest-pinned verifier image before paid execution")
                version=subprocess.run([a.harness,"--version"],capture_output=True,
                                       text=True,timeout=15,check=False)
                if version.returncode or not version.stdout.strip():
                    raise EvaluationError("could not identify installed harness version")
                result={"suite":"openass-coding-v1","mode":a.mode,"harness":a.harness,
                        "model_version":a.model_version,"harness_version":version.stdout.strip()[:256],
                        "budget_cents":a.budget_cents,"verifier_image":a.image,
                        "task_ids":[t["id"] for t in selected],"manifest_sha256":manifest_digest(selected),
                        "starter_sha256":hashlib.sha256(STARTER.encode()).hexdigest(),
                        "status":"partial","results":[]}
                if a.out:write_checkpoint(a.out,result)
                for task in selected:
                    result["results"].append(run_one(task,a.mode,a.harness,a.image,a.budget_cents))
                    if a.out:write_checkpoint(a.out,result)
                result["status"]="complete"
                if a.out:write_checkpoint(a.out,result)
        print(json.dumps(result,indent=2))
    except (EvaluationError,sandbox.SandboxError,live_smoke.LiveSmokeError,
            harness.HarnessError,OSError,ValueError,subprocess.TimeoutExpired) as exc:
        print("eval-suite: "+str(exc),file=sys.stderr)
        raise SystemExit(1)

if __name__=="__main__":
    main()
