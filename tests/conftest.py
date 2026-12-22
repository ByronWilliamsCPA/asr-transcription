"""Keep every test away from real secrets.

The autouse fixture removes the key variables from the environment and points
Path.home() and Path.cwd() at non-existent directories under tmp_path, so
load_keys() can never fall through to a real .env file on this machine.
"""

import pathlib

import pytest

_KEY_VARS = (
    "OPENAI_API_KEY",
    "DEEPGRAM_API_KEY",
    "OPENROUTER_API_KEY",
    "ELEVENLABS_API_KEY",
    "ASR_TRANSCRIPTION_ENV_FILE",
)


@pytest.fixture(autouse=True)
def _isolate_keys_and_home(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> pathlib.Path:
    for name in _KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    cwd = tmp_path / "cwd"
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(pathlib.Path, "cwd", classmethod(lambda cls: cwd))
    return tmp_path
