@echo off
rem Daily ingestion, called by Windows Task Scheduler. Logs to %LOCALAPPDATA%\content-analytics\logs.
setlocal
cd /d "%~dp0.."
set "LOGDIR=%LOCALAPPDATA%\content-analytics\logs"
set "LOG=%LOGDIR%\run_daily.log"
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
rem Rotate at ~2 MB, keep 3 old files (run_daily.log.1 is the newest old one).
if exist "%LOG%" for %%F in ("%LOG%") do if %%~zF GTR 2000000 (
  if exist "%LOG%.3" del "%LOG%.3"
  if exist "%LOG%.2" move /y "%LOG%.2" "%LOG%.3" >nul
  if exist "%LOG%.1" move /y "%LOG%.1" "%LOG%.2" >nul
  move /y "%LOG%" "%LOG%.1" >nul
)
rem After waking from sleep the network can take a few seconds: wait up to ~60s for it.
for /l %%i in (1,1,12) do (
  ping -n 1 -w 2000 8.8.8.8 >nul 2>&1 && goto online
  timeout /t 5 /nobreak >nul
)
:online
set PYTHONIOENCODING=utf-8
echo ==== %DATE% %TIME% ==== >> "%LOG%"
".venv\Scripts\python.exe" -m backend.run_daily >> "%LOG%" 2>&1
echo exit %ERRORLEVEL% >> "%LOG%"
