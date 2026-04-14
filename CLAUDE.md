# pdftomd

PDF to Markdown/JSON converter. Streamlit UI + CLI wrapper over `opendataloader-pdf` (docling).

## Quick start

```bash
cd ~/projects/pdftomd

# Activate venv
source .venv/bin/activate

# Streamlit UI
streamlit run app.py

# CLI (fast mode, defaults to input/ -> output/)
python cli.py

# CLI with options
python cli.py -i my_paper.pdf -o results/ -m hybrid -f markdown
```

## Modes

| Mode | Backend required | Use case |
|------|-----------------|----------|
| `fast` | No | Digital PDFs, text extraction |
| `hybrid` | Yes | Complex tables, mixed layouts |
| `ocr` | Yes | Scanned PDFs, images |
| `formula` | Yes | Mathematical formulas |
| `picture` | Yes | Image/chart descriptions |

## Hybrid backend

Modes other than `fast` require the hybrid backend running:

```bash
# Start (from Streamlit UI or manually)
.venv/bin/opendataloader-pdf-hybrid --port 5002

# Check if running
cat .hybrid_backend.pid && kill -0 $(cat .hybrid_backend.pid)
```

## Dependencies

- Python 3.12+, Java 21 (for docling)
- `opendataloader-pdf[hybrid]` — main library
- `streamlit` — web UI
- venv is 5.8GB (includes torch, docling models)

## Project structure

```
app.py              # Streamlit web UI
cli.py              # CLI interface
input/              # Drop PDFs here (gitignored)
output/             # Converted files land here (gitignored)
.venv/              # Virtual environment (gitignored)
requirements.txt    # Pinned dependencies
pyproject.toml      # Project metadata
```

## Notes

- This server has no GPU — torch `pin_memory` warnings in logs are harmless.
- Large PDFs (>200 pages) can take 3+ minutes per file in hybrid mode.
- Output filenames mirror input filenames with `.md`/`.json` extensions.
