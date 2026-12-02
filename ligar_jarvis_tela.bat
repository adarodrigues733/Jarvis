@echo off
cd /d "%~dp0"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama"
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min ollama serve
where pyw >nul 2>&1 && (start "" pyw -3.13 "%~dp0jarvis_tela.pyw") || (start "" /min py -3.13 "%~dp0jarvis_tela.pyw")
