$ErrorActionPreference = "Stop"

# Run from the project root (the parent of this script's folder), so that the
# virtual environment and all build outputs land in the expected locations.
$builderDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent $builderDir
Set-Location $projectRoot
$spec = Join-Path $builderDir "file_structure_builder.spec"
if (-not (Test-Path $spec)) {
    throw "PyInstaller spec not found: $spec"
}

$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtual environment not found: $python"
}

# Native tools (pip, PyInstaller) write normal progress to stderr. With
# ErrorActionPreference = "Stop" PowerShell would treat that as a terminating
# error and abort the build, so relax it for the native calls and detect real
# failures via $LASTEXITCODE instead.
$previousEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"

& $python -m pip install -r requirements-build.txt
$pipExit = $LASTEXITCODE
if ($pipExit -ne 0) {
    $ErrorActionPreference = $previousEap
    throw "Build dependencies could not be installed."
}

if (Test-Path (Join-Path $projectRoot "icon.ico")) {
    Write-Host "Using icon: icon.ico"
} else {
    Write-Host "icon.ico not found; building without a custom icon."
}

& $python -m PyInstaller --clean --noconfirm $spec
$pyinstallerExit = $LASTEXITCODE
$ErrorActionPreference = $previousEap
if ($pyinstallerExit -ne 0) {
    throw "PyInstaller build failed."
}

$exe = Join-Path $projectRoot "dist\FileStructureBuilder.exe"
if (-not (Test-Path $exe)) {
    throw "Expected executable was not created: $exe"
}

Write-Host "Build complete: $exe"
