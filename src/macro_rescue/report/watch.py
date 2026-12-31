import hashlib
import json
import time
from collections.abc import Callable
from pathlib import Path

from macro_rescue.report.pipeline import INPUT_FILES

STATE_FILE = ".macro-rescue-state.json"


def quarter_folders(inbox: Path) -> list[Path]:
    subfolders = sorted(p for p in inbox.iterdir() if p.is_dir() and not p.name.startswith("."))
    if any((inbox / name).is_file() for name in INPUT_FILES) or not subfolders:
        return [inbox]
    return subfolders


def sizes(folder: Path) -> dict[str, int]:
    return {
        name: (folder / name).stat().st_size for name in INPUT_FILES if (folder / name).is_file()
    }


def content_hash(folder: Path) -> str:
    digest = hashlib.sha256()
    for name in INPUT_FILES:
        digest.update(name.encode())
        digest.update(hashlib.sha256((folder / name).read_bytes()).digest())
    return digest.hexdigest()


def free_path(out: Path, stem: str) -> Path:
    path = out / f"{stem}.xlsx"
    number = 2
    while path.exists():
        path = out / f"{stem}_{number}.xlsx"
        number += 1
    return path


def already_done(folder: Path, report: str) -> str:
    return f"{folder.name}: Inhalt bereits verarbeitet ({report})."


class Watcher:
    def __init__(
        self,
        inbox: Path,
        out: Path,
        process: Callable[[Path, Path], str],
        say: Callable[[str], None],
    ):
        self.inbox, self.out, self.process, self.say = inbox, out, process, say
        self.state = out / STATE_FILE
        self.done: dict[str, str] = {}
        self.failed: set[str] = set()
        self.said: dict[Path, str] = {}
        inbox.mkdir(parents=True, exist_ok=True)
        out.mkdir(parents=True, exist_ok=True)

    def _done(self) -> dict[str, str]:
        try:
            saved = json.loads(self.state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        return (saved if isinstance(saved, dict) else {}) | self.done

    def _save(self) -> None:
        try:
            self.state.write_text(json.dumps(self._done(), indent=1) + "\n", encoding="utf-8")
        except OSError:
            raise OSError(
                f"{STATE_FILE} ist nicht beschreibbar. "
                "Nach einem Neustart entsteht der Bericht noch einmal."
            ) from None

    def _once(self, folder: Path, message: str) -> None:
        if self.said.get(folder) != message:
            self.said[folder] = message
            self.say(message)

    def poll(self, settle: float) -> bool:
        succeeded = True
        folders = quarter_folders(self.inbox)
        before = {folder: sizes(folder) for folder in folders}
        time.sleep(settle)
        for folder in folders:
            try:
                self._handle(folder, before[folder])
            except Exception as error:
                succeeded = False
                self._once(folder, f"{folder.name}: Fehler – {error}")
        return succeeded

    def _handle(self, folder: Path, before: dict[str, int]) -> None:
        now = sizes(folder)
        missing = [name for name in INPUT_FILES if name not in now]
        if missing:
            self._once(folder, f"{folder.name}: warte auf {', '.join(missing)}")
            return
        if now != before:
            self._once(folder, f"{folder.name}: Dateien werden noch geschrieben.")
            return
        digest = content_hash(folder)
        done = self._done()
        if digest in done:
            self._once(folder, already_done(folder, done[digest]))
            return
        if digest in self.failed:
            return
        target = free_path(self.out, f"Werbecontrolling_{folder.resolve().name}")
        partial = target.with_suffix(".tmp")
        try:
            summary = self.process(folder, partial)
            partial.replace(target)
        except Exception:
            self.failed.add(digest)
            partial.unlink(missing_ok=True)
            raise
        self.done[digest] = target.name
        self.said[folder] = already_done(folder, target.name)
        self.say(f"{folder.name}: {summary}")
        self.say(f"Bericht: {target}")
        self._save()
