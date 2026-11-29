import unittest
from unittest.mock import patch
from pathlib import Path
import json
import subprocess

from app.ivan_ai.gpu import parse_dxgi_output, detect_gpu_adapters, GpuAdapter


class DxgiOutputTests(unittest.TestCase):
    def test_parses_multiple_adapters_and_software_flag(self):
        payload = {"adapters": [
            {"name": "GPU A", "vendor_id": 4318, "device_id": 1,
             "dedicated_video_memory_bytes": 4096, "dedicated_system_memory_bytes": 0,
             "shared_system_memory_bytes": 8192, "software": False},
            {"name": "Microsoft Basic Render Driver", "vendor_id": 0, "device_id": 0,
             "dedicated_video_memory_bytes": 0, "dedicated_system_memory_bytes": 0,
             "shared_system_memory_bytes": 8192, "software": True},
        ]}
        result = parse_dxgi_output(json.dumps(payload))
        self.assertEqual(len(result), 2)
        self.assertFalse(result[0].software)
        self.assertTrue(result[1].software)

    def test_rejects_invalid_or_incomplete_json(self):
        self.assertIsNone(parse_dxgi_output("not json"))
        self.assertIsNone(parse_dxgi_output('{"adapters":[{"name":"GPU"}]}'))
        self.assertIsNone(parse_dxgi_output('{"adapters":{}}'))

    def test_rejects_boolean_as_numeric_identifier(self):
        payload = {"adapters": [{
            "name": "GPU", "vendor_id": True, "device_id": 1,
            "dedicated_video_memory_bytes": 0, "dedicated_system_memory_bytes": 0,
            "shared_system_memory_bytes": 0, "software": False,
        }]}
        self.assertIsNone(parse_dxgi_output(json.dumps(payload)))


class DxgiExecutionTests(unittest.TestCase):
    def test_non_windows_never_launches_probe(self):
        with patch("app.ivan_ai.gpu.os.name", "posix"), patch(
            "app.ivan_ai.gpu.subprocess.run"
        ) as run:
            self.assertIsNone(detect_gpu_adapters(Path(".")))
            run.assert_not_called()

    def test_missing_binary_returns_unknown(self):
        with patch("app.ivan_ai.gpu.os.name", "nt"), patch.object(
            Path, "is_file", return_value=False
        ), patch("app.ivan_ai.gpu.subprocess.run") as run:
            self.assertIsNone(detect_gpu_adapters(Path(".")))
            run.assert_not_called()

    def test_timeout_returns_unknown(self):
        with patch("app.ivan_ai.gpu.os.name", "nt"), patch.object(
            Path, "is_file", return_value=True
        ), patch("app.ivan_ai.gpu.subprocess.run", side_effect=subprocess.TimeoutExpired("probe", 3)):
            self.assertIsNone(detect_gpu_adapters(Path(".")))


if __name__ == "__main__":
    unittest.main()
