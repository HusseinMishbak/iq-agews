"""الفيديو التوضيحي: يُنسخ مع الموقع، وتسمح به سياسة المحتوى، ويُخدَم مجزّأً لمتصفح Safari."""
import functools
import http.server
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import run

ASSETS = Path(__file__).resolve().parent.parent / "agews" / "assets"


class FilmTest(unittest.TestCase):
    def test_page_files_exist_and_csp_allows_them(self):
        # الرابط يحمل بصمة الملف (?v=) حتى لا يُعرض فيلم قديم مخزن
        refs = [r.split("?")[0] for r in re.findall(r'"(media/[^"]+)"', (ASSETS / "app.js").read_text("utf-8"))]
        self.assertEqual(len(refs), 2)
        for r in refs:
            self.assertTrue((ASSETS / r).is_file(), r)
        self.assertIn("media-src 'self'", (ASSETS / "index.html").read_text("utf-8"))

    def test_film_starts_muted_and_only_a_click_unmutes_it(self):
        """الموسيقى مدمجة في الملف ومكتومة افتراضياً؛ لا يلغي الكتم إلا زر الصوت بنقرة الزائر."""
        app = (ASSETS / "app.js").read_text("utf-8")
        self.assertRegex(app, r'<video id="agews-hero-video"[^>]* muted ')
        self.assertIn("let heroMuted = true", app)
        # كل إسناد لـ muted إما true، أو داخل معالج نقرة الزر، أو استعادة اختيار الزائر نفسه
        allowed = ("vid.muted = true", "vid.muted = !vid.muted", "vid.muted = heroMuted")
        for m in re.finditer(r"\.muted = [^;]+", app):
            self.assertIn("vid" + m.group(0), allowed)
        click = re.search(r"btn\.addEventListener\('click', \(\) => \{[^}]*\}", app)[0]
        self.assertIn("vid.muted = !vid.muted", click)

    def test_server_answers_range_requests(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.mp4").write_bytes(bytes(range(100)))

            class Quiet(run.range_handler()):
                def log_message(self, *a):
                    pass
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=d))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                def get(rng=None):
                    q = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/a.mp4", headers={"Range": rng} if rng else {})
                    with urllib.request.urlopen(q) as r:
                        return r.status, r.headers.get("Content-Range"), r.read()
                self.assertEqual(get("bytes=0-1"), (206, "bytes 0-1/100", b"\x00\x01"))
                self.assertEqual(get("bytes=90-"), (206, "bytes 90-99/100", bytes(range(90, 100))))
                self.assertEqual(get()[0], 200)
                with self.assertRaises(urllib.error.HTTPError) as e:
                    get("bytes=100-")
                self.assertEqual(e.exception.code, 416)
                e.exception.close()
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
