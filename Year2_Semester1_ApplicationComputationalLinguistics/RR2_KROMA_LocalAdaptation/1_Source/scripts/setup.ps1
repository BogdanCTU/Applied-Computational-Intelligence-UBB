$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RootDir

if (Get-Command uv -ErrorAction SilentlyContinue) {
    Write-Host "Using uv to create/sync Python 3.13 virtual environment..."
    uv venv --python 3.13 .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host "uv not found; falling back to standard Python 3.13 venv + pip..."
    $VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
    if (-not (Test-Path $VenvPython)) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            py -3.13 --version | Out-Null
            if ($LASTEXITCODE -ne 0) {
                throw "Python 3.13 was not found via 'py -3.13'. Install Python 3.13 or uv first."
            }
            py -3.13 -m venv .venv
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        } elseif (Get-Command python -ErrorAction SilentlyContinue) {
            $pyVer = python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
            if ($pyVer -ne "3.13") {
                throw "Expected Python 3.13, found Python $pyVer. Install Python 3.13 or uv first."
            }
            python -m venv .venv
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        } else {
            throw "Neither 'uv', 'py', nor 'python' was found on PATH. Install Python 3.13 first."
        }
    }
    & $VenvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host ""
Write-Host "Local LLM Ontology Matching environment (Python 3.13) is ready."
Write-Host "Activate it with: .\.venv\Scripts\Activate.ps1"
Write-Host "Run tests with:   .\.venv\Scripts\python.exe -m pytest 1_Source/tests/ -v"
Write-Host "Run CLI with:     .\.venv\Scripts\python.exe -m 1_Source.application.cli --help"
Write-Host "Launch GUI with:  .\1_Source\scripts\launch_gui.ps1"
