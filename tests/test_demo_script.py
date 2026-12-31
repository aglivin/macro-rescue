import os
import re
import signal
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def start(tmp_path):
    processes = []

    def run(*arguments):
        log = tmp_path / "log.txt"
        environment = {**os.environ, "DEMO_OPEN": "true", "PYTHONUNBUFFERED": "1"}
        with log.open("w") as output:
            process = subprocess.Popen(
                ["./demo.sh", *map(str, arguments)],
                cwd=ROOT,
                stdout=output,
                stderr=subprocess.STDOUT,
                env=environment,
                start_new_session=True,
            )
        processes.append(process)
        return process, log

    yield run
    for process in processes:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)


def wait_for(log: Path, pattern: str) -> re.Match:
    for _ in range(300):
        if match := re.search(pattern, log.read_text("utf-8")):
            return match
        time.sleep(0.1)
    raise AssertionError(log.read_text("utf-8"))


def test_site_starts_on_a_free_port_and_stops_its_server(start):
    process, log = start()
    url = wait_for(log, r"Website: (http://127\.0\.0\.1:\d+/)")[1]
    assert b"<html" in urllib.request.urlopen(url).read()
    os.kill(process.pid, signal.SIGTERM)
    process.wait(10)
    time.sleep(0.5)
    with pytest.raises(OSError):
        urllib.request.urlopen(url, timeout=2)


def test_watch_prepares_the_folders(start, tmp_path):
    inbox, outbox = tmp_path / "in", tmp_path / "out"
    process, log = start("watch", inbox, outbox)
    wait_for(log, "warte auf mediaplan.xlsx")
    assert (inbox / "2026-Q4").is_dir()
    assert outbox.is_dir()
    os.killpg(process.pid, signal.SIGINT)
    process.wait(10)


def test_unknown_word_shows_the_usage():
    result = subprocess.run(["./demo.sh", "nope"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 2
    assert "Aufruf" in result.stderr
