"""A phone gets the terminal-style page, and the QR code that opens it needs nothing installed."""
import hashlib
import re
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from kb import qr, server, terminal_setup
from tests import test_model_first as base


class QrTests(unittest.TestCase):
    def test_a_known_code(self):
        """Made here and read back correctly by OpenCV's decoder (56 codes of 1 to 106 characters)."""
        m = qr.matrix("http://192.168.1.5:8765/pair?c=abc")
        self.assertEqual((len(m), {len(r) for r in m}), (29, {29}))
        dots = "".join("1" if x else "0" for r in m for x in r)
        self.assertEqual(hashlib.sha256(dots.encode()).hexdigest()[:16], "300daba63544cf73")

    def test_size_grows_and_too_long_is_refused(self):
        self.assertEqual([len(qr.matrix("x" * n)) for n in (17, 18, 106)], [21, 25, 37])
        with self.assertRaises(ValueError):
            qr.matrix("x" * 107)
        self.assertEqual(terminal_setup.qr_lines("x" * 107), [])


class PhonePageTests(base.AskDefaultsTests):
    def get(self, path, cookie=""):
        req = urllib.request.Request(f"http://127.0.0.1:{self.frank.server_port}{path}", headers={"Cookie": cookie})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.geturl(), r.read().decode()

    def test_scanning_opens_the_terminal_page_and_keeps_the_phone_connected(self):
        pair = self.app.setup_action({"action": "pair"}, True)[0]

        class Keep(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a):
                return None

        with patch.object(server, "_is_local", return_value=False):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get("/phone")
            self.assertIn(e.exception.code, (401, 403))  # not connected yet
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.build_opener(Keep).open(
                    f"http://127.0.0.1:{self.frank.server_port}/pair?c={pair['code']}", timeout=30)
            self.assertEqual(e.exception.headers["Location"], "/?paired=1")
            cookie = e.exception.headers["Set-Cookie"].split(";")[0]
            self.assertIn('id="out"', self.get("/?paired=1", cookie)[1])
            self.assertIn("libtoggle", self.get("/page", cookie)[1])  # the old page is still there
        self.assertIn("libtoggle", self.get("/")[1])                  # and on the PC itself

    def test_the_page_never_turns_text_into_html(self):
        page = server.PHONE_FILE.read_text(encoding="utf-8")
        self.assertNotRegex(page, r"innerHTML|insertAdjacentHTML|document\.write|eval\(")
        self.assertEqual(re.findall(r'(?:src|href)="(?:https?:)?//', page), [])  # works without internet

    test_by_default_the_model_answers_freely_and_thinks = None
    test_strict_mode_sticks_to_sources_on_safety_topics_only = None
    test_thinking_that_uses_up_all_the_room_still_gets_an_answer = None


if __name__ == "__main__":
    unittest.main()
