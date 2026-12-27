@echo off
chcp 65001 >nul
title IP 多源检测
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 ipcheck.py
  goto end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python ipcheck.py
  goto end
)
echo 这台电脑没有 Python。去 https://www.python.org/downloads/ 下载安装，
echo 安装时勾上 Add python.exe to PATH，再双击这个文件。
:end
pause
