#!/usr/bin/env python3
"""
PDFixer: add bookmarks and clickable links to your copy of a PDF.

You need two files: your PDF, and a small navigation file (JSON) that someone made for that
document. PDFixer puts the bookmarks and links described in the navigation file into a new copy
of your PDF. Your original is not changed.

    pdfixer original.pdf navigation.json

The navigation file holds no text from the document, only where things are. Pages are recognised
by their content, so it also fits when your copy has a few more or fewer pages at the front.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
from collections import Counter

__version__ = "1.0.0"

FORMAT = "pdf-navigation"
HASH = "sha256"


class Problem(Exception):
    """Something the user can fix; its text is shown as it is."""


# --------------------------------------------------------------------------- #
# Recognising pages
# --------------------------------------------------------------------------- #
def page_lines(doc, pno: int) -> list[tuple[str, float, float]]:
    """The lines of text of a page as (text, left, top), in the order the page lists them."""
    import pypdfium2.raw as raw
    page = doc[pno]
    tp = page.get_textpage()
    out: list[tuple[str, float, float]] = []
    try:
        text: list[str] = []
        boxes: list = []
        started = False
        last_box = None

        def flush():
            nonlocal text, boxes, started
            s = "".join(text)
            a = len(s) - len(s.lstrip())
            b = len(s.rstrip())
            if b > a and started:
                bs = [bx for bx in boxes[a:b] if bx]
                if bs:
                    out.append((s[a:b], min(v[0] for v in bs), max(v[3] for v in bs)))
            text, boxes, started = [], [], False

        for ci in range(tp.count_chars()):
            u = raw.FPDFText_GetUnicode(tp.raw, ci)
            if u in (10, 13):
                flush()
                last_box = None
                continue
            if raw.FPDFText_IsGenerated(tp.raw, ci) == 1:
                text.append(" ")
                boxes.append(None)
                continue
            ch = "-" if u == 2 else " " if u < 32 or u in (0xA0, 0xFFFE, 0xFFFF) else chr(u)
            left, bottom, right, top = tp.get_charbox(ci, loose=True)
            if right - left <= 0 or top - bottom <= 0:
                left, bottom, right, top = tp.get_charbox(ci)
            box = (left, bottom, right, top) if right > left and top > bottom else None
            if box and last_box and ch.strip():
                # a new line that is not marked as one: far below / above, and back to the left
                h = max(box[3] - box[1], 1.0)
                if abs(box[1] - last_box[1]) > 0.8 * h and box[0] < last_box[2] - 2:
                    flush()
            text.append(ch)
            boxes.append(box)
            if box and ch.strip():
                started = True
                last_box = box
        flush()
    finally:
        tp.close()
        page.close()
    return out


def page_marks(lines) -> dict[str, tuple[float, float]]:
    """A page's fingerprint: a short hash of each line of text, with the place of that line."""
    out: dict[str, tuple[float, float]] = {}
    for text, left, top in lines:
        t = " ".join(text.replace(" ", " ").split()).lower()
        if len(t) < 8:
            continue
        h = hashlib.sha256(t.encode("utf-8")).hexdigest()[:12]
        if h not in out:
            out[h] = (round(left, 1), round(top, 1))
            if len(out) >= 80:
                break
    return out


def match_pages(nav: dict, ours: list[dict]) -> tuple[dict[int, int], dict[int, tuple[float, float]], bool]:
    """Which page of this PDF each page of the navigation file is, and how far its content is shifted.

    Returns ({their page: our page}, {their page: (dx, dy)}, same document?)."""
    theirs = nav.get("pages") or []
    where: dict[str, list[int]] = {}
    for j, marks in enumerate(ours):
        for h in marks:
            where.setdefault(h, []).append(j)
    mapping: dict[int, int] = {}
    for i, pg in enumerate(theirs):
        marks = pg.get("marks") or []
        votes: Counter = Counter()
        for h, _x, _y in marks:
            for j in where.get(h, ()):
                votes[j] += 1
        if not votes:
            continue
        best = votes.most_common(2)
        j, n = best[0]
        if n >= max(2, 0.3 * len(marks)) and (len(best) == 1 or best[1][1] < n or j == i):
            mapping[i] = j
    # the same document: most pages that have text of their own are found by that text. A few pages
    # alike (a publisher's standard page, a common foreword) do not make two documents the same.
    with_text = sum(1 for pg in theirs if len(pg.get("marks") or []) >= 3)
    if with_text == 0:
        # no text to go by (a scan): the page numbers have to be the same
        if theirs and len(theirs) != len(ours):
            return {}, {}, False
        return {i: i for i in range(len(ours))}, {}, True
    if len(mapping) < 0.5 * with_text:
        return mapping, {}, False
    # pages with too little text of their own (a figure): the place their neighbours give them
    total = max(len(theirs), int(nav.get("page_count", 0)))
    for i in range(total):
        if i in mapping:
            continue
        before = next((k for k in range(i - 1, -1, -1) if k in mapping), None)
        after = next((k for k in range(i + 1, total) if k in mapping), None)
        cands = set()
        if before is not None:
            cands.add(mapping[before] + (i - before))
        if after is not None:
            cands.add(mapping[after] - (after - i))
        if len(cands) == 1:
            j = cands.pop()
            if 0 <= j < len(ours) and j not in mapping.values():
                mapping[i] = j
    shifts: dict[int, tuple[float, float]] = {}
    for i, j in mapping.items():
        if i >= len(theirs):
            continue
        dx, dy = [], []
        for h, x, y in theirs[i].get("marks") or []:
            if h in ours[j]:
                dx.append(ours[j][h][0] - x)
                dy.append(ours[j][h][1] - y)
        if dx:
            dx.sort()
            dy.sort()
            sx, sy = dx[len(dx) // 2], dy[len(dy) // 2]
            if abs(sx) > 0.5 or abs(sy) > 0.5:
                shifts[i] = (sx, sy)
    return mapping, shifts, True


# --------------------------------------------------------------------------- #
# Adding bookmarks and links
# --------------------------------------------------------------------------- #
def check(nav) -> None:
    if not isinstance(nav, dict) or nav.get("format") != FORMAT:
        raise Problem("This is not a navigation file for PDFixer.")
    if int(nav.get("version", 0)) > 1:
        raise Problem("This navigation file needs a newer version of PDFixer.")
    if not isinstance(nav.get("bookmarks"), list) or not isinstance(nav.get("links"), list):
        raise Problem("The navigation file is damaged.")
    if nav.get("pages") and nav.get("hash") != HASH:
        raise Problem("This navigation file uses a page fingerprint this version of PDFixer does not know. "
                      "Ask for a new export.")


def apply(pdf_path: str, nav: dict, out_path: str, password: str = "") -> dict:
    """Write a copy of *pdf_path* with the bookmarks and links of *nav* to *out_path*.

    Returns the counts: bookmarks, links, skipped, pages_matched, pages_total."""
    try:
        import pikepdf
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise Problem("PDFixer needs two libraries. Install them with:\n\n"
                      "    python -m pip install pikepdf pypdfium2") from exc
    check(nav)
    with open(pdf_path, "rb") as fh:
        data = fh.read()
    try:
        pdf = pikepdf.open(io.BytesIO(data), password=password)
    except pikepdf.PasswordError as exc:
        raise Problem("This PDF needs a password: add  --password YOURPASSWORD") from exc
    except pikepdf.PdfError as exc:
        raise Problem(f"This file could not be read as a PDF: {exc}") from exc
    doc = pdfium.PdfDocument(data, password=password or None)
    try:
        ours = [page_marks(page_lines(doc, p)) for p in range(len(doc))]
    finally:
        doc.close()

    mapping, shifts, same = match_pages(nav, ours)
    total = int(nav.get("page_count", 0)) or len(nav.get("pages") or [])
    res = {"bookmarks": 0, "links": 0, "skipped": 0, "pages_matched": len(mapping), "pages_total": total}
    if not same or not mapping:
        raise Problem(f"This navigation file was made for another document: only {len(mapping)} of its "
                      f"{total} pages were found in your PDF. Nothing was written.")

    def dest(to):
        if not isinstance(to, dict) or to.get("page") not in mapping:
            return None
        obj = pdf.pages[mapping[to["page"]]].obj
        top = to.get("top")
        if top is None:
            return pikepdf.Array([obj, pikepdf.Name.Fit])
        return pikepdf.Array([obj, pikepdf.Name.XYZ, None, round(top + shifts.get(to["page"], (0, 0))[1], 1), None])

    # bookmarks: the ones of the navigation file replace what the PDF has
    marks = [b for b in nav["bookmarks"] if isinstance(b, dict) and str(b.get("title", "")).strip()]
    dests = [dest(b) for b in marks]
    if any(d is not None for d in dests):
        if "/Outlines" in pdf.Root:
            del pdf.Root["/Outlines"]
        with pdf.open_outline() as outline:
            stack: list = []
            for k, (b, d) in enumerate(zip(marks, dests)):
                level = max(1, int(b.get("level", 1)))
                if d is None:
                    has_children = k + 1 < len(marks) and int(marks[k + 1].get("level", 1)) > level
                    if not has_children:                 # its page is not in this PDF
                        res["skipped"] += 1
                        continue
                title = str(b["title"])[:300]
                item = pikepdf.OutlineItem(title, d) if d is not None else pikepdf.OutlineItem(title)
                while stack and stack[-1][0] >= level:
                    stack.pop()
                if stack:
                    stack[-1][1].children.append(item)
                else:
                    outline.root.append(item)
                item.is_closed = bool(b.get("closed"))
                stack.append((level, item))
                res["bookmarks"] += 1
        if "/PageMode" not in pdf.Root:
            pdf.Root.PageMode = pikepdf.Name.UseOutlines         # open with the bookmarks showing

    # links: added where the PDF has none yet
    existing: dict[int, list] = {}

    def link_rects(page: int) -> list:
        if page not in existing:
            rects = []
            annots = pdf.pages[page].obj.get("/Annots")
            if isinstance(annots, pikepdf.Array):
                for a in annots:
                    try:
                        if str(a.get("/Subtype", "")) == "/Link":
                            x0, y0, x1, y1 = (float(v) for v in a.Rect)
                            rects.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
                    except Exception:  # noqa: BLE001
                        continue
            existing[page] = rects
        return existing[page]

    new: dict[int, list] = {}
    for ln in nav["links"]:
        try:
            p = ln["page"]
            uri = str(ln.get("uri") or "")
            d = None if uri else dest(ln.get("to"))
            if p not in mapping or (not uri and d is None):
                res["skipped"] += 1
                continue
            sx, sy = shifts.get(p, (0.0, 0.0))
            x0, y0, x1, y1 = (float(v) for v in ln["rect"])
            x0, y0, x1, y1 = x0 + sx, y0 + sy, x1 + sx, y1 + sy
            page = mapping[p]
            if any(x0 + 1 < r[2] and r[0] < x1 - 1 and y0 + 1 < r[3] and r[1] < y1 - 1 for r in link_rects(page)):
                continue                                 # something already links from here
            a = pikepdf.Dictionary(Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Link, Border=[0, 0, 0], F=4,
                                   Rect=[round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)])
            if uri:
                a.A = pikepdf.Dictionary(S=pikepdf.Name.URI, URI=pikepdf.String(uri))
            else:
                a.Dest = d
            new.setdefault(page, []).append(a)
            res["links"] += 1
        except Exception:  # noqa: BLE001
            res["skipped"] += 1
    for page, items in new.items():
        obj = pdf.pages[page].obj
        if not isinstance(obj.get("/Annots"), pikepdf.Array):
            obj.Annots = pikepdf.Array()
        for a in items:
            obj.Annots.append(pdf.make_indirect(a))

    pdf.save(out_path)        # title, author and the other document info of your PDF stay as they are
    pdf.close()
    return res


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="pdfixer",
        description="Add bookmarks and clickable links to your copy of a PDF, from a navigation file (JSON).",
        epilog="Example:  pdfixer original.pdf navigation.json     ->  original_fixed.pdf")
    ap.add_argument("files", nargs="+", metavar="FILE",
                    help="your PDF and the navigation file (.json), in any order")
    ap.add_argument("-o", "--output", metavar="PDF", help="name of the new PDF (default: <your pdf>_fixed.pdf)")
    ap.add_argument("--password", default="", help="password of your PDF, if it has one")
    ap.add_argument("--version", action="version", version=f"PDFixer {__version__}")
    args = ap.parse_args(argv)
    try:
        pdfs = [f for f in args.files if f.lower().endswith(".pdf")]
        navs = [f for f in args.files if f.lower().endswith(".json")]
        if len(pdfs) != 1 or len(navs) != 1 or len(args.files) != 2:
            raise Problem("Give exactly two files: your PDF and the navigation file (.json).\n\n"
                          "    pdfixer original.pdf navigation.json")
        pdf_path, nav_path = pdfs[0], navs[0]
        for f in (pdf_path, nav_path):
            if not os.path.isfile(f):
                raise Problem(f"File not found: {f}")
        out = args.output or os.path.splitext(pdf_path)[0] + "_fixed.pdf"
        if os.path.abspath(out) == os.path.abspath(pdf_path):
            raise Problem("Choose another name for the new PDF: your original is never changed.")
        try:
            with open(nav_path, "r", encoding="utf-8-sig") as fh:
                nav = json.load(fh)
        except (ValueError, UnicodeDecodeError) as exc:
            raise Problem(f"The navigation file could not be read: {exc}") from exc
        r = apply(pdf_path, nav, out, args.password)
    except Problem as exc:
        print(exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"{exc.strerror or exc}: {exc.filename or ''}".strip(), file=sys.stderr)
        return 1
    print(f"Added {r['bookmarks']} bookmarks and {r['links']} links.")
    if r["pages_matched"] < r["pages_total"]:
        print(f"{r['pages_matched']} of the {r['pages_total']} pages were found in your PDF.")
    if r["skipped"]:
        print(f"{r['skipped']} bookmarks or links were left out: their page is not in your PDF.")
    print(f"Saved as: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
