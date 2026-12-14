@echo off
setlocal EnableExtensions
title AquaLens Launcher

rem ---------------------------------------------------------------------------
rem AquaLens zero-config launcher.
rem All paths are derived from this script's own location [%~dp0], so it works
rem from any current directory. Structure is intentionally goto/label based:
rem parenthesized blocks break when echo text contains parentheses, which is
rem the classic "... was unexpected at this time" batch syntax error.
rem ---------------------------------------------------------------------------

set "ROOT=%~dp0"
set "BACKEND_DIR=%ROOT%backend\"
set "FRONTEND_DIR=%ROOT%frontend\"
set "VENV_DIR=%BACKEND_DIR%.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "VENV_PIP=%VENV_DIR%\Scripts\pip.exe"
set "DEPS_FLAG=%VENV_DIR%\deps_installed.flag"
set "REQ_FILE=%BACKEND_DIR%requirements.txt"

echo === AquaLens launcher ===
echo Project root: %ROOT%
echo.

rem --- 1. Virtual environment: create only when missing ----------------------
if exist "%VENV_PY%" goto :venv_ready
echo Python virtual environment not found - creating it, first run only...
where python >nul 2>nul
if not errorlevel 1 goto :py_found
where py >nul 2>nul
if errorlevel 1 goto :fail_python
set "PYEXE=py -3"
goto :create_venv
:py_found
set "PYEXE=python"
:create_venv
%PYEXE% -m venv "%VENV_DIR%"
if errorlevel 1 goto :fail_venv
if not exist "%VENV_PY%" goto :fail_venv
echo Virtual environment created.
echo.
:venv_ready
set "PYEXE=%VENV_PY%"

rem --- 2. Python deps: install only when requirements.txt changed -----------
call :ensure_deps
if errorlevel 1 goto :fail_deps
echo.

rem --- 3. ML model artifacts: train only when missing ------------------------
if not exist "%BACKEND_DIR%ml_pipeline\artifacts\et_pipeline.joblib" goto :train_needed
if not exist "%BACKEND_DIR%ml_pipeline\artifacts\rf_pipeline.joblib" goto :train_needed
if exist "%BACKEND_DIR%ml_pipeline\artifacts\metrics.json" goto :train_done
:train_needed
echo ML model artifacts not found - training calibrated ensemble, first run only...
pushd "%BACKEND_DIR%ml_pipeline"
"%PYEXE%" train_models.py
if errorlevel 1 goto :fail_train
popd
:train_done

rem --- 4. Sample images: generate only when missing --------------------------
if exist "%BACKEND_DIR%app\static\samples\clear_tap.png" goto :samples_done
echo Sample water images not found - generating them...
pushd "%BACKEND_DIR%"
"%PYEXE%" -m app.static.generate_samples
if errorlevel 1 goto :fail_samples
popd
:samples_done

rem --- 5. Frontend dependencies: install only when node_modules missing -----
where node >nul 2>nul
if errorlevel 1 goto :fail_node
where npm >nul 2>nul
if errorlevel 1 goto :fail_node
if exist "%FRONTEND_DIR%node_modules" goto :frontend_deps_done
echo Frontend dependencies not found - installing, first run only...
pushd "%FRONTEND_DIR%"
call npm install
if errorlevel 1 goto :fail_npm
popd
:frontend_deps_done

rem --- 6. Launch both servers in their own windows ---------------------------
echo Starting backend on http://127.0.0.1:8000 ...
start "AquaLens Backend :8000" /D "%BACKEND_DIR%" "%PYEXE%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto :fail_start
echo Starting frontend on http://localhost:5173 ...
start "AquaLens Frontend :5173" /D "%FRONTEND_DIR%" cmd /k npm run dev
if errorlevel 1 goto :fail_start
echo.
echo AquaLens is starting:
echo   Frontend  http://localhost:5173
echo   Backend   http://127.0.0.1:8000/api/health
echo   Logins: admin@aqualens.local / Admin@123
echo           researcher@aqualens.local / Research@123
echo           citizen@aqualens.local / Citizen@123
echo This window can be closed - the servers keep running in their own windows.
pause
exit /b 0

rem ===========================================================================
rem Failure exits: clear message, keep window open so the user can read it
rem ===========================================================================
:fail_python
echo ERROR: Python 3.11 or newer was not found on PATH.
echo Install Python from python.org, tick "Add python.exe to PATH", then rerun.
pause
exit /b 1

:fail_venv
echo ERROR: Failed to create the Python virtual environment in %VENV_DIR%.
echo Delete that folder if it is half-created, then rerun this script.
pause
exit /b 1

:fail_deps
echo ERROR: Python dependency installation failed.
echo Check your internet connection, then delete %DEPS_FLAG% and rerun.
pause
exit /b 1

:fail_train
popd
echo ERROR: ML model training failed - see the trace above.
pause
exit /b 1

:fail_samples
popd
echo ERROR: Sample image generation failed - see the trace above.
pause
exit /b 1

:fail_node
echo ERROR: Node.js and npm were not found on PATH.
echo Install Node.js 18 or newer from nodejs.org, then rerun this script.
pause
exit /b 1

:fail_npm
popd
echo ERROR: Frontend dependency installation failed.
echo Check your internet connection, delete the frontend node_modules folder, then rerun.
pause
exit /b 1

:fail_start
echo ERROR: Failed to start a server. Port 8000 or 5173 may already be in use.
echo Close the program using that port, then rerun this script.
pause
exit /b 1

rem ===========================================================================
rem Subroutine: install Python deps only when requirements.txt has changed.
rem Stores the SHA-256 of requirements.txt in deps_installed.flag next to the
rem venv; certutil ships with Windows. Falls back to plain flag existence
rem when certutil is unavailable. Returns 0 on success/skip, 1 on failure.
rem ===========================================================================
:ensure_deps
set "REQ_HASH="
where certutil >nul 2>nul
if errorlevel 1 goto :deps_no_hash
for /f "skip=1 tokens=1" %%H in ('certutil -hashfile "%REQ_FILE%" SHA256') do if not defined REQ_HASH set "REQ_HASH=%%H"
:deps_no_hash
if not exist "%DEPS_FLAG%" goto :deps_install
if not defined REQ_HASH goto :deps_ok
set "SAVED_HASH="
set /p SAVED_HASH=<"%DEPS_FLAG%"
if "%SAVED_HASH%"=="%REQ_HASH%" goto :deps_ok
echo requirements.txt has changed - refreshing Python dependencies...
goto :deps_install
:deps_install
echo Installing Python dependencies - first run only, skipped when up to date...
"%VENV_PIP%" install -r "%REQ_FILE%"
if errorlevel 1 exit /b 1
if defined REQ_HASH goto :deps_write_hash
type nul>"%DEPS_FLAG%"
goto :deps_ok
:deps_write_hash
echo %REQ_HASH%>"%DEPS_FLAG%"
:deps_ok
exit /b 0
