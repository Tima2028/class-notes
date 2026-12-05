@echo off
rem Class Notes for Windows: double-click this file to install (or update) the app.
title Class Notes - installer
cd /d "%~dp0"
if exist "%~dp0install-windows.ps1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-windows.ps1" %*
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/Tima2028/class-notes/main/install-windows.ps1 | iex"
)
pause
