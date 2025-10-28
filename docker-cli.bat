@echo off
python docker-cli.py %*
if errorlevel 1 pause 