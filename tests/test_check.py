"""The checker against made-up good and bad copies. No sample files here: only things made on the spot."""
import math, os, struct, wave

import pytest

from agent import check

PAGE = ("When, in disgrace with fortune and men's eyes, I all alone beweep my outcast state, and trouble deaf heaven with my "
        "bootless cries, and look upon myself and curse my fate, wishing me like to one more rich in hope")


def judge(path, tmp_path):
    return check.check(str(path), str(tmp_path), "t")


def pdf(path, lines):
    """A tiny PDF written by hand, so the tests need no PDF writer."""
    text = "".join(f"1 0 0 1 60 {760 - 16 * i} Tm ({l.replace('(', '').replace(')', '')}) Tj\n" for i, l in enumerate(lines))
    stream = f"BT /F 12 Tf\n{text}ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F 5 0 R >> >> >>",
            f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"]
    out, at = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{a:010d} 00000 n \n" for a in at) + f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF"
    path.write_text(out)
    return path


def test_a_good_page_passes(tmp_path):
    words = PAGE.split()
    r = judge(pdf(tmp_path / "a.pdf", [" ".join(words[i:i + 8]) for i in range(0, len(words), 8)]), tmp_path)
    assert r["ok"], r["problems"]
    assert r["words"]["verdict"] == "good" and os.path.getsize(r["previews"][0]) > 1000


def test_letters_dropped_from_words_is_refused(tmp_path):
    words = [w[:-1] if len(w) > 2 else w for w in PAGE.split()]        # what LibreOffice does to WordStar files
    r = judge(pdf(tmp_path / "a.pdf", [" ".join(words[i:i + 8]) for i in range(0, len(words), 8)]), tmp_path)
    assert not r["ok"] and "words are not right" in r["problems"][0]


def test_a_blank_but_valid_pdf_is_refused(tmp_path):
    r = judge(pdf(tmp_path / "a.pdf", []), tmp_path)
    assert not r["ok"] and "blank" in r["problems"][0]


@pytest.mark.parametrize("name,data,why", [
    ("a.pdf", b"", "empty"), ("a.pdf", b"%PDF-1.4 cut off", "does not open"), ("a.txt", b"   \n \n", "empty"),
    ("a.txt", bytes(range(256)) * 10, "not one of the kinds"), ("a.pdf", b"just some words", "name should end in"),
    ("a.csv", b"name,town\n", "no rows")])
def test_broken_things_are_refused(tmp_path, name, data, why):
    p = tmp_path / name
    p.write_bytes(data)
    r = judge(p, tmp_path)
    assert not r["ok"] and any(why in x for x in r["problems"]), r["problems"]


def test_control_codes_all_over_the_text_are_refused(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text(PAGE.replace(" ", " \x02"))
    assert not judge(p, tmp_path)["ok"]


def test_one_word_and_other_languages_are_not_called_good_or_bad(tmp_path):
    for text in ("Tabelle", "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore magna aliqua ut enim ad minim veniam"):
        p = tmp_path / "a.txt"
        p.write_text(text)
        r = judge(p, tmp_path)
        assert r["ok"] and r["words"]["verdict"] == "cannot_tell"


def test_a_list_full_of_foreign_titles_is_not_called_damaged():
    r = check.judge_words("the best of the piano works, convivium, clavier, motets and partita, alte musik, annees de pelerinage, une saison en enfer, "
                          "la mer, the four last songs, nuits d'ete, lieder eines fahrenden gesellen, with the orchestra of the opera, verklarte nacht")
    assert r["verdict"] == "cannot_tell" and 0.3 < r["known_share"] < 0.8


def test_a_page_with_only_some_damaged_words_is_still_caught():
    words = (PAGE.split() * 3)
    r = check.judge_words(" ".join(w[:-1] if len(w) > 4 and i % 2 else w for i, w in enumerate(words)))
    assert r["verdict"] == "bad" and r["known_share"] > 0.6


def test_pictures(tmp_path):
    from PIL import Image
    flat, real = Image.new("RGB", (80, 50), "white"), Image.new("RGB", (80, 50), "white")
    real.paste((200, 0, 0), (10, 10, 40, 40))
    flat.save(tmp_path / "flat.png"), real.save(tmp_path / "real.png")
    assert not judge(tmp_path / "flat.png", tmp_path)["ok"]
    assert judge(tmp_path / "real.png", tmp_path)["ok"]


def sound(path, loud, seconds=3):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", int(loud * 20000 * math.sin(i / 5))) for i in range(8000 * seconds)))
    return path


def test_sound(tmp_path):
    assert judge(sound(tmp_path / "a.wav", 1), tmp_path)["ok"]
    r = judge(sound(tmp_path / "b.wav", 0), tmp_path)
    assert not r["ok"] and "silent" in r["problems"][0]


def movie(path, seconds, codec="libx264", moving=True):
    import av
    from PIL import Image
    with av.open(str(path), "w") as c:
        s = c.add_stream(codec, rate=10)
        s.codec_context.width, s.codec_context.height, s.codec_context.pix_fmt = 160, 120, "yuv420p"
        for i in range(int(seconds * 10)):
            img = Image.new("RGB", (160, 120), "black")
            if moving:
                img.paste((255, 255, 0), (i % 100, 20, i % 100 + 40, 80))
            c.mux(s.encode(av.VideoFrame.from_image(img)))
        c.mux(s.encode())
    return path


def test_video(tmp_path):
    good = judge(movie(tmp_path / "a.mp4", 4), tmp_path)
    assert good["ok"], good["problems"]
    assert any("too short" in p for p in judge(movie(tmp_path / "b.mp4", 1), tmp_path)["problems"])
    assert any("flat colour" in p for p in judge(movie(tmp_path / "c.mp4", 4, moving=False), tmp_path)["problems"])
    assert any("cannot play" in p for p in judge(movie(tmp_path / "d.mp4", 4, codec="mpeg4"), tmp_path)["problems"])


@pytest.mark.parametrize("name", ["EXAMPLE.DOC", "NAMEADD.DOC", "QSO.DOC", "SAMPLE.WS", "XMAIL.DOC"])
def test_real_wordstar_text_read_well_is_good_and_read_badly_is_bad(name):
    """The same five files read two ways: with the marked last letters kept, and with them dropped as LibreOffice does."""
    raw = open(os.path.join(os.path.dirname(__file__), "..", "samples", "wordstar", name), "rb").read().split(b"\x1a")[0]
    clean = lambda b: "".join(chr(c) for c in b if c >= 32 or c == 10)
    assert check.judge_words(clean(bytes(c & 127 for c in raw)))["verdict"] == "good"
    assert check.judge_words(clean(bytes(c for c in raw if c < 128)))["verdict"] == "bad"
