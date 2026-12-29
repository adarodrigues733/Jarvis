@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===== Instalador do Jarvis (versao gratis) =====
echo.
echo [1/4] Garantindo o Python 3.13 (necessario para o microfone^)...
py install 3.13
py -3.13 -c "print('Python 3.13 OK')"
if errorlevel 1 (
  echo [!] Nao consegui instalar o Python 3.13. Rode "py install 3.13" no Prompt de Comando
  echo     ou baixe o 3.13 em https://www.python.org/downloads/
  pause
  exit /b
)
echo.
echo [2/4] Instalando bibliotecas...
py -3.13 -m pip install --upgrade pip
py -3.13 -m pip install SpeechRecognition pyttsx3 pyaudio edge-tts pygame PySide6 piper-tts icalendar recurring-ical-events
py -3.13 -c "import nucleo; nucleo.baixar_voz_offline()"
if errorlevel 1 (
  echo [!] Erro ao instalar as bibliotecas. Tire um print desta janela e mande para o Claude.
  pause
  exit /b
)
echo.
echo [3/4] Instalando o Ollama (programa que roda a IA no seu PC^)...
where ollama >nul 2>&1
if errorlevel 1 (
  winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
)
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama"
where ollama >nul 2>&1
if errorlevel 1 (
  echo [!] Nao consegui instalar o Ollama automaticamente.
  echo     Baixe em https://ollama.com/download , instale e rode este instalador de novo.
  start https://ollama.com/download
  pause
  exit /b
)
echo.
set "MODELO=gemma3:4b"
for /f "usebackq delims=" %%m in (`py -3.13 -c "import nucleo; print(nucleo.carregar_config()['modelo'])"`) do set "MODELO=%%m"
echo [4/4] Baixando o cerebro do Jarvis: %MODELO% (alguns GB, pode demorar^)...
ollama pull %MODELO%
if errorlevel 1 (
  echo [!] Erro ao baixar o modelo. Abra o programa Ollama e rode este instalador de novo.
  pause
  exit /b
)
echo.
echo Pronto! Para ligar o Jarvis, de dois cliques em "ligar_jarvis.bat".
pause
