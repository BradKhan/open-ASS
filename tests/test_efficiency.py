import json
import tempfile
import unittest
from pathlib import Path

from scripts import efficiency


class EfficiencyTests(unittest.TestCase):
    def test_heuristic_is_labelled_and_unicode_safe(self):
        result = efficiency.estimate_tokens("hello 世界")
        self.assertGreater(result["tokens"], 0)
        self.assertFalse(result["exact_for_encoding"])
        self.assertEqual(result["tokenizer"], "utf8-bytes-div-3.5")

    def test_tiktoken_requires_model(self):
        with self.assertRaisesRegex(efficiency.EfficiencyError, "explicit supported"):
            efficiency.estimate_tokens("x", "tiktoken")

    def test_plan_measures_same_serialized_handoff_as_harness(self):
        import hashlib
        from scripts import harness
        from scripts import agents as agent_module
        result = efficiency.plan_context("engineer", 100000, ["examples/task.json"])
        bundle = agent_module.bundle("engineer", ["examples/task.json"])
        prompt = harness.make_prompt("engineer", ["examples/task.json"])
        measured = efficiency.estimate_tokens(prompt)
        self.assertEqual(result["budget"]["measured_tokens"], measured["tokens"])
        self.assertEqual(result["context_bundle_sha256"], hashlib.sha256(prompt.encode()).hexdigest())
        self.assertTrue(result["budget"]["within_budget"])
        self.assertEqual({x["path"] for x in result["sources"]},
                         {x["path"] for x in bundle["sources"]})

    def test_prompt_budget_reserves_hidden_context_and_fails_closed(self):
        within = efficiency.measure_prompt_budget("short prompt", 100, 25)
        self.assertEqual(within["budget"]["usable_tokens"], 75)
        self.assertTrue(within["budget"]["within_budget"])
        over = efficiency.measure_prompt_budget("x" * 1000, 10, 2)
        self.assertFalse(over["budget"]["within_budget"])
        with self.assertRaisesRegex(efficiency.EfficiencyError, "requires an explicit"):
            efficiency.measure_prompt_budget("x", None, 1)

    def test_plan_respects_reserved_budget_and_reports_overage(self):
        result = efficiency.plan_context("engineer", 10, reserve_tokens=2)
        self.assertFalse(result["budget"]["within_budget"])
        self.assertLess(result["budget"]["remaining_tokens"], 0)

    def test_plan_rejects_invalid_budget_and_secret_path(self):
        with self.assertRaisesRegex(efficiency.EfficiencyError, "reserve_tokens"):
            efficiency.plan_context("engineer", 10, reserve_tokens=10)
        with self.assertRaises(Exception):
            efficiency.plan_context("engineer", 1000, ["../../etc/passwd"])

    def test_usage_record_validates_otel_totals_and_cache_subsets(self):
        record = efficiency.make_record("anthropic", "claude-test", 100, 20,
                                        cache_read_input_tokens=60,
                                        cache_write_input_tokens=10,
                                        reasoning_output_tokens=5)
        self.assertEqual(record["attributes"]["gen_ai.usage.input_tokens"], 100)
        self.assertEqual(efficiency.validate_record(record), record)
        record["attributes"]["gen_ai.usage.cache_read.input_tokens"] = 101
        with self.assertRaisesRegex(efficiency.EfficiencyError, "cache token counts"):
            efficiency.validate_record(record)

    def test_usage_record_preserves_api_calls_and_coverage(self):
        record = efficiency.make_record(
            "openrouter","openai/gpt-5.5",100,20,api_calls=4,
            usage_source="hermes-usage-file",usage_coverage="main-plus-auxiliary")
        self.assertEqual(record["run"]["api_calls"],4)
        self.assertEqual(record["attributes"]["openass.usage.source"],"hermes-usage-file")
        self.assertEqual(record["attributes"]["openass.usage.coverage"],"main-plus-auxiliary")
        self.assertEqual(efficiency.validate_record(record),record)

    def test_usage_record_rejects_reasoning_above_output(self):
        with self.assertRaisesRegex(efficiency.EfficiencyError, "reasoning tokens"):
            efficiency.make_record("openai", "test", 10, 2, reasoning_output_tokens=3)

    def test_append_and_read_ledger_without_prompt_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            record = efficiency.make_record("openai", "test-model", 100, 20,
                                            cache_read_input_tokens=50,
                                            cost_usd=0.02, cost_source="provider",
                                            task_id="task-1", mode="openass")
            path = efficiency.append_record(record, Path(".openass/efficiency/usage.jsonl"), root)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            rows = efficiency.read_ledger(Path(".openass/efficiency/usage.jsonl"), root)
            self.assertEqual(rows, [record])
            self.assertNotIn("prompt", path.read_text())
            path.chmod(0o644)
            efficiency.append_record(record,Path(".openass/efficiency/usage.jsonl"),root)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertEqual(len(efficiency.read_ledger(Path(".openass/efficiency/usage.jsonl"),root)),2)

    def test_ledger_rejects_traversal_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            with self.assertRaisesRegex(efficiency.EfficiencyError, "relative"):
                efficiency.append_record(
                    efficiency.make_record("openai", "test", 1, 1),
                    Path("../outside.jsonl"), root)
            (root / "link").symlink_to(Path(outside), target_is_directory=True)
            with self.assertRaisesRegex(efficiency.EfficiencyError, "symlinks"):
                efficiency.append_record(
                    efficiency.make_record("openai", "test", 1, 1),
                    Path("link/usage.jsonl"), root)
            external_file=Path(outside)/"external.jsonl"
            external_file.write_text("{}\\n")
            (root/"usage-link.jsonl").symlink_to(external_file)
            with self.assertRaisesRegex(efficiency.EfficiencyError,"symlink"):
                efficiency.read_ledger(Path("usage-link.jsonl"),root)

    def test_report_aggregates_cost_cache_and_acceptance_without_imputation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = Path("usage.jsonl")
            rows = [
                efficiency.make_record("openai", "model-a", 100, 20,
                    cache_read_input_tokens=50, cost_usd=0.02, cost_source="provider",
                    accepted=True, duration_ms=1000, mode="openass", run_id="one",
                    api_calls=3, usage_source="provider", usage_coverage="cli-reported"),
                efficiency.make_record("openai", "model-a", 200, 10,
                    accepted=False, duration_ms=2000, mode="openass", run_id="two")
            ]
            for row in rows:
                efficiency.append_record(row, ledger, root)
            result = efficiency.report(ledger, Path("missing.sqlite3"), True, False, root)
            overall = result["overall"]
            self.assertEqual(overall["total_tokens"], 330)
            self.assertEqual(overall["cache_read_input_tokens"], 50)
            self.assertAlmostEqual(overall["cache_read_rate"], 50 / 300, places=4)
            self.assertEqual(overall["accepted"], 1)
            self.assertEqual(overall["accepted_tasks"],1)
            self.assertEqual(overall["acceptance_observations"],2)
            self.assertEqual(overall["api_calls"],3)
            self.assertEqual(overall["usage_coverage"],{"cli-reported":1})
            self.assertEqual(overall["tokens_per_accepted_task"],120)
            self.assertEqual(overall["runs_per_accepted_task"],1)
            self.assertAlmostEqual(overall["provider_reported_cost_usd_per_accepted_task"],0.02)
            self.assertAlmostEqual(overall["provider_reported_cost_usd"], 0.02)
            self.assertEqual(overall["runs_with_unknown_cost"], 1)

    def test_accepted_task_metrics_include_retries_without_counting_attempts_as_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ledger=Path("retries.jsonl")
            rows=[
                efficiency.make_record("openai","m",100,10,accepted=True,
                    status="failed",task_id="task-one",run_id="task-one:1"),
                efficiency.make_record("openai","m",200,20,accepted=True,
                    status="completed",task_id="task-one",run_id="task-one:2"),
                efficiency.make_record("openai","m",500,50,accepted=False,
                    status="failed",task_id="task-two",run_id="task-two:1")
            ]
            for row in rows:
                efficiency.append_record(row,ledger,root)
            result=efficiency.report(ledger,Path("missing.sqlite3"),True,False,root)["overall"]
            self.assertEqual(result["accepted"],1)
            self.assertEqual(result["acceptance_observations"],2)
            self.assertEqual(result["tokens_per_accepted_task"],330)
            self.assertEqual(result["runs_per_accepted_task"],2)
            self.assertEqual(result["rework_attempts_on_accepted_tasks"],1)

    def test_supervisor_attempts_inherit_final_task_acceptance(self):
        import time
        from scripts import lifecycle, supervisor
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            db_path=root/".openass"/"tasks.sqlite3"
            db=lifecycle.connect(db_path)
            lifecycle.create(db,"task-one",42,"Verify the accepted behavior",budget=1000)
            lifecycle.transition(db,"task-one","ready","owner",0)
            lifecycle.transition(db,"task-one","start","agent",1)
            lifecycle.transition(db,"task-one","verify","agent",2)
            lifecycle.transition(db,"task-one","review","agent",3,head_sha="a"*40)
            lifecycle.transition(db,"task-one","accept","reviewer",4,verified=True)
            supervisor.init(db)
            for revision,status,input_tokens,output_tokens in (
                (2,"failed",100,10),(3,"verifying",200,20)
            ):
                result={
                    "provider":"openai","model":"gpt-test",
                    "tokens":{"input":input_tokens,"output":output_tokens,
                              "cache_read":0,"cache_write":0,"reasoning":0},
                    "api_calls":2,"tool_calls":1,"duration_ms":100,
                    "usage_source":"codex-turn-completed","usage_coverage":"codex-cli-reported"
                }
                db.execute(
                    "INSERT INTO attempts(task,revision,harness,actor,worker_pid,heartbeat,status,result_json) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("task-one",revision,"codex","agent",1234,time.time(),status,json.dumps(result))
                )
            db.close()
            records=efficiency._attempt_records(Path(".openass/tasks.sqlite3"),root)
            self.assertEqual(len(records),2)
            self.assertTrue(all(record["run"]["accepted"] is True for record in records))
            overall=efficiency._stats(records)
            self.assertEqual(overall["accepted_tasks"],1)
            self.assertEqual(overall["tokens_per_accepted_task"],330)
            self.assertEqual(overall["rework_attempts_on_accepted_tasks"],1)
            self.assertEqual(overall["api_calls"],4)

    def test_schema_accepts_normalized_record(self):
        import jsonschema
        schema = json.loads((efficiency.ROOT / "contracts/usage.schema.json").read_text())
        record = efficiency.make_record("openai", "model", 10, 3)
        jsonschema.validate(record, schema)

    def test_check(self):
        self.assertTrue(efficiency.check())


if __name__ == "__main__":
    unittest.main()
