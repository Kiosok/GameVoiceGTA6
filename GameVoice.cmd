@echo off
setlocal
if "%~1"=="" (
    echo GameVoice commands:
    echo   GameVoice.cmd start  - app, recording and automatic processing
    echo   GameVoice.cmd app    - open app only
    echo   GameVoice.cmd pause  - stop recording, keep processing
    echo   GameVoice.cmd stop   - stop everything before shutting down
    echo   GameVoice.cmd status - current recording and processing status
    pause
    exit /b 0
)
"%~dp0work\venv\Scripts\python.exe" "%~dp0tools\gamevoice_control.py" %*
exit /b %errorlevel%
