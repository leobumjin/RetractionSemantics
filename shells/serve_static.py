"""Local static preview with persistent connections and explicit asset caching."""
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


class PreviewHandler(SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def end_headers(self):
        url = urlsplit(self.path)
        suffix = Path(url.path).suffix.lower()
        if suffix in {'.css', '.js', '.png', '.webp', '.svg', '.ico', '.woff', '.woff2'}:
            # Versioned URLs change whenever the site's code changes.
            policy = 'public, max-age=31536000, immutable' if 'v' in parse_qs(url.query) else 'public, max-age=3600'
        else:
            # HTML and generated JSON should reflect local edits immediately.
            policy = 'no-cache'
        self.send_header('Cache-Control', policy)
        super().end_headers()

    def do_GET(self):
        if urlsplit(self.path).path == '/.well-known/appspecific/com.chrome.devtools.json':
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', type=int)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    from functools import partial
    handler = partial(PreviewHandler, directory=str(args.directory))
    with ThreadingHTTPServer((args.bind, args.port), handler) as server:
        print(f'Serving HTTP on {args.bind} port {args.port} (http://{args.bind}:{args.port}/) ...', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
