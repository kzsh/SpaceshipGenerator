#!/usr/bin/env python3
"""Serve the spaceship gallery on http://localhost:8765"""

import http.server
import os
import shutil
import webbrowser

PORT = 8765
DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')

# Copy static assets into output/ so they're served alongside generated content.
HERE = os.path.dirname(os.path.abspath(__file__))
shutil.copy(os.path.join(HERE, 'viewer.html'), os.path.join(DIRECTORY, 'index.html'))

os.chdir(DIRECTORY)
handler = http.server.SimpleHTTPRequestHandler
handler.log_message = lambda *_: None

with http.server.HTTPServer(('', PORT), handler) as httpd:
    url = f'http://localhost:{PORT}'
    print(f'Serving at {url}  (Ctrl-C to stop)')
    webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')
