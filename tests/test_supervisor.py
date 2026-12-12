"""Real subprocess supervision, cancellation and recovery tests with fake CLIs."""
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import lifecycle, supervisor

ROOT=Path(__file__).resolve().parents[1]
SIMPLE="import sys;data=sys.stdin.read();print('fixture response', len(data))"
SLOW="import sys,time;sys.stdin.read();time.sleep(10)"

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.dbpath=Path(self.tmp.name)/"tasks.sqlite3"
        self.db=lifecycle.connect(self.dbpath)
        lifecycle.create(self.db,"fixture-"+str(id(self)),42,
                         "The fixture agent process must finish with real logs",200,2)
        self.task=self.db.execute("SELECT id FROM tasks").fetchone()[0]
        lifecycle.transition(self.db,self.task,"ready","owner",0)
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def runtime(self,script):
        return (patch.object(supervisor,"safe_branch",return_value="feature/fixture"),
                patch.object(supervisor,"shutil_which",return_value=sys.executable),
                patch.object(supervisor.harness,"command",
                             return_value=[sys.executable,"-c",script]))
    def enter(self,patches):
        for p in patches:self.addCleanup(p.stop);p.start()
    def test_claim_and_attempt_are_atomic(self):
        self.enter(self.runtime(SIMPLE))
        with patch.object(supervisor.os,"getpid",return_value=456):
            rev=supervisor.claim(self.db,self.task,"worker",1,30,"codex")
        self.assertEqual(rev,2)
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"running")
        self.assertEqual(supervisor.previous(self.db,self.task)["worker_pid"],456)
        self.assertEqual(lifecycle.show(self.db,self.task)["spent"],30)

    def test_claim_rolls_back_when_attempt_insert_fails(self):
        supervisor.init(self.db)
        self.db.execute("CREATE TRIGGER block_attempt BEFORE INSERT ON attempts BEGIN SELECT RAISE(ABORT,'injected crash'); END")
        with self.assertRaises(sqlite3.DatabaseError):
            supervisor.claim(self.db,self.task,"worker",1,20,"codex")
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"ready")
        self.assertEqual(lifecycle.show(self.db,self.task)["spent"],0)
        self.assertIsNone(supervisor.previous(self.db,self.task))

    def test_atomic_claim_prevents_duplicate_workers(self):
        supervisor.claim(self.db,self.task,"first",1,20,"codex")
        with self.assertRaisesRegex(supervisor.SupervisorError,"claim lost"):
            supervisor.claim(self.db,self.task,"second",1,20,"codex")

    def test_stdin_backpressure_obeys_timeout(self):
        # Child never reads the full pipe. A synchronous stdin.write would deadlock.
        self.enter(self.runtime("import time;time.sleep(10)"))
        with patch.object(supervisor.harness,"make_prompt",return_value="x"*2000000):
            began=time.monotonic()
            result=supervisor.run(self.db,self.task,"codex","engineer","worker",root=ROOT,
                                  reserve_cents=20,execute=True,ack_unmetered=True,timeout=1)
            self.assertLess(time.monotonic()-began,8)
        self.assertEqual(result["status"],"timeout")
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"failed")

    def test_direct_cli_container_backend_reports_clean_policy_error(self):
        # The user-facing openass.py entrypoint executes supervisor.py as a script.
        # Its fallback import path must have the container sandbox module.
        task=lifecycle.show(self.db,self.task)
        cmd=[sys.executable,str(ROOT/"scripts/openass.py"),"run",
             "--db",str(self.dbpath),"run",self.task,"--harness","codex",
             "--role","engineer","--actor","worker","--reserve-cents","20",
             "--backend","container","--container-image","untrusted:latest"]
        completed=__import__("subprocess").run(cmd,cwd=ROOT,text=True,
                                              capture_output=True,timeout=20,check=False)
        self.assertNotEqual(completed.returncode,0)
        self.assertIn("digest-pinned",completed.stderr)
        self.assertNotIn("NameError",completed.stderr)
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],task["state"])

    def test_container_requires_pinned_image_before_start(self):
        from scripts import sandbox
        self.enter(self.runtime(SIMPLE))
        with self.assertRaises(sandbox.SandboxError):
            supervisor.run(self.db,self.task,"codex","engineer","worker",root=ROOT,
                           reserve_cents=30,backend="container",container_image="ubuntu:latest")
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"ready")

    def test_dry_run_does_not_charge_or_mutate(self):
        self.enter(self.runtime(SIMPLE))
        r=supervisor.run(self.db,self.task,"codex","engineer","worker",
                         reserve_cents=50,root=ROOT)
        self.assertEqual(r["status"],"dry-run")
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"ready")
        self.assertEqual(lifecycle.show(self.db,self.task)["spent"],0)
    def test_dry_run_reports_context_budget_without_mutating(self):
        self.enter(self.runtime(SIMPLE))
        with patch.object(supervisor.harness,"make_prompt",return_value="x"*1000):
            result=supervisor.run(self.db,self.task,"codex","engineer","worker",
                                  root=ROOT,reserve_cents=20,context_budget_tokens=10,
                                  context_reserve_tokens=2)
        self.assertEqual(result["status"],"dry-run")
        self.assertFalse(result["context_budget"]["within_budget"])
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"ready")
        self.assertIsNone(supervisor.previous(self.db,self.task))

    def test_context_budget_blocks_paid_execution_before_claim(self):
        self.enter(self.runtime(SIMPLE))
        with patch.object(supervisor.harness,"make_prompt",return_value="x"*1000):
            with self.assertRaisesRegex(supervisor.SupervisorError,"context budget exceeded"):
                supervisor.run(self.db,self.task,"codex","engineer","worker",root=ROOT,
                               reserve_cents=20,execute=True,ack_unmetered=True,
                               context_budget_tokens=10,context_reserve_tokens=2)
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"ready")
        self.assertIsNone(supervisor.previous(self.db,self.task))

    def test_refuses_unmetered_execution_without_ack(self):
        self.enter(self.runtime(SIMPLE))
        with self.assertRaisesRegex(supervisor.SupervisorError,"ack-unmetered"):
            supervisor.run(self.db,self.task,"codex","engineer","worker",root=ROOT,
                           reserve_cents=50,execute=True)
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"ready")
    def test_live_fake_process_to_verification(self):
        self.enter(self.runtime(SIMPLE))
        r=supervisor.run(self.db,self.task,"codex","engineer","worker",
                         root=ROOT,reserve_cents=50,execute=True,ack_unmetered=True)
        self.assertEqual(r["status"],"verifying")
        self.assertEqual(r["exit_code"],0)
        self.assertRegex(r["context_bundle_sha256"], r"^[a-f0-9]{64}$")
        self.assertGreater(r["estimated_context_tokens"], 0)
        self.assertIn("stdout_sha256",r)
        self.assertNotIn("stdout",r)
        actual=lifecycle.show(self.db,self.task)
        self.assertEqual(actual["state"],"verifying")
        self.assertEqual(actual["spent"],50)
        self.assertEqual(supervisor.previous(self.db,self.task)["status"],"verifying")
    def test_process_failure_transitions_and_allows_manual_retry(self):
        self.enter(self.runtime("import sys;sys.stdin.read();sys.exit(9)"))
        r=supervisor.run(self.db,self.task,"claude","engineer","worker",
                         root=ROOT,reserve_cents=30,execute=True,ack_unmetered=True)
        self.assertEqual(r["exit_code"],9)
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"failed")
        current=lifecycle.show(self.db,self.task)
        lifecycle.transition(self.db,self.task,"retry","owner",current["rev"])
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"ready")
    def test_real_child_cancellation(self):
        self.enter(self.runtime(SLOW))
        outcome=[]
        def worker():
            with lifecycle.connect(self.dbpath) as separate:
                outcome.append(supervisor.run(separate,self.task,"hermes","engineer","worker",
                                root=ROOT,reserve_cents=30,execute=True,ack_unmetered=True,
                                timeout=20))
        thread=threading.Thread(target=worker)
        thread.start()
        deadline=time.monotonic()+8
        while lifecycle.show(self.db,self.task)["state"]!="running" and time.monotonic()<deadline:
            time.sleep(0.03)
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"running")
        snapshot=lifecycle.show(self.db,self.task)
        lifecycle.transition(self.db,self.task,"cancel","owner",snapshot["rev"])
        thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(outcome[0]["status"],"cancelled")
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"cancelled")
    def test_stale_lease_can_be_recovered(self):
        row=lifecycle.show(self.db,self.task)
        started=lifecycle.transition(self.db,self.task,"start","worker",row["rev"])
        supervisor.init(self.db)
        self.db.execute("INSERT INTO attempts(task,revision,harness,actor,worker_pid,agent_pid,heartbeat,status) VALUES (?,?,?,?,?,?,?,?)",
                        (self.task,started["rev"],"codex","worker",91234567,91234568,time.time()-1000,"running"))
        recovered=supervisor.recover(self.db,self.task,"owner",120,
                                     process_alive=lambda pid: False)
        self.assertEqual(recovered["state"],"failed")
        self.assertEqual(supervisor.previous(self.db,self.task)["status"],"interrupted")
    def test_live_process_cannot_be_recovered(self):
        started=lifecycle.transition(self.db,self.task,"start","worker",1)
        supervisor.init(self.db)
        self.db.execute("INSERT INTO attempts(task,revision,harness,actor,worker_pid,agent_pid,heartbeat,status) VALUES (?,?,?,?,?,?,?,?)",
                        (self.task,started["rev"],"codex","worker",91234567,91234568,time.time()-1000,"running"))
        with self.assertRaisesRegex(supervisor.SupervisorError,"still alive"):
            supervisor.recover(self.db,self.task,"owner",120,
                               process_alive=lambda pid: pid==91234568)
    def test_claude_provider_reported_billing(self):
        import json
        self.enter(self.runtime("import sys,json;sys.stdin.read();print(json.dumps({'total_cost_usd':0.12}))"))
        result=supervisor.run(self.db,self.task,"claude","engineer","worker",root=ROOT,
                              reserve_cents=50,execute=True,ack_unmetered=True)
        self.assertEqual(result["provider_reported_cost_cents"],12)
        self.assertEqual(result["status"],"verifying")

    def test_codex_turn_usage_includes_cached_input_and_multiple_turns(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "codex.jsonl"
            path.write_text(
                json.dumps({"type":"turn.completed","usage":{"input_tokens":100,"cached_input_tokens":70,"output_tokens":20,"reasoning_output_tokens":4}}) + "\n" +
                json.dumps({"type":"turn.completed","usage":{"input_tokens":50,"cached_input_tokens":10,"output_tokens":5}}) + "\n" +
                json.dumps({"type":"item.started","item":{"type":"mcp_tool_call"}}) + "\n")
            usage = supervisor.usage_from_output(path, "codex")
            self.assertEqual(usage["provider"], "openai")
            self.assertEqual(usage["tokens"], {"input":150,"output":25,"total":175,"cache_read":80,"cache_write":0,"reasoning":4})
            self.assertEqual(usage["turns"], 2)
            self.assertEqual(usage["tool_calls"], 1)

    def test_codex_usage_includes_early_turns_after_long_event_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "codex-long.jsonl"
            events = [
                {"type":"turn.completed","usage":{"input_tokens":123,"cached_input_tokens":80,"output_tokens":9}}
            ]
            events.extend({"type":"item.started","item":{"type":"reasoning","index":i}} for i in range(225))
            path.write_text("\n".join(json.dumps(event) for event in events) + "\n")
            usage = supervisor.usage_from_output(path, "codex")
            self.assertEqual(usage["turns"], 1)
            self.assertEqual(usage["tokens"]["input"], 123)
            self.assertEqual(usage["tokens"]["cache_read"], 80)

    def test_claude_pretty_json_usage_is_parsed_as_one_document(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "claude-pretty.json"
            path.write_text(json.dumps({
                "total_cost_usd":0.12,"model":"claude-sonnet-4-6","num_turns":3,
                "usage":{"input_tokens":100,"cache_read_input_tokens":50,
                         "cache_creation_input_tokens":10,"output_tokens":20}
            },indent=2))
            usage = supervisor.usage_from_output(path, "claude")
            self.assertEqual(usage["provider_cost_cents"], 12)
            self.assertEqual(usage["tokens"]["input"], 160)
            self.assertEqual(usage["tokens"]["output"], 20)

    def test_hermes_usage_file_includes_auxiliary_inference(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "hermes.jsonl"
            report = Path(folder) / "usage.json"
            output.write_text(
                json.dumps({"type":"tool_use"}) + "\n" +
                json.dumps({"type":"result","provider":"openrouter","model":"openai/gpt-5.5","num_turns":3}) + "\n")
            report.write_text(json.dumps({
                "input_tokens":1000,"output_tokens":200,"cache_read_tokens":800,
                "cache_write_tokens":20,"reasoning_tokens":30,"estimated_cost_usd":0.01,
                "api_calls":3,"provider":"openrouter","model":"openai/gpt-5.5",
                "auxiliary":{"input_tokens":40,"output_tokens":5,"cache_read_tokens":10,
                             "cache_write_tokens":0,"reasoning_tokens":2,
                             "estimated_cost_usd":0.002,"api_calls":1},
                "total_including_auxiliary":{"estimated_cost_usd":0.012,
                                             "total_tokens":1245,"api_calls":4}
            }))
            usage = supervisor.usage_from_output(output,"hermes",report)
            self.assertIsNone(usage["provider_cost_cents"])
            self.assertEqual(usage["estimated_cost_cents"],2)
            self.assertEqual(usage["api_calls"],4)
            self.assertEqual(usage["usage_source"],"hermes-usage-file")
            self.assertEqual(usage["usage_coverage"],"main-plus-auxiliary")
            self.assertEqual(usage["tokens"],{"input":1040,"output":205,"total":1245,
                                              "cache_read":810,"cache_write":20,"reasoning":32})
            self.assertEqual(usage["tool_calls"],1)
            missing_stdout = Path(folder) / "missing.stdout"
            auxiliary_only = supervisor.usage_from_output(missing_stdout,"hermes",report)
            self.assertEqual(auxiliary_only["api_calls"],4)
            self.assertEqual(auxiliary_only["tokens"]["total"],1245)

    def test_supervisor_requests_hermes_usage_file(self):
        self.enter(self.runtime(SIMPLE))
        result=supervisor.run(self.db,self.task,"hermes","engineer","worker",
                              root=ROOT,reserve_cents=20,execute=True,ack_unmetered=True)
        self.assertEqual(result["status"],"verifying")
        call=supervisor.harness.command.call_args_list[-1]
        self.assertIn(".openass/runs/",call.kwargs["usage_file"])
        self.assertTrue(call.kwargs["usage_file"].endswith(".usage.json"))

    def test_claude_usage_adds_cached_tokens_to_input_total(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "claude.json"
            path.write_text(json.dumps({
                "total_cost_usd":0.12,"model":"claude-sonnet-4-6","num_turns":3,
                "usage":{"input_tokens":100,"cache_read_input_tokens":50,
                         "cache_creation_input_tokens":10,"output_tokens":20}
            }))
            usage = supervisor.usage_from_output(path, "claude")
            self.assertEqual(usage["provider_cost_cents"], 12)
            self.assertEqual(usage["provider"], "anthropic")
            self.assertEqual(usage["tokens"], {"input":160,"output":20,"total":180,
                                               "cache_read":50,"cache_write":10,"reasoning":0})

    def test_hermes_usage_keeps_estimated_cost_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hermes.jsonl"
            path.write_text(json.dumps({
                "type":"result","provider":"openrouter","model":"test-model","num_turns":2,
                "tokens":{"input":100,"output":20,"total":140,"cache_read":15,
                          "cache_write":5,"reasoning":3},
                "estimated_cost_usd":0.03
            }))
            usage = supervisor.usage_from_output(path, "hermes")
            self.assertIsNone(usage["provider_cost_cents"])
            self.assertEqual(usage["estimated_cost_cents"], 3)
            self.assertEqual(usage["tokens"], {"input":120,"output":20,"total":140,
                                               "cache_read":15,"cache_write":5,"reasoning":3})

    def test_cost_overrun_rejects_verification(self):
        self.enter(self.runtime("import sys,json;sys.stdin.read();print(json.dumps({'total_cost_usd':0.5}))"))
        result=supervisor.run(self.db,self.task,"claude","engineer","worker",root=ROOT,
                              reserve_cents=10,execute=True,ack_unmetered=True)
        self.assertEqual(result["status"],"budget-overrun")
        self.assertEqual(lifecycle.show(self.db,self.task)["state"],"failed")

    def test_output_limit_terminates_run(self):
        self.enter(self.runtime("import sys;sys.stdin.read();print('X'*2000)"))
        with patch.object(supervisor,"MAX_OUTPUT_BYTES",1000):
            result=supervisor.run(self.db,self.task,"codex","engineer","worker",root=ROOT,
                                  reserve_cents=20,execute=True,ack_unmetered=True)
        self.assertEqual(result["status"],"output-limit")

    def test_refuses_dirty_checkout(self):
        from subprocess import CompletedProcess
        fake=[CompletedProcess([],0,"feature/work\n",""),CompletedProcess([],0," M app.py\n","")]
        with patch.object(supervisor.subprocess,"run",side_effect=fake):
            with self.assertRaisesRegex(supervisor.SupervisorError,"uncommitted"):
                supervisor.safe_branch(ROOT)

    def test_refuses_to_mutate_default_branch(self):
        with patch.object(supervisor.subprocess,"run",return_value=type("R",(),{"returncode":0,"stdout":"main\n"})()):
            with self.assertRaisesRegex(supervisor.SupervisorError,"default branch"):
                supervisor.safe_branch(ROOT)

if __name__=="__main__":unittest.main()
