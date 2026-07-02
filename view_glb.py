#!/usr/bin/env python3
"""
Serve a .glb file in the browser using Google's <model-viewer> web component.

Usage:
    uv run python view_glb.py /tmp/spaceship_test_output.glb
    uv run python view_glb.py /tmp/spaceship_test_output.glb --port 8765 --no-open
"""

import argparse
import http.server
import os
import shutil
import socket
import socketserver
import sys
import tempfile
import threading
import webbrowser

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{filename}</title>
  <script type="module"
    src="https://ajax.googleapis.com/ajax/libs/model-viewer/3.5.0/model-viewer.min.js">
  </script>
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{ background: #1a1a2e; display: flex; flex-direction: column;
            align-items: center; height: 100vh; font-family: monospace; color: #ccc; }}
    h1 {{ padding: 12px; font-size: 0.9rem; opacity: 0.6; }}
    model-viewer {{
      width: 100vw;
      height: calc(100vh - 44px);
      --progress-bar-color: #7f5af0;
    }}
  </style>
</head>
<body>
  <h1>{filename}</h1>
  <model-viewer
    src="/{model_file}"
    alt="{filename}"
    auto-rotate
    camera-controls
    shadow-intensity="1"
  ></model-viewer>
</body>
</html>
"""


def find_free_port(preferred: int) -> int:
    try:
        with socket.socket() as s:
            s.bind(('', preferred))
            return preferred
    except OSError:
        with socket.socket() as s:
            s.bind(('', 0))
            return s.getsockname()[1]


def main() -> None:
    parser = argparse.ArgumentParser(description='View a .glb file in the browser')
    parser.add_argument('glb', help='Path to .glb file')
    parser.add_argument('--port', type=int, default=8765, help='HTTP port (default: 8765)')
    parser.add_argument('--no-open', action='store_true', help='Print URL instead of opening browser')
    args = parser.parse_args()

    glb_path = os.path.abspath(args.glb)
    if not os.path.isfile(glb_path):
        print(f"error: file not found: {glb_path}", file=sys.stderr)
        sys.exit(1)

    filename = os.path.basename(glb_path)
    port = find_free_port(args.port)

    # Serve from a temp dir so we control exactly what's exposed.
    serve_dir = tempfile.mkdtemp(prefix='glb_viewer_')
    try:
        shutil.copy(glb_path, os.path.join(serve_dir, filename))
        html = HTML_TEMPLATE.format(filename=filename, model_file=filename)
        with open(os.path.join(serve_dir, 'index.html'), 'w') as f:
            f.write(html)

        handler = http.server.SimpleHTTPRequestHandler
        handler.log_message = lambda *_: None  # silence request logs

        with socketserver.TCPServer(('', port), handler) as httpd:
            httpd.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            os.chdir(serve_dir)

            url = f'http://localhost:{port}/'
            if args.no_open:
                print(url)
            else:
                print(f'Serving {filename} at {url}  (Ctrl-C to stop)')
                threading.Timer(0.3, webbrowser.open, args=[url]).start()

            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                print('\nStopped.')
    finally:
        shutil.rmtree(serve_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
