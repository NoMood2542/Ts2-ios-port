@echo off
setlocal
title Prepare private Sims 2 iOS source bundle

set "GAME_ROOT=%~1"
if not defined GAME_ROOT (
  echo Enter the folder that contains EP9\TSBin\Sims2EP9.exe
  set /p "GAME_ROOT=Game folder: "
)

if not defined GAME_ROOT (
  echo No game folder supplied.
  pause
  exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0prepare_sims2_ios_lift.ps1" -GameRoot "%GAME_ROOT%"
if errorlevel 1 (
  echo.
  echo The private source preparation failed. Read the error above.
  pause
  exit /b 1
)

echo.
echo Private source bundle prepared successfully.
pause
