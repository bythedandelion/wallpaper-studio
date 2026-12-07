@echo off
rem Inicia Wallpaper Studio amb l'entorn local del projecte (sense consola).
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo No s'ha trobat l'entorn .venv. Segueix les instruccions del README.md.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m wallpaper_studio
