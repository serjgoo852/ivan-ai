from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from tools.learning_lab_dispatch import (
    GitHubActionsClient,
    _run_unit_gate,
    _missing_required_artifacts,
    classify_run,
    find_active_run,
    run_lab,
    redact_secret,
    required_artifacts,
    select_new_run,
)


class LearningLabDispatchTests(unittest.TestCase):
    def test_selects_only_new_run_for_exact_branch_and_sha(self):
        runs = [
            {"id": 10, "head_branch": "integration/lab", "head_sha": "abc", "event": "workflow_dispatch"},
            {"id": 11, "head_branch": "integration/lab", "head_sha": "old", "event": "workflow_dispatch"},
            {"id": 12, "head_branch": "other", "head_sha": "abc", "event": "workflow_dispatch"},
            {"id": 13, "head_branch": "integration/lab", "head_sha": "abc", "event": "push"},
        ]
        selected = select_new_run(runs, {10}, "abc", "integration/lab")
        self.assertIsNone(selected)
        runs.append({"id": 14, "head_branch": "integration/lab", "head_sha": "abc", "event": "workflow_dispatch"})
        self.assertEqual(select_new_run(runs, {10}, "abc", "integration/lab")["id"], 14)

    def test_reuses_active_run_for_same_sha_and_blocks_different_sha(self):
        runs = [
            {"id": 20, "head_branch": "integration/lab", "head_sha": "old", "event": "workflow_dispatch", "status": "in_progress"},
            {"id": 21, "head_branch": "integration/lab", "head_sha": "new", "event": "workflow_dispatch", "status": "queued"},
        ]
        same_sha, other_sha = find_active_run(runs, "new", "integration/lab")
        self.assertEqual(same_sha["id"], 21)
        self.assertIsNone(other_sha)
        same_sha, other_sha = find_active_run(runs[:1], "new", "integration/lab")
        self.assertIsNone(same_sha)
        self.assertEqual(other_sha["id"], 20)

    def test_classifies_terminal_and_nonterminal_run_states(self):
        cases = [
            ({"status": "queued", "conclusion": None}, "QUEUED"),
            ({"status": "in_progress", "conclusion": None}, "IN_PROGRESS"),
            ({"status": "completed", "conclusion": "success"}, "PASS"),
            ({"status": "completed", "conclusion": "cancelled"}, "CANCELLED"),
            ({"status": "completed", "conclusion": "timed_out"}, "FAIL"),
            ({"status": "completed", "conclusion": "failure"}, "FAIL"),
            ({"status": "waiting", "conclusion": None}, "IN_PROGRESS"),
            ({"status": "unknown", "conclusion": None}, "UNKNOWN"),
        ]
        for run, expected in cases:
            with self.subTest(run=run):
                self.assertEqual(classify_run(run), expected)

    def test_required_artifacts_cover_installer_both_gui_videos_and_real_model_logs(self):
        self.assertEqual(required_artifacts("windows-package.yml"), ("IvanAI-Setup-", "IvanAI-Windows-folder-"))
        self.assertEqual(required_artifacts("windows-gui-recording.yml"), ("IvanAI-Windows-GUI-MP4",))
        self.assertEqual(required_artifacts("local-model-smoke-test.yml"), ("IvanAI-Real-Gemma3-4B-GUI-", "ivan-local-model-smoke-test"))

    def test_redacts_token_from_api_error_text(self):
        self.assertEqual(redact_secret("request failed: secret-token-123", "secret-token-123"), "request failed: [REDACTED]")

    def test_dispatch_posts_exact_ref_without_logging_token(self):
        captured = {}

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b""

        def opener(request, timeout):
            captured["url"] = request.full_url
            captured["method"] = request.get_method()
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["auth"] = request.get_header("Authorization") or request.get_header("authorization")
            return Response()

        client = GitHubActionsClient("secret-token", "owner/repo", opener=opener)
        client.dispatch("windows-package.yml", "feature/lab")
        self.assertEqual(captured["method"], "POST")
        self.assertTrue(captured["url"].endswith("/actions/workflows/windows-package.yml/dispatches"))
        self.assertEqual(captured["body"], {"ref": "feature/lab"})
        self.assertEqual(captured["auth"], "Bearer secret-token")

    def test_list_runs_filters_to_branch_and_manual_dispatch(self):
        captured = {}

        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b'{"workflow_runs": []}'

        def opener(request, timeout):
            captured["url"] = request.full_url
            captured["method"] = request.get_method()
            return Response()

        client = GitHubActionsClient("secret-token", "owner/repo", opener=opener)
        self.assertEqual(client.list_runs("windows-package.yml", "feature/lab"), [])
        self.assertEqual(captured["method"], "GET")
        self.assertIn("branch=feature%2Flab", captured["url"])
        self.assertIn("event=workflow_dispatch", captured["url"])

    def test_list_jobs_and_artifacts_read_github_run_evidence(self):
        responses = [
            b'{"jobs": [{"name": "package", "status": "completed", "conclusion": "failure", "steps": []}]}',
            b'{"artifacts": [{"id": 9, "name": "IvanAI-Setup-sha", "expired": false}]}',
        ]
        requested = []

        class Response:
            def __init__(self, body):
                self.body = body
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return self.body

        def opener(request, timeout):
            requested.append(request.full_url)
            return Response(responses.pop(0))

        client = GitHubActionsClient("secret-token", "owner/repo", opener=opener)
        self.assertEqual(client.list_jobs(77)[0]["name"], "package")
        self.assertEqual(client.list_artifacts(77)[0]["id"], 9)
        self.assertTrue(requested[0].endswith("/actions/runs/77/jobs?per_page=100"))
        self.assertTrue(requested[1].endswith("/actions/runs/77/artifacts?per_page=100"))

    def test_missing_artifact_detector_rejects_expired_or_missing_video(self):
        artifacts = [
            {"name": "IvanAI-Windows-GUI-MP4", "expired": True},
            {"name": "debug-logs", "expired": False},
        ]
        self.assertEqual(
            _missing_required_artifacts("windows-gui-recording.yml", artifacts),
            ["IvanAI-Windows-GUI-MP4"],
        )

    def test_unit_gate_fails_when_project_source_directory_is_missing(self):
        import tools.learning_lab_dispatch as lab_dispatch

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tools").mkdir()
            (root / "run_ivan_ai.py").write_text("", encoding="utf-8")
            with patch.object(lab_dispatch, "ROOT", root):
                report = _run_unit_gate(root / "artifacts")
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["phase"], "preflight")
        self.assertIn("app", report["error"])

    @patch("tools.learning_lab_dispatch.subprocess.run")
    def test_compile_failure_blocks_unit_suite(self, run_process):
        run_process.return_value.returncode = 1
        run_process.return_value.stdout = "SyntaxError: invalid syntax"
        run_process.return_value.stderr = ""
        with TemporaryDirectory() as tmp:
            report = _run_unit_gate(Path(tmp))
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["phase"], "compileall")
        self.assertEqual(run_process.call_count, 1)

    @patch("tools.learning_lab_dispatch.subprocess.run")
    def test_compile_timeout_blocks_unit_suite(self, run_process):
        run_process.side_effect = subprocess.TimeoutExpired("compileall", 300, output=b"still compiling")
        with TemporaryDirectory() as tmp:
            report = _run_unit_gate(Path(tmp))
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["phase"], "compileall")
        self.assertEqual(report["exit_code"], 124)
        self.assertEqual(run_process.call_count, 1)

    def test_api_error_does_not_expose_bearer_token(self):
        token = "secret-token"

        def opener(request, timeout):
            raise HTTPError(request.full_url, 403, "Forbidden", {}, None)

        client = GitHubActionsClient(token, "owner/repo", opener=opener)
        with self.assertRaises(RuntimeError) as raised:
            client.dispatch("windows-package.yml", "main")
        self.assertNotIn(token, str(raised.exception))

    def test_run_lab_dispatches_three_children_and_writes_aggregate_reports(self):
        class FakeClient:
            def __init__(self):
                self.runs = {}
                self.dispatched = []

            def list_runs(self, workflow, branch):
                return [self.runs[workflow]] if workflow in self.runs else []

            def dispatch(self, workflow, ref):
                self.dispatched.append((workflow, ref))
                self.runs[workflow] = {
                    "id": 100 + len(self.dispatched),
                    "head_branch": ref,
                    "head_sha": "sha-123",
                    "event": "workflow_dispatch",
                    "status": "queued",
                    "conclusion": None,
                    "html_url": f"https://github.com/owner/repo/actions/runs/{100 + len(self.dispatched)}",
                }

            def get_run(self, run_id):
                workflow = next(name for name, run in self.runs.items() if run["id"] == run_id)
                run = dict(self.runs[workflow])
                run.update({"status": "completed", "conclusion": "success"})
                return run

            def list_artifacts(self, run_id):
                workflow = next(name for name, run in self.runs.items() if run["id"] == run_id)
                names = {
                    "windows-package.yml": ["IvanAI-Setup-sha", "IvanAI-Windows-folder-sha"],
                    "windows-gui-recording.yml": ["IvanAI-Windows-GUI-MP4"],
                    "local-model-smoke-test.yml": ["IvanAI-Real-Gemma3-4B-GUI-200", "ivan-local-model-smoke-test"],
                }[workflow]
                return [{"id": i + 1, "name": name, "expired": False} for i, name in enumerate(names)]

            def list_jobs(self, run_id):
                return [{"name": "windows-checks", "status": "completed", "conclusion": "success", "steps": []}]

        with TemporaryDirectory() as tmp:
            client = FakeClient()
            report = run_lab(
                "owner/repo", "integration/lab", "sha-123", "secret-token", Path(tmp),
                client=client, sleeper=lambda _: None,
                unit_runner=lambda _: {"status": "PASS", "exit_code": 0},
            )
            self.assertEqual(report["overall_status"], "PASS")
            self.assertEqual(len(client.dispatched), 3)
            self.assertTrue(all(ref == "integration/lab" for _, ref in client.dispatched))
            self.assertTrue(all(child["status"] == "PASS" for child in report["children"]))
            self.assertTrue(all(child["jobs"][0]["conclusion"] == "success" for child in report["children"]))
            self.assertEqual(len(list(Path(tmp).glob("ivan-learning-lab-*.json"))), 1)
            self.assertEqual(len(list(Path(tmp).glob("ivan-learning-lab-*.md"))), 1)

    def test_run_lab_does_not_cancel_an_active_run_on_another_sha(self):
        class ActiveRunClient:
            def __init__(self):
                self.dispatched = []
            def list_runs(self, workflow, branch):
                if workflow == "windows-package.yml":
                    return [{"id": 77, "head_branch": branch, "head_sha": "older-sha", "event": "workflow_dispatch", "status": "in_progress", "html_url": "https://github.com/owner/repo/actions/runs/77"}]
                return []
            def dispatch(self, workflow, ref):
                self.dispatched.append((workflow, ref))

        with TemporaryDirectory() as tmp:
            client = ActiveRunClient()
            fake_time = [0.0]
            def fake_sleep(seconds):
                fake_time[0] += seconds
            report = run_lab(
                "owner/repo", "integration/lab", "new-sha", "secret-token", Path(tmp),
                client=client, sleeper=fake_sleep, clock=lambda: fake_time[0],
                unit_runner=lambda _: {"status": "PASS", "exit_code": 0},
            )
            package = report["children"][0]
            self.assertEqual(package["status"], "BLOCKED_ACTIVE_RUN")
            self.assertIn("refusing to dispatch", package["error"])
            self.assertNotIn(("windows-package.yml", "integration/lab"), client.dispatched)

    def test_run_lab_blocks_windows_jobs_when_unit_gate_fails(self):
        class NeverDispatchClient:
            dispatched = False
            def list_runs(self, workflow, branch):
                return []
            def dispatch(self, workflow, ref):
                self.dispatched = True

        with TemporaryDirectory() as tmp:
            client = NeverDispatchClient()
            report = run_lab(
                "owner/repo", "integration/lab", "sha-123", "secret-token", Path(tmp),
                client=client, unit_runner=lambda _: {"status": "FAIL", "exit_code": 1},
            )
            self.assertEqual(report["overall_status"], "FAIL")
            self.assertEqual(report["children"], [])
            self.assertFalse(client.dispatched)
            self.assertIn("blocked_reason", report)

    def test_run_lab_marks_unfinished_child_as_timeout(self):
        class SlowClient:
            def __init__(self):
                self.runs = {}
            def list_runs(self, workflow, branch):
                return [self.runs[workflow]] if workflow in self.runs else []
            def dispatch(self, workflow, ref):
                run_id = len(self.runs) + 1
                self.runs[workflow] = {"id": run_id, "head_branch": ref, "head_sha": "sha-123", "event": "workflow_dispatch", "status": "queued", "html_url": f"https://github.com/owner/repo/actions/runs/{run_id}"}
            def get_run(self, run_id):
                return next(run for run in self.runs.values() if run["id"] == run_id)

        with TemporaryDirectory() as tmp:
            fake_time = [0.0]
            def fake_sleep(seconds):
                fake_time[0] += seconds
            report = run_lab(
                "owner/repo", "integration/lab", "sha-123", "secret-token", Path(tmp),
                poll_interval=60, timeout_seconds=120, client=SlowClient(),
                sleeper=fake_sleep, clock=lambda: fake_time[0],
                unit_runner=lambda _: {"status": "PASS", "exit_code": 0},
            )
            self.assertEqual(report["overall_status"], "FAIL")
            self.assertTrue(all(child["status"] == "TIMEOUT" for child in report["children"]))

    def test_run_lab_fails_when_a_successful_child_omits_required_video(self):
        class MissingVideoClient:
            def __init__(self):
                self.runs = {}
            def list_runs(self, workflow, branch):
                return [self.runs[workflow]] if workflow in self.runs else []
            def dispatch(self, workflow, ref):
                run_id = len(self.runs) + 1
                self.runs[workflow] = {"id": run_id, "head_branch": ref, "head_sha": "sha-123", "event": "workflow_dispatch", "status": "queued", "html_url": "https://github.com/owner/repo/actions/runs/1"}
            def get_run(self, run_id):
                run = next(run for run in self.runs.values() if run["id"] == run_id)
                return {**run, "status": "completed", "conclusion": "success"}
            def list_artifacts(self, run_id):
                workflow = next(name for name, run in self.runs.items() if run["id"] == run_id)
                names = {
                    "windows-package.yml": ["IvanAI-Setup-sha", "IvanAI-Windows-folder-sha"],
                    "windows-gui-recording.yml": [],
                    "local-model-smoke-test.yml": ["IvanAI-Real-Gemma3-4B-GUI-200", "ivan-local-model-smoke-test"],
                }[workflow]
                return [{"id": i + 1, "name": name, "expired": False} for i, name in enumerate(names)]
            def list_jobs(self, run_id):
                return []

        with TemporaryDirectory() as tmp:
            report = run_lab(
                "owner/repo", "integration/lab", "sha-123", "secret-token", Path(tmp),
                client=MissingVideoClient(), sleeper=lambda _: None,
                unit_runner=lambda _: {"status": "PASS", "exit_code": 0},
            )
            gui = next(child for child in report["children"] if child["workflow"] == "windows-gui-recording.yml")
            self.assertEqual(gui["status"], "FAIL_EVIDENCE")
            self.assertEqual(gui["missing_artifacts"], ["IvanAI-Windows-GUI-MP4"])
            self.assertEqual(report["overall_status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
