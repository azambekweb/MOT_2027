@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv315\Scripts\python.exe" (
    py -3 -m venv .venv315
    if errorlevel 1 exit /b %errorlevel%
)

".venv315\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 exit /b %errorlevel%

".venv315\Scripts\python.exe" -m PyInstaller --noconfirm --clean --distpath dist_docx --workpath build_docx MarkaziOnlayniTest.spec
if errorlevel 1 exit /b %errorlevel%

echo.
echo Executable created: dist_docx\MarkaziOnlayniTest_DOCX.exe
