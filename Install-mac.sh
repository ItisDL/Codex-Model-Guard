#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CODEX_HOME=${CODEX_HOME:-$HOME/.codex}
MARKET=model-guard-local
PLUGIN=codex-model-guard@$MARKET

if ! command -v codex >/dev/null 2>&1; then
  echo '找不到 codex CLI，请先安装并登录 Codex。' >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo '找不到 python3。' >&2
  exit 1
fi
if ! command -v node >/dev/null 2>&1; then
  echo '找不到 node。' >&2
  exit 1
fi

# Register the source checkout as a local marketplace and install the plugin.
codex plugin marketplace add "$ROOT" --json >/dev/null 2>&1 || true
codex plugin add "$PLUGIN" --json >/dev/null

# Deploy and start the macOS launchd runtime.
"$ROOT/Service-mac.sh" Install

echo "插件已安装并启用: $PLUGIN"
echo '请在 Codex 中新开本地对话后使用 $codex-model-guard:guard-console。'
