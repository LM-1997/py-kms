# PYkms 使用说明

PYkms 是 Windows 诊断工具。`catalog` 查询内嵌的 Windows 和 Office 产品目录，`check` 检查指定端点的 DNS 和 TCP 连通性，`status` 读取本机 Windows 和批量许可版 Office 的许可状态。目录查询可离线进行。TCP 连通结果表示目标端口是否可建立连接，许可状态由本机 Windows 和 Office 另行报告。

## 从菜单使用

将 `PYkms.exe`、`PYkms-menu.bat` 和 `PYkms-menu.ps1` 放在同一目录，双击 `PYkms-menu.bat` 进入中文菜单。也可以在 PowerShell 中启动 `PYkms-menu.ps1`。

```powershell
.\PYkms-menu.ps1
```

菜单可以手动检查主机和端口、按域名检查 DNS SRV 和 TCP、查询产品目录、读取本机许可状态。查询目录时产品名可以留空以查看全部产品，也可以输入具体版本名称来筛选。

## 在 PowerShell 中使用

```powershell
.\PYkms.exe --help
.\PYkms.exe catalog
.\PYkms.exe catalog Office2024 --sku 'Professional Plus'
.\PYkms.exe catalog Office2019
.\PYkms.exe catalog WindowsServer2025
.\PYkms.exe check --host kms.example.org
.\PYkms.exe check --host kms.example.org --port 1688
.\PYkms.exe check --domain example.org
.\PYkms.exe status
```

示例中的主机和域名请替换为你有权检查的目标。手动指定主机时，菜单和命令行都默认检查 `61688`，也可以指定 `1688` 或实际端口。`--domain` 查询 `_vlmcs._tcp` 的 SRV 记录，并使用其中公布的端口。`--timeout` 用来调整每次查询或连接的超时秒数。

## 从源码构建

在 Windows 上使用 PowerShell 7 和 Python 3.13 至 3.15。下面的命令在新的构建目录创建虚拟环境，按 `requirements-build.txt` 安装依赖，并生成包含产品目录的单文件 `PYkms.exe`。脚本结束时输出 EXE 的路径。

```powershell
.\build.ps1
```

如已有对应 Windows 架构的依赖 wheel，可从指定目录安装。

```powershell
.\build.ps1 -WheelHouse .\wheels
```

源码版与 EXE 版使用相同的命令参数。建议构建完成后先运行 `catalog Office2024`，核对 EXE 可以读取内嵌目录。
