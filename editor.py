"""Name card editor: edit people.json in a browser, rebuild, preview, publish.

Start with "Edit name cards.cmd" (or: python editor.py). It opens
http://127.0.0.1:8766 on this PC only. Close the black window to stop it.

Save & preview -> writes people.json and runs build.py; the cards open under /preview/<link>/.
Publish        -> git add, commit, push; GitHub Pages updates card.safetyplastics.com.my.
"""
import json
import mimetypes
import re
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
PEOPLE = ROOT / "people.json"
DOCS = ROOT / "docs"
PAGE = ROOT / "editor.html"
PORT = 8766

PERSON_FIELDS = ["slug", "name", "name_cn", "position", "phone", "email"]
SITE_TEXT = ["company", "company_cn", "reg_no", "reg_no_old", "tin", "sst_no", "msic", "msic_desc",
             "tagline", "office_phone", "office_email", "website", "website_label", "maps_query"]
lock = threading.Lock()


def run(cmd):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr).strip()


def check(data, old_slugs):
    """Returns (clean data, list of problems)."""
    problems = []
    site_in = data.get("site") or {}
    old = json.loads(PEOPLE.read_text(encoding="utf-8"))
    site = dict(old["site"])                      # keeps base_url and anything not edited here
    for k in SITE_TEXT:
        if k in site_in:
            site[k] = str(site_in[k] or "").strip()
    lines = site_in.get("address_lines")
    if isinstance(lines, list):
        site["address_lines"] = [str(l).strip() for l in lines if str(l).strip()]
    if not site.get("company"):
        problems.append("Company name is empty.")

    people, seen = [], set()
    for i, p in enumerate(data.get("people") or [], 1):
        q = {k: str(p.get(k) or "").strip() for k in PERSON_FIELDS}
        who = q["name"] or f"Row {i}"
        if not q["name"]:
            problems.append(f"Row {i}: name is empty.")
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", q["slug"]):
            problems.append(f"{who}: the link must be small letters only (e.g. junong).")
        elif q["slug"] in seen:
            problems.append(f"{who}: the link /{q['slug']} is used twice.")
        seen.add(q["slug"])
        d = re.sub(r"\D", "", q["phone"])
        if not 9 <= len(d) <= 12:
            problems.append(f"{who}: mobile number looks wrong.")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", q["email"]):
            problems.append(f"{who}: email looks wrong.")
        people.append(q)
    if not people:
        problems.append("There must be at least one person.")
    return {"site": site, "people": people}, problems


def summary(old, new):
    o = {p["slug"]: p for p in old["people"]}
    n = {p["slug"]: p for p in new["people"]}
    parts = [f"add {n[s]['name']}" for s in n if s not in o]
    parts += [f"remove {o[s]['name']}" for s in o if s not in n]
    parts += [f"{n[s]['name']}" for s in n if s in o and n[s] != o[s]]
    if old["site"] != new["site"]:
        parts.append("company details")
    return ", ".join(parts)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/index.html"):
            return self.send(200, PAGE.read_text(encoding="utf-8"), "text/html; charset=utf-8")
        if path == "/api/data":
            data = json.loads(PEOPLE.read_text(encoding="utf-8"))
            code, out = run(["git", "status", "--porcelain"])
            _, ahead = run(["git", "rev-list", "--count", "@{u}..HEAD"])
            data["unpublished"] = bool(out.strip()) or ahead.strip() not in ("", "0")
            return self.send(200, data)
        if path.startswith("/preview/"):
            rel = path[len("/preview/"):]
            target = (DOCS / rel).resolve()
            if target.is_dir():
                target = target / "index.html"
            if DOCS.resolve() not in target.parents or not target.is_file():
                return self.send(404, "Not built yet. Press Save & preview first.", "text/plain; charset=utf-8")
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix == ".vcf":
                ctype = "text/vcard"
            return self.send(200, target.read_bytes(), ctype)
        self.send(404, {"message": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if self.headers.get("Origin", "").rstrip("/") not in ("", f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.send(403, {"message": "Only this PC can use the editor."})
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self.send(400, {"message": "Bad request."})
        with lock:
            if path == "/api/save":
                old = json.loads(PEOPLE.read_text(encoding="utf-8"))
                clean, problems = check(body, {p["slug"] for p in old["people"]})
                if problems:
                    return self.send(422, {"message": "Not saved.", "problems": problems})
                PEOPLE.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                code, out = run([sys.executable, "build.py"])
                if code != 0:
                    PEOPLE.write_text(json.dumps(old, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                    run([sys.executable, "build.py"])
                    return self.send(500, {"message": "The build failed, nothing was changed.", "problems": [out[-800:]]})
                return self.send(200, {"message": "Saved. Open each card to check it, then press Publish.",
                                       "changes": summary(old, clean)})
            if path == "/api/publish":
                code, out = run(["git", "status", "--porcelain"])
                _, ahead = run(["git", "rev-list", "--count", "@{u}..HEAD"])
                if not out.strip() and ahead.strip() in ("", "0"):
                    return self.send(200, {"message": "Nothing new to publish. The live cards are already up to date."})
                if out.strip():
                    msg = (body.get("changes") or "").strip() or "update"
                    run(["git", "add", "-A"])
                    code, out = run(["git", "commit", "-m", f"Cards: {msg[:120]}"])
                    if code != 0:
                        return self.send(500, {"message": "Could not save the change in git.", "problems": [out[-800:]]})
                code, out = run(["git", "push"])
                if code != 0:
                    return self.send(500, {"message": "Could not publish to GitHub. Check the internet, then press Publish again.",
                                           "problems": [out[-800:]]})
                return self.send(200, {"message": "Published. card.safetyplastics.com.my shows the change within about 1 minute."})
        self.send(404, {"message": "not found"})


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Name card editor is open at {url}")
    print("Keep this window open while you edit. Close it when you are done.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
