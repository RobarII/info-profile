@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
python tools\build_icon.py
python tools\build_dataset.py
python -m pytest -q
if errorlevel 1 exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GUI --icon "%CD%\assets\app.ico" --paths . --distpath dist --workpath build\gui --specpath build\gui gui_entry.py
if errorlevel 1 exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --console --name CLI --icon "%CD%\assets\app.ico" --paths . --distpath dist --workpath build\cli --specpath build\cli cli_entry.py
if errorlevel 1 exit /b 1
copy /Y dist\GUI.exe GUI.exe >nul
if errorlevel 1 (
  echo Не удалось обновить GUI.exe: закройте запущенный GUI.exe и повторите.
  exit /b 1
)
copy /Y dist\CLI.exe CLI.exe >nul
if errorlevel 1 (
  echo Не удалось обновить CLI.exe: закройте запущенный CLI.exe и повторите.
  exit /b 1
)
echo Готово: GUI.exe, CLI.exe, CLI.bat
endlocal & exit /b 0
