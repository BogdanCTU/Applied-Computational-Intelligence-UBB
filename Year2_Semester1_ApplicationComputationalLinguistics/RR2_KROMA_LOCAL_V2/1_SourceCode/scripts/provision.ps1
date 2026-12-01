$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RootDir
& .venv\Scripts\python.exe 1_SourceCode\scripts\provision_resources.py @args
