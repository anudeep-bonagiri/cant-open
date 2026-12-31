"""Write the page and its recorded run as plain files, for a host that only serves files. No key, no agent, nothing live.

  python3 scripts/export_page.py OUT [ADDRESS]      for example _out/hackathon/hack-mas https://anudeepb.tech/hackathon/hack-mas

The answers are the ones agent/page.py gives, so the two cannot disagree. vercel.json maps /api/jobs to api/jobs.json.
Only the recorded run is ever written: this never reads a live Sprite's folder."""
import json, os, shutil, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agent import page  # noqa: E402


def export(out, address=""):
    page.SHOW = page.RECORDED
    address = address.rstrip("/")
    os.makedirs(os.path.join(out, "api", "jobs"), exist_ok=True)
    rows = page.jobs()

    def write(path, data):
        with open(os.path.join(out, path), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    write("api/jobs.json", {"jobs": rows, "recorded": True, "also_box": page.also_box(), "opened_again": page.opened_again()})
    for j in rows:
        write(f"api/jobs/{j['job']}.json", {"steps": [page.step(s) for s in page.read("trace-" + j["job"])]})
        for kind, names in (("copies", j["copies"]), ("previews", [c + ".png" for c in j["copies"]])):
            for name in names:
                if os.path.splitext(name)[1].lower() not in page.SAFE:
                    raise SystemExit(f"{name} is not a kind the page may show as itself")
                source = next(p for p in (os.path.join(d, kind, f"{j['job']}--{name}") for d in page.shows()) if os.path.isfile(p))
                os.makedirs(os.path.join(out, kind, j["job"]), exist_ok=True)
                shutil.copyfile(source, os.path.join(out, kind, j["job"], name))
    for name in sorted(os.listdir(page.SITE)):
        source = os.path.join(page.SITE, name)
        if not name.endswith(".html"):
            shutil.copyfile(source, os.path.join(out, name))
            continue
        with open(source, encoding="utf-8") as f:
            text = f.read()
        text = text.replace('<a href="/">', f'<a href="{address}/">')
        text = text.replace("</title>\n", "</title>\n<meta name=\"robots\" content=\"noindex\">\n", 1)
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(text)
    return rows


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print(f"wrote {len(export(*sys.argv[1:3]))} files' pages to {sys.argv[1]}")
