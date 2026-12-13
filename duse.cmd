@echo off
setlocal
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" -m duse %*
) else (
  python -m duse %*
)
exit /b %errorlevel%
