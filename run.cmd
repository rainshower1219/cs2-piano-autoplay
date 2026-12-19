@echo off
rem Run the CS2 piano player control end (single-PC mode).
rem Requires Python 3.10+ in PATH (or set PYTHON to a full python.exe path).
setlocal
if not defined PYTHON set "PYTHON=python"
"%PYTHON%" "%~dp0run.py" %*
pause
