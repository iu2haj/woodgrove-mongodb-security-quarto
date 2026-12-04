# woodgrove-mongodb-security-quarto
woodgrove-mongodb-security-quarto


# Hardening MongoDB Enterprise — Quarto Book Project

This archive contains the complete English edition of **Hardening MongoDB Enterprise: A Practical Guide to Securing an Insurance and Pension Database (Woodgrove Insurance Case Study)** formatted as a Quarto Book project.

## Prerequisites

- [Quarto CLI](https://quarto.org/docs/get-started/) (v1.4+)
- For PDF output: a LaTeX distribution (`quarto install tinytex`)

## Usage

```bash
# Live HTML preview in your browser
quarto preview

# Render all configured formats (HTML, PDF, EPUB)
quarto render

# Render a specific format
quarto render --to html
quarto render --to pdf
quarto render --to epub
```

## Hands-On Lab Notebook

`notebooks/woodgrove-lab.ipynb` contains every step of the book as a runnable Jupyter notebook. It is **generated** from the chapters, so do not edit it by hand. After changing any `.qmd` file, regenerate it:

```bash
python3 tools/qmd_to_ipynb.py
```

Open it on the lab VM that hosts MongoDB Enterprise Server 9.0:

```bash
pip install jupyterlab "pymongo[encryption]" pydantic email-validator faker cryptography
jupyter lab notebooks/woodgrove-lab.ipynb
```

Run the setup cell first, then the chapters in order. Python listings run in the kernel, `bash` listings run as `%%bash` cells (steps that need `sudo` or user interaction are best run in a terminal), and `mongosh` listings run through a `run_mongosh()` helper. `mongod.conf` snippets are written to `~/woodgrove-pki/conf/` for review before being installed. Use an isolated VM only: the lab starts from a deliberately insecure configuration.
