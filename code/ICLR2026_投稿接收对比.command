#!/bin/zsh
set -u

PROJECT_DIR='/Users/liujiaxiang/Documents/New project'
SCRIPT_PATH="$PROJECT_DIR/tools/iclr_paper_stats.py"
OUT_DIR="$PROJECT_DIR/output/iclr2026_dashboard"
HTML_PATH="$OUT_DIR/index.html"

mkdir -p "$OUT_DIR"

echo '正在更新 ICLR 2026 投稿/接收数据...'
python3 -u "$SCRIPT_PATH" --year 2026 --outdir "$OUT_DIR"
STATUS=$?

if [ $STATUS -ne 0 ]; then
  echo '数据更新失败，尝试打开已有结果...'
fi

if [ -f "$HTML_PATH" ]; then
  echo "打开: $HTML_PATH"
  open "$HTML_PATH"
else
  echo '未找到可打开的结果文件 index.html'
  exit 1
fi
