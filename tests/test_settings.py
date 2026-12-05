import pytest

from jarvis_stt import settings
from jarvis_stt.desktop import ActiveWindow, TextInjector, is_terminal, resolve_paste_keys


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    return tmp_path / "jarvis-stt" / "config.toml"


def test_defaults_without_file(cfg):
    assert not cfg.exists()
    assert settings.get("paste-keys") == "auto"
    assert "konsole" in settings.get("terminal_apps")


def test_set_get_unset_roundtrip(cfg):
    settings.set_value("paste-keys", "Ctrl+Shift+V")
    settings.set_value("terminal-apps", "konsole, code ,")
    assert cfg.exists()
    assert settings.get("paste_keys") == "ctrl+shift+v"
    assert settings.get("terminal_apps") == ["konsole", "code"]
    settings.unset("paste-keys")
    assert settings.get("paste_keys") == "auto"
    assert settings.get("terminal_apps") == ["konsole", "code"]


def test_rejects_bad_values(cfg):
    with pytest.raises(ValueError):
        settings.set_value("paste-keys", "ctrl+x")
    with pytest.raises(KeyError):
        settings.set_value("nope", "1")


def test_bad_file_is_ignored(cfg, capsys):
    cfg.parent.mkdir(parents=True)
    cfg.write_text('paste_keys = "ctrl+x"\nunknown = 1\n')
    assert settings.get("paste_keys") == "auto"
    cfg.write_text("not toml [")
    assert settings.get("paste_keys") == "auto"
    assert "ignoring" in capsys.readouterr().err


def test_window_matching():
    konsole = ActiveWindow("org.kde.konsole", "konsole", "org.kde.konsole", "~ : bash")
    assert is_terminal(konsole, ["konsole"])
    assert is_terminal(ActiveWindow("com.mitchellh.ghostty"), ["ghostty"])
    assert not is_terminal(ActiveWindow("firefox", "firefox", "firefox"), settings.DEFAULT_TERMINAL_APPS)
    assert is_terminal(ActiveWindow("code", "code", "code"), ["Code"])


class FakeInjector(TextInjector):
    def __init__(self, window=None, error=None):
        self.window, self.error, self.sent = window, error, []

    def get_clipboard(self):
        return None

    def set_clipboard(self, text):
        pass

    def send_paste(self, keys="ctrl+v"):
        self.sent.append(keys)

    def active_window(self):
        if self.error:
            raise self.error
        return self.window


def test_resolve_paste_keys(cfg):
    term = FakeInjector(ActiveWindow("org.kde.konsole"))
    assert resolve_paste_keys(None, term) == "ctrl+shift+v"
    assert resolve_paste_keys("auto", FakeInjector(ActiveWindow("firefox"))) == "ctrl+v"
    assert resolve_paste_keys("auto", FakeInjector(None)) == "ctrl+v"
    assert resolve_paste_keys("auto", FakeInjector(error=RuntimeError("no kwin"))) == "ctrl+v"
    assert resolve_paste_keys("shift+insert", term) == "shift+insert"
    settings.set_value("paste-keys", "ctrl+v")
    assert resolve_paste_keys(None, term) == "ctrl+v"  # config wins over auto
    assert resolve_paste_keys("ctrl+shift+v", FakeInjector(ActiveWindow("firefox"))) == "ctrl+shift+v"


def test_cli_flags():
    from jarvis_stt.cli import build_parser

    assert build_parser().parse_args(["dictate"]).paste_keys is None
    assert build_parser().parse_args(["paste", "x", "--paste-keys", "auto"]).paste_keys == "auto"
    assert build_parser().parse_args(["paste", "x", "--terminal"]).paste_keys == "ctrl+shift+v"


def test_file_keeps_comments_and_unset_keys_commented(cfg):
    settings.set_value("paste-keys", "ctrl+v")
    text = cfg.read_text()
    assert 'paste_keys = "ctrl+v"' in text
    assert '# terminal_apps = [' in text  # not set: commented out at its default
    assert "# One of: auto, ctrl+v" in text
    assert settings.load() == {"paste_keys": "ctrl+v"}


def test_reset_writes_defaults_and_keeps_backup(cfg):
    settings.set_value("paste-keys", "ctrl+v")
    path, backup = settings.reset()
    assert path == cfg and backup.read_text().count('paste_keys = "ctrl+v"') == 1
    assert settings.load() == {key: s.default for key, s in settings.SETTINGS.items()}
    assert settings.reset()[1] is not None


def test_first_run_creates_the_file(cfg, capsys):
    from jarvis_stt.cli import main

    assert main(["config", "path"]) == 0
    assert cfg.exists()
    assert "Created the settings file" in capsys.readouterr().err
    assert settings.ensure_file() is None  # only once
    cfg.unlink()
    assert main(["config", "reset"]) == 0
    assert not cfg.with_suffix(".toml.bak").exists()  # nothing to back up
