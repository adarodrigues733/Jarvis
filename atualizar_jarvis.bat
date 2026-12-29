@echo off
rem Roda a partir de uma copia temporaria, porque o proprio arquivo pode ser atualizado
if not "%~1"=="copia" (
  copy /y "%~f0" "%TEMP%\atualizar_jarvis_copia.bat" >nul
  "%TEMP%\atualizar_jarvis_copia.bat" copia "%~dp0"
  exit /b
)
set "PASTA=%~2"
cd /d "%PASTA%"
echo ================================================
echo   Atualizando o Jarvis (baixando do GitHub)
echo ================================================

rem 1. Fecha o Jarvis que estiver aberto
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'py%%'\" | Where-Object { $_.CommandLine -match 'jarvis_(hud|tela)|jarvis\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1

rem 2. Baixa a versao nova (sua foto avatar.png e a memoria nao sao apagadas)
git --version >nul 2>&1 || (
  echo O Git nao esta instalado. Instale em https://git-scm.com e rode de novo.
  pause
  exit /b
)
git fetch origin etapa1-memoria || (
  echo Nao consegui baixar do GitHub. Confira a internet e tente de novo.
  pause
  exit /b
)
git checkout -q etapa1-memoria 2>nul || git checkout -q -b etapa1-memoria origin/etapa1-memoria
git stash -q 2>nul
git reset -q --hard origin/etapa1-memoria
echo.
echo Versao instalada:
git log -1 --format="  %%cd  %%s" --date=format:"%%d/%%m %%H:%%M"
echo.

rem 3. Atualiza a voz natural (versoes antigas do edge-tts param de funcionar)
echo Atualizando a voz natural...
py -3.13 -m pip install -U -q edge-tts pygame piper-tts icalendar recurring-ical-events
echo Conferindo a voz offline (so baixa na primeira vez, uns 60 MB)...
py -3.13 -c "import nucleo; nucleo.baixar_voz_offline()"
echo.

rem 4. Liga o Jarvis de novo
echo Ligando o Jarvis...
call "%PASTA%ligar_jarvis_tela.bat"
timeout /t 3 >nul
