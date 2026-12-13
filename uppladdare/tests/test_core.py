"""Kör:  python3 -B -m unittest discover uppladdare/tests   (rör varken R2 eller sajten)"""

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core  # noqa: E402

PUBLIC = "https://example.r2.dev"


def head(text):
    return yaml.safe_load(core.split_post(text)[1])


class FakeClient:
    def __init__(self, fail=()):
        self.keys, self.fail = [], fail

    def put_object(self, Bucket, Key, Body, ContentType):
        if any(name in Key for name in self.fail):
            raise OSError("nätfel")
        self.keys.append(Key)


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.site = Path(self.tmp.name)
        core.posts_dir(self.site).mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def photos(self, *names, folder="bilder"):
        directory = self.site / folder
        directory.mkdir(parents=True, exist_ok=True)
        for name in names:
            (directory / name).write_bytes(b"x")
        return directory

    def test_guess_from_folder(self):
        guess = core.guess_from_folder(
            Path("/x/Ulricehamns IFK/2026/20260725 Örgryte IS - UIFK/Webb"))
        self.assertEqual(guess["date"], dt.date(2026, 7, 25))
        self.assertEqual(guess["title"], "Örgryte IS - Ulricehamns IFK")
        self.assertEqual(guess["away_team"], "Ulricehamns IFK")
        self.assertEqual(guess["club"], "Ulricehamns IFK")

    def test_collect_uses_webb_subfolder(self):
        self.photos("b.jpg", "a.JPG", ".dold.jpg", "text.txt", folder="match/Webb")
        names = [p.name for p in core.collect_photos([self.site / "match"])]
        self.assertEqual(names, ["a.JPG", "b.jpg"])

    def test_add_keeps_everything_else(self):
        for indent in ("  ", ""):
            text = ("---\ntitle: T\ndate: 2026-01-02T10:00:00\nexcerpt: >-\n  Rad ett\n\n\n  Rad två\n"
                    f"images:\n{indent}- https://a/1.jpg\n{indent}- \"https://a/2.jpg\"\n"
                    "sports:\n  - fotboll\n---\n\nBrödtext\n---\nmer\n")
            new = core.add_images_to_text(text, ["https://a/3.jpg"])
            self.assertEqual(new.replace(f'{indent}- "https://a/3.jpg"\n', ""), text)
            self.assertEqual(head(new)["images"][-1], "https://a/3.jpg")

    def test_add_to_empty_and_missing_list(self):
        for text in ("---\ntitle: T\nimages: []\n---\n", "---\ntitle: T\n---\n"):
            self.assertEqual(head(core.add_images_to_text(text, ["u"]))["images"], ["u"])

    def test_add_refuses_unknown_format(self):
        with self.assertRaises(core.AppError):
            core.add_images_to_text("---\nimages: [a, b]\n---\n", ["u"])

    def test_plan_skips_existing_and_separates_same_names(self):
        first = self.photos("E1.jpg", "E2.jpg", "Ö 3.jpg", folder="a")
        second = self.photos("E2.jpg", folder="b")
        photos = core.collect_photos([first, second])
        plan, skipped = core.plan_uploads(photos, "match", "2026-07-25", PUBLIC,
                                          [f"{PUBLIC}/wp-content/uploads/2026/07/e1.jpg"])
        self.assertEqual(skipped, ["E1.jpg"])
        self.assertEqual([url.rsplit("/", 1)[-1] for _, _, url in plan],
                         ["match-E2.jpg", "match-O-3.jpg", "match-E2-2.jpg"])

    def test_new_post_and_partial_failure(self):
        photos = core.collect_photos([self.photos("1.jpg", "2.jpg")])
        meta = {"title": 'Seger "3-0": UIFK', "date": dt.date(2026, 7, 25), "sports": ["fotboll"],
                "home_score": 3, "away_score": 0, "excerpt": "Bra: match", "club": ""}
        slug = core.check_new_post(meta, self.site)
        plan, _ = core.plan_uploads(photos, slug, "2026-07-25", PUBLIC)
        done, errors = core.upload(plan, FakeClient(fail=["2.jpg"]), "b")
        self.assertEqual((len(done), len(errors)), (1, 1))
        url = next(iter(done.values()))
        path = core.create_post(meta, [url], url, self.site)
        data = head(path.read_text(encoding="utf-8"))
        self.assertEqual(data["title"], meta["title"])
        self.assertEqual(data["date"], dt.datetime(2026, 7, 25))
        self.assertEqual((data["home_score"], data["away_score"]), (3, 0))
        self.assertNotIn("club", data)
        self.assertEqual(data["images"], [url])
        with self.assertRaises(core.AppError):
            core.check_new_post(meta, self.site)

    def test_future_date_refused(self):
        meta = {"title": "Ny", "date": dt.date(2030, 1, 1), "sports": ["fotboll"]}
        with self.assertRaises(core.AppError):
            core.check_new_post(meta, self.site)

    def test_every_real_post_accepts_an_image(self):
        for path in core.posts_dir(core.SITE).glob("*.md"):
            with self.subTest(path.name):
                text = path.read_bytes().decode("utf-8")
                new = core.add_images_to_text(text, ["https://example/ny.jpg"])
                self.assertEqual(new.replace("\r\n", "\n").count("https://example/ny.jpg"), 1)


if __name__ == "__main__":
    unittest.main()
