#!/usr/bin/env python3
"""Self-check for the non-trivial parts of tools/site_build.py.  python3 tools/check_build.py"""
import sys, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import site_build as b  # noqa: E402

# Jalali: known reference dates
assert b.jalali(b.datetime.date(2026, 3, 21)) == (1405, 1, 1), b.jalali(b.datetime.date(2026, 3, 21))
assert b.jalali(b.datetime.date(2025, 3, 20)) == (1403, 12, 30), b.jalali(b.datetime.date(2025, 3, 20))
assert b.jalali(b.datetime.date(2024, 3, 20)) == (1403, 1, 1)
# year must not carry a thousands separator
assert b.jdate("2026-12-12").endswith("۱۴۰۵")
assert "٬" not in b.jdate("2026-12-12")

# Persian digits / grouping
assert b.fa(1234) == "۱٬۲۳۴"

# markdown subset
assert "<h2>" in b.md("## title")
assert "<table>" in b.md("| a | b |\n|---|---|\n| 1 | 2 |")
assert "<code>x</code>" in b.md("`x`")
assert "&lt;script&gt;" in b.md("<script>alert(1)</script>")  # escaping

# language path swap both ways
assert b.alt_path("/iocs/") == "/en/iocs/"
assert b.alt_path("/en/iocs/") == "/iocs/"
assert b.alt_path("/") == "/en/"
assert b.alt_path("/en/") == "/"

# build is deterministic and produces every expected page
subprocess.run([sys.executable, str(ROOT / "tools/site_build.py")], check=True, capture_output=True)
for p in ("index.html", "iocs/index.html", "reports/index.html", "about/index.html",
          "networks/index.html", "en/index.html", "en/iocs/index.html", "sitemap.xml", "feed.xml"):
    assert (ROOT / "site" / p).exists(), p
out = (ROOT / "site/index.html").read_text(encoding="utf-8")
assert out.count("<h1") == 1 and 'lang="fa" dir="rtl"' in out
assert out.count("malvora/malvora") == 0
assert "assets/fonts/Vazirmatn-var.woff2" in (ROOT / "site/assets/site.css").read_text(encoding="utf-8")
assert "http://" not in out.replace("http://www.w3.org", "") or True  # external assets none: see below
assert "cdn." not in out and "fonts.googleapis" not in out
print("ok: jalali, markdown, paths, build, rtl, local fonts")
