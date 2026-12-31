import socket
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import serve_site  # noqa: E402

BURST = 40


@pytest.fixture
def server(tmp_path):
    (tmp_path / "index.html").write_text("<html>hello</html>", encoding="utf-8")
    with serve_site.SiteServer(tmp_path, 0) as running:
        yield running


def test_a_burst_of_connections_waits_instead_of_being_reset(server):
    connections = []
    try:
        for _ in range(BURST):
            connections.append(socket.create_connection(server.server_address, timeout=2))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        for connection in connections:
            connection.sendall(b"GET / HTTP/1.0\r\n\r\n")
        answers = [connection.makefile("rb").read() for connection in connections]
        server.shutdown()
        thread.join(5)
    finally:
        for connection in connections:
            connection.close()
    assert sum(b"200 OK" in answer and b"hello" in answer for answer in answers) == BURST


def test_only_this_computer_reaches_the_site(server):
    assert server.server_address[0] == "127.0.0.1"


def test_folder_is_served(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/index.html") as answer:
        assert answer.read() == b"<html>hello</html>"
    server.shutdown()
