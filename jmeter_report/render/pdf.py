"""Convert a .docx to .pdf using LibreOffice in headless mode.

LibreOffice is the only reliable, license-free, cross-platform engine that
renders a python-docx document to PDF with high fidelity (fonts, tables, images
all intact). This keeps a single source of truth: we build the .docx once, then
render the identical content to PDF — the two artifacts can never diverge.

The function locates ``soffice`` across common Windows/macOS/Linux install paths
and via PATH, runs a one-shot conversion into the target directory, and returns
the resulting PDF path. If LibreOffice is not found it raises a clear, actionable
error rather than silently skipping.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_WINDOWS_CANDIDATES = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]
_MAC_CANDIDATES = [
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
]
_LINUX_CANDIDATES = [
    "/usr/bin/soffice",
    "/usr/local/bin/soffice",
    "/opt/libreoffice/program/soffice",
]


class LibreOfficeNotFound(RuntimeError):
    pass


def find_soffice() -> str | None:
    """Return a path to the soffice/soffice.exe binary, or None."""
    env = os.environ.get("SOFFICE_PATH")
    if env and Path(env).exists():
        return env
    for name in ("soffice", "soffice.exe", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    candidates = (_WINDOWS_CANDIDATES if sys.platform.startswith("win")
                  else _MAC_CANDIDATES if sys.platform == "darwin"
                  else _LINUX_CANDIDATES)
    for c in candidates:
        if Path(c).exists():
            return c
    return None


def convert_to_pdf(docx_path: str | Path, out_dir: str | Path | None = None,
                   timeout: int = 180) -> Path:
    docx = Path(docx_path).resolve()
    if not docx.exists():
        raise FileNotFoundError(docx)
    out_dir = Path(out_dir).resolve() if out_dir else docx.parent

    soffice = find_soffice()
    if not soffice:
        raise LibreOfficeNotFound(
            "LibreOffice (soffice) was not found. Install it, add it to PATH, or "
            "set the SOFFICE_PATH environment variable. On Windows: "
            "`winget install TheDocumentFoundation.LibreOffice`."
        )

    # A dedicated user-profile dir avoids clashes with an interactive LO session
    # and makes CI runs reproducible. It MUST live on a space-free path — a
    # file:/// UserInstallation URL with spaces makes LibreOffice silently fail
    # to create the profile and abort the conversion. The output directory itself
    # may contain spaces; only the profile URL is sensitive.
    profile = Path(tempfile.gettempdir()) / "jmeter_report_lo_profile"
    profile_url = "file:///" + profile.as_posix()

    # LibreOffice bundles its own Python. If PYTHONHOME/PYTHONPATH point at our
    # (embeddable) interpreter, LO's Python mis-initialises ("Could not find
    # platform independent libraries") and can fail. Strip them for the child.
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)

    cmd = [
        soffice, "--headless", "--norestore", "--nologo", "--nofirststartwizard",
        f"-env:UserInstallation={profile_url}",
        "--convert-to", "pdf:writer_pdf_Export",
        "--outdir", str(out_dir), str(docx),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    pdf = out_dir / (docx.stem + ".pdf")
    if proc.returncode != 0 or not pdf.exists():
        raise RuntimeError(
            "LibreOffice PDF conversion failed.\n"
            f"cmd: {' '.join(cmd)}\nstdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    return pdf
