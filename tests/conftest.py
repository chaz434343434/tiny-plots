import pytest


@pytest.fixture(autouse=True)
def own_appdata(tmp_path_factory, monkeypatch):
    """The note about the CC Game Launcher looks in %APPDATA%: never the player's real one."""
    folder = tmp_path_factory.mktemp("appdata")
    monkeypatch.setenv("APPDATA", str(folder))
    return folder
