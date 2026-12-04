# PDFixer

**Add bookmarks and clickable links to your own copy of the CRA harmonised
standards EN 40000-1-1 and EN 40000-1-2.**

PDFixer works with any other PDF too, as long as you have a navigation file
made for it.

## Why PDFixer

If you work with the Cyber Resilience Act (CRA), you have probably bought the
harmonised standards **EN 40000-1-1** and **EN 40000-1-2**. CEN/CENELEC
published them without bookmarks and without a single clickable link: the
table of contents is plain text, and so is every reference ("see 7.4", "Annex B" or
"[5]"). This makes the original files painful to navigate for practitioners.

Well, until now. At [cetome](https://cetome.com) we rebuilt the bookmarks
and the links, and we share them here. PDFixer puts our work into **your**
copy of the standard:

    pdfixer original.pdf bookmarks/EN_40000-1-2.nav.json

You get `original_fixed.pdf` next to your file, with

- a bookmark panel that follows the structure of the standard,
- a clickable table of contents,
- clickable references to clauses, annexes, tables, figures and the
  bibliography, and clickable web addresses.

Your original PDF is never changed. Works on Windows, macOS and Linux. It is
fully legal, free and open source (MIT).

## Standards covered

| Standard | Title | Navigation file | Adds |
|---|---|---|---|
| EN 40000-1-1:2026 | Cybersecurity requirements for products with digital elements. Part 1-1: Vocabulary | [EN_40000-1-1.nav.json](bookmarks/EN_40000-1-1.nav.json) | 52 bookmarks, 65 links |
| EN 40000-1-2:2026 | Cybersecurity requirements for products with digital elements. Part 1-2: Principles, product risk management, and lifecycle activities | [EN_40000-1-2.nav.json](bookmarks/EN_40000-1-2.nav.json) | 169 bookmarks, 432 links |

Made from and tested with the English edition. The cover pages each national
standards body adds do not matter: copies from different bodies should fit
as long as the pages of the standard itself are the same. If yours is
refused, please open an issue.

Missing a standard (EN 40000-1-3, the EN 40000 vertical standards, EN 18031,
…)? Open an issue.

## Legal

PDFixer is fully legal.

- **Nothing from the content of the standards is shared.** A navigation file
  only holds metadata about references in the PDF: the titles of the
  bookmarks, which are the headings already public in the outline of each
  standard, positions on the page, and a short fingerprint of each page. It
  is useless without the PDF.
- **You own your copy of the standard.** PDFixer adds bookmarks and links to
  it without touching the original text. It is the same as adding bookmarks
  or comments yourself in your favourite PDF reader.

## About cetome

[cetome](https://cetome.com) is an independent product cyber security
advisory. We help manufacturers secure their products and achieve regulatory
compliance with the EU Cyber Resilience Act (CRA), the EU Radio Equipment
Directive (RED) and the UK PSTI, from the first assessment to the last piece
of evidence. Securing products since 2017.

## Install

You need [Python](https://www.python.org/downloads/) 3.9 or newer. Then:

    python -m pip install pikepdf pypdfium2

Download `pdfixer.py` from this page and put it next to your PDF. That is
all: there is nothing else to set up.

(On macOS and Linux the command may be `python3` instead of `python`.)

## Use

    python pdfixer.py original.pdf navigation.json

For example, with `EN_40000-1-2.nav.json` downloaded from the
[bookmarks](bookmarks/) folder into the same folder as your PDF:

    python pdfixer.py EN_40000-1-2.pdf EN_40000-1-2.nav.json

The two files can be given in any order. Options:

| Option | What it does |
|---|---|
| `-o new.pdf` | Name of the new PDF. Default: `<your pdf>_fixed.pdf` |
| `--password PASSWORD` | Password of your PDF, if it has one |

Example of what you see:

    Added 169 bookmarks and 432 links.
    Saved as: original_fixed.pdf

### Install as a command (optional)

To type `pdfixer` from any folder instead of `python pdfixer.py`:

    python -m pip install git+https://github.com/cetome/PDFixer

## Good to know

- **It has to be the same document and edition.** PDFixer recognises each
  page by its content. A copy with a few more or fewer pages at the front, or
  with a different header or footer line, still fits. A navigation file made for
  another document is refused and nothing is written.
- Bookmarks from the navigation file replace the bookmarks your PDF has.
  Links are only added where your PDF has none. Nothing else is changed:
  the title, author and other document info of your PDF stay as they are.
- Scanned PDFs without a text layer only work when they have exactly the
  same pages as the copy the navigation file was made from.

## The navigation file

A plain JSON file:

```json
{
  "format": "pdf-navigation",
  "version": 1,
  "hash": "sha256",
  "page_count": 52,
  "bookmarks": [
    {"title": "1 Scope", "level": 1, "closed": false, "page": 6, "top": 764.3}
  ],
  "links": [
    {"page": 7, "rect": [228.6, 291.9, 243.5, 304.6], "to": {"page": 11, "top": 641.8}},
    {"page": 50, "rect": [90.0, 400.1, 310.2, 412.9], "uri": "https://example.org/"}
  ],
  "pages": [
    {"size": [595.3, 841.9], "marks": [["3f2a9c01be7d", 70.9, 758.2]]}
  ]
}
```

- Pages are counted from 0. Positions are in PDF points, measured from the
  bottom-left corner of the page.
- `bookmarks`: in reading order; `level` 1 is the top level. `top` is where
  the page is scrolled to (leave it out to show the whole page).
- `links`: `rect` is the clickable area; it leads to a place in the document
  (`to`) or to a web address (`uri`).
- `pages[].marks`: for each line of text, the first 12 characters of the SHA-256
  of the line (lower case, spaces collapsed) and the position of the line.
  They are how a page is recognised in another copy.

## Licence

MIT, see [LICENSE](LICENSE).

## Libraries

PDFixer uses [pikepdf](https://github.com/pikepdf/pikepdf) (MPL-2.0) to
write the PDF and [pypdfium2](https://github.com/pypdfium2-team/pypdfium2)
(Apache-2.0 / BSD-3-Clause) to read its text.
