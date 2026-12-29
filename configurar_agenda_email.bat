@echo off
cd /d "%~dp0"
title Configurar agenda, e-mails e Spotify do Jarvis
py -3.13 -m pip install -q icalendar recurring-ical-events
py -3.13 configurar_agenda_email.py
