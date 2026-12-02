@echo off
setlocal
title Prepare private Sims 2 iOS source bundle

set "GAME_ROOT=%~1"
if not defined GAME_ROOT (
  echo.
  echo If the pinned generated outputs already exist in:
  echo   %%LOCALAPPDATA%%\Ts2IosPort\pc_decomp_ts2\generated
  echo leave this blank and press Enter to reuse them.
  echo Otherwise enter the Sims 2 Legacy Collection install folder.
  echo Example: C:\Program Files (x86)\Steam\steamapps\common\The Sims 2 Legacy Collection
  echo.
  set /p "GAME_ROOT=Game folder (blank = reuse existing generated output): "
)

if defined GAME_ROOT (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0prepare_sims2_ios_lift.ps1" -GameRoot "%GAME_ROOT%"
) else (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0prepare_sims2_ios_lift.ps1"
)

if errorlevel 1 (
  echo.
  echo The private source preparation failed. Read the error above.
  pause
  exit /b 1
)

echo.
echo Private source bundle prepared successfully.
pause
