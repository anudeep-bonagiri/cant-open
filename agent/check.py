#!/usr/bin/env python3
"""The checker: plain code that decides whether a finished copy is a good copy.

Runs on the machine, as the plain user, with the internet off. It opens each copy, measures it,
draws a preview picture, and prints one JSON line. "ok" is only true when nothing is wrong.
An exit code of 0 from a converter is never used as proof.
"""
import csv, io, json, math, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MB = 1024 * 1024
MAX_BYTES = 300 * MB
KINDS = "PDF, PNG, JPEG, MP4 (H.264), MP3, WAV, CSV or plain UTF-8 text"
_words = None


# ---- words ----

def known_words():
    global _words
    if _words is None:
        with open(os.path.join(HERE, "words.txt"), encoding="utf-8") as f:
            _words = {w.strip() for w in f if w.strip() and not w.startswith("#")}
    return _words


def one_letter_off(word, known):
    """(a letter is missing, a letter is missing or changed): would one letter turn it into a real word?"""
    abc = "abcdefghijklmnopqrstuvwxyz"
    short = any(word[:i] + c + word[i:] in known for i in range(len(word), -1, -1) for c in abc)
    return short, short or any(word[:i] + c + word[i + 1:] in known for i in range(len(word)) for c in abc)


def judge_words(text):
    """good, bad or cannot_tell, with the numbers behind it.

    Only words written fully in small letters are looked up, so names do not count against a page. A page where
    nearly all are found is good. If many are not found, the question is why. When a conversion drops or changes
    letters, most of the lost words are one letter away from a real word ("fortun", "disgrac"). Foreign words and
    music titles are not. Only the first is bad. Everything else is cannot_tell, and the look at the page decides.
    """
    odd = sum(1 for c in text if c == "\ufffd" or (ord(c) < 32 and c not in "\n\r\t\f") or 0x7F <= ord(c) < 0xA0 or 0xE000 <= ord(c) < 0xF900)
    odd_share = odd / max(1, len(text))
    words = re.findall(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)*", text)
    small = [w.replace("\u2019", "'") for w in words if w.islower() and len(w) > 1]
    known = known_words()
    lost = [w for w in small if w not in known and not (w.endswith("'s") and w[:-2] in known)]
    share = 1 - len(lost) / len(small) if small else 0.0
    r = {"words": len(words), "looked_up": len(small), "known_share": round(share, 3), "odd_share": round(odd_share, 4)}
    if odd_share > 0.02:
        return {**r, "verdict": "bad", "why": f"{odd_share:.0%} of the characters are control codes or broken characters"}
    if len(small) < 20:
        return {**r, "verdict": "cannot_tell", "why": f"only {len(small)} plain words to look up"}
    if share >= 0.9:
        return {**r, "verdict": "good", "why": f"{share:.0%} of {len(small)} plain words are in the word list"}
    found = f"{share:.0%} of {len(small)} plain words are in the English word list. Not found: " + ", ".join(list(dict.fromkeys(lost))[:12])
    if share < 0.3:
        return {**r, "verdict": "cannot_tell", "why": found + ". It may be another language"}
    near = [one_letter_off(w, known) for w in lost if len(w) >= 4][:400]
    if len(near) < 5:           # a page of very short words: look at three letter words too
        near = [one_letter_off(w, known) for w in lost if len(w) >= 3][:400]
    short, off = (sum(n[k] for n in near) / max(1, len(near)) for k in (0, 1))
    r.update(one_letter_short=round(short, 2), one_letter_off=round(off, 2))
    if len(near) >= 5 and (short >= 0.6 or off >= 0.7):
        return {**r, "verdict": "bad", "why": f"{found}. {max(short, off):.0%} of the longer ones are one letter away from a real word, so letters are missing or changed"}
    return {**r, "verdict": "cannot_tell", "why": found + ". They do not look like damaged English words. They may be names, titles or another language"}


# ---- pictures ----

def ink(img):
    """Share of the picture that differs from its most common colour. 0 means blank."""
    g = img.convert("L").resize((min(600, img.width), min(600, img.height)))
    h = g.histogram()
    top = max(range(256), key=h.__getitem__)
    return 1 - sum(h[max(0, top - 10):top + 11]) / max(1, sum(h))


def fit(img, side):
    k = side / max(img.size)
    if k > 1:                   # small old pictures are enlarged in whole steps, so they stay sharp
        k = max(1, int(k))
        return img.resize((img.width * k, img.height * k), 0)
    return img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))))


def save(img, out, name):
    p = os.path.join(out, name)
    img.convert("RGB").save(p, "PNG")
    return p


def text_picture(text, out, name):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.load_default(size=15)
    lines = [l[:110].expandtabs(4) for l in text.splitlines()[:45]] or [""]
    img = Image.new("RGB", (900, 24 + 20 * len(lines)), "white")
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text((14, 12 + 20 * i), l, fill="black", font=font)
    return save(img, out, name)


# ---- one kind of file each: (facts, problems, previews, text) ----

def check_pdf(path, out, n):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(path)
    pages = len(doc)
    if not pages:
        return {"pages": 0}, ["the PDF has no pages"], [], ""
    text = "\n".join(doc[i].get_textpage().get_text_range() for i in range(min(pages, 40)))
    shown, inks = [], []
    for i in sorted({0, pages // 2, pages - 1}):
        w, h = doc[i].get_size()
        img = doc[i].render(scale=min(4, 1100 / max(w, h, 1))).to_pil()
        inks.append(round(ink(img), 5))
        if len(shown) < 2:
            shown.append(save(img, out, f"{n}-page{i + 1}.png"))
    facts = {"pages": pages, "letters": len(re.sub(r"\s", "", text)), "ink": inks}
    return facts, (["every page I looked at is blank"] if max(inks) < 0.0005 else []), shown, text


def check_image(path, out, n):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 80_000_000
    img = Image.open(path)
    img.load()
    share, bad = ink(img), []
    if min(img.size) < 16:
        bad.append(f"the picture is only {img.width} by {img.height}")
    if share < 0.0005:
        bad.append("the picture is one flat colour")
    return {"width": img.width, "height": img.height, "ink": round(share, 4)}, bad, [save(fit(img, 900), out, f"{n}.png")], ""


def loudness(container):
    """Goes through the sound and gives (seconds, loudness in dB below full, share of near-silent half seconds, levels)."""
    import av
    s = container.streams.audio[0]
    r = av.AudioResampler(format="s16", layout="mono", rate=8000)
    levels, buf, n = [], b"", 0

    def level(b):
        v = struct.unpack(f"<{len(b) // 2}h", b)
        return math.sqrt(sum(x * x for x in v) / max(1, len(v))) / 32768

    for frame in container.decode(s):
        for f in r.resample(frame):
            buf += bytes(f.planes[0])[: f.samples * 2]
            n += f.samples
        while len(buf) >= 8000:
            levels.append(level(buf[:8000]))
            buf = buf[8000:]
        if n > 8000 * 1800:
            break
    if len(buf) > 400:
        levels.append(level(buf))
    rms = math.sqrt(sum(x * x for x in levels) / max(1, len(levels)))
    return n / 8000, round(20 * math.log10(max(rms, 1e-6)), 1), round(sum(x < 0.001 for x in levels) / max(1, len(levels)), 3), levels


def sound_picture(levels, out, name):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (900, 220), "white")
    d, top = ImageDraw.Draw(img), max(levels + [1e-6])
    for x in range(900):
        v = levels[min(len(levels) - 1, x * len(levels) // 900)] / top if levels else 0
        d.line([(x, 110 - 100 * v), (x, 110 + 100 * v)], fill=(40, 60, 160))
    return save(img, out, name)


def check_audio(path, out, n):
    import av
    with av.open(path) as c:
        if not c.streams.audio:
            return {}, ["there is no sound in it"], [], ""
        codec = c.streams.audio[0].codec_context.name
        secs, db, quiet, levels = loudness(c)
    bad = []
    if secs < 1:
        bad.append(f"it lasts only {secs:.1f} seconds")
    if db < -60:
        bad.append(f"it is silent ({db} dB)")
    return {"seconds": round(secs, 1), "codec": codec, "loudness_db": db, "silent_share": quiet}, bad, [sound_picture(levels, out, f"{n}.png")], ""


def check_video(path, out, n):
    import av
    from PIL import Image
    bad = []
    with av.open(path) as c:
        if not c.streams.video:
            return check_audio(path, out, n)
        s = c.streams.video[0]
        codec, pix = s.codec_context.name, s.codec_context.pix_fmt
        secs = float(c.duration or 0) / 1e6
        want = [secs * k / 6 for k in (0.3, 1.3, 2.3, 3.3, 4.3, 5.3)]
        frames, count = [], 0
        for f in c.decode(s):
            count += 1
            if len(frames) < 6 and (f.time or 0) >= want[len(frames)]:
                frames.append(f.to_image())
            if count > 60000:
                break
        size = (s.codec_context.width, s.codec_context.height)
    facts = {"seconds": round(secs, 1), "frames": count, "width": size[0], "height": size[1], "codec": codec, "pixels": pix}
    if not frames:
        return facts, ["no picture could be read from it"], [], ""
    if secs < 2:
        bad.append(f"it lasts only {secs:.1f} seconds, which is too short to watch. Check how the original is meant to play")
    if max(ink(f) for f in frames) < 0.0005:
        bad.append("every frame I looked at is one flat colour")
    if codec != "h264" or not str(pix).startswith(("yuv420p", "yuvj420p")):
        bad.append(f"most players cannot play it: it is {codec} {pix}, and it should be h264 yuv420p")
    if len(c.streams.audio):
        with av.open(path) as c2:
            a_secs, db, quiet, _ = loudness(c2)
        facts.update(sound_seconds=round(a_secs, 1), loudness_db=db)
    w = 420
    h = max(1, round(w * size[1] / max(1, size[0])))
    sheet = Image.new("RGB", (w * 3 + 20, (h + 10) * 2), "white")
    for i, f in enumerate(frames):
        sheet.paste(f.resize((w, h)), ((i % 3) * (w + 10), (i // 3) * (h + 10)))
    return facts, bad, [save(sheet, out, f"{n}-frames.png")], ""


def check_text(path, out, n):
    raw = open(path, "rb").read(8 * MB)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        return {}, [f"it is not one of the kinds people can open ({KINDS}), and it is not clean UTF-8 text either (byte {e.start})"], [], ""
    facts, bad = {"letters": len(re.sub(r"\s", "", text)), "lines": text.count("\n") + 1}, []
    if not facts["letters"]:
        bad.append("it is empty")
    if path.lower().endswith(".csv"):
        rows = [r for r in csv.reader(io.StringIO(text)) if any(x.strip() for x in r)]
        facts.update(rows=len(rows), columns=max((len(r) for r in rows), default=0))
        if len(rows) < 2:
            bad.append("the table has no rows under its heading")
    return facts, bad, [text_picture(text, out, f"{n}.png")], text


def kind_of(path):
    h = open(path, "rb").read(16)
    if h[:5] == b"%PDF-":
        return "pdf", check_pdf, (".pdf",)
    if h[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", check_image, (".png",)
    if h[:3] == b"\xff\xd8\xff":
        return "jpeg", check_image, (".jpg", ".jpeg")
    if h[4:8] == b"ftyp":
        return "mp4", check_video, (".mp4", ".m4a", ".m4v")
    if h[:4] == b"RIFF" and h[8:12] == b"WAVE":
        return "wav", check_audio, (".wav",)
    if h[:3] == b"ID3" or (h[0:1] == b"\xff" and len(h) > 1 and h[1] & 0xE6 == 0xE2):
        return "mp3", check_audio, (".mp3",)
    return "text", check_text, (".csv", ".txt")


def check(path, out, n):
    r = {"path": path, "ok": False, "problems": [], "facts": {}, "previews": [], "text": "", "words": None}
    try:
        r["bytes"] = os.path.getsize(path)
        if not r["bytes"]:
            r["problems"] = ["the file is empty (0 bytes)"]
            return r
        if r["bytes"] > MAX_BYTES:
            r["problems"] = [f"the file is larger than {MAX_BYTES // MB} MB"]
            return r
        r["type"], fn, ends = kind_of(path)
        r["facts"], r["problems"], r["previews"], text = fn(path, out, n)
        if not path.lower().endswith(ends):
            r["problems"].append(f"the contents are {r['type']}, so the name should end in {' or '.join(ends)}")
        if text.strip():
            r["words"] = judge_words(text)
            r["text"] = text[:3000]
            if r["words"]["verdict"] == "bad":
                r["problems"].append("the words are not right: " + r["words"]["why"])
    except Exception as e:
        r["problems"].append(f"it does not open: {type(e).__name__}: {str(e)[:200]}")
    r["ok"] = not r["problems"]
    return r


def main(paths):
    out = os.path.join(os.environ.get("TMPDIR", "/tmp"), "previews")
    os.makedirs(out, exist_ok=True)
    print(json.dumps({"check": 1, "copies": [check(p, out, f"copy{i}") for i, p in enumerate(paths)]}))


if __name__ == "__main__":
    main(sys.argv[1:])
