from __future__ import annotations

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "windows-checks.yml"


def top_level_trigger_keys(source: str) -> set[str]:
    lines = source.splitlines()
    start = next(index for index, line in enumerate(lines) if line == "on:")
    keys = set()
    for line in lines[start + 1:]:
        if line and not line.startswith(" ") and not line.startswith("#"):
            break
        match = re.match(r"^  ([A-Za-z0-9_-]+):", line)
        if match:
            keys.add(match.group(1))
    return keys


class LearningLabWorkflowTests(unittest.TestCase):
    def test_lab_workflow_has_manual_trigger_and_least_privilege(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(top_level_trigger_keys(source), {"workflow_dispatch"})
        self.assertIn("name: Ivan AI Learning Lab", source)
        self.assertRegex(source, r"(?m)^permissions:\n  contents: read\n  actions: write$")
        self.assertIn("GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}", source)
        self.assertIn("--repo \"${{ github.repository }}\"", source)
        self.assertIn("--ref \"${{ github.ref_name }}\"", source)
        self.assertIn("--sha \"${{ github.sha }}\"", source)

    def test_lab_workflow_always_uploads_its_reports(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertRegex(source, r"(?s)name: Upload Learning Lab reports.*?if: always\(\).*?actions/upload-artifact@v4")
        self.assertIn("artifacts/learning-lab/", source)


if __name__ == "__main__":
    unittest.main()
