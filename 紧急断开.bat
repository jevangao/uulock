@echo off
chcp 65001 >nul
taskkill /F /IM GameViewerServer.exe /IM GameViewerHealthd.exe /IM GameViewer.exe >nul 2>&1
rundll32.exe user32.dll,LockWorkStation
