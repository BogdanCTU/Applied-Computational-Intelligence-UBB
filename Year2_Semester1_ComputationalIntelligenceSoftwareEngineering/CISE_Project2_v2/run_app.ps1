param(
    [int]$Port = $(if ($env:STREAMLIT_SERVER_PORT) { [int]$env:STREAMLIT_SERVER_PORT } else { 8501 }),
    [switch]$Headless
)

$ErrorActionPreference = "Stop"

$ScriptDir = $PSScriptRoot
$VenvPython = Join-Path $ScriptDir ".venv\Scripts\python.exe"
$AppPath = Join-Path $ScriptDir "1_Source\application\app.py"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    Write-Error (
        "Project virtual environment not found at: $VenvPython`n" +
        "Create it with Python 3.13 and install dependencies before launching:`n" +
        "  py -3.13 -m venv .venv`n" +
        "  .venv\Scripts\python.exe -m pip install -r requirements.txt`n" +
        "  `"`$PWD\1_Source`" | Out-File -Encoding ascii .venv\Lib\site-packages\cise_project_source.pth"
    )
    exit 1
}

if (-not (Test-Path -LiteralPath $AppPath)) {
    Write-Error "Streamlit entry point not found at: $AppPath"
    exit 1
}

Write-Host "Launching C# Bug Detection Classifier at http://127.0.0.1:$Port"

$StreamlitArgs = @(
    "-m", "streamlit", "run", $AppPath,
    "--server.port", "$Port",
    "--server.address", "127.0.0.1"
)
if ($Headless) {
    $StreamlitArgs += @("--server.headless", "true")
}

& $VenvPython @StreamlitArgs
exit $LASTEXITCODE
