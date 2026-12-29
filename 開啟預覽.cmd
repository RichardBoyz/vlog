@echo off
uv run "%~dp0.claude\skills\vlog-edit\scripts\preview_server.py"
if errorlevel 1 pause
