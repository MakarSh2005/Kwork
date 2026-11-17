$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONIOENCODING = 'utf-8'
$logDir = Join-Path $PSScriptRoot 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ('auto-' + (Get-Date -Format 'yyyy-MM-dd') + '.log')
$ErrorActionPreference = 'Continue'
"[$(Get-Date -Format o)] Starting" | Out-File -Encoding utf8 -Append $log
& (Join-Path $PSScriptRoot '../.venv/Scripts/python.exe') auto_kwork.py --limit 20 --send 2>&1 |
    Out-File -Encoding utf8 -Append $log
$result = $LASTEXITCODE
"[$(Get-Date -Format o)] Exited with $result" | Out-File -Encoding utf8 -Append $log
exit $result

