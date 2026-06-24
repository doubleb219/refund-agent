# Create and seed the SQLite database (15 customers, 32 orders).
Set-Location "$PSScriptRoot\..\backend"

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

& $py -m app.seed @args
