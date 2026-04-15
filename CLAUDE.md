# pdftomd

PDF to Markdown/JSON converter. Minimalist Streamlit UI + CLI over `opendataloader-pdf` (docling).

## Quick start

```bash
# One command — auto-creates venv, installs deps, launches UI
./run.sh

# Or manually
cd ~/projects/pdftomd
source .venv/bin/activate
streamlit run app.py
```

## CLI

```bash
# Convert all PDFs in input/ (fast mode)
python cli.py convert

# Convert specific file with hybrid mode
python cli.py convert -i paper.pdf -o results/ -m hybrid

# Backend management
python cli.py backend start
python cli.py backend status
python cli.py backend stop
```

## Architecture

```
core.py             # Engine: backend lifecycle + conversion wrapper
app.py              # Streamlit UI (minimalist single-flow)
cli.py              # CLI interface (uses core.py)
run.sh              # One-command launcher with auto-setup
input/              # Drop PDFs here (gitignored)
output/             # Converted files land here (gitignored)
.venv/              # Virtual environment (5.8GB, gitignored)
```

## Modes

| Mode | Backend | Use case |
|------|---------|----------|
| `fast` | No | Digital PDFs, simple layout |
| `hybrid` | Auto | Complex tables, mixed layouts |
| `ocr` | Auto | Scanned PDFs |
| `formula` | Auto | Mathematical formulas |
| `picture` | Auto | Image/chart descriptions |

Backend auto-starts when needed (both UI and CLI). Uses health check on port 5002.

## Dependencies

- Python 3.12+, Java 21 (for docling)
- `opendataloader-pdf[hybrid]` + `streamlit`
- No GPU — torch `pin_memory` warnings in logs are harmless
- No LLM needed — docling handles all ML tasks locally

## Notes

- Large PDFs (>200 pages) can take 3+ minutes in hybrid mode.
- `run.sh` accepts `PORT` and `HOST` env vars: `PORT=9000 ./run.sh`
