import itertools, json, os, subprocess, sys, tempfile, time, unittest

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
        self.assertTrue(res["style_only"])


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


class Rules(unittest.TestCase):
    def test_no_network_or_programs(self):
        with open(SCRIPT, encoding="utf-8") as f:
            code = f.read()
        for word in ("socket", "urllib", "requests", "http.client", "subprocess", "os.system", "eval(", "exec(", "pickle", "open(path, \"w"):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
