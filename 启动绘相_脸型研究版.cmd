@echo off
setlocal
cd /d "%~dp0"
if not defined BLENDER_BIN set "BLENDER_BIN=D:\steam\steamapps\common\Blender\blender.exe"
python -B -s -X utf8 start.py ui --detail
if errorlevel 1 pause
