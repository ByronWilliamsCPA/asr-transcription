"""Run Lighthouse and axe-core on a rendered transcript and summarize the results."""

from __future__ import annotations

import functools
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .env import KEY_NAMES
from .schema import JSON

# Verified in a smoke run during the study: Lighthouse plus axe takes about 6 s per page, far inside five minutes.
AUDIT_TIMEOUT_SECONDS = 300
RESULT_FILES = ("audit_summary.json", "lighthouse.json", "axe.json")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@contextmanager
def serve_page(html_path: Path) -> Iterator[str]:
    """Serve a copy of one page on loopback and yield its http URL.

    Lighthouse rejects file:// URLs with INVALID_URL (seen in a smoke run during the study). Only a copy
    of the page is served, never its directory, so raw vendor responses stay unreachable.
    """
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(html_path, Path(tmp) / html_path.name)
        handler = functools.partial(_QuietHandler, directory=tmp)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}/{html_path.name}"
        finally:
            server.shutdown()
            server.server_close()


def summarize_lighthouse(lh: JSON) -> JSON:
    # Verified in a smoke run during the study: Lighthouse JSON has categories.accessibility.score (0 to 1) and
    # audits.<id>.score, where 0 means failed and None means not applicable or informative.
    score = lh["categories"]["accessibility"]["score"]
    failed = sorted(aid for aid, audit in lh.get("audits", {}).items() if audit.get("score") == 0)
    return {"score": round((score or 0) * 100), "failed": failed}


def summarize_axe(axe: JSON) -> JSON:
    return {
        "violations": len(axe.get("violations", [])),
        "rules": sorted(v["id"] for v in axe.get("violations", [])),
        "incomplete": len(axe.get("incomplete", [])),
    }


def run_audit(html_path: Path, out_dir: Path, root: Path) -> None:
    # Lighthouse runs from a throwaway cwd, so every path handed to a subprocess must be absolute;
    # `--root` defaults to ".", which would otherwise resolve against that temp dir.
    root, html_path, out_dir = root.resolve(), html_path.resolve(), out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    # Remove old results first so a failed re-audit cannot leave stale numbers that build_report
    # would show as current.
    for name in RESULT_FILES:
        (out_dir / name).unlink(missing_ok=True)
    # Verified in a smoke run during the study: google-chrome 150 on PATH runs as a non-root user with --no-sandbox.
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        raise RuntimeError("No Chrome or Chromium found on PATH")
    # Node and Chrome never need the vendor keys, so they are not handed to those processes.
    env = {k: v for k, v in os.environ.items() if k not in KEY_NAMES}
    env["CHROME_PATH"] = chrome
    lh_path = out_dir / "lighthouse.json"
    # Verified in a smoke run during the study: under WSL, Chrome writes C:\\Users\\...\\lighthouse.* temp dirs (they can
    # hold page text) into its cwd. Run it from a throwaway directory, not the repo root and not the
    # served directory, so nothing lands in the project or becomes reachable over HTTP.
    with serve_page(html_path) as url, tempfile.TemporaryDirectory() as scratch:
        subprocess.run(
            [str(root / "node_modules" / ".bin" / "lighthouse"), url, "--only-categories=accessibility",
             "--output=json", f"--output-path={lh_path}", "--quiet",
             "--chrome-flags=--headless=new --no-sandbox"],
            check=True, env=env, capture_output=True, text=True, timeout=AUDIT_TIMEOUT_SECONDS, cwd=scratch,
        )
    subprocess.run(
        ["node", str(root / "scoring" / "axe_audit.mjs"), str(html_path), str(out_dir / "axe.json")],
        check=True, env=env, capture_output=True, text=True, timeout=AUDIT_TIMEOUT_SECONDS, cwd=root,
    )
    summary = {
        "lighthouse": summarize_lighthouse(json.loads(lh_path.read_text())),
        "axe": summarize_axe(json.loads((out_dir / "axe.json").read_text())),
    }
    (out_dir / "audit_summary.json").write_text(json.dumps(summary, indent=2))
