# KmsDiag 使用说明

KmsDiag 是 Windows 命令行工具。`catalog` 查询内嵌的 Windows 和 Office 产品目录，`check` 检查指定端点的 DNS 和 TCP 连通性，`status` 读取本机 Windows 和批量许可版 Office 的许可状态。目录查询可离线进行。TCP 连通结果表示目标端口是否可建立连接，许可状态由本机 Windows 和 Office 另行报告。

## 在 PowerShell 中使用

```powershell
.\KmsDiag.exe --help
.\KmsDiag.exe catalog
.\KmsDiag.exe catalog Office2024 --sku 'Professional Plus'
.\KmsDiag.exe catalog Office2019
.\KmsDiag.exe catalog WindowsServer2025
.\KmsDiag.exe check --host kms.example.org --port 1688
.\KmsDiag.exe check --domain example.org
.\KmsDiag.exe status
```

示例中的主机和域名请替换为你有权检查的目标。`--domain` 查询 `_vlmcs._tcp` 的 SRV 记录。手动指定主机时默认端口为 1688，可以用 `--port` 指定实际端口。需要调整等待时间时，可用 `--timeout` 指定每次查询或连接的超时秒数。

## 从源码构建

在 Windows 上使用 PowerShell 7 和 Python 3.13 至 3.15。下面的命令在新的构建目录创建虚拟环境，按 `requirements-build.txt` 安装依赖，并生成包含产品目录的单文件 EXE。脚本结束时输出 EXE 的路径。

```powershell
.\build.ps1
```

如已有对应 Windows 架构的依赖 wheel，可从指定目录安装。

```powershell
.\build.ps1 -WheelHouse .\wheels
```

源码版与 EXE 版使用相同的命令参数。建议构建完成后先运行 `catalog Office2024`，核对 EXE 可以读取内嵌目录。
