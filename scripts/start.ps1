$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot/.."
$apiProcess = Start-Process -FilePath ./.venv/Scripts/python.exe -ArgumentList '-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000' -PassThru
try { Set-Location frontend; npm.cmd run dev } finally { Stop-Process -Id $apiProcess.Id -ErrorAction SilentlyContinue }
