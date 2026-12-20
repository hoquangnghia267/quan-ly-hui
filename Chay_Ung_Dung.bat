@echo off
chcp 65001 > null
start "" pythonw main.py
if errorlevel 1 (
    python main.py
    pause
)
