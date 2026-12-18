import pytest

from hub.links import LinkError, is_link, link_target, make_dir_link


def test_make_dir_link_creates_link_to_target(tmp_path):
    target = tmp_path / "real"
    target.mkdir()
    (target / "datei.txt").write_text("x", encoding="utf-8")
    link = tmp_path / "link"
    make_dir_link(link, target)
    assert is_link(link)
    assert (link / "datei.txt").read_text(encoding="utf-8") == "x"
    assert link_target(link).resolve() == target.resolve()


def test_plain_folder_is_no_link(tmp_path):
    folder = tmp_path / "ordner"
    folder.mkdir()
    assert not is_link(folder)
    assert link_target(folder) is None
    assert not is_link(tmp_path / "gibt-es-nicht")


def test_link_error_is_oserror():
    assert issubclass(LinkError, OSError)


def test_removing_link_keeps_target(tmp_path):
    target = tmp_path / "real"
    target.mkdir()
    (target / "a.txt").write_text("x", encoding="utf-8")
    link = tmp_path / "link"
    make_dir_link(link, target)
    link.rmdir() if not link.is_symlink() else link.unlink()
    assert (target / "a.txt").exists()
