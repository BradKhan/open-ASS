"""Real evaluation mechanics and negative cases without model billing."""
import json
import tempfile
import unittest
from pathlib import Path
from scripts import eval_suite as ev

class EvaluationSuiteTests(unittest.TestCase):
    def test_eighteen_unique_tasks_with_held_back_cases(self):
        rows=ev.load()
        self.assertEqual(len(rows),18)
        self.assertGreaterEqual(sum(len(x["cases"]) for x in rows),54)
        self.assertEqual(len({x["id"] for x in rows}),18)
    def test_starter_fails_and_reference_solution_passes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            task=ev.load()[0]
            prompt=ev.prepare(root,task)
            self.assertNotIn("one two three",prompt)
            self.assertFalse(ev.verify(root,task["cases"],backend="unsafe-local")["passed"])
            (root/"solution.py").write_text(
                "def solve(value):\n    return ' '.join(reversed(value.split()))\n")
            self.assertTrue(ev.verify(root,task["cases"],backend="unsafe-local")["passed"])
    def test_agent_workspace_never_receives_validation_cases(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            task=ev.load()[5]
            ev.prepare(root,task,"openass")
            for p in root.rglob("*"):
                if p.is_file():self.assertNotIn('"expected"',p.read_text())
            self.assertTrue((root/"AGENTS.md").is_file())
    def test_live_runner_does_not_add_smoke_proof_or_accept_modified_task(self):
        from unittest.mock import patch
        task=ev.load()[0]
        observed=[]
        def invoke(argv,prompt,root,timeout):
            observed.append(sorted(p.name for p in root.iterdir() if p.name!=".git"))
            (root/"solution.py").write_text(
                "def solve(value):\n    return ' '.join(reversed(value.split()))\n")
            (root/"TASK.md").write_text("tampered")
            return {"exit_code":0}
        with patch.object(ev,"verify",return_value={"passed":True}):
            r=ev.run_one(task,"baseline","codex","image",invoke=invoke)
        self.assertNotIn("AGENTS.md",observed[0])
        self.assertNotIn("acceptance.txt",observed[0])
        self.assertFalse(r["accepted"])
        self.assertFalse(r["instruction_files_unchanged"])

    def test_compare_matching_records(self):
        base={"suite":"openass-coding-v1","mode":"baseline","harness":"codex",
              "model_version":"test","task_ids":["one"],
              "starter_sha256":"a"*64,
              "results":[{"id":"one","accepted":False,"elapsed_seconds":1.2,"reported_cost_usd":None}]}
        enhanced=dict(base,mode="openass",results=[
                 {"id":"one","accepted":True,"elapsed_seconds":1.5,"reported_cost_usd":None}])
        result=ev.compare(base,enhanced)
        self.assertEqual(result["baseline"]["accepted"],0)
        self.assertEqual(result["openass"]["accepted"],1)
        self.assertIsNone(result["openass"]["cost_usd"])
    def test_usage_capture_and_truncation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            call={"stdout":json.dumps({"type":"turn.completed","usage":{
                "input_tokens":100,"output_tokens":20,"cached_input_tokens":40}})}
            usage=ev.capture_usage(call,"codex",root)
            self.assertEqual(usage["tokens"]["total"],120)
            self.assertEqual(usage["tokens"]["cache_read"],40)
            self.assertIsNone(ev.capture_usage(dict(call,truncated=True),"codex",root))

    def test_checkpoint_preserves_partial_results(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"results.json"
            report={"status":"partial","results":[{"id":"one"}]}
            ev.write_checkpoint(path,report)
            self.assertEqual(json.loads(path.read_text()),report)
            report["status"]="complete"
            ev.write_checkpoint(path,report)
            self.assertEqual(json.loads(path.read_text()),report)
            self.assertEqual(list(Path(d).iterdir()),[path])

    def test_compare_counts_failed_task_usage_in_cost_per_success(self):
        def row(id_,accepted,tokens,cost):
            return {"id":id_,"accepted":accepted,"elapsed_seconds":2,
                    "reported_cost_usd":cost,
                    "usage":{"tokens":{"total":tokens},"usage_coverage":"test"}}
        base={"mode":"baseline","task_ids":["one","two"],"status":"complete",
              "results":[row("one",True,100,0.1),row("two",False,50,0.2)]}
        enhanced=dict(base,mode="openass")
        result=ev.compare(base,enhanced)["baseline"]
        self.assertEqual(result["tokens_per_accepted_task"],150)
        self.assertAlmostEqual(result["cost_usd_per_accepted_task"],0.3)
        enhanced["status"]="partial"
        with self.assertRaisesRegex(ev.EvaluationError,"complete"):
            ev.compare(base,enhanced)
        enhanced["status"]="complete"
        enhanced["results"]=[row("one",True,100,0.1),row("one",False,50,0.2)]
        with self.assertRaisesRegex(ev.EvaluationError,"mismatched"):
            ev.compare(base,enhanced)

    def test_compare_rejects_different_model(self):
        base={"suite":"x","mode":"baseline","harness":"codex","model_version":"A",
              "task_ids":[],"starter_sha256":"a","results":[]}
        enhanced=dict(base,mode="openass",model_version="B")
        with self.assertRaisesRegex(ev.EvaluationError,"model_version"):
            ev.compare(base,enhanced)
    def test_bad_docker_image_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            ev.prepare(Path(folder),ev.load()[0])
            with self.assertRaises(ev.sandbox.SandboxError):
                ev.verify(Path(folder),ev.load()[0]["cases"],backend="container",image="python:latest")
    def test_manifest_validates_all_cases(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"tasks.json"
            doc={"version":1,"tasks":ev.load()}
            doc["tasks"][1]["id"]=doc["tasks"][0]["id"]
            p.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ev.EvaluationError,"duplicate"):
                ev.load(p)
if __name__=="__main__":
    unittest.main()
