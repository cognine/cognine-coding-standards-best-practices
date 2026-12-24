## run-tests.bat (the engine's runner; keeps Allure history; adapt SUITE_NAME and REPORT_ROOT)
This is exactly the file `qa_core.py playwright` writes (`playwright_gen.run_tests_bat`); a test keeps the two identical. Hand-written suites use it unchanged apart from `SUITE_NAME`.
```bat
@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "SUITE_NAME=GeneratedSuite"
if not defined REPORT_ROOT set "REPORT_ROOT=C:\QA\AllureReports\%SUITE_NAME%"
set "LATEST=%REPORT_ROOT%\latest"

where node >nul 2>nul
if errorlevel 1 (
  echo [error] Node.js LTS was not found. Install it from https://nodejs.org, open a new terminal and rerun.
  goto :fail
)
for /f "tokens=1 delims=." %%v in ('node -v') do set "NODE_MAJOR=%%v"
set "NODE_MAJOR=!NODE_MAJOR:v=!"
if !NODE_MAJOR! LSS 20 (
  echo [error] Node.js !NODE_MAJOR! is too old for this suite: version 20 or later is needed. Install the current LTS from https://nodejs.org and rerun.
  goto :fail
)
where java >nul 2>nul
if errorlevel 1 (echo [warn] Java 17 was not found: the tests run, but the Allure HTML report needs a JDK 17. Install one to get it.) else set "HAVE_JAVA=1"

if not exist node_modules (
  if exist package-lock.json (
    echo [setup] Installing npm packages from package-lock.json...
    call npm ci --ignore-scripts --no-audit --no-fund || goto :fail
  ) else (
    echo [setup] No package-lock.json: installing the pinned versions from package.json...
    call npm install --ignore-scripts --no-audit --no-fund || goto :fail
  )
)
if not defined BROWSERS set "BROWSERS=chromium"
echo [setup] Ensuring the Playwright browsers of this suite: %BROWSERS%
call npx playwright install %BROWSERS:,= % || goto :fail
if not exist .env if exist .env.example copy .env.example .env >nul

echo [check] Type-checking the suite...
call npx tsc --noEmit || (echo [error] The suite does not compile: fix the errors above before running. & goto :fail)

for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%i"
REM Keep earlier results: move them aside under a timestamped name instead of deleting them
if exist allure-results move allure-results "allure-results_previous_%TS%" >nul
mkdir allure-results
REM Carry Allure history forward so trends and retries show across runs
if exist "%LATEST%\history" xcopy /e /i /y /q "%LATEST%\history" "allure-results\history" >nul

echo [run] Executing tests... extra arguments are passed through, for example --headed --grep @smoke
call npx playwright test %*
set "TEST_EXIT=%ERRORLEVEL%"

if not defined HAVE_JAVA goto :done
echo [report] Generating Allure report...
if not exist "%REPORT_ROOT%" mkdir "%REPORT_ROOT%"
call npx allure generate allure-results --clean -o "%REPORT_ROOT%\%TS%" || (echo [warn] The Allure report could not be generated. & goto :done)
if exist "%LATEST%" rmdir /s /q "%LATEST%"
xcopy /e /i /y /q "%REPORT_ROOT%\%TS%" "%LATEST%" >nul
echo Report saved to: %REPORT_ROOT%\%TS%   also copied to %LATEST%
if "%OPEN_REPORT%"=="1" call npx allure open "%REPORT_ROOT%\%TS%"

:done
exit /b %TEST_EXIT%

:fail
echo [error] Setup failed. See the messages above.
exit /b 1
```
Notes for the README: it installs nothing outside the suite folder. A missing Node.js is reported with the download address and the script stops; a missing Java only skips the Allure HTML report (the tests still run). Nothing is installed with `winget` and no licence agreement is accepted on the user's behalf. `npm ci` is used only when a `package-lock.json` is present, otherwise `npm install` of the pinned versions in `package.json`. Both run with `--ignore-scripts`, and only the suite's own browsers are downloaded (`BROWSERS`, default the ones chosen at generation; `chromium` when none was chosen), by the suite's pinned Playwright, so their revisions match it. `set OPEN_REPORT=1` before the run opens the report. Behind a corporate proxy, set `HTTPS_PROXY` first. If Node or Java was just installed and is still not found, open a new terminal and rerun.
