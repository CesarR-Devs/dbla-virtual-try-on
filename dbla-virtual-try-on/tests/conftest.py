import pytest
from PIL import Image

from app.settings import OUTPUT_DIR_NAME, Settings


def _img(path, size=(40, 60)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 190, 180)).save(path)
    return path


class Tree:
    def __init__(self, root, settings):
        self.root = root
        self.settings = settings


@pytest.fixture
def tree(tmp_path):
    """An inbox holding every shape the scanner has to cope with."""
    inbox = tmp_path / "DBLA-Studio"

    # a set with two loose images: one job each
    _img(inbox / "set" / "a.jpg")
    _img(inbox / "set" / "b.jpg")

    # a gown folder inside that set: one job, three angles
    for name in ("front.jpg", "back.jpg", "side.jpg"):
        _img(inbox / "set" / "E2343" / name, size=(60, 90))

    # a gown folder dropped at depth 1, with no set around it
    for name in ("front.jpg", "back.jpg"):
        _img(inbox / "E9999" / name)

    # nested deeper than set/gown
    _img(inbox / "set" / "gown" / "extra" / "a.jpg")

    # output, never scanned
    _img(inbox / OUTPUT_DIR_NAME / "done.jpg")

    # things that are not photographs
    (inbox / "desktop.ini").write_text("[.ShellClassInfo]\n", encoding="utf-8")
    (inbox / "set" / "note.gdoc").write_text("{}", encoding="utf-8")
    (inbox / "set" / "half.jpg").write_bytes(b"")

    settings = Settings(inbox=inbox, output=inbox / OUTPUT_DIR_NAME,
                        work=tmp_path / "work")
    return Tree(inbox, settings)
