@echo off
setlocal
rem Developer controls for the author's configured checkout (not the player build).
set "ROOT=%~dp0..\..\"
if "%~1"=="" (
    echo GameVoice commands, run from the repository folder:
    echo   tools\dev\GameVoice.cmd start  - app, recording and automatic processing
    echo   tools\dev\GameVoice.cmd app    - open app only
    echo   tools\dev\GameVoice.cmd pause  - stop recording, keep processing
    echo   tools\dev\GameVoice.cmd stop   - stop everything before shutting down
    echo   tools\dev\GameVoice.cmd status - current recording and processing status
    pause
    exit /b 0
)
"%ROOT%work\venv\Scripts\python.exe" "%ROOT%tools\gamevoice_control.py" %*
exit /b %errorlevel%
