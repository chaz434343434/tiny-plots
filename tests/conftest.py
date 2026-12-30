import pytest


@pytest.fixture(autouse=True)
def own_appdata(tmp_path_factory, monkeypatch):
    """The note about the CC Game Launcher looks in %APPDATA%: never the player's real one.
    The same goes for the crash log."""
    folder = tmp_path_factory.mktemp("appdata")
    monkeypatch.setenv("APPDATA", str(folder))
    monkeypatch.setenv("CC_LIBRARY", str(folder / "CC Games"))     # crash logs go here
    monkeypatch.delenv("CC_NO_LOG", raising=False)
    return folder
