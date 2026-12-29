$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Set-Location frontend
npm ci
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Set-Location ../backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -m app.bootstrap
.\.venv\Scripts\python.exe -m app
