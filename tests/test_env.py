from __future__ import annotations

from typing import TYPE_CHECKING, Never

import pytest

from asr_transcription.env import (
    MissingKeyError,
    load_keys,
    parse_env_file,
    redact,
    require_keys,
)

if TYPE_CHECKING:
    from pathlib import Path


def write_env(tmp_path: Path, text: str) -> Path:
    path = tmp_path / ".env"
    path.write_text(text)
    return path


def test_parse_extracts_only_known_names(tmp_path: Path) -> None:
    path = write_env(
        tmp_path,
        "OTHER_SECRET=nope\nOPENAI_API_KEY=abc\n# comment\nexport DEEPGRAM_API_KEY='dg1'\n",
    )
    assert parse_env_file(path) == {"OPENAI_API_KEY": "abc", "DEEPGRAM_API_KEY": "dg1"}


def test_parse_last_duplicate_wins(tmp_path: Path) -> None:
    path = write_env(tmp_path, "DEEPGRAM_API_KEY=old\nDEEPGRAM_API_KEY=new\n")
    assert parse_env_file(path)["DEEPGRAM_API_KEY"] == "new"


def test_environment_beats_file(tmp_path: Path) -> None:
    path = write_env(tmp_path, "OPENAI_API_KEY=from_file\n")
    keys = load_keys(environ={"OPENAI_API_KEY": "from_env"}, env_file=path)
    assert keys["OPENAI_API_KEY"] == "from_env"


def test_file_fills_missing(tmp_path: Path) -> None:
    path = write_env(tmp_path, "OPENAI_API_KEY=from_file\n")
    assert load_keys(environ={}, env_file=path) == {"OPENAI_API_KEY": "from_file"}


def test_env_file_var_is_honored(tmp_path: Path) -> None:
    path = write_env(tmp_path, "OPENAI_API_KEY=via_var\n")
    keys = load_keys(environ={"ASR_TRANSCRIPTION_ENV_FILE": str(path)})
    assert keys["OPENAI_API_KEY"] == "via_var"


def test_env_in_working_directory_is_used(tmp_path: Path) -> None:
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    (cwd / ".env").write_text("OPENAI_API_KEY=from_cwd\n")
    assert load_keys(environ={}) == {"OPENAI_API_KEY": "from_cwd"}


def test_env_file_var_replaces_the_working_directory_search(tmp_path: Path) -> None:
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    (cwd / ".env").write_text("OPENAI_API_KEY=from_cwd\n")
    named = tmp_path / "named.env"
    named.write_text("DEEPGRAM_API_KEY=from_named\n")
    keys = load_keys(environ={"ASR_TRANSCRIPTION_ENV_FILE": str(named)})
    assert keys == {"DEEPGRAM_API_KEY": "from_named"}


def test_old_env_file_variable_name_is_ignored(tmp_path: Path) -> None:
    path = write_env(tmp_path, "OPENAI_API_KEY=via_old_var\n")
    assert load_keys(environ={"ASR_PILOT_ENV_FILE": str(path)}) == {}


def test_loader_does_not_look_in_the_former_private_checkout_directory(
    tmp_path: Path,
) -> None:
    # An earlier version fell back to ~/dev/<private infra checkout>/.env. The name is assembled here
    # so that no tracked file contains it. conftest points Path.home() at tmp_path/home and
    # Path.cwd() at a directory without a .env.
    infra = tmp_path / "home" / "dev" / ("homelab" + "-infra")
    infra.mkdir(parents=True)
    (infra / ".env").write_text("OPENAI_API_KEY=must_not_be_read\n")
    (tmp_path / "home" / ".env").write_text("OPENAI_API_KEY=must_not_be_read\n")
    assert load_keys(environ={}) == {}


def test_empty_values_count_as_missing(tmp_path: Path) -> None:
    path = write_env(tmp_path, "OPENAI_API_KEY=\n")
    assert "OPENAI_API_KEY" not in load_keys(environ={}, env_file=path)


def test_require_keys_names_missing_but_never_values() -> None:
    secret = "s3cr3t-value"
    with pytest.raises(MissingKeyError) as exc:
        require_keys({"OPENAI_API_KEY": secret}, ["OPENAI_API_KEY", "DEEPGRAM_API_KEY"])
    assert "DEEPGRAM_API_KEY" in str(exc.value)
    assert secret not in str(exc.value)


def test_values_are_stripped_of_whitespace_from_environment_and_file(
    tmp_path: Path,
) -> None:
    path = write_env(
        tmp_path, "DEEPGRAM_API_KEY='dg1 \t'\nOPENROUTER_API_KEY=\" or1\t\"\n"
    )
    keys = load_keys(environ={"OPENAI_API_KEY": "  oa1\n"}, env_file=path)
    assert keys == {
        "OPENAI_API_KEY": "oa1",
        "DEEPGRAM_API_KEY": "dg1",
        "OPENROUTER_API_KEY": "or1",
    }


def test_whitespace_only_value_counts_as_missing(tmp_path: Path) -> None:
    path = write_env(tmp_path, "OPENAI_API_KEY=\n")
    assert load_keys(environ={"OPENAI_API_KEY": " \n"}, env_file=path) == {}


def test_redact_covers_raw_repr_escaped_and_stripped_forms() -> None:
    secret = "sk-test-FAKEKEY-0123456789\n"
    message = (
        "Illegal header value b'Bearer sk-test-FAKEKEY-0123456789\\n' and raw "
        "sk-test-FAKEKEY-0123456789 and tab sk-test-FAKEKEY-0123456789\\t"
    )
    shown = redact(message, [secret])
    assert "FAKEKEY" not in shown
    assert shown.count("[redacted]") == 3


def test_crlf_file_values_are_clean(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_bytes(b"OPENAI_API_KEY=abc\r\nDEEPGRAM_API_KEY=dg1\r\n")
    assert load_keys(environ={}, env_file=path) == {
        "OPENAI_API_KEY": "abc",
        "DEEPGRAM_API_KEY": "dg1",
    }


def test_redact_covers_repr_escaped_form_with_inner_quote_and_backslash() -> None:
    secret = "sk-te'st\\KEY\"99"
    escaped = repr(secret)[1:-1]
    assert (
        escaped != secret and escaped not in secret
    )  # only the repr form appears in the message below
    message = f"Illegal header value {escaped}"
    assert secret not in message

    shown = redact(message, [secret])

    assert "KEY" not in shown and "[redacted]" in shown


def test_load_keys_for_redaction_falls_back_to_env_keys_when_file_is_unreadable(
    tmp_path: Path,
) -> None:
    from asr_transcription.env import load_keys_for_redaction

    bad = tmp_path / "bad.env"
    bad.write_bytes(b"DEEPGRAM_API_KEY=\xff\xfe\n")
    environ = {"OPENAI_API_KEY": " oa1\n", "ASR_TRANSCRIPTION_ENV_FILE": str(bad)}
    assert load_keys_for_redaction(environ=environ) == {"OPENAI_API_KEY": "oa1"}


def test_load_keys_for_redaction_falls_back_on_oserror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from asr_transcription import env as env_mod

    def boom(path: Path) -> Never:
        raise PermissionError(13, "denied")

    monkeypatch.setattr(env_mod, "parse_env_file", boom)
    path = write_env(tmp_path, "DEEPGRAM_API_KEY=dg1\n")
    assert env_mod.load_keys_for_redaction(
        environ={"OPENAI_API_KEY": "oa1"}, env_file=path
    ) == {"OPENAI_API_KEY": "oa1"}


def test_elevenlabs_key_is_a_known_name_read_from_file_and_environment(
    tmp_path: Path,
) -> None:
    from asr_transcription.env import KEY_NAMES

    assert "ELEVENLABS_API_KEY" in KEY_NAMES
    path = write_env(tmp_path, "OTHER=nope\nELEVENLABS_API_KEY=xi-file\n")
    assert parse_env_file(path) == {"ELEVENLABS_API_KEY": "xi-file"}
    assert load_keys(environ={"ELEVENLABS_API_KEY": " xi-env\n"}, env_file=path) == {
        "ELEVENLABS_API_KEY": "xi-env"
    }
    assert redact("header xi-file here", ["xi-file"]) == "header [redacted] here"
