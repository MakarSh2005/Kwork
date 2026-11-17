$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONIOENCODING = 'utf-8'
$folder = Join-Path $PSScriptRoot 'logs'
New-Item -ItemType Directory -Force $folder | Out-Null
$log = Join-Path $folder ('orders-' + (Get-Date -Format 'yyyy-MM-dd') + '.log')
$ErrorActionPreference = 'Continue'
& (Join-Path $PSScriptRoot '../.venv/Scripts/python.exe') monitor_orders.py --notify 2>&1 |
    Out-File -Encoding utf8 -Append -FilePath $log
exit $LASTEXITCODE
