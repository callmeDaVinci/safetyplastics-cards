@echo off
REM Opens the name card editor in the browser (this PC only). Keep this window open while editing.
cd /d "%~dp0"
title Name card editor
python editor.py
if errorlevel 1 pause
