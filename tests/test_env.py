import pytest

from asr_pilot.env import MissingKeyError, load_keys, parse_env_file, require_keys


def write_env(tmp_path, text):
    path = tmp_path / ".env"
    path.write_text(text)
    return path


def test_parse_extracts_only_known_names(tmp_path):
    path = write_env(
        tmp_path,
        "OTHER_SECRET=nope\nOPENAI_API_KEY=abc\n# comment\nexport DEEPGRAM_API_KEY='dg1'\n",
    )
    assert parse_env_file(path) == {"OPENAI_API_KEY": "abc", "DEEPGRAM_API_KEY": "dg1"}


def test_parse_last_duplicate_wins(tmp_path):
    path = write_env(tmp_path, "DEEPGRAM_API_KEY=old\nDEEPGRAM_API_KEY=new\n")
    assert parse_env_file(path)["DEEPGRAM_API_KEY"] == "new"


def test_environment_beats_file(tmp_path):
    path = write_env(tmp_path, "OPENAI_API_KEY=from_file\n")
    keys = load_keys(environ={"OPENAI_API_KEY": "from_env"}, env_file=path)
    assert keys["OPENAI_API_KEY"] == "from_env"


def test_file_fills_missing(tmp_path):
    path = write_env(tmp_path, "OPENAI_API_KEY=from_file\n")
    assert load_keys(environ={}, env_file=path) == {"OPENAI_API_KEY": "from_file"}


def test_env_file_var_is_honored(tmp_path):
    path = write_env(tmp_path, "OPENAI_API_KEY=via_var\n")
    keys = load_keys(environ={"ASR_PILOT_ENV_FILE": str(path)})
    assert keys["OPENAI_API_KEY"] == "via_var"


def test_empty_values_count_as_missing(tmp_path):
    path = write_env(tmp_path, "OPENAI_API_KEY=\n")
    assert "OPENAI_API_KEY" not in load_keys(environ={}, env_file=path)


def test_require_keys_names_missing_but_never_values():
    secret = "s3cr3t-value"
    with pytest.raises(MissingKeyError) as exc:
        require_keys({"OPENAI_API_KEY": secret}, ["OPENAI_API_KEY", "DEEPGRAM_API_KEY"])
    assert "DEEPGRAM_API_KEY" in str(exc.value)
    assert secret not in str(exc.value)
