import contextlib
import io
from pathlib import Path
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import dns.name
import dns.resolver

import kmsdiag


CATALOG = """<KmsData>
  <AppItem DisplayName="Office">
    <KmsItem DisplayName="Office 2019" DefaultKmsProtocol="6.0">
      <SkuItem DisplayName="Office Standard 2019"/>
    </KmsItem>
    <KmsItem DisplayName="Office 2024" DefaultKmsprotocol="6.0">
      <SkuItem DisplayName="Office LTSC Professional Plus 2024"/>
      <SkuItem DisplayName="Office LTSC Standard 2024"/>
    </KmsItem>
  </AppItem>
  <AppItem DisplayName="Windows">
    <KmsItem DisplayName="Windows Server 2025" DefaultKmsProtocol="6.0">
      <SkuItem DisplayName="Windows Server 2025 Datacenter"/>
    </KmsItem>
  </AppItem>
</KmsData>"""


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = kmsdiag.main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_catalog_is_offline_and_accepts_historical_alias(self):
        with patch.object(kmsdiag.ET, "parse", wraps=lambda _: kmsdiag.ET.ElementTree(kmsdiag.ET.fromstring(CATALOG))), \
             patch.object(kmsdiag.socket, "create_connection") as connect, \
             patch.object(kmsdiag.dns.resolver, "resolve") as resolve:
            code, output, _ = self.run_cli("catalog", "Office2019")
        self.assertEqual(code, 0)
        self.assertIn("Office Standard 2019", output)
        self.assertNotIn("Office 2024", output)
        connect.assert_not_called()
        resolve.assert_not_called()

    def test_sku_filter_addresses_a_specific_ltsc_edition(self):
        with patch.object(kmsdiag.ET, "parse", return_value=kmsdiag.ET.ElementTree(kmsdiag.ET.fromstring(CATALOG))):
            code, output, _ = self.run_cli("catalog", "Office LTSC 2024", "--sku", "professional plus")
        self.assertEqual(code, 0)
        self.assertIn("Office LTSC Professional Plus 2024", output)
        self.assertIn("6.0", output)
        self.assertNotIn("Standard", output)

    def test_unknown_product_returns_error(self):
        with patch.object(kmsdiag.ET, "parse", return_value=kmsdiag.ET.ElementTree(kmsdiag.ET.fromstring(CATALOG))):
            code, _, error = self.run_cli("catalog", "Office2099")
        self.assertEqual(code, 1)
        self.assertIn("Office2099", error)

    def test_catalog_uses_bundled_resource(self):
        self.assertEqual(kmsdiag.CATALOG_PATH, Path(kmsdiag.__file__).with_name("KmsCatalog.xml"))

    def test_domain_with_no_srv_records_never_connects(self):
        with patch.object(kmsdiag.dns.resolver, "resolve", side_effect=dns.resolver.NoAnswer) as resolve, \
             patch.object(kmsdiag.socket, "create_connection") as connect:
            code, output, _ = self.run_cli("check", "--domain", "example.test")
        self.assertEqual(code, 1)
        self.assertIn("无 SRV 记录", output)
        resolve.assert_called_once_with("_vlmcs._tcp.example.test.", "SRV", lifetime=3, search=False)
        connect.assert_not_called()

    def test_domain_connects_to_srv_host_and_port_without_sending_data(self):
        record = SimpleNamespace(priority=10, target=dns.name.from_text("kms.example.test."), port=1689)
        connection = MagicMock()
        with patch.object(kmsdiag.dns.resolver, "resolve", return_value=[record]), \
             patch.object(kmsdiag.socket, "create_connection", return_value=connection) as connect:
            code, output, _ = self.run_cli("check", "--domain", "example.test")
        self.assertEqual(code, 0)
        self.assertIn("kms.example.test:1689", output)
        connect.assert_called_once_with(("kms.example.test", 1689), timeout=3)
        connection.__enter__.return_value.send.assert_not_called()
        connection.__enter__.return_value.sendall.assert_not_called()
        connection.__enter__.return_value.recv.assert_not_called()

    def test_srv_root_target_means_unavailable(self):
        record = SimpleNamespace(priority=0, target=dns.name.root, port=0)
        with patch.object(kmsdiag.dns.resolver, "resolve", return_value=[record]), \
             patch.object(kmsdiag.socket, "create_connection") as connect:
            code, output, _ = self.run_cli("check", "--domain", "example.test")
        self.assertEqual(code, 1)
        self.assertIn("未提供可用的服务端点", output)
        connect.assert_not_called()

    def test_direct_host_defaults_to_61688(self):
        with patch.object(kmsdiag.socket, "create_connection") as connect:
            code, output, _ = self.run_cli("check", "--host", "localhost")
        self.assertEqual(code, 0)
        self.assertIn("[TCP] localhost:61688", output)
        connect.assert_called_once_with(("localhost", 61688), timeout=3)

    def test_direct_host_accepts_1688_override(self):
        with patch.object(kmsdiag.socket, "create_connection") as connect:
            code, output, _ = self.run_cli("check", "--host", "localhost", "--port", "1688")
        self.assertEqual(code, 0)
        self.assertIn("[TCP] localhost:1688", output)
        connect.assert_called_once_with(("localhost", 1688), timeout=3)

    def test_tcp_timeout_uses_selected_timeout(self):
        with patch.object(kmsdiag.socket, "create_connection", side_effect=socket.timeout) as connect:
            code, output, _ = self.run_cli("check", "--host", "localhost", "--port", "1689", "--timeout", "0.5")
        self.assertEqual(code, 1)
        self.assertIn("连接超时", output)
        connect.assert_called_once_with(("localhost", 1689), timeout=0.5)


if __name__ == "__main__":
    unittest.main()
