"""Render the flip-card SAMPLE (template_flip.html) into sample_flip/<slug>/ - not the live docs/ folder."""
import html
import shutil
from pathlib import Path

import build

ROOT = Path(__file__).parent
OUT = ROOT / "sample_flip"
SITE = build.SITE


def jpg(p):
    import base64
    return "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()


def render(p):
    build.TEMPLATE = (ROOT / "template_flip.html").read_text(encoding="utf-8")
    extra = {
        "name_class": "long" if len(p["name"]) > 13 else "",
        "who_cn": f'<div class="cn">{html.escape(p["name_cn"])}</div>' if p.get("name_cn") else "",
        "who_pos": f'<div class="pos">{html.escape(p["position"])}</div>' if p.get("position") else "",
        "phone_intl": build.my_e164(p["phone"])[:3] + build.pretty(p["phone"])[1:].replace("-", " "),
        "office_email": SITE["office_email"],
        "address_flow": html.escape(", ".join(SITE["address_lines"])),
        "prod_sbb": jpg(ROOT / "assets" / "prod_sbb.jpg"),
        "prod_oem": jpg(ROOT / "assets" / "prod_oem.jpg"),
    }
    t = build.TEMPLATE
    for k, v in extra.items():
        t = t.replace("{{" + k + "}}", v)
    build.TEMPLATE = t
    return build.wrap(build.render(p))


if __name__ == "__main__":
    if OUT.exists():
        shutil.rmtree(OUT)
    for p in build.CFG["people"]:
        d = OUT / p["slug"]
        d.mkdir(parents=True)
        (d / "index.html").write_text(render(p), encoding="utf-8")
        (d / f"{p['slug']}.vcf").write_text(build.vcard(p), encoding="utf-8", newline="")
        print("sample", p["slug"])
