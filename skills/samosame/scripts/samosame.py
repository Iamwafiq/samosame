#!/usr/bin/env python3
"""Samosame: finds videos that are too alike. Offline: no network, no installs.

  samosame.py review channel.json            compare every video with every other
  samosame.py check  channel.json ideas.json compare new ideas with the channel
  samosame.py labels                         list the allowed story and look labels

Text comparison uses the standard library only. Pillow is needed only when
thumbnail image files are given.
"""
import argparse
import difflib
import itertools
import json
import os
import re
import sys
import unicodedata

MAX_VIDEOS, MAX_TITLE, MAX_SCRIPT, MAX_WORDS = 100, 300, 40000, 1200
MAX_JSON, MAX_IMAGE = 12_000_000, 15_000_000
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")

# Words that carry grammar, not meaning (English, Hindi, Hinglish).
GRAMMAR = set("""
a an the this that these those i you he she it we they me him her us them my your his its our their
is are was were be been am do does did have has had will would can could should may might must
of in on at to for from by with as into over under about after before up down out off than then
and or but so if because while when where who what which why how not no yes just very too also only
there here all any some more most other s t re ve ll d m
hai hain tha thi the ho hota hoti hote hua hui hue raha rahi rahe ka ki ke ko se me mein par pe ne
aur ya to toh bhi hi na nahi nahin ye yeh wo woh vo is us in un kya kyu kyun kyon kaise kab kahan kaun
ek jo jab tab ab phir fir kuch koi sab apna apni apne mera meri mere tera teri tere aap tum main hum
kar karo karke kiya kiye karte karta karti liye wala wali wale gaya gayi gaye
है हैं था थी थे हो होता होती होते हुआ हुई हुए रहा रही रहे का की के को से में पर ने और या तो भी ही न
नहीं ये यह वो वह इस उस इन उन क्या क्यों कैसे कब कहाँ कहां कौन एक जो जब तब अब फिर कुछ कोई सब अपना अपनी अपने
मेरा मेरी मेरे तेरा तेरी तेरे आप तुम मैं हम कर करो करके किया किए करते करता करती लिए वाला वाली वाले गया गई गए
""".split())

# Fixed choices, so the same kind of story always gets the same label.
STORY = {
    "format": "story list explainer how-to challenge experiment riddle review news opinion vlog sketch",
    "hook": "question shocking-claim time-or-place introduces-someone number problem joke talks-to-viewer mid-scene",
    "lead": "underdog genius company place object animal ordinary-person expert group criminal creator viewer",
    "problem": "poverty mockery disappearance ignored-warning danger rivalry mystery own-mistake everyday-annoyance "
               "misconception puzzle rule-or-law none",
    "turn": "hard-work rival-wins reveal twist kind-stranger failed-attempts discovery change-of-mind steps none",
    "ending": "moral unsolved punchline success downfall quiet-moment asks-for-comments fact instructions answer",
}
STORY = {k: tuple(v.split()) for k, v in STORY.items()}
LOOK = {
    "background": "red orange yellow green blue purple pink black white grey brown photo-indoor photo-outdoor gradient",
    "subject": "face two-people body object animal place text-only drawing logo screenshot",
    "position": "left right centre top bottom full split",
    "expression": "shocked happy sad angry scared neutral none",
    "text_amount": "none 1-2-words 3-5-words 6-plus-words",
    "text_colour": "none white yellow red black green blue mixed",
    "extra": "none arrow circle border emoji split-screen number blur",
}
LOOK = {k: tuple(v.split()) for k, v in LOOK.items()}


class InputError(Exception):
    pass


# ---------- text ----------
def tokens(text):
    """Split into words. Keeps Hindi vowel signs attached, unlike \\w."""
    out, cur = [], []
    for ch in unicodedata.normalize("NFC", text or "").lower():
        if unicodedata.category(ch)[0] in "LMN" or ch in "\u200c\u200d":
            cur.append(ch)
        elif ch in "'’" and cur:
            continue
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    norm = []
    for t in out:
        t = t.replace("\u200c", "").replace("\u200d", "")
        if t.isdigit():
            t = "#"
        elif t.isascii():
            t = re.sub(r"([a-z])\1{2,}", r"\1", t)
        if t:
            norm.append(t)
    return norm


def weight(tok):
    return 0.35 if tok in GRAMMAR else 0.6 if tok == "#" else 1.0


def lcs(a, b):
    """Longest run of words in the same order, favouring meaningful words."""
    n, m = len(a), len(b)
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = max(dp[i + 1][j], dp[i][j + 1])
            if a[i] == b[j]:
                dp[i][j] = max(dp[i][j], weight(a[i]) + dp[i + 1][j + 1])
    i = j = 0
    shared = []
    while i < n and j < m:
        if a[i] == b[j] and abs(dp[i][j] - weight(a[i]) - dp[i + 1][j + 1]) < 1e-9:
            shared.append(a[i])
            i, j = i + 1, j + 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return dp[0][0], shared


def order_match(a, b):
    if not a or not b:
        return 0.0, []
    score, shared = lcs(a, b)
    wa, wb = sum(map(weight, a)), sum(map(weight, b))
    return score / ((wa + wb) / 2), shared


def clean_titles(titles):
    """Drop hashtags and channel branding, so a show name isn't called repetition."""
    parts = []
    for t in titles:
        t = re.sub(r"[#@]\S+", " ", t)
        parts.append([p.strip() for p in re.split(r"\s*[|•·–—]\s*|\s+-\s+", t) if p.strip()])
    # A name set apart at the start or end of three titles is branding, even if other videos don't use it.
    count, apart = {}, {}
    for ps in parts:
        ps = [" ".join(tokens(p)) for p in ps]
        for p in set(ps):
            count[p] = count.get(p, 0) + 1
        if len(ps) > 1:
            for p in {ps[0], ps[-1]}:
                apart[p] = apart.get(p, 0) + 1
    need = max(3, 0.6 * len(titles))
    brand = {p for p, c in count.items() if p and (c >= need or apart.get(p, 0) >= 3)}
    cleaned = []
    for t, ps in zip(titles, parts):
        keep = [p for p in ps if " ".join(tokens(p)) not in brand]
        cleaned.append(" ".join(keep) if keep else t)
    return cleaned, sorted(brand)


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?।॥])\s+|\n+", text or "") if s.strip()]


def split_boilerplate(scripts):
    """Lines most videos share (greeting, sign-off) are reported, not counted."""
    have = [s for s in scripts if s]
    lines = [[tuple(tokens(x)) for x in sentences(s)] for s in have]
    common = set()
    if len(have) >= 4:
        for ls in lines:
            for l in ls:
                if len(l) < 3 or l in common:
                    continue
                hits = sum(any(l == o or (abs(len(l) - len(o)) <= 3 and
                               difflib.SequenceMatcher(None, l, o, False).ratio() >= 0.8)
                               for o in other) for other in lines)
                if hits >= max(4, 0.7 * len(have)):
                    common.add(l)
    out = []
    for s in scripts:
        keep = [x for x in sentences(s or "") if tuple(tokens(x)) not in common]
        out.append(" ".join(keep))
    return out, [" ".join(l) for l in sorted(common)]


def compare_scripts(a, b):
    ta, tb = tokens(a)[:MAX_WORDS], tokens(b)[:MAX_WORDS]
    if len(ta) < 15 or len(tb) < 15:
        return None
    sm = difflib.SequenceMatcher(None, ta, tb, False)
    blocks = [x for x in sm.get_matching_blocks() if x.size >= 2]
    frame = sum(x.size for x in blocks) / (len(ta) + len(tb)) * 2
    g = lambda t: {tuple(t[i:i + 5]) for i in range(len(t) - 4)}
    ga, gb = g(ta), g(tb)
    copied = len(ga & gb) / max(1, min(len(ga), len(gb)))
    hook, _ = order_match(ta[:20], tb[:20])
    close, _ = order_match(ta[-20:], tb[-20:])
    phrases = sorted((" ".join(ta[x.a:x.a + x.size]) for x in blocks
                      if x.size >= 3 and sum(map(weight, ta[x.a:x.a + x.size])) >= 1.6),
                     key=len, reverse=True)[:4]
    return {"frame": frame, "copied": copied, "hook": hook, "close": close, "phrases": phrases}


# ---------- tags filled in by Claude ----------
def compare_tags(a, b, fields, minimum):
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    both = [f for f in fields if a.get(f) and b.get(f)]
    if len(both) < minimum:
        return None
    same = [f for f in both if a[f] == b[f]]
    return {"ratio": len(same) / len(both), "same": same, "of": len(both)}


# ---------- thumbnails ----------
LAYOUT_COVER, LAYOUT_MATCH = 0.30, 0.40


def fingerprint(path, base):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 40_000_000
    root = os.path.realpath(base)
    full = os.path.realpath(os.path.join(root, str(path)))
    if os.path.commonpath([root, full]) != root:
        raise InputError("thumbnails must be in the same folder as the channel file")
    if not full.lower().endswith(IMAGE_TYPES) or not os.path.isfile(full):
        raise InputError(f"thumbnail not found or not an image: {os.path.basename(path)}")
    if os.path.getsize(full) > MAX_IMAGE:
        raise InputError(f"thumbnail too large: {os.path.basename(path)}")
    with Image.open(full) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
    im = ImageOps.fit(im, (320, 180))
    grey = im.convert("L")
    px = lambda i: list(i.get_flattened_data() if hasattr(i, "get_flattened_data") else i.getdata())
    h, v = px(grey.resize((9, 8))), px(grey.resize((8, 9)))
    bits = [h[r * 9 + c] > h[r * 9 + c + 1] for r in range(8) for c in range(8)]
    bits += [v[r * 8 + c] > v[(r + 1) * 8 + c] for r in range(8) for c in range(8)]
    hist = [0] * 96
    for hh, s, val in px(im.resize((80, 45)).convert("HSV")):
        k = 72 + min(3, val // 64) * 6 if s < 40 or val < 35 else (hh * 24 // 256) * 3 + min(2, val // 86)
        hist[k] += 1
    total = sum(hist)
    return {"bits": bits, "hist": [x / total for x in hist], "grid": px(im.resize((8, 5))),
            **backdrop(px(im.resize((160, 90))))}


def backdrop(pixels):
    """The main colour around the edge, how much of the edge it covers, and which parts of the picture it fills."""
    edge = [pixels[y * 160 + x] for y in range(90) for x in range(160) if y < 6 or x < 6 or x > 153]
    buckets = {}
    for p in edge:
        buckets.setdefault((p[0] // 32, p[1] // 32, p[2] // 32), []).append(p)
    top = max(buckets.values(), key=len)
    main = [sum(c) / len(top) for c in zip(*top)]
    near = lambda p: abs(p[0] - main[0]) + abs(p[1] - main[1]) + abs(p[2] - main[2]) < 90
    plan, shades = [0] * 144, [{} for _ in range(12)]
    for i, p in enumerate(pixels):
        if near(p):
            plan[i // 1600 * 16 + i % 160 // 10] += 1
        cell, key = shades[i // 4800 * 4 + i % 160 // 40], (p[0] // 48, p[1] // 48, p[2] // 48)
        cell[key] = cell.get(key, 0) + 1
    # Words use few colours and pictures use many, which tells the two apart.
    variety = [sum(n >= 12 for n in cell.values()) for cell in shades]
    return {"main": main, "cover": sum(map(near, edge)) / len(edge), "plan": plan, "variety": variety}


def alike(p, q):
    """How closely two lists rise and fall together, from -1 to 1."""
    mp, mq = sum(p) / len(p), sum(q) / len(q)
    spread = sum((x - mp) ** 2 for x in p) * sum((y - mq) ** 2 for y in q)
    return sum((x - mp) * (y - mq) for x, y in zip(p, q)) / spread ** 0.5 if spread else 0.0


def same_layout(a, b):
    """Same plain backdrop with things in the same places, even when the drawings differ."""
    if min(a["cover"], b["cover"]) < LAYOUT_COVER or sum(abs(x - y) for x, y in zip(a["main"], b["main"])) > 60:
        return False
    mirrored = [b["variety"][y * 4 + 3 - x] for y in range(3) for x in range(4)]
    if alike(a["variety"], b["variety"]) < max(0, alike(a["variety"], mirrored)):
        return False
    for dy in (0, -1, 1):
        for dx in (0, -1, 1):
            cells = [(y * 16 + x, (y - dy) * 16 + x - dx) for y in range(max(0, dy), min(9, 9 + dy))
                     for x in range(max(0, dx), min(16, 16 + dx))]
            if alike([a["plan"][i] for i, _ in cells], [b["plan"][j] for _, j in cells]) >= LAYOUT_MATCH:
                return True
    return False


def compare_images(a, b):
    shape = 1 - sum(x != y for x, y in zip(a["bits"], b["bits"])) / 128
    colour = sum(min(x, y) for x, y in zip(a["hist"], b["hist"]))
    diff = sum(abs(p - q) for x, y in zip(a["grid"], b["grid"]) for p, q in zip(x, y)) / (40 * 3 * 255)
    layout = max(0.0, 1 - diff * 2.5)
    return {"score": max(0, (shape - 0.5) * 2) * 0.35 + colour * 0.3 + layout * 0.35,
            "shape": shape, "colour": colour, "layout": layout}


# ---------- verdict ----------
def level(x, moderate, strong):
    return 0 if x is None else 2 if x >= strong else 1 if x >= moderate else 0


def judge(a, b):
    """Style alone is never a problem: a lookalike needs evidence from the content."""
    why = []
    t, shared = order_match(a["_t"], b["_t"])
    meat = [w for w in shared if w not in GRAMMAR and w != "#"]
    T = level(t, 0.42, 0.60) if len(shared) >= 2 and (meat or len(shared) >= 4) else 0
    if T:
        why.append({"where": "title", "level": T, "detail": "same wording in the same order: " + " … ".join(shared)})

    s = compare_scripts(a["_s"], b["_s"])
    S = 0
    if s:
        S = max(level(s["frame"], 0.26, 0.34), level(s["copied"], 0.08, 0.20))
        if S < 2 and s["hook"] >= 0.55:
            S = max(S, 1)
        if S:
            bits = [f"{round(s['frame'] * 100)}% shared wording"]
            if s["hook"] >= 0.5:
                bits.append("same opening")
            if s["close"] >= 0.5:
                bits.append("same ending")
            if s["phrases"]:
                bits.append("repeats: “" + "” / “".join(s["phrases"][:3]) + "”")
            why.append({"where": "script", "level": S, "detail": "; ".join(bits)})

    d = compare_tags(a.get("story"), b.get("story"), STORY, 5)
    D = level(d["ratio"], 0.65, 0.83) if d else 0
    if D:
        why.append({"where": "story", "level": D, "detail": f"{len(d['same'])} of {d['of']} story parts match: " + ", ".join(d["same"])})

    H, img = 0, None
    if a.get("_i") and b.get("_i"):
        img = compare_images(a["_i"], b["_i"])
        H = level(img["score"], 0.62, 0.76)
    tag = compare_tags(a.get("look"), b.get("look"), LOOK, 5)
    if tag:
        H = max(H, level(tag["ratio"], 0.65, 0.83))
    # A shared layout can only ever mean "same look", and labels that disagree overrule it.
    L = bool(img) and (not tag or tag["ratio"] >= 0.5) and same_layout(a["_i"], b["_i"])
    if H or L:
        detail = "same layout" if L else f"image match {round(img['score'] * 100)}%" if img else ""
        if tag and tag["same"]:
            detail += ("; " if detail else "") + "same " + ", ".join(tag["same"]).replace("_", " ")
        why.append({"where": "thumbnail", "level": 2 if L else H, "detail": detail})

    knows_content = bool(s or d)
    if s and s["copied"] >= 0.45:
        verdict = "near-copy"
    elif S == 2 or (S == 1 and D == 2) or (D == 2 and T == 2) or (D == 2 and H == 2 and S):
        verdict = "same template"
    elif T == 2 or H == 2 or L or (T and H):
        verdict = "same story shape" if D == 2 else "check" if S else \
                  "looks alike, content differs" if knows_content else "looks alike, content unknown"
    elif D == 2:
        verdict = "same story shape"
    elif S == 1:
        verdict = "check"
    else:
        verdict = "different"
    strength = max(S / 2 * (0.6 + 0.4 * min(1, (s or {}).get("frame", 0) / 0.6)) if s else 0, D / 2 * 0.55) \
        + 0.12 * T + 0.08 * (2 if L else H)
    return {"a": a["id"], "b": b["id"], "verdict": verdict, "strength": round(strength, 3), "why": why}


PROBLEM = ("near-copy", "same template")


def groups(videos, pairs, kinds):
    link = {frozenset((p["a"], p["b"])) for p in pairs if p["verdict"] in kinds}
    left, out = [v["id"] for v in videos], []
    while True:
        best = []
        for seed in left:
            g = [seed]
            for o in sorted((x for x in left if x != seed),
                            key=lambda x: -sum(frozenset((x, y)) in link for y in left)):
                if sum(frozenset((o, m)) in link for m in g) >= max(1, 0.6 * len(g)):
                    g.append(o)
            if len(g) > len(best):
                best = g
        if len(best) < 2:
            return out
        out.append([v["id"] for v in videos if v["id"] in best])
        left = [x for x in left if x not in best]


def title_openings(videos):
    seen = {}
    for v in videos:
        for n in (2, 3, 4):
            if len(v["_t"]) > n:
                seen.setdefault(tuple(v["_t"][:n]), []).append(v["id"])
    good = [(k, i) for k, i in seen.items() if len(i) >= max(3, 0.25 * len(videos))]
    good.sort(key=lambda x: (-len(x[1]), -len(x[0])))
    out, used = [], []
    for k, i in good:
        if not any(set(i) <= set(u) and k[:2] == uk[:2] for uk, u in used):
            longest = max((x for x in good if x[0][:len(k)] == k and len(x[1]) == len(i)), key=lambda x: len(x[0]))
            used.append((longest[0], i))
            out.append({"opening": " ".join(longest[0]), "videos": i})
    return out[:5]


def similar_titles(videos, pairs, alike):
    """Titles that nearly match, kept apart from matching thumbnails so a shared look can't hide them."""
    done = [set(g) for g in alike]
    close = [{**p, "verdict": "title"} for p in pairs if not any({p["a"], p["b"]} <= g for g in done)
             and any(w["where"] == "title" and w["level"] == 2 for w in p["why"])]
    known = {frozenset((p["a"], p["b"])): p["verdict"] for p in pairs}
    out = []
    for g in groups(videos, close, ("title",)):
        inside = [known[frozenset(x)] for x in itertools.combinations(g, 2)]
        out.append({"videos": g, "titles": [names(videos)[i] for i in g],
                    "content": "unknown" if "looks alike, content unknown" in inside else "compared",
                    "may_be_a_show": len(g) >= max(4, len(videos) / 3)})
    return out


# ---------- input ----------
def load(path):
    if os.path.getsize(path) > MAX_JSON:
        raise InputError("file is too large")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_videos(raw, prefix):
    if not isinstance(raw, list) or not raw:
        raise InputError("no videos found: expected a list called \"videos\"")
    if len(raw) > MAX_VIDEOS:
        raise InputError(f"too many videos: the limit is {MAX_VIDEOS}")
    out, ids = [], set()
    for n, v in enumerate(raw, 1):
        if not isinstance(v, dict) or not str(v.get("title") or "").strip():
            raise InputError(f"video {n} has no title")
        v = {k: v.get(k) for k in ("id", "title", "script", "thumbnail", "story", "look")}
        v["id"] = str(v["id"] or f"{prefix}{n}")
        if v["id"] in ids:
            raise InputError(f"two videos share the id {v['id']}")
        ids.add(v["id"])
        for key, allowed in (("story", STORY), ("look", LOOK)):
            tags = v[key]
            if tags is None:
                continue
            if not isinstance(tags, dict):
                raise InputError(f"{v['id']}: \"{key}\" must be a set of labels")
            for f, x in tags.items():
                if f not in allowed:
                    raise InputError(f"{v['id']}: \"{key}\" has no part called {str(f)[:40]}; use {', '.join(allowed)}")
                if x is not None and x not in allowed[f]:
                    raise InputError(f"{v['id']}: {str(x)[:40]} is not a choice for {f}; use {', '.join(allowed[f])}")
        v["title"] = str(v["title"])[:MAX_TITLE]
        v["script"] = str(v["script"] or "")[:MAX_SCRIPT]
        out.append(v)
    return out


def prepare(videos, base):
    titles, brand = clean_titles([v["title"] for v in videos])
    scripts, common = split_boilerplate([v["script"] for v in videos])
    for v, t, s in zip(videos, titles, scripts):
        v["_t"], v["_s"] = tokens(t), s
        v["_i"] = fingerprint(v["thumbnail"], base) if v.get("thumbnail") else None
    return brand, common


def names(videos):
    return {v["id"]: v["title"] for v in videos}


def review(path):
    data = load(path)
    videos = read_videos(data.get("videos"), "v")
    if len(videos) < 2:
        raise InputError("at least 2 videos are needed")
    brand, common = prepare(videos, os.path.dirname(os.path.abspath(path)))
    pairs = [judge(a, b) for a, b in itertools.combinations(videos, 2)]
    alike = groups(videos, pairs, PROBLEM)
    flagged = {i for g in alike for i in g}
    run = best = 0
    for a, b in zip(videos, videos[1:]):
        same = any(a["id"] in g and b["id"] in g for g in alike)
        run = run + 1 if same else 0
        best = max(best, run)
    with_script = sum(len(tokens(v["_s"])) >= 15 for v in videos)
    tagged = sum(bool(v.get("story")) for v in videos)
    return {
        "videos": len(videos), "with_script": with_script, "with_story_tags": tagged,
        "with_thumbnail": sum(bool(v["_i"] or v.get("look")) for v in videos),
        "confidence": "high" if with_script >= 0.8 * len(videos) and len(videos) >= 8 else
                      "medium" if with_script + tagged >= 0.5 * len(videos) else "low: titles and thumbnails only",
        "lookalikes": len(flagged), "longest_run_in_upload_order": best + 1 if best else 0,
        "groups": [{"videos": [{"id": i, "title": names(videos)[i]} for i in g],
                    "evidence": sorted((p for p in pairs if p["a"] in g and p["b"] in g and p["verdict"] in PROBLEM),
                                       key=lambda p: -p["strength"])[:3]} for g in alike],
        "same_story_to_confirm": [{"videos": g, "titles": [names(videos)[i] for i in g]}
                                  for g in groups(videos, pairs, ("same story shape", "same template", "near-copy"))
                                  if any(p["verdict"] == "same story shape" for p in pairs if p["a"] in g and p["b"] in g)],
        "check_by_reading": sorted((p for p in pairs if p["verdict"] == "check"
                                    and not (p["a"] in flagged and p["b"] in flagged)), key=lambda p: -p["strength"])[:8],
        "similar_titles": similar_titles(videos, pairs, alike),
        "style_only": [{"videos": g} for g in groups(videos, [p for p in pairs if any(w["where"] == "thumbnail" for w in p["why"])],
                       ("looks alike, content differs", "looks alike, content unknown"))],
        "content_unknown": any(p["verdict"] == "looks alike, content unknown" for p in pairs),
        "repeated_title_openings": title_openings(videos),
        "ignored_branding": brand, "ignored_shared_lines": common,
        "titles": names(videos),
    }


def check(path, ideas_path):
    old = read_videos(load(path).get("videos"), "v")
    raw = load(ideas_path)
    new = read_videos(raw.get("ideas") if isinstance(raw, dict) else raw, "idea")
    if {v["id"] for v in old} & {v["id"] for v in new}:
        for v in new:
            v["id"] = "idea-" + v["id"]
    base = os.path.dirname(os.path.abspath(path))
    joint = [dict(v) for v in old] + new
    prepare(joint, base)
    joint_old = joint[:len(old)]
    out = []
    for i in new:
        res = sorted((judge(i, v) for v in joint_old), key=lambda p: -p["strength"])
        res_new = [judge(i, o) for o in new if o is not i]
        bad = [p for p in res + res_new if p["verdict"] in PROBLEM]
        look = [p for p in res + res_new if p["verdict"] != "different" and p not in bad]
        opening = [v["id"] for v in joint_old if len(i["_t"]) > 2 and v["_t"][:3] == i["_t"][:3]]
        out.append({"id": i["id"], "title": i["title"],
                    "result": "too similar" if bad else "close" if look or len(opening) >= 2 else "fresh",
                    "checked": [k for k, ok in (("title", True), ("script", len(tokens(i["_s"])) >= 15),
                                ("story", bool(i.get("story"))), ("thumbnail", bool(i["_i"] or i.get("look")))) if ok],
                    "same_title_opening_as": opening, "closest": (bad + [p for p in res if p not in bad])[:3]})
    return {"ideas": out, "titles": {**names(old), **names(new)}}


def main():
    ap = argparse.ArgumentParser(description="Find videos that are too alike.")
    ap.add_argument("command", choices=("review", "check", "labels"))
    ap.add_argument("channel", nargs="?")
    ap.add_argument("ideas", nargs="?")
    a = ap.parse_args()
    if a.command == "labels":
        print(json.dumps({"story": STORY, "look": LOOK}, indent=1))
        return 0
    try:
        if not a.channel:
            raise InputError("give the channel file")
        if a.command == "check" and not a.ideas:
            raise InputError("check needs a second file with the new ideas")
        res = review(a.channel) if a.command == "review" else check(a.channel, a.ideas)
    except (InputError, OSError, ValueError, TypeError, AttributeError, ImportError, RecursionError) as e:
        msg = str(e) if isinstance(e, InputError) else f"could not read the input ({type(e).__name__})"
        print(json.dumps({"error": msg}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
