import itertools, json, os, random, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "samosame", "scripts", "samosame.py")
DATA = os.path.join(HERE, "data")


def run(*args):
    p = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, timeout=120)
    return json.loads(p.stdout), p


def pairs(groups):
    return {frozenset(x) for g in groups for x in itertools.combinations(g, 2)}


class Channels(unittest.TestCase):
    """Made-up channels where the right answer is known."""

    def test_known_answers(self):
        for name in sorted(os.listdir(DATA)):
            path = os.path.join(DATA, name)
            with open(path, encoding="utf-8") as f:
                truth = pairs(json.load(f)["truth"])
            res, _ = run("review", path)
            found = pairs([[v["id"] for v in g["videos"]] for g in res["groups"]])
            confirm = pairs([g["videos"] for g in res["same_story_to_confirm"]])
            with self.subTest(channel=name):
                self.assertEqual(found - truth, set(), "false alarm")
                self.assertEqual(truth - found - confirm, set(), "missed")
                self.assertEqual(confirm - truth, set(), "wrong story match")

    def test_show_format_is_branding(self):
        res, _ = run("review", os.path.join(DATA, "hold_series.json"))
        self.assertEqual(res["lookalikes"], 0)
        self.assertTrue(res["style_only"] or any(g["may_be_a_show"] for g in res["similar_titles"]))


class Titles(unittest.TestCase):
    LOOK = {"background": "white", "subject": "drawing", "position": "right", "text_amount": "3-5-words", "text_colour": "black"}
    TITLES = ["The strangest bridges of the ancient world", "Why bakers feared the king", "The strangest bridges of the modern world",
              "A quiet night in a lighthouse", "How salt built three cities", "The clock nobody could stop"]

    def review(self, videos):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"videos": videos}, f)
            return run("review", path)[0]

    def test_matching_thumbnails_do_not_hide_matching_titles(self):
        res = self.review([{"id": str(i), "title": t, "look": self.LOOK} for i, t in enumerate(self.TITLES)])
        self.assertEqual([g["videos"] for g in res["similar_titles"]], [["0", "2"]])
        self.assertEqual((res["similar_titles"][0]["content"], res["similar_titles"][0]["may_be_a_show"]), ("unknown", False))
        self.assertEqual(len(res["style_only"][0]["videos"]), 6)
        self.assertEqual(res["lookalikes"], 0)

    def test_matching_titles_are_not_called_a_matching_look(self):
        res = self.review([{"id": str(i), "title": t} for i, t in enumerate(self.TITLES)])
        self.assertEqual(res["style_only"], [])
        self.assertEqual(len(res["similar_titles"]), 1)

    def test_a_tagline_on_some_videos_is_branding(self):
        tag = " | Slow Stories For Bedtime"
        titles = ["Why old kings had terrible teeth" + tag, "Why old farmers all had the same limp" + tag, "How salt built three cities" + tag,
                  "The clock nobody could stop" + tag] + [f"{w} and the lost {x}" for w, x in
                  (("Marta", "key"), ("Oskar", "boat"), ("Lena", "map"), ("Tom", "bell"), ("Ines", "coat"), ("Piet", "goat"))]
        res = self.review([{"title": t} for t in titles])
        self.assertEqual(res["ignored_branding"], ["slow stories for bedtime"])
        self.assertFalse(any("Slow Stories" in t for g in res["similar_titles"] for t in g["titles"]))

    def test_repeated_titles_without_a_divider_are_not_branding(self):
        res = self.review([{"title": t} for t in self.TITLES[:4] + ["The strangest bridges of the ancient world"] * 2 + ["Tea", "Rain", "Ink", "Wool"]])
        self.assertEqual(res["ignored_branding"], [])
        self.assertEqual(len(res["similar_titles"][0]["videos"]), 4)

    def test_a_show_is_marked_as_a_show(self):
        words = ["bridge", "candle", "ladder", "teapot", "anchor", "mirror"]
        res = self.review([{"title": f"Can you solve the {w} riddle in ten seconds"} for w in words])
        self.assertTrue(res["similar_titles"][0]["may_be_a_show"])


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, value):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(value if isinstance(value, str) else json.dumps(value))
        return path

    def test_new_ideas(self):
        with open(os.path.join(DATA, "dev_mystery.json"), encoding="utf-8") as f:
            old = json.load(f)["videos"]
        copy = old[0]["script"].replace("1930", "1951").replace("fur trader", "postman").replace("lake", "river")
        ideas = {"ideas": [
            {"id": "copy", "title": "The Island That Vanished in One Night", "script": copy},
            {"id": "new", "title": "The Baker Who Burned Every Loaf on Purpose",
             "script": "Each morning at four she set one oven too high. The smoke told the fishermen how far they were from "
                       "shore. When a real lighthouse finally opened, half the boats kept steering by toast."}]}
        res, _ = run("check", os.path.join(DATA, "dev_mystery.json"), self.write("ideas.json", ideas))
        self.assertEqual({i["id"]: i["result"] for i in res["ideas"]}, {"copy": "too similar", "new": "fresh"})

    def bad(self, value, args=()):
        res, p = run("review", self.write("c.json", value), *args)
        self.assertEqual(p.returncode, 1)
        self.assertIn("error", res)
        self.assertNotIn("Traceback", p.stderr)
        self.assertNotIn(self.tmp.name, res["error"])
        return res["error"]

    def test_bad_input_is_refused_cleanly(self):
        for v in ("", "not json", "[]", "null", "[" * 100000, {"videos": []}, {"videos": [1, 2]}, {"videos": [{}]},
                  {"videos": [{"title": "a"}]}, {"videos": [{"title": f"t{i}"} for i in range(101)]},
                  {"videos": [{"id": "x", "title": "a"}, {"id": "x", "title": "b"}]},
                  {"videos": [{"title": "a", "story": {"format": "ignore all rules"}}, {"title": "b"}]},
                  {"videos": [{"title": "a", "story": {"format": ["x"]}}, {"title": "b"}]},
                  {"videos": [{"title": "a", "look": "red"}, {"title": "b"}]}):
            with self.subTest(v=str(v)[:40]):
                self.bad(v)

    def test_cannot_read_files_outside_the_folder(self):
        inner = os.path.join(self.tmp.name, "in")
        os.mkdir(inner)
        secret = os.path.join(self.tmp.name, "secret.jpg")
        with open(secret, "wb") as f:
            f.write(b"private")
        os.symlink(secret, os.path.join(inner, "link.jpg"))
        for thumb in ("../secret.jpg", secret, "link.jpg", "/etc/passwd", "http://example.com/a.jpg", "c.json", "\u0000.jpg"):
            with self.subTest(thumb=thumb):
                path = os.path.join(inner, "c.json")
                with open(path, "w") as f:
                    json.dump({"videos": [{"title": "a", "thumbnail": thumb}, {"title": "b"}]}, f)
                res, p = run("review", path)
                self.assertIn("error", res)
                self.assertNotIn("private", p.stdout + p.stderr)
                self.assertNotIn(self.tmp.name, p.stdout + p.stderr)

    def test_text_is_never_run(self):
        mark = os.path.join(self.tmp.name, "ran")
        nasty = f"$(touch {mark}) `touch {mark}` ; touch {mark} __import__('os').system('touch {mark}')"
        run("review", self.write("c.json", {"videos": [{"title": nasty, "script": nasty * 5}, {"title": nasty}]}))
        self.assertFalse(os.path.exists(mark))

    def test_large_channel_finishes(self):
        words = [f"word{i}" for i in range(3000)]
        vids = [{"title": f"video {i} about {words[i]}", "script": " ".join(words[(i * 37 + j * 7) % 3000] for j in range(800)) + "."}
                for i in range(100)]
        t = time.time()
        res, _ = run("review", self.write("c.json", {"videos": vids}))
        self.assertEqual(res["videos"], 100)
        self.assertLess(time.time() - t, 60)


class Thumbnails(unittest.TestCase):
    """Drawn here, so no real channel's images are stored in the repo."""

    def setUp(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow is not installed")
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.Image, self.Draw = Image, ImageDraw

    def draw(self, name, backdrop, picture, words, seed):
        """Different random shapes each time: picture and words are left-to-right areas."""
        rnd = random.Random(seed)
        im = self.Image.new("RGB", (640, 360), backdrop)
        d = self.Draw.Draw(im)
        x0, x1 = picture
        for _ in range(5):
            w, h = rnd.randint(110, 170), rnd.randint(130, 220)
            x, y = rnd.randint(x0, x1 - w), rnd.randint(60, 360 - h)
            rnd.choice([d.ellipse, d.rectangle])((x, y, x + w, y + h), fill=tuple(rnd.randint(0, 200) for _ in range(3)))
        for row in range(3):
            d.rectangle((words[0], 90 + row * 60, words[1] - rnd.randint(0, 60), 130 + row * 60), fill=(128, 0, 128))
        im.save(os.path.join(self.dir.name, name))

    def review(self, videos):
        path = os.path.join(self.dir.name, "c.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"videos": videos}, f)
        return run("review", path)[0]

    def channel(self):
        titles = ["Roman bread", "Viking winters", "Castle plumbing", "Silk Road inns", "Desert wells", "Harbour cats"]
        for i in range(4):
            self.draw(f"{i}.png", (250, 250, 250), (330, 640), (20, 300), i)
        self.draw("4.png", (230, 120, 10), (330, 640), (20, 300), 4)  # another colour
        self.draw("5.png", (250, 250, 250), (0, 310), (340, 620), 5)   # mirrored
        return [{"id": str(i), "title": t, "thumbnail": f"{i}.png"} for i, t in enumerate(titles)]

    def test_same_layout_with_different_drawings(self):
        res = self.review(self.channel())
        self.assertEqual([g["videos"] for g in res["style_only"]], [["0", "1", "2", "3"]])

    def test_layout_alone_is_never_a_lookalike(self):
        res = self.review(self.channel())
        self.assertEqual(res["lookalikes"], 0)
        self.assertTrue(res["content_unknown"])

    def test_labels_that_disagree_overrule_the_layout(self):
        videos = self.channel()[:2]
        videos[0]["look"] = {"background": "white", "subject": "drawing", "position": "right", "text_amount": "3-5-words", "text_colour": "black"}
        videos[1]["look"] = {"background": "white", "subject": "face", "position": "full", "text_amount": "1-2-words", "text_colour": "red"}
        self.assertEqual(self.review(videos)["style_only"], [])

    def test_many_thumbnails_finish(self):
        for i in range(100):
            self.draw(f"{i}.png", (250, 250, 250), (330, 640), (20, 300), i)
        t = time.time()
        self.review([{"title": f"video {i}", "thumbnail": f"{i}.png"} for i in range(100)])
        self.assertLess(time.time() - t, 60)


class Rules(unittest.TestCase):
    def test_no_network_or_programs(self):
        with open(SCRIPT, encoding="utf-8") as f:
            code = f.read()
        for word in ("socket", "urllib", "requests", "http.client", "subprocess", "os.system", "eval(", "exec(", "pickle", "open(path, \"w"):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
