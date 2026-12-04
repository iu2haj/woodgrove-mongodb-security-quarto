#!/usr/bin/env python3
"""Convert the Woodgrove Quarto book into a single runnable Jupyter notebook.

The book's listings are display-only fenced blocks (```python, ```bash, ...),
so `quarto convert` would keep them as Markdown. This script turns them into
cells you can execute, step by step, on the lab VM:

    ```python   labeled `name.py`:  -> %%writefile name.py  + a "%run name.py" cell
    ```python   (unlabeled)         -> plain Python code cell
    ```bash                         -> %%bash cell
    ```javascript (mongosh)         -> run_mongosh(r'''...''', profile=...) cell
    ```yaml     (mongod.conf)       -> %%writefile conf/<name>.yaml cell
    ```text                         -> Markdown (expected output / diagrams)

Prose, tables and callouts stay as Markdown. Cross-references (@sec-...) are
replaced with the referenced section title.

Usage (from the repository root):
    python3 tools/qmd_to_ipynb.py            # writes notebooks/woodgrove-lab.ipynb
Only the Python standard library is required.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "notebooks" / "woodgrove-lab.ipynb"

# Scripts that run forever (daemons): written to disk, but started from a terminal.
LONG_RUNNING = {"fraud_detector.py"}

# mongosh connection profile per chapter (see the setup cell).
CHAPTER_PROFILE = {"ch01.qmd": "baseline", "ch02.qmd": "baseline"}
# Exceptions for individual mongosh listings: (file, index of the JS block in that file).
BLOCK_PROFILE = {("ch04.qmd", 0): "tls"}   # localhost exception: no user exists yet

CALLOUT_ICON = {"note": "ℹ️", "tip": "💡", "warning": "⚠️", "important": "❗", "caution": "📰"}


def chapter_files():
    """Chapters in book order, read from _quarto.yml without a YAML dependency."""
    files = re.findall(r"^\s*-\s+([\w-]+\.qmd)\s*$", (ROOT / "_quarto.yml").read_text(), re.M)
    return [f for f in files if f not in ("acronyms.qmd", "analytical-index.qmd")]


def section_titles(files):
    titles = {}
    for f in files:
        for m in re.finditer(r"^#+\s+(.*?)\s*\{#(sec-[\w-]+)[^}]*\}", (ROOT / f).read_text(), re.M):
            titles[m.group(2)] = m.group(1)
    return titles


def clean_markdown(text, titles):
    text = re.sub(r"\s*\{#sec-[\w-]+[^}]*\}", "", text)          # heading anchors
    text = re.sub(r"\s*\{\.unnumbered\}", "", text)
    text = re.sub(r"@(sec-[\w-]+)", lambda m: f"*“{titles.get(m.group(1), m.group(1))}”*", text)

    def callout(m):
        kind, title = m.group(1), m.group(2) or m.group(1).capitalize()
        return f"**{CALLOUT_ICON.get(kind, '')} {title}**"
    text = re.sub(r'^::: \{\.callout-(\w+)(?: title="(.*?)")?\}\s*$', callout, text, flags=re.M)
    text = re.sub(r"^:::\s*$", "", text, flags=re.M)
    text = re.sub(r"\\\$", "$", text)
    return text.strip("\n")


def md_cell(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text.splitlines(keepends=True)}


def code_cell(text, tags=None):
    meta = {"tags": tags} if tags else {}
    return {"cell_type": "code", "metadata": meta, "execution_count": None,
            "outputs": [], "source": text.rstrip("\n").splitlines(keepends=True)}


def label_of(prose):
    """Return the file name announced just before a listing, e.g. `models.py`:"""
    lines = [l for l in prose.strip().splitlines() if l.strip()]
    if not lines:
        return None
    m = re.search(r"`([\w./-]+\.(?:py|conf))`[^`]*:\s*$", lines[-1])
    if not m:
        m = re.search(r"\(`([\w.-]+\.py)`\):\s*$", lines[-1])
    return m.group(1) if m else None


def conf_name(chapter, prose, counter):
    lines = [l for l in prose.strip().splitlines() if l.strip()]
    m = re.search(r"\((.*?)\)", lines[-1]) if lines else None
    slug = re.sub(r"[^a-z0-9]+", "-", (m.group(1) if m else "snippet").lower()).strip("-")
    return f"conf/{chapter[:-4]}-{counter}-{slug}.yaml"


SETUP = r'''# ============================================================================
# Lab setup - run this cell first.
# ============================================================================
import os, subprocess
from pathlib import Path

# All certificates, keys, generated scripts and config files live here.
# Chapter 3 creates the PKI in this same directory.
WORKDIR = Path.home() / "woodgrove-pki"
WORKDIR.mkdir(exist_ok=True)
(WORKDIR / "conf").mkdir(exist_ok=True)
os.chdir(WORKDIR)
print("Working directory:", Path.cwd())

CA, DBA = str(WORKDIR / "woodgrove-ca.crt"), str(WORKDIR / "dba-breakglass.pem")
MONGOSH_PROFILES = {
    # Chapters 1-2: zero-security baseline, no TLS, no authentication.
    "baseline": ["mongosh", "--quiet", "mongodb://127.0.0.1:27017/?directConnection=true"],
    # mTLS but not authenticated (localhost exception in Chapter 4).
    "tls": ["mongosh", "--quiet", "--host", "127.0.0.1", "--tls",
            "--tlsCAFile", CA, "--tlsCertificateKeyFile", DBA],
    # Chapter 3 onwards: break-glass DBA, X.509 authentication.
    "dba": ["mongosh", "--quiet", "--host", "127.0.0.1", "--tls",
            "--tlsCAFile", CA, "--tlsCertificateKeyFile", DBA,
            "--authenticationMechanism", "MONGODB-X509",
            "--authenticationDatabase", "$external"],
}

def run_mongosh(script: str, profile: str = "dba"):
    """Feed a mongosh script through stdin (so `use <db>` works) and print the result."""
    res = subprocess.run(MONGOSH_PROFILES[profile], input=script, text=True, capture_output=True)
    print(res.stdout, end="")
    if res.returncode or res.stderr.strip():
        print(res.stderr, end="")
'''

INTRO = """# Hardening MongoDB Enterprise — Hands-On Lab Notebook

This notebook is generated from the Quarto book by `tools/qmd_to_ipynb.py`. **Do not edit it by hand**: change the `.qmd` chapters and regenerate it.

**How to use it**

1. Run it with a Python 3 kernel **on the lab VM** that hosts MongoDB Enterprise Server 9.0. Install `pymongo[encryption]`, `pydantic`, `email-validator`, `faker` and `cryptography`, plus `mongosh`, the MongoDB Database Tools, `openssl`, `tcpdump` and `jq`.
2. Run the **setup cell** first. Then follow the chapters in order: each step depends on the previous ones (certificates, users, keys).
3. Cell types:
   - **Python** listings run in the kernel. Files the book names (for example `seed_database.py`) are first written to disk with `%%writefile` and then executed with `%run`.
   - **bash** listings run with `%%bash`. Several need `sudo` or are interactive (`tcpdump`, OIDC login). Run those in a terminal if the notebook cannot answer a prompt.
   - **mongosh** listings run through `run_mongosh()` with the connection profile for that chapter.
   - **mongod.conf** listings are written to `conf/`. Review them, then install with `sudo cp conf/<file> /etc/mongod.conf && sudo systemctl restart mongod`.
   - **Expected output** blocks are kept as text, so you can compare them with your results.
4. Long-running daemons (`fraud_detector.py`) are written to disk but should be started from a terminal.

⚠️ This lab deliberately starts from an **insecure** configuration. Use an isolated VM only.
"""


def convert():
    files = chapter_files()
    titles = section_titles(files)
    cells = [md_cell(INTRO), code_cell(SETUP, tags=["setup"])]

    fence = re.compile(r"^```(\w*)\s*\n(.*?)^```\s*$", re.S | re.M)
    for chapter in files:
        text = (ROOT / chapter).read_text()
        pos, js_idx, conf_idx = 0, 0, 0
        for m in fence.finditer(text):
            lang, body = m.group(1), m.group(2)
            prose = text[pos:m.start()]
            if lang in ("", "text"):
                continue  # keep inside the surrounding Markdown
            md = clean_markdown(prose, titles)
            if md:
                cells.append(md_cell(md))
            pos = m.end()

            if lang == "python":
                name = label_of(prose)
                if name:
                    cells.append(code_cell(f"%%writefile {name}\n{body}"))
                    if name in LONG_RUNNING:
                        cells.append(md_cell(f"Start this daemon in a terminal: `cd ~/woodgrove-pki && python3 {name}`"))
                    else:
                        cells.append(code_cell(f"%run {name}"))
                else:
                    cells.append(code_cell(body))
            elif lang == "bash":
                cells.append(code_cell(f"%%bash\n{body}"))
            elif lang == "javascript":
                profile = BLOCK_PROFILE.get((chapter, js_idx), CHAPTER_PROFILE.get(chapter, "dba"))
                js_idx += 1
                safe = body.replace("'''", "\\'\\'\\'")
                cells.append(code_cell(f"run_mongosh(r'''\n{safe}''', profile=\"{profile}\")"))
            elif lang == "yaml":
                conf_idx += 1
                cells.append(code_cell(f"%%writefile {conf_name(chapter, prose, conf_idx)}\n{body}"))
            else:
                cells.append(md_cell(f"```{lang}\n{body}```"))
        tail = clean_markdown(text[pos:], titles)
        if tail:
            cells.append(md_cell(tail))

    nb = {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    for i, c in enumerate(nb["cells"]):
        c["id"] = f"cell-{i:04d}"
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(cells)} cells)")


if __name__ == "__main__":
    sys.exit(convert())
