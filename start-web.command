#!/bin/bash
# Double-click in Finder: starts a local server and opens the pages in your browser.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null; then
  echo "Please install Python from https://www.python.org/downloads/"; read -r -p "Press Return to close."; exit 1
fi
exec python3 -u - "$@" <<'PY'
import functools, http.server, sys, webbrowser
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=".")
for port in range(8000, 8020):
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
        break
    except OSError:
        continue
else:
    sys.exit("No free port between 8000 and 8019.")
url = f"http://127.0.0.1:{port}/viewer.html"
print(f"3D viewer:  {url}\nHands demo: http://127.0.0.1:{port}/\nWeb app:    http://127.0.0.1:{port}/examples/web-app.html\nPress Ctrl+C to stop.")
webbrowser.open(url)
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
PY
