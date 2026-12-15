"""Offline product catalog and passive Windows KMS diagnostics."""

import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import socket
import sys
import xml.etree.ElementTree as ET

import dns.exception
import dns.resolver


CATALOG_PATH = Path(__file__).with_name("KmsCatalog.xml")
DEFAULT_DIRECT_PORT = 61688
PRODUCT_ALIASES = {
    "officeltsc2021": "Office 2021",
    "officeltsc2024": "Office 2024",
    "windows8": "Windows 8 (Volume)",
    "windows81": "Windows 8.1 (Volume)",
    "windows10": "Windows 10/11 2015 (Volume)",
}


@dataclass(frozen=True)
class Product:
    name: str
    protocol: str
    editions: tuple[str, ...]


@dataclass(frozen=True, order=True)
class ServiceEndpoint:
    priority: int
    host: str
    port: int


def load_catalog(path: Path) -> list[Product]:
    root = ET.parse(path).getroot()
    products = [
        Product(
            name=item.attrib["DisplayName"],
            protocol=item.get("DefaultKmsProtocol") or item.get("DefaultKmsprotocol", ""),
            editions=tuple(sku.attrib["DisplayName"] for sku in item.findall("SkuItem")),
        )
        for item in root.findall("./AppItem/KmsItem")
    ]
    if not products:
        raise ValueError("产品目录中没有产品条目")
    return products


def normalized_name(name: str) -> str:
    return "".join(char for char in name.casefold() if char.isalnum())


def show_catalog(product_filter: str | None, sku_filter: str | None) -> int:
    try:
        products = load_catalog(CATALOG_PATH)
    except (OSError, ET.ParseError, KeyError, ValueError) as error:
        print(f"无法读取产品目录：{error}", file=sys.stderr)
        return 1

    if product_filter is not None:
        filter_name = normalized_name(product_filter)
        alias = PRODUCT_ALIASES.get(filter_name, product_filter)
        alias_name = normalized_name(alias)
        products = [product for product in products if normalized_name(product.name) == alias_name]
        if not products:
            print(f"未找到产品：{product_filter}。可用 catalog 查看产品列表。", file=sys.stderr)
            return 1

    needle = normalized_name(sku_filter) if sku_filter is not None else None
    if needle == "":
        print("版本筛选至少需要一个字母或数字。", file=sys.stderr)
        return 1
    show_editions = product_filter is not None or needle is not None
    found = False
    for product in products:
        editions = product.editions
        if needle is not None:
            editions = tuple(name for name in editions if needle in normalized_name(name))
            if not editions:
                continue
        found = True
        protocol = f"协议 {product.protocol}，" if product.protocol else ""
        print(f"{product.name}（{protocol}{len(editions)} 个版本）")
        if show_editions:
            for edition in editions:
                print(f"  {edition}")
    if not found:
        print(f"未找到匹配的版本：{sku_filter}。", file=sys.stderr)
    return 0 if found else 1


def discover_services(query: str, timeout: float) -> tuple[ServiceEndpoint, ...]:
    records = dns.resolver.resolve(query, "SRV", lifetime=timeout, search=False)
    return tuple(sorted({
        ServiceEndpoint(record.priority, record.target.to_text(omit_final_dot=True), record.port)
        for record in records
        if record.target.to_text() != "."
    }))


def check_connectivity(host: str | None, domain: str | None, port: int, timeout: float) -> int:
    if domain is not None:
        query = f"_vlmcs._tcp.{domain.rstrip('.')}."
        try:
            endpoints = discover_services(query, timeout)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            print(f"[DNS] {query}  无 SRV 记录。")
            return 1
        except dns.exception.Timeout:
            print(f"[DNS] {query}  查询超时。")
            return 1
        except (dns.exception.DNSException, OSError, UnicodeError) as error:
            print(f"[DNS] {query}  查询失败（{error}）。")
            return 1
        if not endpoints:
            print(f"[DNS] {query}  未提供可用的服务端点。")
            return 1
        print(f"[DNS] {query}  找到 {len(endpoints)} 个服务端点。")
    else:
        target = host[1:-1] if host.startswith("[") and host.endswith("]") else host
        print(f"[DNS] {target}  使用指定主机，跳过 SRV 查询。")
        endpoints = (ServiceEndpoint(0, target, port),)

    reachable = False
    for endpoint in endpoints:
        host_display = f"[{endpoint.host}]" if ":" in endpoint.host else endpoint.host
        address = f"{host_display}:{endpoint.port}"
        try:
            with socket.create_connection((endpoint.host, endpoint.port), timeout=timeout):
                pass
        except socket.timeout:
            print(f"[TCP] {address}  连接超时。")
        except (socket.gaierror, UnicodeError) as error:
            print(f"[DNS] {endpoint.host}  无法解析（{error}）。")
            print(f"[TCP] {address}  无法建立连接。")
        except OSError as error:
            print(f"[TCP] {address}  连接失败（{error}）。")
        else:
            print(f"[TCP] {address}  连接成功。")
            reachable = True
    return 0 if reachable else 1


def show_local_status() -> int:
    from local_status import format_local_status, get_local_status

    report = get_local_status()
    for line in format_local_status(report):
        print(line)
    return 0 if any(section["state"] == "ok" for section in report.values()) else 1


def valid_port(raw: str) -> int:
    port = int(raw)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口必须在 1 到 65535 之间")
    return port


def valid_timeout(raw: str) -> float:
    timeout = float(raw)
    if not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise argparse.ArgumentTypeError("超时必须大于 0 且不超过 60 秒")
    return timeout


def required_text(raw: str) -> str:
    text = raw.strip()
    if not text:
        raise argparse.ArgumentTypeError("参数不能为空")
    return text


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="PYkms", description="KMS 产品目录与连接诊断")
    commands = parser.add_subparsers(dest="command", required=True)

    catalog = commands.add_parser("catalog", help="查看离线产品目录")
    catalog.add_argument("product", nargs="?", type=required_text, help="产品名称或旧别名")
    catalog.add_argument("--sku", type=required_text, help="按版本名称中的文字筛选")

    check = commands.add_parser("check", help="查看 DNS 和 TCP 连通性")
    target = check.add_mutually_exclusive_group(required=True)
    target.add_argument("--host", type=required_text, help="指定主机名或 IP 地址")
    target.add_argument("--domain", type=required_text, help="通过域名查询 KMS SRV 记录")
    check.add_argument("--port", type=valid_port, help=f"与 --host 搭配，默认 {DEFAULT_DIRECT_PORT}，可指定 1688")
    check.add_argument("--timeout", type=valid_timeout, default=3, help="每次查询或连接的超时秒数")

    commands.add_parser("status", help="读取本机 Windows 和 Office 的许可状态")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = create_parser()
    args = parser.parse_args(argv)
    if args.command == "catalog":
        return show_catalog(args.product, args.sku)
    if args.command == "check":
        if args.domain is not None and args.port is not None:
            parser.error("--port 只能与 --host 一起使用。")
        return check_connectivity(args.host, args.domain, args.port or DEFAULT_DIRECT_PORT, args.timeout)
    return show_local_status()


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
