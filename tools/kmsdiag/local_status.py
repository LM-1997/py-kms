"""Read the local licensing state using Windows and Office's own tools."""

import json
import os
import re
import subprocess
from pathlib import Path
from time import monotonic


WINDOWS_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$products = @(Get-CimInstance -Namespace 'root/cimv2' -ClassName SoftwareLicensingProduct `
    -Filter "ApplicationID='55c92734-d682-4d71-983e-d6ec3f16059f' AND PartialProductKey IS NOT NULL" `
    -Property Name,LicenseStatus | Select-Object Name,LicenseStatus)
ConvertTo-Json -InputObject $products -Compress
"""
WINDOWS_STATUS = {
    0: "未许可",
    1: "已许可",
    2: "初始宽限期",
    3: "超出容差宽限期",
    4: "非正版宽限期",
    5: "通知状态",
    6: "延长宽限期",
}
OFFICE_STATUS = {
    "UNLICENSED": WINDOWS_STATUS[0],
    "LICENSED": WINDOWS_STATUS[1],
    "OOB_GRACE": WINDOWS_STATUS[2],
    "OOT_GRACE": WINDOWS_STATUS[3],
    "NON_GENUINE_GRACE": WINDOWS_STATUS[4],
    "NONGENUINE_GRACE": WINDOWS_STATUS[4],
    "NOTIFICATIONS": WINDOWS_STATUS[5],
    "NOTIFICATION": WINDOWS_STATUS[5],
    "EXTENDED_GRACE": WINDOWS_STATUS[6],
    "未授权": WINDOWS_STATUS[0],
    "未授予许可": WINDOWS_STATUS[0],
    "已授权": WINDOWS_STATUS[1],
    "已授予许可": WINDOWS_STATUS[1],
}
OFFICE_NAME_FIELDS = {"LICENSE NAME", "许可证名称", "许可名称", "授权名称"}
OFFICE_STATUS_FIELDS = {"LICENSE STATUS", "许可证状态", "许可状态", "授权状态"}
IDENTIFIER = re.compile(
    r"\b(?:(?:[A-Z0-9]{5}-){4}[A-Z0-9]{5}|[A-F0-9]{8}(?:-[A-F0-9]{4}){3}-[A-F0-9]{12})\b",
    re.IGNORECASE,
)


def _result(state, detail, products=()):
    unique_products = dict.fromkeys(products)
    return {
        "state": state,
        "products": [{"name": name, "status": status} for name, status in unique_products],
        "detail": detail,
    }


def _product_name(value):
    if not isinstance(value, str):
        return ""
    redacted = IDENTIFIER.sub("[已隐藏]", value)
    return " ".join("".join(char if char.isprintable() else " " for char in redacted).split())[:200]


def _run(arguments, timeout):
    return subprocess.run(
        [str(argument) for argument in arguments],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _decode_script_output(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data:
        return data.decode("utf-16-le", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("mbcs", errors="replace")


def _windows_status(system_directory):
    executable = system_directory / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        result = _run((executable, "-NoProfile", "-NonInteractive", "-NoLogo", "-Command", WINDOWS_QUERY), 15)
    except subprocess.TimeoutExpired:
        return _result("error", "Windows 许可查询超时。")
    except OSError:
        return _result("error", "无法启动 Windows 的许可查询程序。")

    if result.returncode != 0:
        return _result("error", "Windows 许可查询失败。请检查本机 CIM 服务和账户权限。")

    try:
        records = json.loads(result.stdout.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _result("error", "无法读取 Windows 许可查询结果。")
    if not isinstance(records, list):
        return _result("error", "Windows 许可查询没有返回产品列表。")

    products = []
    for record in records:
        if not isinstance(record, dict):
            continue
        name = _product_name(record.get("Name"))
        status = record.get("LicenseStatus")
        if name and type(status) is int:
            products.append((name, WINDOWS_STATUS.get(status, f"未知状态（{status}）")))
    if products:
        return _result("ok", "本机 Windows 许可服务返回的状态。", products)
    if records:
        return _result("error", "Windows 许可列表缺少可识别的状态。")
    return _result("unavailable", "未找到已安装产品密钥的本机 Windows 许可条目。")


def _office_scripts(environment):
    roots = dict.fromkeys(environment.get(name) for name in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"))
    for root in roots:
        if not root or not Path(root).is_absolute():
            continue
        office_root = Path(root) / "Microsoft Office"
        for version in ("Office16", "Office15", "Office14"):
            for layout in (office_root / "root", office_root):
                script = layout / version / "ospp.vbs"
                if script.is_file():
                    yield script


def _office_records(output):
    name = ""
    for line in output.splitlines():
        label, separator, value = line.replace("：", ":", 1).partition(":")
        if not separator:
            continue
        label = label.strip().upper()
        if label in OFFICE_NAME_FIELDS:
            name = _product_name(value)
        if label in OFFICE_STATUS_FIELDS and name:
            token = value.strip(" -\t").upper()
            yield name, OFFICE_STATUS.get(token, "未知状态")
            name = ""


def _office_status(system_directory, environment):
    try:
        scripts = list(_office_scripts(environment))
    except OSError:
        return _result("error", "无法访问 Office 的许可诊断脚本目录。")
    if not scripts:
        return _result("unavailable", "未找到 Office 批量许可诊断脚本。Microsoft 365 订阅许可需使用 Office 自带的订阅诊断。")

    deadline = monotonic() + 20
    products = []
    errors = []
    for script in scripts:
        remaining = deadline - monotonic()
        if remaining <= 0:
            errors.append("Office 许可查询超时。")
            break
        try:
            result = _run(
                (system_directory / "cscript.exe", "//B", "//Nologo", "//U", script, "/dstatusall"),
                remaining,
            )
        except subprocess.TimeoutExpired:
            errors.append("Office 许可查询超时。")
            break
        except OSError:
            errors.append("无法启动 Office 的许可查询程序。")
            break

        output = _decode_script_output(result.stdout)
        records = list(_office_records(output))
        products.extend(records)
        if "0x80070005" in output.casefold() or result.returncode != 0:
            errors.append("Office 许可查询失败。请检查本机 Office 和账户权限。")
        elif not records and not _no_office_license(output):
            errors.append("无法识别 Office 的许可查询结果。")

    if products:
        detail = "本机 Office 批量许可工具返回的条目，可能包含同一产品的多种许可。"
        if errors:
            detail = f"{detail} 部分查询未完成。{' '.join(dict.fromkeys(errors))}"
        return _result("ok", detail, products)
    if errors:
        return _result("error", " ".join(dict.fromkeys(errors)))
    return _result("unavailable", "Office 批量许可工具未报告已安装的许可条目。")


def _no_office_license(output):
    return any(message in output.casefold() for message in (
        "no installed product keys detected",
        "no licenses were found",
        "未检测到已安装的产品密钥",
        "未找到许可证",
    ))


def get_local_status():
    """Read product names and license states for Windows and volume-licensed Office."""
    if os.name != "nt":
        return {name: _result("unavailable", "仅支持在 Windows 本机查询。") for name in ("windows", "office")}
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    system_directory = system_root / "System32"
    return {
        "windows": _windows_status(system_directory),
        "office": _office_status(system_directory, os.environ),
    }


def format_local_status(result):
    """Format the allowed fields without printing any raw command output."""
    lines = []
    for key, title in (("windows", "Windows"), ("office", "Office")):
        item = result[key]
        lines.append(f"{title} — {item['detail']}")
        for product in item["products"]:
            lines.append(f"  {product['name']} — {product['status']}")
    return lines
