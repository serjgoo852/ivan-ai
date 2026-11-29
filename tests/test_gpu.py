import json
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.ivan_ai.gpu import detect_gpu_adapters, parse_dxgi_output


class DxgiOutputTests(unittest.TestCase):
    def test_parses_multiple_adapters_and_software_flag(self):
        payload = {"adapters": [
            {"name": "GPU A", "vendor_id": 4318, "device_id": 1,
             "dedicated_video_memory_bytes": 4096, "dedicated_system_memory_bytes": 0,
             "shared_system_memory_bytes": 8192, "software": False,
             "local_memory_budget_bytes": 6442450944, "local_memory_usage_bytes": 1073741824,
             "non_local_memory_budget_bytes": 8589934592, "non_local_memory_usage_bytes": 536870912},
            {"name": "Microsoft Basic Render Driver", "vendor_id": 0, "device_id": 0,
             "dedicated_video_memory_bytes": 0, "dedicated_system_memory_bytes": 0,
             "shared_system_memory_bytes": 8192, "software": True,
             "local_memory_budget_bytes": None, "local_memory_usage_bytes": None,
             "non_local_memory_budget_bytes": None, "non_local_memory_usage_bytes": None},
        ]}
        result = parse_dxgi_output(json.dumps(payload))
        self.assertEqual(len(result), 2)
        self.assertFalse(result[0].software)
        self.assertTrue(result[1].software)
        self.assertEqual(result[0].local_memory_budget_bytes, 6442450944)
        self.assertEqual(result[0].local_memory_usage_bytes, 1073741824)
        self.assertIsNone(result[1].local_memory_budget_bytes)

    def test_rejects_invalid_or_incomplete_json(self):
        self.assertIsNone(parse_dxgi_output("not json"))
        self.assertIsNone(parse_dxgi_output('{"adapters":[{"name":"GPU"}]}'))
        self.assertIsNone(parse_dxgi_output('{"adapters":{}}'))

    def test_rejects_boolean_as_optional_memory_value(self):
        payload = {"adapters": [{
            "name": "GPU", "vendor_id": 1, "device_id": 2,
            "dedicated_video_memory_bytes": 0, "dedicated_system_memory_bytes": 0,
            "shared_system_memory_bytes": 0, "software": False,
            "local_memory_budget_bytes": True,
        }]}
        self.assertIsNone(parse_dxgi_output(json.dumps(payload)))

    def test_missing_optional_budget_fields_remain_unknown(self):
        payload = {"adapters": [{
            "name": "GPU", "vendor_id": 1, "device_id": 2,
            "dedicated_video_memory_bytes": 0, "dedicated_system_memory_bytes": 0,
            "shared_system_memory_bytes": 0, "software": False,
        }]}
        result = parse_dxgi_output(json.dumps(payload))
        self.assertIsNone(result[0].local_memory_budget_bytes)
        self.assertIsNone(result[0].non_local_memory_usage_bytes)

    def test_rejects_boolean_as_numeric_identifier(self):
        payload = {"adapters": [{
            "name": "GPU", "vendor_id": True, "device_id": 1,
            "dedicated_video_memory_bytes": 0, "dedicated_system_memory_bytes": 0,
            "shared_system_memory_bytes": 0, "software": False,
        }]}
        self.assertIsNone(parse_dxgi_output(json.dumps(payload)))


class DxgiExecutionTests(unittest.TestCase):
    def test_non_windows_never_launches_probe(self):
        app_root = Path(".")
        with patch("app.ivan_ai.gpu.os", SimpleNamespace(name="posix")), patch(
            "app.ivan_ai.gpu.subprocess.run"
        ) as run:
            self.assertIsNone(detect_gpu_adapters(app_root))
            run.assert_not_called()

    def test_missing_binary_returns_unknown(self):
        app_root = Path(".")
        with patch("app.ivan_ai.gpu.os", SimpleNamespace(name="nt")), patch.object(
            Path, "is_file", return_value=False
        ), patch("app.ivan_ai.gpu.subprocess.run") as run:
            self.assertIsNone(detect_gpu_adapters(app_root))
            run.assert_not_called()

    def test_timeout_returns_unknown(self):
        app_root = Path(".")
        with patch("app.ivan_ai.gpu.os", SimpleNamespace(name="nt")), patch.object(
            Path, "is_file", return_value=True
        ), patch("app.ivan_ai.gpu.subprocess.run", side_effect=subprocess.TimeoutExpired("probe", 3)):
            self.assertIsNone(detect_gpu_adapters(app_root))


if __name__ == "__main__":
    unittest.main()
