import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kb import packs


class PackBuildTests(unittest.TestCase):
    def test_a_file_windows_will_not_open_does_not_stop_the_pack(self):
        real = packs.load_document

        def load(path):
            if path.name == "blocked.md":  # what the virus scanner does to a page with sample attack code
                raise OSError(22, "Invalid argument")
            return real(path)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            src, said = Path(d) / "docs", io.StringIO()
            src.mkdir()
            for name in ("blocked", "good"):
                (src / f"{name}.md").write_text(f"# {name}\n\n" + "How to secure a server. " * 20, encoding="utf-8")
            with patch.object(packs, "load_document", load), contextlib.redirect_stderr(said):
                packs.build(str(src), str(Path(d) / "x.kbpack"))
            self.assertIn("won't open it: blocked.md", said.getvalue())
            self.assertIn("+ good.md", said.getvalue())
            self.assertTrue((Path(d) / "x.kbpack").is_file())


if __name__ == "__main__":
    unittest.main()
