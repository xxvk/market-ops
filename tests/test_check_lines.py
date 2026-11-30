from pathlib import Path

from scripts.check_lines import main, scan


def _w(p: Path, n: int):
    p.write_text("x = 1\n" * n)


def test_thresholds_and_skips(tmp_path, capsys):
    _w(tmp_path / "ok.py", 200)
    _w(tmp_path / "warn.py", 201)
    (tmp_path / "data").mkdir()
    _w(tmp_path / "data" / "huge.py", 999)  # generated/ignored dirs do not count
    assert main(tmp_path) == 0 and "WARN" in capsys.readouterr().out
    _w(tmp_path / "bad.py", 301)
    assert main(tmp_path) == 1 and "FAIL" in capsys.readouterr().out
    assert [n for _, n in scan(tmp_path)][:1] == [301]


def test_repo_itself_is_under_the_hard_cap():
    assert main(Path(__file__).resolve().parent.parent) == 0
