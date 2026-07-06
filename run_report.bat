@echo off
REM ===========================================================================
REM  run_report.bat - portable entry point for the JMeter report generator.
REM
REM  Generates a PDF + Word performance report from a JMeter results file.
REM  Callable from: the JMeter tearDown OS Process Sampler, a CI step, or by
REM  double-clicking / running it manually.
REM
REM  Usage:
REM     run_report.bat <results.jtl-or-statistics.json-or-dir> [extra args...]
REM
REM  Examples:
REM     run_report.bat results.jtl
REM     run_report.bat results.jtl -o report_out --project "DBP_UB"
REM     run_report.bat dashboard\statistics.json --no-pdf
REM
REM  Runtime resolution order (portable first, then system):
REM     Python      : %BUNDLE%\python\python.exe   ->  PY_EXE env  ->  "python"
REM     LibreOffice : %BUNDLE%\libreoffice\program\soffice.exe -> SOFFICE_PATH -> PATH
REM ===========================================================================
setlocal EnableDelayedExpansion

REM --- locate this script's own directory (works with spaces) ---
set "HERE=%~dp0"
REM strip trailing backslash
if "%HERE:~-1%"=="\" set "HERE=%HERE:~0,-1%"

REM --- require at least the results argument ---
if "%~1"=="" (
  echo [run_report] ERROR: no input file given.
  echo   Usage: run_report.bat ^<results.jtl^> [extra args...]
  exit /b 2
)

REM --- pick Python: bundled, then PY_EXE override, then PATH ---
set "PYEXE="
if exist "%HERE%\python\python.exe" set "PYEXE=%HERE%\python\python.exe"
if not defined PYEXE if defined PY_EXE set "PYEXE=%PY_EXE%"
if not defined PYEXE (
  where python >nul 2>nul && set "PYEXE=python"
)
if not defined PYEXE (
  echo [run_report] ERROR: no Python found. Bundle one at "%HERE%\python\",
  echo   set PY_EXE to a python.exe, or put python on PATH.
  exit /b 3
)

REM --- pick LibreOffice: bundled, then existing SOFFICE_PATH, else leave unset ---
if exist "%HERE%\libreoffice\program\soffice.exe" (
  set "SOFFICE_PATH=%HERE%\libreoffice\program\soffice.exe"
)
REM (if SOFFICE_PATH is already set in the environment we keep it; pdf.py also
REM  searches common install locations and PATH.)

REM --- default output dir next to the results file's working dir ---
REM  (users can override by passing -o themselves)
set "RUNPY=%HERE%\run.py"
if not exist "%RUNPY%" (
  echo [run_report] ERROR: run.py not found next to this script at "%RUNPY%".
  exit /b 4
)

echo [run_report] Python     : %PYEXE%
if defined SOFFICE_PATH echo [run_report] LibreOffice: %SOFFICE_PATH%
echo [run_report] Generating report for: %~1

REM --- run it, passing every argument through ---
"%PYEXE%" "%RUNPY%" %*
set "RC=%ERRORLEVEL%"

if not "%RC%"=="0" (
  echo [run_report] FAILED with exit code %RC%.
) else (
  echo [run_report] Done.
)
endlocal & exit /b %RC%
