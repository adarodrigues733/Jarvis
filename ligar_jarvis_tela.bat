@echo off
cd /d "%~dp0"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama"
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min ollama serve

rem Visual novo (PySide6). Na primeira vez, instala sozinho.
py -3.13 -c "import PySide6" >nul 2>&1 || (
  echo Instalando o visual novo do Jarvis, so na primeira vez...
  py -3.13 -m pip install PySide6
)
set "TELA=jarvis_tela.pyw"
py -3.13 -c "import PySide6" >nul 2>&1 && set "TELA=jarvis_hud.pyw"

where pyw >nul 2>&1 && (start "" pyw -3.13 "%~dp0%TELA%") || (start "" /min py -3.13 "%~dp0%TELA%")
