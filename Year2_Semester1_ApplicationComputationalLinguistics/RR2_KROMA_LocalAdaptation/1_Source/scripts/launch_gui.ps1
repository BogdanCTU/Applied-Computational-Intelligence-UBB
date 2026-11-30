$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RootDir

$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    throw "Virtual environment not found at $VenvPython. Run .\1_Source\scripts\setup.ps1 first."
}

& $VenvPython -m 1_Source.gui @args
exit $LASTEXITCODE
