Set-Location "$PSScriptRoot/.."
& ./.venv/Scripts/python.exe -m mcp_server.server @args
exit $LASTEXITCODE
