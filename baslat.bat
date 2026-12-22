@echo off
chcp 65001 > nul
cd /d "%~dp0"
rem Kurulum klasorunde (install.ps1) paketler .venv icindedir; elle kurulumda sistem python kullanilir.
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m app.main
) else (
    python -m app.main
)
pause
