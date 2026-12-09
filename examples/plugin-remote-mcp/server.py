"""Contract baseline stub; reserve a local socket but refuse all MCP calls."""

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer


class Unimplemented(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(501)

    def do_POST(self):
        self.send_error(501)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", required=True)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    with HTTPServer(("127.0.0.1", args.port), Unimplemented) as server:
        print(f"http://127.0.0.1:{server.server_port}/mcp", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
