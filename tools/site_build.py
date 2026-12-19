#!/usr/bin/env python3
"""MALVORA public site generator — builds ./site/ from this repository's public data only.

  python3 tools/site_build.py

Inputs: data/stats.json, iocs/*.csv, iocs/firebase_projects.txt, reports/*.md, docs/*.md,
        detection/*, assets/*  (no internal lab directories required).
Design source: DESIGN.md (Palantir system — white canvas, ink text, one forest-green marker,
        radius <= 6px, decimal section indices, hairline-ruled tables).
"""
import csv, html, json, os, re, shutil, datetime, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site"
SITE = os.environ.get("SITE_URL", "https://malvora.webamooz.com").rstrip("/")
BASE = os.environ.get("SITE_BASE", "/")
if not BASE.endswith("/"):
    BASE += "/"
TODAY = datetime.date.today()
GH = "https://github.com/m4tinbeigi-official/malvora"
PAYPAL = "https://www.paypal.com/donate/?hosted_button_id=MALVORA"

# ------------------------------------------------------------------ helpers
def jload(p, d=None):
    try:
        return json.loads((ROOT / p).read_text(encoding="utf-8"))
    except Exception:
        return d


def fa(n):
    return f"{n:,}".translate(str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬"))


def num(n, L):
    return fa(n) if L == "fa" else f"{n:,}"


def jalali(d):
    """Gregorian -> Jalali (Borkowski algorithm)."""
    gy, gm, gd = d.year, d.month, d.day
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    jy = 979 if gy > 1600 else 0
    gy2 = gy - 1600 if gy > 1600 else gy - 621
    gy3 = gy2 + 1 if gm > 2 else gy2
    days = 365 * gy2 + (gy3 + 3) // 4 - (gy3 + 99) // 100 + (gy3 + 399) // 400 - 80 + gd + g_d_m[gm - 1]
    jy += 33 * (days // 12053); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365:
        jy += (days - 1) // 365; days = (days - 1) % 365
    jm = 1 + days // 31 if days < 186 else 7 + (days - 186) // 30
    jd = 1 + (days % 31 if days < 186 else (days - 186) % 30)
    return jy, jm, jd


JM = ["", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
JME = ["", "Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar", "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand"]


def jdate(iso, L="fa"):
    try:
        y, m, d = jalali(datetime.date.fromisoformat(iso[:10]))
    except Exception:
        return iso
    ys = str(y).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")) if L == "fa" else str(y)
    return f"{num(d, L)} {JM[m] if L == 'fa' else JME[m]} {ys}"


# ------------------------------------------------------------------ markdown (subset)
def _inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    return s


def md(text):
    """Headings, paragraphs, tables, 2-level lists, code fences, blockquotes, hr."""
    out, i = [], 0
    lines = text.replace("\r\n", "\n").split("\n")
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            buf = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(html.escape(lines[i])); i += 1
            i += 1
            out.append("<pre><code>" + "\n".join(buf) + "</code></pre>")
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", ln)
        if m:
            lvl = min(len(m.group(1)), 3)
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
            i += 1
            continue
        if re.match(r"^\s*[-*_]{3,}\s*$", ln):
            out.append("<hr>"); i += 1
            continue
        if ln.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not re.match(r"^:?-{2,}:?$", cells[0]):
                    rows.append(cells)
                i += 1
            if rows:
                head = "".join(f"<th>{_inline(c)}</th>" for c in rows[0])
                body = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
                out.append(f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
            continue
        if ln.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(_inline(lines[i].lstrip("> ").strip())); i += 1
            out.append("<blockquote><p>" + " ".join(buf) + "</p></blockquote>")
            continue
        if re.match(r"^\s*([-*]|\d+\.)\s+", ln):
            items = []
            while i < len(lines) and (re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]) or (lines[i].startswith("   ") and lines[i].strip())):
                mm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", lines[i])
                if mm:
                    items.append((len(mm.group(1)), mm.group(2)[0].isdigit(), mm.group(3)))
                elif items:
                    items[-1] = (items[-1][0], items[-1][1], items[-1][2] + " " + lines[i].strip())
                i += 1
            out.append(_list(items)); continue
        if not ln.strip():
            i += 1; continue
        buf = []
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|\s*\||\s*([-*]|\d+\.)\s|>|```)", lines[i]):
            buf.append(_inline(lines[i].strip())); i += 1
        out.append("<p>" + " ".join(buf) + "</p>")
    return "\n".join(out)


def _list(items):
    if not items:
        return ""
    tag = "ol" if items[0][1] else "ul"
    res, lvl = [f"<{tag}>"], items[0][0]
    for ind, _, txt in items:
        if ind > lvl:
            res.append(f"<{tag}>")
        elif ind < lvl:
            res.append(f"</{tag}>")
        lvl = ind
        res.append(f"<li>{_inline(txt)}</li>")
    res.append(f"</{tag}>")
    return "".join(res)


# ------------------------------------------------------------------ data
st = jload("data/stats.json", {}) or {}

def read_csv(p):
    try:
        with open(ROOT / p, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


indicators = read_csv("iocs/indicators.csv")
samples = read_csv("iocs/samples_sha256.csv")
wallets = read_csv("iocs/crypto_wallets.csv")
firebase = [x.strip() for x in (ROOT / "iocs/firebase_projects.txt").read_text(encoding="utf-8").splitlines()
            if x.strip() and not x.startswith("#")] if (ROOT / "iocs/firebase_projects.txt").exists() else []

# reports/*.md — first H1 is the title, "YYYY-MM-DD_name.md"
reports = []
for p in sorted((ROOT / "reports").glob("*.md"), reverse=True):
    raw = p.read_text(encoding="utf-8")
    title = next((l[2:].strip() for l in raw.splitlines() if l.startswith("# ")), p.stem)
    m = re.match(r"(\d{4}-\d{2}-\d{2})_(.*)", p.stem)
    reports.append({"slug": p.stem, "file": p.name, "title": title, "date": m.group(1) if m else "",
                     "raw": raw, "body": md(raw.split("\n", 1)[1] if raw.startswith("# ") else raw)})

# families table from docs/families.md
def parse_families():
    p = ROOT / "docs/families.md"
    if not p.exists():
        return []
    rows, head = [], None
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if set(cells[0]) <= set("-: "):
            continue
        if head is None:
            head = cells; continue
        rows.append(cells)
    return rows


families = parse_families()
for r in families:
    for j, c in enumerate(r):
        if j == 0:
            r[j] = re.sub(r"\*\*(.+?)\*\*", r"\1", c).strip()
        else:
            r[j] = re.sub(r"`([^`]+)`", r"\1", c).strip()
docs_method = md((ROOT / "docs/methodology.md").read_text(encoding="utf-8").split("\n", 1)[1]) if (ROOT / "docs/methodology.md").exists() else ""
docs_disc = md((ROOT / "docs/DISCLOSURE.md").read_text(encoding="utf-8").split("\n", 1)[1]) if (ROOT / "docs/DISCLOSURE.md").exists() else ""

STATUS_FA = {"up": "فعال", "down": "خاموش", "dead": "خاموش", "parked": "پارک‌شده",
             "suspended": "مسدود", "": "—"}
STATUS_EN = {"up": "live", "down": "down", "dead": "dead", "parked": "parked",
             "suspended": "suspended", "": "—"}
he = html.escape

# ------------------------------------------------------------------ strings
S = {
    "tag": ("پروژهٔ تحقیقاتی مستقل", "Independent research project"),
    "home": ("خانه", "Home"),
    "networks": ("خانواده‌ها", "Families"),
    "iocs": ("شاخص‌های آلودگی", "IOCs"),
    "reports": ("گزارش‌ها", "Reports"),
    "about": ("روش کار", "Methodology"),
    "h1": ("بدافزار موبایل فارسی‌زبان، زیر ذره‌بین", "Persian-language mobile malware, under review"),
    "lede": ("نمونه‌های ارسالی مردم و نمونه‌های جمع‌آوری‌شده از کانال‌های عمومی فروش بدافزار را ایستا و پویا تحلیل می‌کنیم، زیرساخت فرماندهی را نقشه می‌کشیم و حذف آن را پیگیری می‌کنیم.",
             "We analyse submitted and publicly sold Android samples statically and dynamically, map their command-and-control infrastructure, and follow the takedowns through."),
    "fact": ("{s} نمونه تحلیل شده؛ در {c} مورد از {r} نمونهٔ پرخطر، کانال فرماندهی تأیید شد.",
             "{s} samples analysed; a command channel was confirmed in {c} of {r} risky samples."),
    "fig1": ("نمونهٔ تحلیل‌شده", "Samples analysed"),
    "fig2": ("کانال فرماندهی تأییدشده", "Confirmed command channels"),
    "fig3": ("زیرساخت رصدشده", "Infrastructure tracked"),
    "fig4": ("زیرساخت خاموش‌شده", "Infrastructure taken down"),
    "s1": ("وضعیت", "Status"),
    "s2": ("تازه‌ترین گزارش‌ها", "Latest reports"),
    "s3": ("خانواده‌های تحت رصد", "Tracked families"),
    "s4": ("دادهٔ خام", "Raw data"),
    "s5": ("صادرکردن داده", "Take the data"),
    "read": ("خواندن گزارش", "Read report"),
    "all_reports": ("همهٔ گزارش‌ها", "All reports"),
    "all_networks": ("همهٔ خانواده‌ها", "All families"),
    "all_iocs": ("جدول کامل شاخص‌ها", "Full indicator table"),
    "fam_cols": ("تخصص|طعمهٔ رایج|درآمدزایی|یادداشت فنی", "Speciality|Typical lures|Monetisation|Technical notes"),
    "ioc_intro": ("هر شاخص پس از ثبت درخواست حذف منتشر می‌شود. دامنه‌ها و هش‌ها برای مسدودسازی در شبکه و آنتی‌ویروس قابل استفاده‌اند؛ هیچ دادهٔ قربانی در این جدول نیست.",
                  "An indicator is published after its takedown request is filed. Domains and hashes are safe to block on the network and in antivirus; no victim data is in this table."),
    "filter": ("جست‌وجو در شاخص‌ها، خانواده یا نقش", "Search indicator, family or role"),
    "f_family": ("همهٔ خانواده‌ها", "All families"),
    "col_ind": ("شاخص|نوع|خانواده|نقش|نخستین مشاهده|وضعیت|گزارش‌شده", "Indicator|Type|Family|Role|First seen|Status|Reported"),
    "yes": ("بله", "yes"),
    "hashes": ("هش نمونه‌ها (SHA-256)", "Sample hashes (SHA-256)"),
    "wallets": ("کیف‌های رمزارز فروشندگان", "Seller crypto wallets"),
    "firebase": ("پروژه‌های Firebase", "Firebase projects"),
    "col_hash": ("هش|خانواده|بسته|برچسب", "Hash|Family|Package|Label"),
    "col_wallet": ("آدرس|زنجیره|نقش|خوشه", "Address|Chain|Role|Cluster"),
    "method": ("روش کار", "Methodology"),
    "disclosure": ("سیاست انتشار", "Disclosure policy"),
    "cite": ("استناد", "Cite"),
    "cite_text": ("اگر از این داده در گزارش یا محصول دفاعی استفاده می‌کنید، به MALVORA (وب‌آموز) ارجاع دهید؛ داده تحت مجوز CC BY 4.0 است.",
                  "If you use this data in a report or a defensive product, credit MALVORA (Webamooz); the data is CC BY 4.0."),
    "counts": ("{n} ردیف", "{n} rows"),
    "showing": ("{a} از {b} ردیف", "{a} of {b} rows"),
}
T = lambda k, L: S[k][0 if L == "fa" else 1]

# ------------------------------------------------------------------ design tokens
CSS = r"""
@font-face{font-family:"Vazirmatn";src:url("/assets/fonts/Vazirmatn-var.woff2") format("woff2-variations");font-weight:100 900;font-display:swap;font-style:normal}
:root{
  --canvas:#ffffff; --canvas-soft:#f7f7f7; --ink:#1e2124; --ink-soft:#1e1f2b;
  --graphite:#767676; --silver:#aaaaaa; --hairline:#e4e4e4; --hairline-strong:#aaaaaa;
  --accent:#2b5945; --error:#ff4136;
  --r-xs:2px; --r-sm:4px; --r-md:6px;
  --pad:20px; --sec:72px; --sec-lg:105px;
  --max:1440px;
  --font:"Vazirmatn","Inter",system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif;
}
@media (prefers-color-scheme:dark){
  :root{--canvas:#1e2124;--canvas-soft:#24272b;--ink:#f2f2f2;--ink-soft:#e6e6e6;--graphite:#a0a4a8;
        --silver:#8a8e92;--hairline:#33373b;--hairline-strong:#5a5e63;--accent:#6fbf93;--error:#ff5a50}
}
*{box-sizing:border-box}
html{ -webkit-text-size-adjust:100% }
body{margin:0;background:var(--canvas);color:var(--ink);font-family:var(--font);
     font-size:16px;line-height:1.7;font-weight:400;letter-spacing:0;text-align:start}
img{max-width:100%;height:auto;display:block}
a{color:inherit;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px;
  text-decoration-color:var(--hairline-strong)}
a:hover{text-decoration-color:currentColor}
:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
button{font:inherit;color:inherit;background:none;border:0;cursor:pointer}
code,pre,.mono{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:13px;font-variant-numeric:tabular-nums}
code{background:var(--canvas-soft);padding:1px 5px;border-radius:var(--r-xs);direction:ltr;unicode-bidi:embed}
pre{background:var(--canvas-soft);padding:16px;overflow-x:auto;border-radius:var(--r-xs);direction:ltr;text-align:start}
.wrap{max-width:var(--max);margin:0 auto;padding:0 var(--pad)}
.skip{position:absolute;inset-inline-start:-9999px;top:8px;background:var(--ink);color:var(--canvas);padding:10px 14px;z-index:60;border-radius:var(--r-sm)}
.skip:focus{inset-inline-start:var(--pad)}
h1,h2,h3,h4{margin:0;font-weight:400;line-height:1.08;letter-spacing:-.02em;text-wrap:balance}
p{margin:0 0 1em}
p:last-child{margin-bottom:0}
.lede{font-size:19px;line-height:1.55;color:var(--graphite);max-width:62ch}
.num{font-variant-numeric:tabular-nums}
.ltr{direction:ltr;unicode-bidi:embed;display:inline-block}

/* header */
.top{position:sticky;top:0;z-index:40;background:var(--canvas);border-bottom:1px solid var(--hairline)}
.top .wrap{display:flex;align-items:center;gap:28px;height:64px}
.logo{display:flex;align-items:center;gap:10px;text-decoration:none;min-height:44px}
.logo img{width:28px;height:28px}
.logo b{font-size:15px;font-weight:700;letter-spacing:.06em}
nav.main{margin-inline-start:auto}
nav.main ul{display:flex;gap:18px;list-style:none;margin:0;padding:0;align-items:center}
nav.main a{padding:11px 2px;min-height:44px;min-width:44px;display:inline-flex;align-items:center;font-size:14px;text-decoration:none;color:var(--graphite)}
nav.main a:hover{color:var(--ink)}
nav.main a[aria-current] {color:var(--ink);box-shadow:inset 0 -1px 0 var(--accent)}
.lang{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;font-size:13px;text-decoration:none;color:var(--graphite);border:1px solid var(--hairline);
      border-radius:var(--r-sm);padding:5px 9px;text-underline-offset:0;text-decoration:none}
.lang:hover{color:var(--ink);border-color:var(--hairline-strong)}
.menu-btn{display:none}

/* hero */
.hero{padding-block:clamp(56px,9vw,105px) 0;display:grid;grid-template-columns:minmax(0,1.5fr) minmax(280px,360px);
      gap:clamp(32px,5vw,80px);align-items:end}
.hc-panel{border-top:1px solid var(--ink);padding-top:14px;font-size:13px;margin-bottom:6px}
.hc-h{margin:0 0 12px;font-size:12.5px;color:var(--graphite)}
.hc{display:grid;grid-template-columns:minmax(0,1fr) 76px 44px;gap:10px;align-items:center;padding:7px 0;
    border-bottom:1px solid var(--hairline)}
.hc-l{color:var(--graphite)}
.hc-b{display:block;height:4px;background:var(--canvas-soft);border-radius:1px;overflow:hidden}
.hc-b i{display:block;height:100%;background:var(--accent)}
.hc-n{text-align:end;font-variant-numeric:tabular-nums}
.hero h1{font-size:clamp(38px,6.2vw,80px);line-height:.97;letter-spacing:-.035em;max-width:24ch;
         color:var(--silver);font-weight:400}
.hero h1 strong{color:var(--ink);font-weight:400}
.hero .lede{margin-top:28px}
.figs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-top:1px solid var(--hairline-strong);
      margin-top:clamp(40px,6vw,72px)}
.fig{padding:22px 20px 0;border-inline-start:1px solid var(--hairline)}
.fig:first-child{border-inline-start:0;padding-inline-start:0}
.fig b{display:block;font-size:clamp(30px,3.6vw,48px);font-weight:400;line-height:1;letter-spacing:-.03em}
.fig span{display:block;margin-top:10px;font-size:13px;color:var(--graphite)}

/* sections */
.sec{padding-block:var(--sec)}
.sec-lg{padding-block:var(--sec-lg)}
.sec-head{display:flex;align-items:baseline;gap:14px;border-top:1px solid var(--ink);padding-top:14px;
          margin-bottom:36px}
.sec-head .idx{font-size:13px;color:var(--graphite);font-variant-numeric:tabular-nums}
.sec-head h2,.sec-head .ph{font-size:clamp(22px,2.2vw,32px);letter-spacing:-.02em;margin:0}
.sec-head .more{margin-inline-start:auto;font-size:14px;display:inline-flex;align-items:center;min-height:44px;align-self:center}
.split{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:clamp(32px,5vw,72px)}

/* feed rows (reports) */
.feed{list-style:none;margin:0;padding:0}
.feed li{border-top:1px solid var(--hairline)}
.feed a{display:grid;grid-template-columns:92px minmax(0,1fr);gap:20px;padding:20px 0;text-decoration:none;align-items:baseline}
.feed time{font-size:13px;color:var(--graphite);font-variant-numeric:tabular-nums}
.feed h3{font-size:20px;line-height:1.3;letter-spacing:-.01em}
.feed a:hover h3{text-decoration:underline;text-underline-offset:4px}

/* tables */
.tw{overflow-x:auto;border-top:1px solid var(--ink);margin-top:8px}
table{width:100%;border-collapse:collapse;font-size:14px;min-width:640px}
th{text-align:start;font-weight:400;font-size:12px;color:var(--graphite);padding:12px 14px 10px;
   border-bottom:1px solid var(--hairline-strong);white-space:nowrap}
td{padding:13px 14px;border-bottom:1px solid var(--hairline);vertical-align:top}
tbody tr:hover{background:var(--canvas-soft)}
td.mono,.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;direction:ltr;text-align:start;
              word-break:break-all}
td .fam{white-space:nowrap}
.dot{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--silver);
     margin-inline-end:7px;vertical-align:1px}
.dot.ok{background:var(--accent)}
.tag{display:inline-block;font-size:12px;color:var(--graphite);border:1px solid var(--hairline);
     border-radius:999px;padding:2px 9px}

/* filters */
.filters{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:20px}
.filters label{font-size:13px;color:var(--graphite);display:flex;flex-direction:column;gap:6px}
input[type=search],select{font:inherit;font-size:14px;color:var(--ink);background:var(--canvas);
  border:1px solid var(--hairline-strong);border-radius:var(--r-sm);padding:9px 12px;min-height:44px;min-width:190px}
input[type=search]{direction:rtl;min-width:240px}
html[lang=en] input[type=search]{direction:ltr}
td.hide{display:none}
.empty{padding:28px 0;color:var(--graphite);font-size:14px}

/* prose */
.prose{max-width:76ch}
.prose h2{font-size:clamp(22px,2.4vw,30px);margin:1.9em 0 .5em;letter-spacing:-.02em}
.prose h3{font-size:19px;margin:1.6em 0 .4em}
.prose ul,.prose ol{padding-inline-start:1.3em;margin:0 0 1em}
.prose li{margin:.35em 0}
.prose blockquote{margin:1.4em 0;padding-inline-start:18px;border-inline-start:2px solid var(--accent);color:var(--graphite)}
.prose hr{border:0;border-top:1px solid var(--hairline);margin:2em 0}

/* empty-state note */
.note{border-top:1px solid var(--hairline);padding-top:18px;font-size:14px;color:var(--graphite);max-width:70ch}

/* buttons */
.actions{display:flex;flex-wrap:wrap;gap:12px;margin-top:26px}
.btn{display:inline-flex;align-items:center;min-height:44px;padding:0 18px;border-radius:var(--r-sm);
     font-size:15px;text-decoration:none;border:1px solid var(--ink);background:var(--ink);color:var(--canvas)}
.btn:hover{background:transparent;color:var(--ink)}
.btn.ghost{background:transparent;color:var(--ink);border-color:var(--hairline-strong)}
.btn.ghost:hover{border-color:var(--ink)}

/* footer */
footer{border-top:1px solid var(--hairline);margin-top:clamp(56px,8vw,105px);padding-block:56px 40px;font-size:13.5px;color:var(--graphite)}
footer .cols{display:grid;grid-template-columns:1.4fr repeat(2,minmax(0,1fr));gap:32px;margin-bottom:36px}
footer .fh{font-size:12px;color:var(--ink);margin-bottom:12px;letter-spacing:.02em}
footer ul{list-style:none;margin:0;padding:0}
footer li{margin-bottom:2px}
footer li a{display:inline-flex;align-items:center;min-height:44px}
footer a{color:var(--graphite)}
footer a:hover{color:var(--ink)}
.partners{display:flex;flex-wrap:wrap;gap:22px;align-items:center;padding-top:24px;border-top:1px solid var(--hairline)}
.partners a{text-decoration:none;color:var(--graphite);font-size:13px;display:inline-flex;align-items:center;min-height:44px}

@media (max-width:900px){
  .hero{grid-template-columns:1fr}
  .hc-panel{margin-top:8px}
  .split{grid-template-columns:1fr}
  .figs{grid-template-columns:repeat(2,minmax(0,1fr))}
  .fig{padding-inline:0;border-inline-start:0;border-top:1px solid var(--hairline);padding-top:18px;margin-top:18px}
  .fig:nth-child(-n+2){border-top:0;margin-top:0;padding-top:4px}
  footer .cols{grid-template-columns:1fr 1fr}
}
@media (max-width:720px){
  :root{--pad:18px;--sec:48px;--sec-lg:60px}
  .top .wrap{height:56px;gap:12px}
  nav.main{position:absolute;inset-inline:0;top:56px;background:var(--canvas);border-bottom:1px solid var(--hairline);
           display:none;padding:8px var(--pad) 16px}
  nav.main.open{display:block}
  nav.main ul{flex-direction:column;align-items:stretch;gap:0}
  nav.main li{border-bottom:1px solid var(--hairline)}
  nav.main a{display:block;padding:15px 0;font-size:16px}
  .menu-btn{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;
            margin-inline-start:auto;border:1px solid var(--hairline);border-radius:var(--r-sm)}
  .menu-btn + .lang{margin-inline-start:0}
  .feed a{grid-template-columns:1fr;gap:6px}
  .figs{grid-template-columns:1fr}
  .fig{border-inline-start:0;border-top:1px solid var(--hairline);padding-top:18px;margin-top:18px}
  .fig:first-child{border-top:0;margin-top:0}
  footer .cols{grid-template-columns:1fr}
}
@media (prefers-reduced-motion:no-preference){
  .hero h1{animation:rise .5s cubic-bezier(.2,.7,.2,1) both}
  @keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
}
"""
JS = r"""(function(){
  var d=document,m=d.querySelector('.menu-btn'),n=m&&m.closest('.top').querySelector('nav.main');
  if(m&&n){m.addEventListener('click',function(){var o=n.classList.toggle('open');m.setAttribute('aria-expanded',o)});}
  var f=d.getElementById('q'),s=d.getElementById('fam'),t=d.getElementById('rows'),c=d.getElementById('cnt');
  function run(){
    if(!t)return;var q=(f&&f.value||'').trim().toLowerCase(),fam=s&&s.value||'',n=0;
    [].forEach.call(t.rows,function(r){
      var ok=(!q||r.textContent.toLowerCase().indexOf(q)>-1)&&(!fam||r.getAttribute('data-f')===fam);
      r.style.display=ok?'':'none';if(ok)n++;
    });
    if(c)c.textContent=c.getAttribute('data-rows').replace('{a}',n.toLocaleString('fa-IR')).replace('{b}',t.rows.length.toLocaleString('fa-IR'));
  }
  if(f)f.addEventListener('input',run);if(s)s.addEventListener('change',run);
})();"""


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def av(name):
    try:
        return hashlib.md5((OUT / "assets" / name).read_bytes()).hexdigest()[:8]
    except Exception:
        return "1"


def alt_path(path):
    return path[3:] if path.startswith("/en/") else ("/en" + path if path != "/404.html" else "/en/404.html")


NAV = {"fa": [("/", T("home", "fa")), ("/networks/", T("networks", "fa")), ("/iocs/", T("iocs", "fa")),
              ("/reports/", T("reports", "fa")), ("/about/", T("about", "fa"))],
       "en": [("/en/", T("home", "en")), ("/en/networks/", T("networks", "en")), ("/en/iocs/", T("iocs", "en")),
              ("/en/reports/", T("reports", "en")), ("/en/about/", T("about", "en"))]}

LANG_JS = r"""(function(){var BASE='__BASE__';try{var L=document.documentElement.lang,alt=document.querySelector('a.lang'),saved=null;
try{saved=localStorage.getItem('malvora_lang')}catch(e){}
var root=(location.pathname===BASE||location.pathname===BASE+'en/');
if(saved){if(saved!==L&&alt&&root)location.replace(alt.getAttribute('href'));return}
if(root&&!sessionStorage.getItem('malvora_autolang')){sessionStorage.setItem('malvora_autolang','1');
var first=String((navigator.languages&&navigator.languages[0])||navigator.language||'').toLowerCase();
var want=!first?'fa':(first.indexOf('fa')===0?'fa':'en');if(want!==L&&alt)location.replace(alt.getAttribute('href'))}}catch(e){}})();"""


def page(path, title, desc, body, active="/", L="fa", ld=None):
    U = SITE + BASE
    url, alt = U + path.lstrip("/"), U + alt_path(path).lstrip("/")
    nav_items = "".join(
        f'<li><a href="{h}"{" aria-current=\"page\"" if h == active else ""}>{he(t)}</a></li>' for h, t in NAV[L])
    toggle = (f'<a class="lang" href="{alt_path(active)}" hreflang="{"en" if L == "fa" else "fa"}" '
              f'data-setlang="{"en" if L == "fa" else "fa"}">{"EN" if L == "fa" else "فا"}</a>')
    foot = (
        f'<p>MALVORA یک پروژهٔ تحقیقاتی مستقل از <a href="https://webamooz.com" rel="noopener">وب‌آموز</a> است. '
        f'درخواست‌های حذف با <a href="https://scamminder.com" rel="noopener">ScamMinder</a> ثبت می‌شوند. '
        f'هیچ دادهٔ شخصی قربانیان منتشر نمی‌شود.</p>'
        if L == "fa" else
        f'<p>MALVORA is an independent research project by <a href="https://webamooz.com" rel="noopener">Webamooz</a>. '
        f'Takedown requests are filed with <a href="https://scamminder.com" rel="noopener">ScamMinder</a>. '
        f'No victim data is published here.</p>')
    if L == "fa":
        fcols = (
            f'<div><p class="fh">داده و ابزار</p><ul>'
            f'<li><a href="/data/stats.json">آمار خام (JSON)</a></li>'
            f'<li><a href="/iocs/">شاخص‌های آلودگی</a></li>'
            f'<li><a href="{GH}" rel="noopener">مخزن GitHub: قواعد YARA و Suricata</a></li>'
            f'<li><a href="/feed.xml">خوراک RSS</a></li></ul></div>'
            f'<div><p class="fh">پروژه</p><ul>'
            f'<li><a href="/about/">روش کار</a></li>'
            f'<li><a href="/reports/">گزارش‌ها</a></li>'
            f'<li><a href="{alt_path(path)}" data-setlang="en">English</a></li></ul></div>')
        datestr = jdate(TODAY.isoformat(), L)
        last = f'آخرین به‌روزرسانی داده: {datestr}'
    else:
        fcols = (
            f'<div><p class="fh">Data &amp; tooling</p><ul>'
            f'<li><a href="/data/stats.json">Raw statistics (JSON)</a></li>'
            f'<li><a href="/en/iocs/">Indicators</a></li>'
            f'<li><a href="{GH}" rel="noopener">GitHub: YARA &amp; Suricata rules</a></li>'
            f'<li><a href="/feed.xml">RSS feed</a></li></ul></div>'
            f'<div><p class="fh">Project</p><ul>'
            f'<li><a href="/en/about/">Methodology</a></li>'
            f'<li><a href="/en/reports/">Reports</a></li>'
            f'<li><a href="{alt_path(path)}" data-setlang="fa">فارسی</a></li></ul></div>')
        last = f"Data last updated {TODAY.isoformat()}"
    ldjson = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>' if ld else ""
    cssv = hashlib.md5(CSS.encode()).hexdigest()[:8]
    jsv = hashlib.md5(JS.encode()).hexdigest()[:8]
    return f"""<!DOCTYPE html>
<html lang="{L}" dir="{'rtl' if L == 'fa' else 'ltr'}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{he(title)}</title>
<meta name="description" content="{he(desc)}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="fa" href="{url if L == 'fa' else alt}"><link rel="alternate" hreflang="en" href="{url if L == 'en' else alt}"><link rel="alternate" hreflang="x-default" href="{url if L == 'fa' else alt}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#1e2124" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="website"><meta property="og:site_name" content="MALVORA"><meta property="og:locale" content="{'fa_IR' if L == 'fa' else 'en_US'}"><meta property="og:locale:alternate" content="{'en_US' if L == 'fa' else 'fa_IR'}">
<meta property="og:title" content="{he(title)}"><meta property="og:description" content="{he(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{U}assets/og.png">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{he(title)}"><meta name="twitter:description" content="{he(desc)}"><meta name="twitter:image" content="{U}assets/og.png">
<link rel="icon" href="/assets/icon-32.png" sizes="32x32" type="image/png"><link rel="apple-touch-icon" href="/assets/icon-180.png">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="alternate" type="application/rss+xml" title="MALVORA reports" href="/feed.xml">
<link rel="preload" href="/assets/fonts/Vazirmatn-var.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/site.css?v={cssv}">
<script>{LANG_JS}</script>
{ldjson}
</head>
<body>
<a class="skip" href="#main">{'رفتن به محتوا' if L == 'fa' else 'Skip to content'}</a>
<header class="top"><div class="wrap">
<a class="logo" href="{'/' if L == 'fa' else '/en/'}" aria-label="MALVORA"><img src="/assets/mark.png?v={av('mark.png')}" alt="" width="28" height="28"><b>MALVORA</b></a>
<button class="menu-btn" aria-expanded="false" aria-label="{'منو' if L == 'fa' else 'Menu'}"><svg width="18" height="14" viewBox="0 0 18 14" aria-hidden="true"><path d="M0 1h18M0 7h18M0 13h18" stroke="currentColor" stroke-width="1.6"/></svg></button>
<nav class="main" aria-label="{'منوی اصلی' if L == 'fa' else 'Main'}"><ul>{nav_items}<li>{toggle}</li></ul></nav>
</div></header>
<main id="main" class="wrap">
{body}
</main>
<footer><div class="wrap">
<div class="cols"><div>{foot}</div>{fcols}</div>
<div class="partners">
<a href="https://webamooz.com" rel="noopener">Webamooz</a>
<a href="https://scamminder.com" rel="noopener">ScamMinder</a>
<span>{last}</span>
</div>
</div></footer>
<script src="/assets/site.js?v={jsv}" defer></script>
</body></html>"""


# ------------------------------------------------------------------ blocks
def sec_head(idx, title, more=None, more_href=None, L="fa", level=2):
    m = f'<a class="more" href="{more_href}">{he(more)}</a>' if more else ""
    t = f"h{level}"
    return (f'<div class="sec-head"><span class="idx">{idx}</span><{t} class="ph">{he(title)}</{t}>{m}</div>')


def fig_figures(L):
    figs = [(st.get("samples", 0), T("fig1", L)), (st.get("risky_with_c2", 0), T("fig2", L)),
            (st.get("infra_total", 0), T("fig3", L)), (st.get("takedown_down", 0), T("fig4", L))]
    return '<div class="figs">' + "".join(
        f'<div class="fig"><b class="num">{num(v, L)}</b><span>{he(lbl)}</span></div>' for v, lbl in figs) + "</div>"


def report_feed(items, L, limit=None):
    rows = []
    for r in items[:limit]:
        rows.append(f'<li><a href="{rpath(r, L)}"><time datetime="{r["date"]}">{jdate(r["date"], L) if L == "fa" else r["date"]}</time>'
                    f'<h3>{he(r["title"])}</h3></a></li>')
    return '<ul class="feed">' + "".join(rows) + "</ul>"


def rpath(r, L):
    return f"/{'en/' if L == 'en' else ''}reports/{r['slug']}/"


def families_table(L, limit=None):
    cols = T("fam_cols", L).split("|")
    rows = families[:limit] if limit else families
    if not rows:
        return ""
    head = "".join(f"<th>{he(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(
        f'<td{" class=\"mono\"" if False else ""}>{he(c)}</td>' for c in r) + "</tr>" for r in rows)
    return f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def ioc_table(L):
    cols = T("col_ind", L).split("|")
    head = "".join(f"<th>{he(c)}</th>" for c in cols)
    stat = STATUS_FA if L == "fa" else STATUS_EN
    body = []
    for r in indicators:
        s = (r.get("last_check") or "").strip().lower()
        cls = "dot ok" if s in ("suspended", "dead", "down", "parked") else "dot"
        body.append(
            f'<tr data-f="{he(r.get("family") or "unattributed")}">'
            f'<td class="mono">{he(r.get("indicator") or "")}</td>'
            f'<td>{he(r.get("type") or "")}</td>'
            f'<td class="fam"><span class="{cls}"></span>{he(r.get("family") or "unattributed")}</td>'
            f'<td>{he(r.get("role") or "")}</td>'
            f'<td class="num">{he(r.get("first_seen") or "")}</td>'
            f'<td>{he(stat.get(s, s))}</td>'
            f'<td>{"✓" if (r.get("reported") or "").strip() in ("yes", "true", "1") else "—"}</td></tr>')
    fams = sorted({(r.get("family") or "unattributed") for r in indicators})
    opts = "".join(f'<option value="{he(f)}">{he(f)}</option>' for f in fams)
    cnt_tpl = T("showing", L).replace("{a}", "{a}").replace("{b}", "{b}")
    return f"""<div class="filters">
<label>{he(T("filter", L))}<input id="q" type="search" autocomplete="off" spellcheck="false"></label>
<label>{he(T("f_family", L))}<select id="fam"><option value="">{he(T("f_family", L))}</option>{opts}</select></label>
</div>
<div class="tw"><table id="rows"><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>
<p class="note" id="cnt" data-rows="{he(cnt_tpl)}">{he(cnt_tpl.replace('{a}', num(len(indicators), L)).replace('{b}', num(len(indicators), L)))}</p>"""


def hash_table(L):
    cols = T("col_hash", L).split("|")
    head = "".join(f"<th>{he(c)}</th>" for c in cols)
    body = "".join(
        f'<tr><td class="mono">{he(r.get("sha256") or "")}</td><td>{he(r.get("family") or "")}</td>'
        f'<td class="mono">{he(r.get("package") or "")}</td><td>{he(r.get("app_label") or r.get("label") or "")}</td></tr>'
        for r in samples)
    return f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def wallet_table(L):
    cols = T("col_wallet", L).split("|")
    head = "".join(f"<th>{he(c)}</th>" for c in cols)
    body = "".join(
        f'<tr><td class="mono">{he(r.get("address") or "")}</td><td>{he(r.get("chain") or "")}</td>'
        f'<td>{he(r.get("role") or "")}</td><td>{he(r.get("cluster") or "")}</td></tr>' for r in wallets)
    return f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


# ------------------------------------------------------------------ pages
STATUS_LABEL = {"UP": ("روشن", "up"), "DOWN": ("خاموش", "down"), "DEAD": ("از بین رفته", "dead"),
                "PARKED": ("پارک‌شده", "parked"), "SUSPENDED": ("مسدود", "suspended"),
                "CONTENT_REMOVED": ("محتوا حذف شد", "content removed"), "ORIGIN_DOWN": ("سرور مبدأ خاموش", "origin down")}


def hostcheck_panel(L):
    hc = st.get("hostcheck") or {}
    rows = [(k, v) for k, v in sorted(hc.items(), key=lambda kv: -kv[1]) if k in STATUS_LABEL]
    if not rows:
        return ""
    tot = sum(v for _, v in rows) or 1
    body = "".join(
        f'<div class="hc"><span class="hc-l">{he(STATUS_LABEL[k][0 if L == "fa" else 1])}</span>'
        f'<span class="hc-b"><i style="width:{max(2, round(100 * v / tot))}%"></i></span>'
        f'<span class="hc-n num">{num(v, L)}</span></div>' for k, v in rows)
    cols = ("وضعیت {n} میزبان پس از درخواست حذف" if L == "fa" else "State of {n} hosts after takedown".replace("{n}", "{n}"))
    head = cols.replace("{n}", num(tot, L))
    return f'<aside class="hc-panel"><p class="hc-h">{he(head)}</p>{body}</aside>'


def hero(L):
    fact = T("fact", L).format(
        s=num(st.get("samples", 0), L), c=num(st.get("risky_with_c2", 0), L), r=num(st.get("risky", 0), L))
    h1a, h1b = (("بدافزار موبایل فارسی‌زبان،", "زیر ذره‌بین") if L == "fa"
                else ("Persian-language mobile malware,", "under review"))
    return f"""<section class="hero">
<div class="hero-main">
<h1>{he(h1a)} <strong>{he(h1b)}</strong></h1>
<p class="lede" style="margin-top:28px">{he(T('lede', L))}</p>
<p class="note" style="margin-top:22px">{he(fact)}</p>
</div>
{hostcheck_panel(L)}
</section>{fig_figures(L)}"""


def home(L):
    latest = reports[:3]
    return hero(L) + f"""
<section class="sec" aria-labelledby="s-reports">
{sec_head('/0.1', T('s2', L), T('all_reports', L), f"{'/en' if L == 'en' else ''}/reports/")}
{report_feed(latest, L)}
</section>
<section class="sec" aria-labelledby="s-fam">
{sec_head('/0.2', T('s3', L), T('all_networks', L), f"{'/en' if L == 'en' else ''}/networks/")}
{families_table(L, 4)}
</section>
<section class="sec" aria-labelledby="s-data">
{sec_head('/0.3', T('s4', L), T('all_iocs', L), f"{'/en' if L == 'en' else ''}/iocs/")}
<div class="split">
<div><p class="lede">{he(T('ioc_intro', L))}</p>
<div class="actions">
<a class="btn" href="/data/stats.json">stats.json</a>
<a class="btn ghost" href="{GH}" rel="noopener">GitHub</a>
</div></div>
<div><p class="note">{he(T('cite_text', L))}</p></div>
</div>
</section>"""


def networks(L):
    cols = T("fam_cols", L).split("|")
    head = "".join(f"<th>{he(c)}</th>" for c in cols)
    rows = "".join("<tr>" + "".join(f"<td>{he(c)}</td>" for c in r) + "</tr>" for r in families)
    return f"""<section class="sec-lg">
{sec_head('/1.0', T('s3', L), level=1)}
<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>
</section>"""


def iocs(L):
    return f"""<section class="sec-lg">
{sec_head('/2.0', T('iocs', L), level=1)}
<p class="lede" style="margin-bottom:28px">{he(T('ioc_intro', L))}</p>
{ioc_table(L)}
</section>
<section class="sec">
{sec_head('/2.1', T('hashes', L))}
{hash_table(L)}
</section>
<section class="sec">
{sec_head('/2.2', T('wallets', L))}
{wallet_table(L)}
</section>
<section class="sec">
{sec_head('/2.3', T('firebase', L))}
<div class="tw"><table><thead><tr><th>project</th></tr></thead><tbody>
{''.join(f'<tr><td class="mono">{he(x)}</td></tr>' for x in firebase)}
</tbody></table></div>
</section>"""


def reports_page(L):
    return f"""<section class="sec-lg">
{sec_head('/3.0', T('reports', L), level=1)}
{report_feed(reports, L)}
</section>"""


def report_page(r, L):
    return f"""<article class="sec-lg">
<p class="note" style="border:0;padding:0;margin-bottom:8px"><time datetime="{r['date']}">{jdate(r['date'], L) if L == 'fa' else r['date']}</time></p>
<h1 style="color:var(--ink);font-size:clamp(28px,3.6vw,50px);letter-spacing:-.025em;max-width:30ch">{he(r['title'])}</h1>
<div class="prose" style="margin-top:36px">{r['body']}</div>
</article>"""


def about(L):
    return f"""<section class="sec-lg">
{sec_head('/4.0', T('method', L), level=1)}
<div class="prose">{docs_method}</div>
</section>
<section class="sec">
{sec_head('/4.1', T('disclosure', L))}
<div class="prose">{docs_disc}</div>
</section>"""


def ld_org(L):
    return {"@context": "https://schema.org", "@type": "ResearchProject", "name": "MALVORA",
            "url": SITE + BASE if L == "fa" else SITE + BASE + "en/", "logo": SITE + BASE + "assets/malvora-logo.png",
            "image": SITE + BASE + "assets/og.png",
            "parentOrganization": {"@type": "Organization", "name": "Webamooz", "url": "https://webamooz.com"},
            "inLanguage": L,
            "description": "رصد و تحلیل بدافزارهای موبایلی فارسی‌زبان و حذف زیرساخت آن‌ها" if L == "fa"
            else "Tracking Persian-language mobile malware and taking down its infrastructure"}


# ------------------------------------------------------------------ build
def write(path, text):
    p = OUT / path.lstrip("/")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    # static assets
    (OUT / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "assets").glob("*"):
        if f.is_file():
            shutil.copy2(f, OUT / "assets" / f.name)
    for f in (ROOT / "assets" / "fonts").glob("*"):
        shutil.copy2(f, OUT / "assets" / "fonts" / f.name)
    (OUT / "assets" / "site.css").write_text(CSS, encoding="utf-8")
    (OUT / "assets" / "site.js").write_text(JS, encoding="utf-8")
    (OUT / "data").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "data" / "stats.json", OUT / "data" / "stats.json")

    # pages (fa + en)
    for L in ("fa", "en"):
        pre = "" if L == "fa" else "/en"
        home_t = ("MALVORA: بدافزار موبایل فارسی‌زبان" if L == "fa" else "MALVORA: Persian-language mobile malware")
        desc = T("lede", L)[:158]
        write(f"{pre}/index.html", page(f"{pre}/", home_t, desc, home(L), f"{pre}/", L, ld_org(L)))
        write(f"{pre}/networks/index.html", page(f"{pre}/networks/", f"{T('s3', L)} | MALVORA", desc, networks(L), f"{pre}/networks/", L))
        write(f"{pre}/iocs/index.html", page(f"{pre}/iocs/", f"{T('iocs', L)} | MALVORA", desc, iocs(L), f"{pre}/iocs/", L))
        write(f"{pre}/reports/index.html", page(f"{pre}/reports/", f"{T('reports', L)} | MALVORA", desc, reports_page(L), f"{pre}/reports/", L))
        write(f"{pre}/about/index.html", page(f"{pre}/about/", f"{T('method', L)} | MALVORA", desc, about(L), f"{pre}/about/", L))
        for r in reports:
            write(f"{pre}/reports/{r['slug']}/index.html",
                  page(f"{pre}/reports/{r['slug']}/", f"{r['title']} | MALVORA", r["title"], report_page(r, L), f"{pre}/reports/", L))

    # sitemap, robots, rss, manifest
    U = SITE + BASE
    urls = [(f"{U}", "1.0"), (f"{U}en/", "0.9")]
    for L in ("fa", "en"):
        pre = "" if L == "fa" else "/en"
        for s in ("networks/", "iocs/", "reports/", "about/"):
            urls.append((U + (pre.lstrip("/") + "/" if pre else "") + s, "0.7"))
        for r in reports:
            urls.append((U + (pre.lstrip("/") + "/" if pre else "") + f"reports/{r['slug']}/", "0.6"))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, pr in urls:
        sm.append(f"<url><loc>{u}</loc><lastmod>{TODAY.isoformat()}</lastmod><priority>{pr}</priority></url>")
    sm.append("</urlset>")
    write("/sitemap.xml", "\n".join(sm))
    write("/robots.txt", f"User-agent: *\nAllow: /\nSitemap: {U}sitemap.xml\n")

    items = "".join(
        f"<item><title>{he(r['title'])}</title><link>{U}reports/{r['slug']}/</link>"
        f"<guid>{U}reports/{r['slug']}/</guid><pubDate>{r['date']}T00:00:00Z</pubDate>"
        f"<description>{he(r['title'])}</description></item>" for r in reports)
    write("/feed.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
                       f"<title>MALVORA reports</title><link>{U}</link>"
                       f"<description>Persian-language mobile malware research</description>{items}</channel></rss>")
    write("/manifest.webmanifest", json.dumps({
        "name": "MALVORA", "short_name": "MALVORA", "start_url": BASE, "display": "standalone",
        "background_color": "#ffffff", "theme_color": "#1e2124",
        "icons": [{"src": BASE + "assets/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": BASE + "assets/icon-512.png", "sizes": "512x512", "type": "image/png"}],
        "lang": "fa", "dir": "rtl"}, ensure_ascii=False))
    if BASE != "/":
        css = (OUT / "assets" / "site.css").read_text(encoding="utf-8").replace('url("/', f'url("{BASE}')
        (OUT / "assets" / "site.css").write_text(css, encoding="utf-8")
        for f in OUT.rglob("*.html"):
            t = f.read_text(encoding="utf-8")
            t = t.replace('href="/', f'href="{BASE}').replace('src="/', f'src="{BASE}')
            t = t.replace("var BASE='__BASE__'", f"var BASE='{BASE}'")
            # relative links inside the page body must stay relative to the deployment root
            t = t.replace(f'href="{BASE}{BASE.lstrip("/")}', f'href="{BASE}')
            f.write_text(t, encoding="utf-8")
    print(f"built {len(list(OUT.rglob('*.html')))} html, {len(reports)} reports, {len(indicators)} iocs, base={BASE}")


if __name__ == "__main__":
    main()
