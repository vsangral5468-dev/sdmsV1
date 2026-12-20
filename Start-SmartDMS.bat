@echo off
title SmartDMS Launcher
setlocal
set "ROOT=%~dp0"
set "OPENSEARCH_HOME=%ROOT%opensearch-2.15.0"

echo ============================================
echo   SmartDMS Launcher
echo   Project     : %ROOT%
echo   OpenSearch  : %OPENSEARCH_HOME%
echo ============================================

:: Check Backend Virtual Environment
if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
    echo [ERROR] Backend venv missing.
    pause
    exit /b 1
)

:: Check Frontend Dependencies
if not exist "%ROOT%frontend\node_modules" (
    echo [ERROR] frontend\node_modules missing.
    pause
    exit /b 1
)

:: Start OpenSearch
if exist "%OPENSEARCH_HOME%\bin\opensearch.bat" (
    echo Starting OpenSearch...
    start "SmartDMS - OpenSearch" cmd /k "cd /d "%OPENSEARCH_HOME%\bin" && call opensearch.bat"
    echo Waiting 10 seconds for OpenSearch to initialize...
    timeout /t 10 /nobreak >nul
) else (
    echo [WARN] OpenSearch not found at %OPENSEARCH_HOME%
)

:: Start Backend
echo Starting backend...
start "SmartDMS - Backend" cmd /k "cd /d "%ROOT%backend" && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
timeout /t 3 /nobreak >nul

:: Start Frontend
echo Starting frontend...
start "SmartDMS - Frontend" cmd /k "cd /d "%ROOT%frontend" && npm run dev"

echo.
echo All windows launched.
echo   Backend  : http://127.0.0.1:8000/docs
echo   Frontend : http://localhost:5173
echo.
pause