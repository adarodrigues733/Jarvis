@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama"
start "" /min ollama serve >nul 2>&1
py -3.13 jarvis.py
pause
