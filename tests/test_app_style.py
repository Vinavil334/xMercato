import os

from xmercato import app_style


def test_cache_is_cleared_only_when_the_data_changes(tmp_path, monkeypatch):
    (tmp_path / "mercato").mkdir()
    data = tmp_path / "mercato" / "x.csv"
    data.write_text("a\n1\n")
    monkeypatch.setattr(app_style, "ROOT", tmp_path)
    monkeypatch.setattr(app_style, "_seen_version", [])
    cleared = []
    monkeypatch.setattr(app_style.st.cache_data, "clear", lambda: cleared.append(1))
    assert not app_style.refresh_on_new_data()  # first run: nothing to clear
    assert not app_style.refresh_on_new_data()
    stamp = data.stat().st_mtime + 60
    os.utime(data, (stamp, stamp))
    assert app_style.refresh_on_new_data() and cleared == [1]
    assert not app_style.refresh_on_new_data()
