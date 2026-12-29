#!/bin/zsh
cd "${0:A:h}" || exit 1
url=http://127.0.0.1:8787/
ready() {
  /usr/bin/curl --noproxy '*' -fs --max-time 1 "$url" | /usr/bin/grep -q '<title>CodaLab'
}
if ready; then
  /usr/bin/open "$url"
  exit 0
fi
if [[ ! -x .venv/bin/python ]]; then
  echo 'Brakuje środowiska Python. Sprawdź instrukcję w README.md.'
  exit 1
fi
echo 'CodaLab działa do zamknięcia tego okna lub naciśnięcia Ctrl+C.'
.venv/bin/python web/server.py &
server=$!
trap 'kill "$server" 2>/dev/null' EXIT
trap 'exit 0' INT TERM HUP
for attempt in {1..100}; do
  if ready; then
    /usr/bin/open "$url"
    break
  fi
  kill -0 "$server" 2>/dev/null || exit 1
  sleep 0.2
done
wait "$server"
trap - EXIT
