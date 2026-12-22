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
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from .env import KEY_NAMES

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .schema import JSON

# Verified in a smoke run during the study: Lighthouse plus axe takes about 6 s per page, far inside five minutes.
AUDIT_TIMEOUT_SECONDS = 300
RESULT_FILES = ("audit_summary.json", "lighthouse.json", "axe.json")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """A static file handler that writes nothing to stderr for each request."""

    def log_message(self, format: str, *args: object) -> None:
        """Discard the access-log line instead of printing it.

        Args:
            format (str): The log line format string (unused).
            *args (object): The values for the format string (unused).
        """


@contextmanager
def serve_page(html_path: Path) -> Iterator[str]:
    """Serve a copy of one page on loopback and yield its http URL.

    Lighthouse rejects file:// URLs with INVALID_URL (seen in a smoke run during the study). Only a copy
    of the page is served, never its directory, so raw vendor responses stay unreachable.

    Args:
        html_path (Path): The page to copy into a temporary directory and serve.

    Yields:
        str: The http://127.0.0.1:<port>/<name> URL of the served copy.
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
    """Reduce a Lighthouse report to its accessibility score and the audits that failed.

    Args:
        lh (JSON): The decoded Lighthouse JSON report.

    Returns:
        JSON: `score`, the accessibility category score as a whole number from 0 to 100 (0 when the
            score is missing), and `failed`, the sorted ids of audits whose score is 0.
    """
    # Verified in a smoke run during the study: Lighthouse JSON has categories.accessibility.score (0 to 1) and
    # audits.<id>.score, where 0 means failed and None means not applicable or informative.
    score = lh["categories"]["accessibility"]["score"]
    failed = sorted(
        aid for aid, audit in lh.get("audits", {}).items() if audit.get("score") == 0
    )
    return {"score": round((score or 0) * 100), "failed": failed}


def summarize_axe(axe: JSON) -> JSON:
    """Reduce an axe-core result to violation counts and rule ids.

    Args:
        axe (JSON): The decoded axe-core JSON result.

    Returns:
        JSON: `violations`, the number of violations; `rules`, the sorted rule id of each violation;
            and `incomplete`, the number of checks axe could not decide.
    """
    return {
        "violations": len(axe.get("violations", [])),
        "rules": sorted(v["id"] for v in axe.get("violations", [])),
        "incomplete": len(axe.get("incomplete", [])),
    }


def run_audit(html_path: Path, out_dir: Path, root: Path) -> None:
    """Audit one rendered page with Lighthouse and axe-core and write the results to `out_dir`.

    Old result files are removed first. Lighthouse runs against a loopback copy of the page and axe
    runs on the file; their raw output goes to lighthouse.json and axe.json, and a short digest goes to
    audit_summary.json. Neither tool receives the vendor API keys.

    A tool that exits non-zero or runs longer than AUDIT_TIMEOUT_SECONDS surfaces as the
    CalledProcessError or TimeoutExpired that `subprocess.run` raises.

    Args:
        html_path (Path): The rendered transcript page.
        out_dir (Path): The folder that receives the three result files; created if missing.
        root (Path): The project root that holds node_modules and scoring/axe_audit.mjs.

    Raises:
        RuntimeError: If neither google-chrome nor chromium is on PATH.
        FileNotFoundError: If `node` is not on PATH when the axe step starts.
    """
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
        msg = "No Chrome or Chromium found on PATH"
        raise RuntimeError(msg)
    # Node and Chrome never need the vendor keys, so they are not handed to those processes.
    env = {k: v for k, v in os.environ.items() if k not in KEY_NAMES}
    env["CHROME_PATH"] = chrome
    lh_path = out_dir / "lighthouse.json"
    # Verified in a smoke run during the study: under WSL, Chrome writes C:\\Users\\...\\lighthouse.* temp dirs (they can
    # hold page text) into its cwd. Run it from a throwaway directory, not the repo root and not the
    # served directory, so nothing lands in the project or becomes reachable over HTTP.
    with serve_page(html_path) as url, tempfile.TemporaryDirectory() as scratch:
        subprocess.run(
            [
                str(root / "node_modules" / ".bin" / "lighthouse"),
                url,
                "--only-categories=accessibility",
                "--output=json",
                f"--output-path={lh_path}",
                "--quiet",
                "--chrome-flags=--headless=new --no-sandbox",
            ],
            check=True,
            env=env,
            capture_output=True,
            text=True,
            timeout=AUDIT_TIMEOUT_SECONDS,
            cwd=scratch,
        )
    node = shutil.which("node")
    if not node:
        msg = "No node executable found on PATH"
        raise FileNotFoundError(msg)
    subprocess.run(
        [
            node,
            str(root / "scoring" / "axe_audit.mjs"),
            str(html_path),
            str(out_dir / "axe.json"),
        ],
        check=True,
        env=env,
        capture_output=True,
        text=True,
        timeout=AUDIT_TIMEOUT_SECONDS,
        cwd=root,
    )
    summary = {
        "lighthouse": summarize_lighthouse(
            json.loads(lh_path.read_text(encoding="utf-8"))
        ),
        "axe": summarize_axe(
            json.loads((out_dir / "axe.json").read_text(encoding="utf-8"))
        ),
    }
    (out_dir / "audit_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
