"""Simple static server for dashboard preview (development only)."""
import http.server
import functools
import os
import sys

directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard", "static")

class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=directory, **kwargs)
    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        super().end_headers()
    def translate_path(self, path):
        if path == '/' or path == '':
            path = '/index.html'
        return super().translate_path(path)

server = http.server.HTTPServer(("0.0.0.0", 8081), NoCacheHandler)
print(f"Preview server on http://localhost:8081 (serving {directory})", flush=True)
server.serve_forever()
