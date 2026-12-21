"""Load API keys by exact name from the environment or a .env file.

Search order: process environment variables always win; a key missing from the environment is then
filled from the file named by ASR_TRANSCRIPTION_ENV_FILE if that variable is set, otherwise from a
`.env` in the current working directory. No other location is searched.

The .env file is parsed line by line and never executed or sourced. The whole file text is read
into memory, but only the named keys are kept; every other line is discarded unparsed.

#ASSUME: a .env file is not logged or echoed, so reading its full text is acceptable.
#VERIFY: parse_env_file returns only the names it is given (tests/test_env.py).
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from pathlib import Path

KEY_NAMES = ("OPENAI_API_KEY", "DEEPGRAM_API_KEY", "OPENROUTER_API_KEY", "ELEVENLABS_API_KEY")
ENV_FILE_VAR = "ASR_TRANSCRIPTION_ENV_FILE"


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
        found[key] = value.strip()  # last duplicate wins; whitespace inside quotes is not part of a key
    return found


def _candidate_files(environ: Mapping[str, str], env_file: Path | None) -> list[Path]:
    if env_file is not None:
        return [env_file]
    if environ.get(ENV_FILE_VAR):
        return [Path(environ[ENV_FILE_VAR])]
    return [Path.cwd() / ".env"]


def _environment_keys(environ: Mapping[str, str]) -> dict[str, str]:
    # #ASSUME: a key never legitimately starts or ends with whitespace; a trailing newline from
    # `export KEY="$(cat file)"` would otherwise reach an HTTP header. #VERIFY: tests/test_env.py.
    return {name: environ[name].strip() for name in KEY_NAMES if environ.get(name, "").strip()}


def load_keys(
    environ: Mapping[str, str] | None = None, env_file: Path | None = None
) -> dict[str, str]:
    environ = os.environ if environ is None else environ
    keys = _environment_keys(environ)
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


def load_keys_for_redaction(
    environ: Mapping[str, str] | None = None, env_file: Path | None = None
) -> dict[str, str]:
    """Like load_keys, but an unreadable .env falls back to the environment keys only.

    For commands that never call a vendor and only need the secrets to scrub failure lines, so
    a bad .env must not crash them.
    """
    environ = os.environ if environ is None else environ
    try:
        return load_keys(environ, env_file)
    except (OSError, UnicodeDecodeError):
        return _environment_keys(environ)


def require_keys(keys: Mapping[str, str], names: Iterable[str]) -> None:
    missing = [name for name in names if not keys.get(name)]
    if missing:
        raise MissingKeyError("Missing API keys: " + ", ".join(missing))


def redact(text: str, secrets: Iterable[str]) -> str:
    """Replace every form of each secret in text: raw, stripped, and repr()-escaped.

    #CRITICAL: an exception message can hold a key only as its repr() form (a trailing newline
    shows up as a backslash-n), which an exact-substring replace of the raw value would miss.
    #VERIFY: tests/test_env.py::test_redact_covers_raw_repr_escaped_and_stripped_forms.
    """
    forms: set[str] = set()
    for secret in secrets:
        for variant in (secret, secret.strip()):
            forms.add(variant)
            forms.add(repr(variant)[1:-1])
    for form in sorted((f for f in forms if f), key=len, reverse=True):  # longest first
        text = text.replace(form, "[redacted]")
    return text
