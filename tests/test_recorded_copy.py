"""The recorded copy the page opens on, against the old file it was made from. Both are in runs/timer1. No key, no network."""
import os, re

import pypdfium2 as pdfium

RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runs", "timer1")


def test_every_word_of_the_wordstar_page_is_in_the_pdf():
    with open(os.path.join(RUN, "in", "XMAIL.DOC"), "rb") as f:
        raw = f.read().split(b"\x1a")[0]
    plain = bytes(b & 127 for b in raw).decode("ascii")        # WordStar sets the top bit on the last letter of many words
    spans = [m.span() for m in re.finditer(r"[A-Za-z0-9]+", plain)]
    assert len(spans) == 315
    assert sum(any(b > 127 for b in raw[a:z]) for a, z in spans) == 68      # the words a program that opens it as text gets wrong
    doc = pdfium.PdfDocument(os.path.join(RUN, "memory", "copies", "XMAIL-DOC-a190de1c--XMAIL.pdf"))
    copy = re.findall(r"[A-Za-z0-9]+", "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc))))
    assert copy == ["1"] + [plain[a:z] for a, z in spans]       # the page number the PDF adds is stored first, then the same words in the same order
