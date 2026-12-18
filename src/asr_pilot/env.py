"""Load API keys by exact name from the environment or a .env file.

The .env file is parsed line by line and never executed or sourced, so
unrelated secrets in it are not read into this process.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from pathlib import Path

KEY_NAMES = ("OPENAI_API_KEY", "DEEPGRAM_API_KEY", "OPENROUTER_API_KEY")
ENV_FILE_VAR = "ASR_PILOT_ENV_FILE"


class MissingKeyError(RuntimeError):
    """Raised when a required API key is not available."""


def parse_env_file(path: Path, names: Iterable[str] = KEY_NAMES) -> dict[str, str]:
    wanted = set(names)
    found: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or key not in wanted:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        found[key] = value  # last duplicate wins
    return found


def _candidate_files(environ: Mapping[str, str], env_file: Path | None) -> list[Path]:
    if env_file is not None:
        return [env_file]
    if environ.get(ENV_FILE_VAR):
        return [Path(environ[ENV_FILE_VAR])]
    return [Path.cwd() / ".env", Path.home() / "dev" / "homelab-infra" / ".env"]


def load_keys(
    environ: Mapping[str, str] | None = None, env_file: Path | None = None
) -> dict[str, str]:
    environ = os.environ if environ is None else environ
    keys = {name: environ[name] for name in KEY_NAMES if environ.get(name)}
    for candidate in _candidate_files(environ, env_file):
        missing = [name for name in KEY_NAMES if name not in keys]
        if not missing:
            break
        if not candidate.is_file():
            continue
        from_file = parse_env_file(candidate)
        for name in missing:
            if from_file.get(name):
                keys[name] = from_file[name]
    return keys


def require_keys(keys: Mapping[str, str], names: Iterable[str]) -> None:
    missing = [name for name in names if not keys.get(name)]
    if missing:
        raise MissingKeyError("Missing API keys: " + ", ".join(missing))
