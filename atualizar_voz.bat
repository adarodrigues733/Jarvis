@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Instalando a voz nova do Jarvis...
py -3.13 -m pip install edge-tts pygame
echo.
echo Pronto! Agora de dois cliques em "ligar_jarvis.bat".
pause
