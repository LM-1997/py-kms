#requires -Version 7.0
[CmdletBinding()]
param(
    [string] $Python = 'python',
    [string] $BuildRoot = '',
    [string] $WheelHouse = ''
)

$ErrorActionPreference = 'Stop'
if (-not $IsWindows) {
    throw 'Build KmsDiag.exe on Windows.'
}

$spec = Join-Path $PSScriptRoot 'KmsDiag.spec'
$requirements = Join-Path $PSScriptRoot 'requirements-build.txt'
foreach ($source in @($spec, $requirements, 'kmsdiag.py', 'local_status.py', 'KmsCatalog.xml')) {
    $sourcePath = [IO.Path]::GetFullPath($source, $PSScriptRoot)
    if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
        throw "Build input is missing: $sourcePath"
    }
}

$pipSource = @()
if ($WheelHouse) {
    $wheelPath = (Resolve-Path -LiteralPath $WheelHouse).ProviderPath
    if (-not (Test-Path -LiteralPath $wheelPath -PathType Container)) {
        throw "WheelHouse is not a directory: $wheelPath"
    }
    $pipSource = @('--no-index', '--find-links', $wheelPath)
}

& $Python -c 'import sys; sys.exit(int(not ((3, 13) <= sys.version_info[:2] <= (3, 15))))'
if ($LASTEXITCODE -ne 0) {
    throw 'Python 3.13, 3.14 or 3.15 is required.'
}

if ($BuildRoot) {
    $BuildRoot = [IO.Path]::GetFullPath($BuildRoot, (Get-Location).ProviderPath)
} else {
    $BuildRoot = Join-Path $PSScriptRoot '.build' ([guid]::NewGuid().ToString('N'))
}

New-Item -ItemType Directory -Path $BuildRoot -ErrorAction Stop | Out-Null
$venvPath = Join-Path $BuildRoot 'venv'
$buildPython = Join-Path $venvPath 'Scripts' 'python.exe'
$distPath = Join-Path $BuildRoot 'dist'
$workPath = Join-Path $BuildRoot 'work'

& $Python -m venv $venvPath
if ($LASTEXITCODE -ne 0) {
    throw "Virtual environment creation failed with exit code $LASTEXITCODE."
}

& $buildPython -m pip --isolated --disable-pip-version-check install --require-virtualenv --no-input --no-cache-dir --only-binary=:all: @pipSource -r $requirements
if ($LASTEXITCODE -ne 0) {
    throw "Build dependency installation failed with exit code $LASTEXITCODE."
}

$previousConfigDir = $env:PYINSTALLER_CONFIG_DIR
try {
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $BuildRoot 'pyinstaller-cache'
    & $buildPython -m PyInstaller --distpath $distPath --workpath $workPath $spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }
} finally {
    $env:PYINSTALLER_CONFIG_DIR = $previousConfigDir
}

$exePath = Join-Path $distPath 'KmsDiag.exe'
if (-not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
    throw "Build output is missing: $exePath"
}
$exePath
