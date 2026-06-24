# Run every demo scenario + prompt-injection attack through the agent and print a table.
Set-Location "$PSScriptRoot\..\backend"

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

if (-not $env:LOG_LEVEL) { $env:LOG_LEVEL = "ERROR" }
& $py -m app.demo
