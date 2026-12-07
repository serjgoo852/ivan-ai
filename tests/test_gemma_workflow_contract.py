import unittest
from pathlib import Path


class GemmaWorkflowFfmpegSetupContractTests(unittest.TestCase):
    def test_ffmpeg_setup_does_not_call_unsupported_refreshenv(self):
        workflow = (
            Path(__file__).resolve().parents[1]
            / ".github"
            / "workflows"
            / "local-model-smoke-test.yml"
        ).read_text(encoding="utf-8")

        self.assertIn("choco install ffmpeg -y --no-progress", workflow)
        self.assertIn("$chocoExitCode = $LASTEXITCODE", workflow)
        self.assertIn('$chocoBin = Join-Path $env:ChocolateyInstall "bin"', workflow)
        self.assertIn('$env:Path = "$chocoBin;$env:Path"', workflow)
        self.assertIn("Get-Command ffmpeg.exe -ErrorAction Stop", workflow)
        self.assertNotIn("\n            refreshenv\n", workflow)


if __name__ == "__main__":
    unittest.main()
