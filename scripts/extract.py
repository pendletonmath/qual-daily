"""Split exam PDFs into per-problem PNG crops + docs/problems.json.
Usage: extract.py RAW_PDF_DIR OUT_DIR   (run with python -I)"""
import sys, re, glob, json, os, io
import pymupdf as fitz
from PIL import Image, ImageChops

RAW, OUT = sys.argv[1], sys.argv[2]
SCALE = 2.5
MONTHS = {"January": "01", "Jan": "01", "August": "08"}
FORCE = {"Jan%202024": ("2024-01", "January 2024"), "WQJan2016": ("2016-01", "January 2016")}
SESS = [("alg", "Algebra", r"algebra"), ("cv", "Complex Variables", r"complex"),
        ("rv", "Real Variables", r"real variables")]
NUM = re.compile(r"^(?:Problem\s+)?(\d)(?:\s*\([^)]*\))?\s*[.:]")
TERM = re.compile(r"^(Part I+\b|End of Session|SOLUTION|Solution:)")

def exam_id(path, first):
    for k, v in FORCE.items():
        if k in path: return v
    m = re.search(r"(January|Jan|August)\s*,?\s*(\d{4})", first)
    mon = MONTHS[m.group(1)]
    return f"{m.group(2)}-{mon}", f"{'January' if mon=='01' else 'August'} {m.group(2)}"

def lines_of(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"]).strip()
            if t: out.append((l["bbox"], t))
    return sorted(out, key=lambda x: (round(x[0][1]), x[0][0]))

def render(page, rect):
    pix = page.get_pixmap(matrix=fitz.Matrix(SCALE, SCALE), clip=rect, colorspace=fitz.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)

def trim(img):
    bg = Image.new("L", img.size, 255)
    bb = ImageChops.difference(img, bg).point(lambda v: 255 if v > 40 else 0).getbbox()
    return img.crop(bb) if bb else None

def stack(imgs, pad=int(8 * SCALE)):
    imgs = [trim(i) for i in imgs]; imgs = [i for i in imgs if i and i.height > 6]
    if not imgs: return None
    W = max(i.width for i in imgs); H = sum(i.height for i in imgs) + pad * (len(imgs) - 1)
    canvas = Image.new("L", (W + 2 * pad, H + 2 * pad), 255); y = pad
    for i in imgs: canvas.paste(i, (pad, y)); y += i.height + pad
    return canvas

problems, report = [], []
for path in sorted(glob.glob(f"{RAW}/*.pdf")):
    doc = fitz.open(path); name = os.path.basename(path)
    eid, elabel = exam_id(path, doc[0].get_text())
    sess = None; expect = 1; cur = None; pieces = {}; solpieces = {}; lastnum = None  # (sess,num) -> list of images
    def close(page, y1):
        global cur
        if cur and y1 - cur[1] > 1:
            (solpieces if cur[4] else pieces).setdefault((sess, cur[0]), []).append(render(page, fitz.Rect(cur[2], cur[1], cur[3], y1)))
    for pno, page in enumerate(doc):
        txt = page.get_text()
        if "Qualifying Examination consists" in txt or "RUTGERS UNIVERSITY" in txt:
            head = txt.lower()
            sess = min((head.find(p), k) for k, _, p in SESS if p in head)[1]
            expect, cur, lastnum = 1, None, None
            continue
        L = lines_of(page)
        if not L: continue
        W, H = page.rect.width, page.rect.height
        left = min(b[0] for b, t in L if len(t) > 25) if any(len(t) > 25 for b, t in L) else 60
        x0, x1 = left - 6, W - left + 6
        top = 30; lock = None
        if cur: cur = (cur[0], top, x0, x1, cur[4])  # continuation from page top
        for bb, t in L:
            if H - bb[3] < 45 and re.fullmatch(r"\d+", t): continue  # page number
            m = NUM.match(t)
            n = int(m.group(1)) if m else None
            isnum = bool(m) and bb[0] <= left + 50 and (n == expect or (expect >= 4 and n == expect - 3)) \
                    and (lock is None or abs(bb[0] - lock) <= 4)
            if TERM.match(t):
                close(page, bb[1] - 2)
                cur = (lastnum, bb[1] - 3, x0, x1, True) if t.upper().startswith("SOLUTION") and lastnum else None
                if t.startswith("Part II") and expect <= 3: expect = 4
            elif isnum:
                lock = bb[0] if lock is None else lock; close(page, bb[1] - 2); cur = (expect, bb[1] - 3, x0, x1, False); lastnum = expect; expect += 1
        if cur: close(page, H - 40)
    for (s, n), imgs in sorted(pieces.items()):
        img = stack(imgs)
        if img is None: continue
        pid = f"{eid}-{s}-{n}"
        img.save(f"{OUT}/img/{pid}.png", optimize=True)
        sp = stack(solpieces.get((s, n), []))
        if sp: sp.save(f"{OUT}/sol/{pid}.png", optimize=True)
        problems.append({"id": pid,**({"solution": f"sol/{pid}.png"} if sp else {}), "exam": elabel, "examKey": eid, "session": s,
                         "sessionName": dict((k, n_) for k, n_, _ in SESS)[s], "number": n,
                         "image": f"img/{pid}.png", "w": img.width, "h": img.height,
                         "source": "https://www.math.rutgers.edu/images/documents/graduate/exams/archived/" + name})
    got = sorted({f"{s}{n}" for (s, n) in pieces})
    report.append((name, elabel, len(got)))
problems.sort(key=lambda p: (p["examKey"], p["session"], p["number"]))
json.dump(problems, open(f"{OUT}/problems_raw.json", "w"), indent=1)
for r in report: print(("OK  " if r[2] == 15 else "!!  ") + f"{r[2]:2d} {r[1]:16s} {r[0][:40]}")
print(len(problems), "problems,", sum("solution" in p for p in problems), "with PDF solutions")
