#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CODEX_HOME=${CODEX_HOME:-$HOME/.codex}
RUNTIME="$CODEX_HOME/model-guard/runtime"
PACKAGE_RUNTIME="$ROOT/plugins/codex-model-guard/runtime"
GUARD="$RUNTIME/codex-model-guard/scripts/guard.py"
PANEL="$RUNTIME/codex-model-guard/scripts/dashboard_server.py"
LAUNCH_AGENTS="$HOME/Library/LaunchAgents"
PLIST="$LAUNCH_AGENTS/com.codex.model-guard.plist"
LABEL="com.codex.model-guard"
PANEL_LABEL="com.codex.model-guard.panel"
PANEL_PLIST="$LAUNCH_AGENTS/$PANEL_LABEL.plist"
PYTHON=${CODEX_MODEL_GUARD_PYTHON:-$(command -v python3 || true)}
NODE=${CODEX_MODEL_GUARD_NODE:-$(command -v node || true)}

fail() { echo "模型守护(macOS): $*" >&2; exit 1; }
need_file() { [ -f "$1" ] || fail "找不到文件: $1"; }

[ "$(uname -s)" = "Darwin" ] || fail "此脚本仅用于 macOS。"
[ -n "$PYTHON" ] && [ -x "$PYTHON" ] || fail "找不到 python3；可用 CODEX_MODEL_GUARD_PYTHON 指定。"
[ -n "$NODE" ] && [ -x "$NODE" ] || fail "找不到 node；可用 CODEX_MODEL_GUARD_NODE 指定。"

copy_runtime() {
  mkdir -p "$RUNTIME" "$RUNTIME/codex-model-guard/scripts" "$RUNTIME/codex-nerfed-win" "$RUNTIME/codex-nerfed-win/bank"
  # Keep the same runtime layout as the Windows package so the Python code and plugin stay in sync.
  cp "$PACKAGE_RUNTIME/codex-model-guard/LICENSE" "$RUNTIME/codex-model-guard/LICENSE"
  cp "$PACKAGE_RUNTIME/codex-model-guard/scripts/guard.py" "$RUNTIME/codex-model-guard/scripts/guard.py"
  cp "$PACKAGE_RUNTIME/codex-model-guard/scripts/dashboard_server.py" "$RUNTIME/codex-model-guard/scripts/dashboard_server.py"
  cp "$PACKAGE_RUNTIME/codex-model-guard/scripts/panel.html" "$RUNTIME/codex-model-guard/scripts/panel.html"
  cp "$PACKAGE_RUNTIME/codex-model-guard/scripts/test_panel.py" "$RUNTIME/codex-model-guard/scripts/test_panel.py"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/nerfed_win.py" "$RUNTIME/codex-nerfed-win/nerfed_win.py"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/codex_appserver.py" "$RUNTIME/codex-nerfed-win/codex_appserver.py"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/modeltrace_core.py" "$RUNTIME/codex-nerfed-win/modeltrace_core.py"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/bank/unified_bank.json" "$RUNTIME/codex-nerfed-win/bank/unified_bank.json"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/bank/provenance.json" "$RUNTIME/codex-nerfed-win/bank/provenance.json"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/bank/score.mjs" "$RUNTIME/codex-nerfed-win/bank/score.mjs"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/bank/fingerprint-core.mjs" "$RUNTIME/codex-nerfed-win/bank/fingerprint-core.mjs"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/LICENSE" "$RUNTIME/codex-nerfed-win/LICENSE"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/LICENSE-Model-Guard.txt" "$RUNTIME/codex-nerfed-win/LICENSE-Model-Guard.txt"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/LICENSE-is-gpt-nerfed.txt" "$RUNTIME/codex-nerfed-win/LICENSE-is-gpt-nerfed.txt"
  cp "$PACKAGE_RUNTIME/codex-nerfed-win/THIRD_PARTY_NOTICES.md" "$RUNTIME/codex-nerfed-win/THIRD_PARTY_NOTICES.md"
  chmod 600 "$RUNTIME/codex-model-guard/scripts/guard.py" "$RUNTIME/codex-model-guard/scripts/dashboard_server.py" \
    "$RUNTIME/codex-nerfed-win/nerfed_win.py" "$RUNTIME/codex-nerfed-win/codex_appserver.py" "$RUNTIME/codex-nerfed-win/modeltrace_core.py"
  need_file "$GUARD"
  need_file "$PANEL"
  CODEX_MODEL_GUARD_NODE="$NODE" "$PYTHON" -I -B -X utf8 "$RUNTIME/codex-nerfed-win/modeltrace_core.py" --check >/dev/null
}

write_plists() {
  mkdir -p "$LAUNCH_AGENTS"
  cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$PYTHON</string><string>-I</string><string>-B</string><string>-X</string><string>utf8</string><string>$GUARD</string><string>tick</string></array>
  <key>WorkingDirectory</key><string>$(dirname "$GUARD")</string>
  <key>EnvironmentVariables</key>
  <dict><key>CODEX_HOME</key><string>$CODEX_HOME</string><key>CODEX_MODEL_GUARD_NODE</key><string>$NODE</string><key>PATH</key><string>$(dirname "$PYTHON"):$(dirname "$NODE"):/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>LowPriorityIO</key><true/>
  <key>StandardOutPath</key><string>$CODEX_HOME/model-guard/launchd.log</string>
  <key>StandardErrorPath</key><string>$CODEX_HOME/model-guard/launchd.error.log</string>
</dict>
</plist>
EOF
  cat > "$PANEL_PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$PANEL_LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$PYTHON</string><string>-I</string><string>-B</string><string>-X</string><string>utf8</string><string>$PANEL</string><string>serve</string></array>
  <key>WorkingDirectory</key><string>$(dirname "$PANEL")</string>
  <key>EnvironmentVariables</key>
  <dict><key>CODEX_HOME</key><string>$CODEX_HOME</string><key>CODEX_MODEL_GUARD_NODE</key><string>$NODE</string><key>PATH</key><string>$(dirname "$PYTHON"):$(dirname "$NODE"):/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardOutPath</key><string>$CODEX_HOME/model-guard/panel.log</string>
  <key>StandardErrorPath</key><string>$CODEX_HOME/model-guard/panel.error.log</string>
</dict>
</plist>
EOF
}

bootstrap() {
  launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || true
  launchctl bootout "gui/$(id -u)/$PANEL_LABEL" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  launchctl bootstrap "gui/$(id -u)" "$PANEL_PLIST"
}

unload() {
  launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || true
  launchctl bootout "gui/$(id -u)/$PANEL_LABEL" >/dev/null 2>&1 || true
}

status() {
  echo "runtime: $RUNTIME"
  echo "python: $PYTHON"
  echo "node: $NODE"
  echo "scanner plist: $PLIST"
  echo "panel plist: $PANEL_PLIST"
  if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then echo "scanner: loaded"; else echo "scanner: not loaded"; fi
  if launchctl print "gui/$(id -u)/$PANEL_LABEL" >/dev/null 2>&1; then echo "panel: loaded"; else echo "panel: not loaded"; fi
  if [ -f "$GUARD" ]; then CODEX_HOME="$CODEX_HOME" CODEX_MODEL_GUARD_NODE="$NODE" "$PYTHON" -I -B -X utf8 "$GUARD" status || echo "guard: 状态查询失败（请查看 $CODEX_HOME/model-guard/*.error.log）"; fi
}

case "${1:-Status}" in
  Install|install)
    copy_runtime
    write_plists
    "$PYTHON" -I -B -X utf8 "$GUARD" prepare >/dev/null
    "$PYTHON" -I -B -X utf8 "$GUARD" enable >/dev/null
    bootstrap
    echo "已安装并启动 macOS launchd 守护。"
    echo "看板: http://127.0.0.1:18427/"
    ;;
  Update|update)
    copy_runtime
    write_plists
    bootstrap
    echo "已更新 macOS 守护运行文件。"
    ;;
  Panel|panel|Start|start)
    [ -f "$PANEL_PLIST" ] || { write_plists; }
    launchctl bootstrap "gui/$(id -u)" "$PANEL_PLIST" >/dev/null 2>&1 || true
    launchctl kickstart -k "gui/$(id -u)/$PANEL_LABEL" >/dev/null 2>&1 || true
    echo "看板: http://127.0.0.1:18427/"
    ;;
  Stop|stop)
    "$PYTHON" -I -B -X utf8 "$GUARD" disable >/dev/null 2>&1 || true
    unload
    echo "已停止 macOS 守护。"
    ;;
  Remove|remove)
    "$PYTHON" -I -B -X utf8 "$GUARD" remove >/dev/null 2>&1 || true
    unload
    rm -f "$PLIST" "$PANEL_PLIST"
    echo "已移除 macOS launchd 任务；记录与运行文件保留。"
    ;;
  Status|status)
    status
    ;;
  *)
    echo "用法: $0 {Install|Update|Panel|Start|Stop|Remove|Status}" >&2
    exit 2
    ;;
esac
