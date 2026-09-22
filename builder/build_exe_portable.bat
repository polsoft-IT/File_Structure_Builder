@echo off
setlocal
rem Run from the project root (the parent of this script's folder), so that the
rem virtual environment and all build outputs land in the expected locations.
pushd "%~dp0.."
if errorlevel 1 (
    echo ERROR: Could not enter the project root.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found: .venv\Scripts\python.exe
    echo Create it in the project root with: python -m venv .venv
    popd
    exit /b 1
)

if not exist "builder\file_structure_builder.spec" (
    echo ERROR: One-file PyInstaller spec not found: builder\file_structure_builder.spec
    popd
    exit /b 1
)

if exist "icon.ico" (
    echo Using icon: icon.ico
) else (
    echo icon.ico not found; building without a custom icon.
)

.venv\Scripts\python.exe -m pip install -r requirements-build.txt
if errorlevel 1 (
    echo ERROR: Build dependencies could not be installed.
    popd
    exit /b 1
)

echo Building portable one-file executable...
.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm ^
    --distpath dist_portable --workpath build_portable ^
    builder\file_structure_builder.spec
if errorlevel 1 (
    echo ERROR: Portable build failed.
    popd
    exit /b 1
)

if not exist "dist_portable\FileStructureBuilder.exe" (
    echo ERROR: Expected portable executable was not created.
    popd
    exit /b 1
)

echo.
echo Portable one-file build complete:
echo dist_portable\FileStructureBuilder.exe
echo Copy this single EXE to another Windows computer to run it.
popd
exit /b 0