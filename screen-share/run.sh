#!/usr/bin/env bash
# Быстрый старт: ./run.sh [--no-tunnel] [--port 8787] ...
set -e
cd "$(dirname "$0")"
command -v node >/dev/null || { echo "❌ Нужен Node.js >= 18: https://nodejs.org"; exit 1; }
exec node server.js "$@"
