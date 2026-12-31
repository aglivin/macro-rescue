import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class SiteServer(ThreadingHTTPServer):
    request_queue_size = 128

    def __init__(self, folder: Path, port: int):
        handler = partial(SimpleHTTPRequestHandler, directory=str(folder))
        super().__init__(("127.0.0.1", port), handler)


def main() -> None:
    folder, port = Path(sys.argv[1]), int(sys.argv[2])
    with SiteServer(folder, port) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
