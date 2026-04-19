@echo off
setlocal
cd /d "%~dp0"

if not defined PYTHON set "PYTHON=python"
if not defined NEUROSCHED_HOST set "NEUROSCHED_HOST=127.0.0.1"
if not defined NEUROSCHED_PORT set "NEUROSCHED_PORT=8000"

echo Starting NeuroSched AI on http://%NEUROSCHED_HOST%:%NEUROSCHED_PORT%
"%PYTHON%" backend.py
