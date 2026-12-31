"""Run a macro of a workbook in a private headless LibreOffice."""

import os
import shutil
import subprocess
import tempfile
from html import escape
from pathlib import Path

DRIVER = Path(__file__).with_name("driver.bas")
MAC_PATH = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
XML = '<?xml version="1.0" encoding="UTF-8"?>'
NAMESPACES = (
    'xmlns:library="http://openoffice.org/2000/library" xmlns:xlink="http://www.w3.org/1999/xlink"'
)
LIBRARIES = (
    f'{XML}<library:libraries {NAMESPACES}><library:library library:name="Standard" '
    'xlink:href="$(USER)/basic/Standard/script.xlb/" xlink:type="simple" library:link="false"/>'
    "</library:libraries>"
)
LIBRARY = (
    f'{XML}<library:library {NAMESPACES} library:name="Standard" library:readonly="false" '
    'library:passwordprotected="false"><library:element library:name="Driver"/></library:library>'
)


def find_soffice() -> str | None:
    configured = os.environ.get("SOFFICE")
    if configured:
        return shutil.which(configured)
    return shutil.which("soffice") or shutil.which("libreoffice") or shutil.which(MAC_PATH)


def _install_driver(profile: Path) -> None:
    library = profile / "user" / "basic" / "Standard"
    library.mkdir(parents=True, exist_ok=True)
    (library.parent / "script.xlc").write_text(LIBRARIES, encoding="utf-8")
    (library / "script.xlb").write_text(LIBRARY, encoding="utf-8")
    code = escape(DRIVER.read_text(encoding="utf-8"), quote=False)
    module = (
        f'{XML}<script:module xmlns:script="http://openoffice.org/2000/script" '
        f'script:name="Driver" script:language="StarBasic">\n{code}</script:module>'
    )
    (library / "Driver.xba").write_text(module, encoding="utf-8")


def run_macro(book: Path, target: Path, macro: str, timeout: int = 300) -> None:
    soffice = find_soffice()
    if soffice is None:
        raise RuntimeError("LibreOffice not found: set SOFFICE to the soffice program")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        profile = Path(folder) / "profile"
        log = Path(folder) / "run.log"
        flags = [
            "--headless",
            "--norestore",
            "--nologo",
            "--nodefault",
            f"-env:UserInstallation={profile.as_uri()}",
        ]
        subprocess.run(
            [soffice, *flags, "--terminate_after_init"], timeout=timeout, capture_output=True
        )
        _install_driver(profile)
        arguments = ",".join(f'"{part}"' for part in (book.resolve(), target.resolve(), macro, log))
        call = f"macro:///Standard.Driver.RunMacro({arguments})"
        done = subprocess.run([soffice, *flags, call], timeout=timeout, capture_output=True)
        message = log.read_text(errors="replace").strip() if log.exists() else "no log"
        if message != "run ok" or not target.exists():
            raise RuntimeError(f"macro failed: {message} (soffice exit code {done.returncode})")
