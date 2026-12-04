@echo off
rem Double-click to install claude-brain on Windows (bypasses the downloaded-script block for this run only).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
pause
