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

if not exist "builder\file_structure_builder_fast.spec" (
    echo ERROR: PyInstaller spec not found: builder\file_structure_builder_fast.spec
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

.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm --distpath dist_fast --workpath build_fast builder\file_structure_builder_fast.spec
if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    popd
    exit /b 1
)

if not exist "dist_fast\FileStructureBuilder\FileStructureBuilder.exe" (
    echo ERROR: Expected fast executable was not created.
    popd
    exit /b 1
)

echo Fast build complete: dist_fast\FileStructureBuilder\FileStructureBuilder.exe
popd
exit /b 0
