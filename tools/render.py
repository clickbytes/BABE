#!/usr/bin/env python3
"""Print a Markdown file to HTML and PDF. Standard library only; uses Pandoc and a browser when they exist.

    python tools/render.py build/paper.md              writes build/paper.html and build/paper.pdf
    python tools/render.py --hello                     a one-page PDF that proves the toolchain: build/hello.pdf

Typesetting is not part of the validated build: `build/paper.md` is the output, and this turns it into pages.
HTML comes from Pandoc when it is on the PATH, and from a small built-in converter otherwise (headings,
paragraphs, lists, code, tables as text). The PDF is the browser's print of that HTML, headless.
Everything that is not a release carries a stamp: DRAFT and the commit it was built from.
"""

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R  # noqa: E402

BROWSERS = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"]
WINDOWS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
           r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]

CSS = ("body{font:11pt/1.5 Georgia,serif;max-width:42em;margin:2em auto;padding:0 1em}"
       "h1,h2,h3{font-family:Helvetica,Arial,sans-serif}code,pre{font-family:Consolas,monospace;font-size:9.5pt}"
       "pre{background:#f4f4f4;padding:.6em;overflow-x:auto}table{border-collapse:collapse}"
       "td,th{border:1px solid #bbb;padding:.2em .5em}.stamp{font:9pt Helvetica,Arial,sans-serif;color:#a00;"
       "border:1px solid #a00;display:inline-block;padding:.1em .5em;margin-bottom:1em}")


def commit():
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=R.ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "no commit"


def inline(text):
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", text)
    return re.sub(r"\[([^\]]+)\]\(([^)]*)\)", r'<a href="\2">\1</a>', text)


def convert(md):
    """The fallback: enough Markdown for a hello world and for reading a draft."""
    out, para, items, code, fenced = [], [], [], [], False

    def flush():
        nonlocal para, items
        if para:
            out.append("<p>%s</p>" % inline(" ".join(para)))
        if items:
            out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % inline(i) for i in items))
        para, items = [], []

    for line in md.replace("\r\n", "\n").split("\n"):
        if line.startswith("```"):
            if fenced:
                out.append("<pre>%s</pre>" % html.escape("\n".join(code)))
                code = []
            else:
                flush()
            fenced = not fenced
        elif fenced:
            code.append(line)
        elif re.match(r"^#{1,6} ", line):
            flush()
            n = len(line.split(" ")[0])
            out.append("<h%d>%s</h%d>" % (n, inline(line[n + 1:]), n))
        elif re.match(r"^\s*[-*] ", line):
            if para:
                flush()
            items.append(line.strip()[2:])
        elif line.startswith("|"):
            flush()
            if not re.match(r"^\|[\s:|-]+\|?$", line):
                out.append("<pre>%s</pre>" % html.escape(line))
        elif line.startswith("<!--") or not line.strip():
            flush()
        else:
            para.append(line.strip())
    flush()
    return "\n".join(out)


def body_html(path):
    text = R.read_text(path)
    if shutil.which("pandoc"):
        r = subprocess.run(["pandoc", "-f", "gfm", "-t", "html"], input=text, capture_output=True, text=True,
                           encoding="utf-8")
        if r.returncode == 0:
            return r.stdout
    return convert(text)


def browser():
    for name in BROWSERS:
        found = shutil.which(name)
        if found:
            return found
    return next((p for p in WINDOWS if os.path.isfile(p)), None)


def render(src, release=False):
    stem = os.path.splitext(src)[0]
    stamp = "" if release else '<div class="stamp">DRAFT · %s</div>' % html.escape(commit())
    page = ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>%s</title><style>%s</style></head><body>%s%s"
            "</body></html>" % (html.escape(os.path.basename(stem)), CSS, stamp, body_html(src)))
    R.write_text(stem + ".html", page)
    exe = browser()
    if not exe:
        print("wrote %s.html; no browser found, so no PDF" % stem)
        return 1
    profile = tempfile.mkdtemp(prefix="render-")
    try:
        r = subprocess.run([exe, "--headless", "--disable-gpu", "--no-sandbox", "--user-data-dir=" + profile,
                            "--no-pdf-header-footer", "--print-to-pdf=" + os.path.abspath(stem + ".pdf"),
                            "file:///" + os.path.abspath(stem + ".html").replace("\\", "/").lstrip("/")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if not os.path.isfile(stem + ".pdf") or r.returncode != 0 and os.path.getsize(stem + ".pdf") == 0:
        print("the browser printed no PDF:\n" + r.stderr[-800:])
        return 1
    print("wrote %s.html and %s.pdf" % (stem, stem))
    return 0


def main(argv):
    if argv == ["--hello"]:
        src = R.path("build", "hello.md")
        R.write_text(src, "# Hello, world\n\nThis page proves the toolchain: Markdown to HTML to PDF.\n\n"
                          "- built from `tools/render.py`\n- stamped as a draft with its commit\n")
        return render(src)
    if len(argv) == 1 and os.path.isfile(argv[0]):
        return render(os.path.abspath(argv[0]))
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
