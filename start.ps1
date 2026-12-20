$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.11 or later first.' }
}
if (!( & '.venv/Scripts/python.exe' -c "import importlib.util; print('ready' if importlib.util.find_spec('prometheus_client') else '')" )) {
    & '.venv/Scripts/python.exe' -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
}
if (-not (Test-Path -LiteralPath 'web/dist/index.html')) {
    throw 'Build the web client first: cd web; pnpm install --frozen-lockfile; pnpm build. Then run start.ps1 from the project root.'
}
Write-Host 'EventOps: http://127.0.0.1:8010'
Write-Host 'Demo login: admin@eventops.test / eventops-demo'
& '.venv/Scripts/python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8010
