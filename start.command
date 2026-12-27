#!/bin/bash
# 双击打开网页版（Mac / Linux）
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then
  echo "这台电脑没有 Python。去 https://www.python.org/downloads/ 装一个，再双击这个文件。"
  read -r -p "按回车关闭" _; exit 1
fi
python3 ipcheck.py || read -r -p "按回车关闭" _
