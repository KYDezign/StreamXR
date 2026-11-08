@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Сначала: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements-dev.txt
  exit /b 1
)
.venv\Scripts\python.exe run_streamxr.py
