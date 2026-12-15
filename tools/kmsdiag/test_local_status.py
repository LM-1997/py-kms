import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import local_status


SYSTEM = Path(r"C:\Windows\System32")


class LocalStatusTests(unittest.TestCase):
    def test_windows_uses_numeric_states_and_omits_unselected_fields(self):
        records = [
            {"Name": "Windows 专业版", "LicenseStatus": 1, "PartialProductKey": "SECRET"},
            {"Name": "Windows Server", "LicenseStatus": 5},
        ]
        query = subprocess.CompletedProcess([], 0, json.dumps(records).encode(), b"")
        with patch.object(local_status, "_run", return_value=query):
            result = local_status._windows_status(SYSTEM)
        self.assertEqual(result["state"], "ok")
        self.assertEqual(result["products"], [
            {"name": "Windows 专业版", "status": "已许可"},
            {"name": "Windows Server", "status": "通知状态"},
        ])
        self.assertNotIn("SECRET", json.dumps(result))

    def test_empty_windows_licenses_are_unavailable(self):
        query = subprocess.CompletedProcess([], 0, b"[]", b"")
        with patch.object(local_status, "_run", return_value=query):
            self.assertEqual(local_status._windows_status(SYSTEM)["state"], "unavailable")

    def test_windows_timeout_and_malformed_result_are_errors(self):
        with patch.object(local_status, "_run", side_effect=subprocess.TimeoutExpired("query", 15)):
            self.assertIn("超时", local_status._windows_status(SYSTEM)["detail"])
        query = subprocess.CompletedProcess([], 0, b'{"unexpected": true}', b"")
        with patch.object(local_status, "_run", return_value=query):
            self.assertEqual(local_status._windows_status(SYSTEM)["state"], "error")

    def test_office_script_discovery_checks_click_to_run_and_legacy_paths(self):
        environment = {
            "ProgramW6432": r"C:\Program Files",
            "ProgramFiles": r"C:\Program Files",
            "ProgramFiles(x86)": r"C:\Program Files (x86)",
        }
        expected = [
            Path(r"C:\Program Files\Microsoft Office\root\Office16\ospp.vbs"),
            Path(r"C:\Program Files (x86)\Microsoft Office\Office15\ospp.vbs"),
        ]
        if not expected[0].is_absolute():
            self.skipTest("Windows Office installation paths")
        with patch.object(Path, "is_file", autospec=True, side_effect=expected.__contains__):
            self.assertEqual(list(local_status._office_scripts(environment)), expected)

    def test_office_reports_unicode_states_without_emitting_keys(self):
        output = (
            "LICENSE NAME: Office 24, ProPlus2024VL\n"
            "LICENSE STATUS:  ---LICENSED---\n"
            "Last 5 characters of installed product key: ABC12\n"
            "许可证名称：Office 2024 标准版\n"
            "许可证状态： ---UNLICENSED---\n"
            "SKU ID: 12345678-1234-1234-1234-123456789012\n"
        )
        query = subprocess.CompletedProcess([], 0, output.encode("utf-16-le"), b"")
        script = Path("ospp.vbs")
        with patch.object(local_status, "_office_scripts", return_value=iter((script,))), \
                patch.object(local_status, "_run", return_value=query) as run:
            result = local_status._office_status(SYSTEM, {})
        self.assertEqual(run.call_args.args[0][-2:], (script, "/dstatusall"))
        self.assertEqual(result["state"], "ok")
        self.assertEqual(result["products"], [
            {"name": "Office 24, ProPlus2024VL", "status": "已许可"},
            {"name": "Office 2024 标准版", "status": "未许可"},
        ])
        self.assertNotIn("ABC12", json.dumps(result))
        self.assertNotIn("12345678", json.dumps(result))

    def test_office_no_script_no_license_and_access_denied_are_distinct(self):
        with patch.object(local_status, "_office_scripts", return_value=iter(())):
            result = local_status._office_status(SYSTEM, {})
        self.assertEqual(result["state"], "unavailable")
        self.assertIn("未找到", result["detail"])

        for output, expected_state in (
            (b"<No installed product keys detected>", "unavailable"),
            (b"ERROR CODE: 0x80070005", "error"),
        ):
            with self.subTest(state=expected_state), \
                    patch.object(local_status, "_office_scripts", return_value=iter((Path("ospp.vbs"),))), \
                    patch.object(local_status, "_run", return_value=subprocess.CompletedProcess([], 0, output, b"")):
                self.assertEqual(local_status._office_status(SYSTEM, {})["state"], expected_state)


if __name__ == "__main__":
    unittest.main()
