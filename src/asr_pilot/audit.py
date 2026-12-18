"""Run Lighthouse and axe-core on a rendered transcript and summarize the results."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


def summarize_lighthouse(lh: dict) -> dict:
    # #ASSUME: Lighthouse JSON has categories.accessibility.score (0 to 1) and audits.<id>.score,
    # where 0 means failed and None means not applicable or informative. #VERIFY: Task 8 smoke test
    # (run `asr-pilot audit` on the smoke page and compare lighthouse.json with this summary).
    score = lh["categories"]["accessibility"]["score"]
    failed = sorted(aid for aid, audit in lh.get("audits", {}).items() if audit.get("score") == 0)
    return {"score": round((score or 0) * 100), "failed": failed}


def summarize_axe(axe: dict) -> dict:
    return {
        "violations": len(axe.get("violations", [])),
        "rules": sorted(v["id"] for v in axe.get("violations", [])),
        "incomplete": len(axe.get("incomplete", [])),
    }


def run_audit(html_path: Path, out_dir: Path, root: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    # #ASSUME: Chrome is on PATH as google-chrome or chromium, and runs as a non-root user with
    # --no-sandbox. #VERIFY: Task 8 smoke test (`which google-chrome chromium` before `asr-pilot audit`).
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        raise RuntimeError("No Chrome or Chromium found on PATH")
    env = {**os.environ, "CHROME_PATH": chrome}
    url = html_path.resolve().as_uri()
    lh_path = out_dir / "lighthouse.json"
    subprocess.run(
        [str(root / "node_modules" / ".bin" / "lighthouse"), url, "--only-categories=accessibility",
         "--output=json", f"--output-path={lh_path}", "--quiet",
         "--chrome-flags=--headless=new --no-sandbox"],
        check=True, env=env, capture_output=True, text=True,
    )
    subprocess.run(
        ["node", str(root / "scoring" / "axe_audit.mjs"), str(html_path.resolve()), str(out_dir / "axe.json")],
        check=True, env=env, capture_output=True, text=True, cwd=root,
    )
    summary = {
        "lighthouse": summarize_lighthouse(json.loads(lh_path.read_text())),
        "axe": summarize_axe(json.loads((out_dir / "axe.json").read_text())),
    }
    (out_dir / "audit_summary.json").write_text(json.dumps(summary, indent=2))
