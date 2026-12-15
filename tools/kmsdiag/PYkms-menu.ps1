$diagnosticExe = Join-Path $PSScriptRoot 'PYkms.exe'

function Read-MenuInput {
    param([string]$Prompt)

    if ([Console]::IsInputRedirected) {
        Write-Host $Prompt
    } else {
        Write-Host $Prompt -NoNewline
    }

    $line = [Console]::ReadLine()
    if ($null -ne $line) {
        return $line.Trim()
    }
}

function Invoke-Diagnostic {
    param(
        [string]$Title,
        [string[]]$ArgumentList,
        [string]$SuccessMessage,
        [string]$FailureMessage
    )

    Write-Host ''
    Write-Host $Title
    Write-Host ''
    $previousExitCode = $global:LASTEXITCODE
    $global:LASTEXITCODE = $null
    try {
        & $diagnosticExe @ArgumentList
        $result = $global:LASTEXITCODE
    } catch {
        Write-Host "无法运行 PYkms.exe。$($_.Exception.Message)"
        return
    } finally {
        $global:LASTEXITCODE = $previousExitCode
    }

    Write-Host ''
    if ($null -eq $result) {
        Write-Host '无法取得 PYkms.exe 的退出码。'
        return
    }

    if ($result -eq 0) {
        Write-Host "$SuccessMessage（退出码 $result）"
    } else {
        Write-Host "$FailureMessage（退出码 $result）"
    }
}

$previousOutputEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    if (-not (Test-Path -LiteralPath $diagnosticExe -PathType Leaf)) {
        Write-Host '找不到 PYkms.exe。请将它与菜单文件放在同一目录。'
        if (-not [Console]::IsInputRedirected) {
            [void](Read-MenuInput '按回车退出。')
        }
        exit 1
    }

    :menu while ($true) {
        Write-Host ''
        Write-Host 'PYkms 诊断菜单'
        Write-Host '  1  指定主机，检查 TCP 连通性'
        Write-Host '  2  按域名查找 KMS 服务并检查 TCP'
        Write-Host '  3  查询离线产品目录'
        Write-Host '  4  读取本机 Windows 和 Office 许可状态'
        Write-Host '  0  退出'
        $choice = Read-MenuInput '请选择 [0–4] '
        if ($null -eq $choice -or $choice -eq '0') {
            break
        }

        switch ($choice) {
            '1' {
                $targetHost = Read-MenuInput '输入主机名或 IP 地址，留空返回 '
                if ($null -eq $targetHost) { break menu }
                if (-not $targetHost) { continue menu }

                Write-Host '  1  61688（默认）'
                Write-Host '  2  1688'
                Write-Host '  3  自定义端口'
                $portChoice = Read-MenuInput '输入选项、61688 或 1688，直接回车使用 61688 '
                if ($null -eq $portChoice) { break menu }

                $port = 61688
                switch ($portChoice) {
                    '' { }
                    '1' { }
                    '61688' { }
                    '2' { $port = 1688 }
                    '1688' { $port = 1688 }
                    '3' {
                        $customPort = Read-MenuInput '输入端口 [1–65535]，留空返回 '
                        if ($null -eq $customPort) { break menu }
                        if (-not $customPort) { continue menu }
                        if (-not [int]::TryParse($customPort, [ref]$port) -or $port -lt 1 -or $port -gt 65535) {
                            Write-Host '端口必须是 1 到 65535 的整数。'
                            continue menu
                        }
                    }
                    default {
                        Write-Host '请输入 1、2、3、61688 或 1688。'
                        continue menu
                    }
                }

                $targetDisplay = $targetHost
                if ($targetHost.Contains(':') -and -not $targetHost.StartsWith('[')) {
                    $targetDisplay = "[$targetHost]"
                }

                Invoke-Diagnostic -Title "TCP 连通性检查  ${targetDisplay}:$port" `
                    -ArgumentList @('check', "--host=$targetHost", "--port=$port") `
                    -SuccessMessage 'TCP 已建立连接，未检测激活状态。' `
                    -FailureMessage 'TCP 未建立连接。'
            }
            '2' {
                $domain = Read-MenuInput '输入 DNS 域名，留空返回 '
                if ($null -eq $domain) { break menu }
                if (-not $domain) { continue menu }

                Invoke-Diagnostic -Title "DNS 与 TCP 检查  _vlmcs._tcp.$domain" `
                    -ArgumentList @('check', "--domain=$domain") `
                    -SuccessMessage '发现 TCP 可达的服务端点，未检测激活状态。' `
                    -FailureMessage '未找到 TCP 可达的服务端点。'
            }
            '3' {
                $product = Read-MenuInput '输入产品名称或别名，留空查全部产品 '
                if ($null -eq $product) { break menu }
                $sku = Read-MenuInput '输入版本关键词，留空不过滤 '
                if ($null -eq $sku) { break menu }

                $catalogArguments = @('catalog')
                if ($sku) {
                    $catalogArguments += "--sku=$sku"
                }
                if ($product) {
                    $catalogArguments += @('--', $product)
                }

                Invoke-Diagnostic -Title '离线产品目录' `
                    -ArgumentList $catalogArguments `
                    -SuccessMessage '已查到目录记录。' `
                    -FailureMessage '目录查询未完成或未找到匹配项。'
            }
            '4' {
                Invoke-Diagnostic -Title '本机许可状态' `
                    -ArgumentList @('status') `
                    -SuccessMessage '已读取至少一项本机许可状态，具体状态见上方。' `
                    -FailureMessage '未能读取本机许可状态。'
            }
            default {
                Write-Host '请选择 0 到 4。'
                continue menu
            }
        }

        $afterAction = Read-MenuInput '按回车返回主菜单，输入 0 退出 '
        if ($null -eq $afterAction -or $afterAction -eq '0') {
            break
        }
    }
} finally {
    [Console]::OutputEncoding = $previousOutputEncoding
}
