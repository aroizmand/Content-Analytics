@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scheduler\setup.ps1"
if errorlevel 1 pause
