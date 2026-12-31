#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

show() {
  "${DEMO_OPEN:-open}" "$1" || echo "Bitte selbst öffnen: $1"
}

free_port() {
  uv run python -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'
}

serve_site() {
  uv run python tools/build_site.py
  local port url
  port="$(free_port)"
  url="http://127.0.0.1:${port}/"
  uv run python -m http.server "$port" --bind 127.0.0.1 --directory site >/dev/null 2>&1 &
  server=$!
  trap 'kill "$server" 2>/dev/null || true' EXIT
  trap 'exit 0' INT TERM
  uv run python -c 'import sys, time, urllib.request
for _ in range(50):
    try:
        urllib.request.urlopen(sys.argv[1]); break
    except OSError:
        time.sleep(0.1)
else:
    sys.exit("Die Website startet nicht.")' "$url"
  echo "Website: $url  (Ende mit Ctrl+C)"
  show "$url"
  wait "$server"
}

watch_inbox() {
  local run inbox outbox
  run="demo-$(date +%Y%m%d-%H%M%S)"
  inbox="${1:-inbox/$run}"
  outbox="${2:-outbox/$run}"
  mkdir -p "$inbox/2026-Q4" "$outbox"
  show "$outbox"
  show "$inbox/2026-Q4"
  show data/2026-Q4
  echo "Die fünf Dateien aus data/2026-Q4 in den Ordner $inbox/2026-Q4 kopieren."
  exec uv run macro-rescue watch "$inbox" --out "$outbox" --interval 1
}

case "${1:-site}" in
  site) serve_site ;;
  watch) shift; watch_inbox "$@" ;;
  *) echo "Aufruf: ./demo.sh [site | watch [Eingang] [Ausgang]]" >&2; exit 2 ;;
esac
