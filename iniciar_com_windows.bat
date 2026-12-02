@echo off
chcp 65001 >nul
set "ATALHO=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Jarvis.lnk"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:ATALHO); $s.TargetPath='%~dp0ligar_jarvis_tela.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
if exist "%ATALHO%" (
  echo Pronto! O Jarvis vai ligar sozinho sempre que o Windows iniciar.
  echo Para desfazer, rode "nao_iniciar_com_windows.bat".
) else (
  echo [!] Nao consegui criar o atalho. Mande um print para o Claude.
)
pause
