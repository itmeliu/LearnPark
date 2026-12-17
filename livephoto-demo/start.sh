#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "[LivePhoto Demo] 检测到 Docker，正在构建并启动容器（端口 ${PORT:-8080}）..."
  docker compose up -d --build
  echo "[LivePhoto Demo] 启动完成！访问地址：http://127.0.0.1:${PORT:-8080}"
  exit 0
fi

echo "[LivePhoto Demo] 未检测到运行中的 Docker，使用本地 Python 环境启动..."

for bin in python3 ffmpeg exiftool; do
  if ! command -v "$bin" >/dev/null 2>&1; then
    echo "缺少依赖: $bin"
    echo "Ubuntu/Debian 安装命令: sudo apt-get update && sudo apt-get install -y python3 python3-venv ffmpeg libimage-exiftool-perl"
    exit 1
  fi
done

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
pip install -r requirements.txt

PORT="${PORT:-8080}"
echo "[LivePhoto Demo] 启动 Uvicorn 服务: http://0.0.0.0:${PORT}"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
