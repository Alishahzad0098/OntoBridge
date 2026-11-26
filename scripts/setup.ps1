$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot/.."
py -3.12 -m venv .venv
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Set-Location frontend
npm.cmd ci
exit $LASTEXITCODE
