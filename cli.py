#!/usr/bin/env python3
"""pdftomd CLI — convert PDFs to Markdown/JSON via opendataloader-pdf."""

import argparse
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENV_PYTHON = BASE_DIR / ".venv" / "bin" / "python"


def convert(args: argparse.Namespace) -> int:
    input_path = args.input or str(BASE_DIR / "input")
    output_dir = args.output or str(BASE_DIR / "output")

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    kwargs = {
        "input_path": [input_path],
        "output_dir": output_dir,
        "format": args.format,
        "use_struct_tree": not args.no_struct_tree,
        "image_output": args.image_output,
        "image_format": args.image_format,
        "sanitize": args.sanitize,
    }
    if args.mode in ("hybrid", "ocr", "formula", "picture"):
        kwargs["hybrid"] = "docling-fast"

    kwargs_repr = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
    script = f"import opendataloader_pdf; opendataloader_pdf.convert({kwargs_repr})"

    python = str(VENV_PYTHON) if VENV_PYTHON.exists() else sys.executable
    result = subprocess.run([python, "-c", script], cwd=str(BASE_DIR))
    return result.returncode


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="pdftomd",
        description="Convert PDFs to Markdown/JSON using opendataloader-pdf (docling)",
    )
    parser.add_argument(
        "-i", "--input",
        help=f"Input file or directory (default: {BASE_DIR / 'input'})",
    )
    parser.add_argument(
        "-o", "--output",
        help=f"Output directory (default: {BASE_DIR / 'output'})",
    )
    parser.add_argument(
        "-m", "--mode",
        choices=["fast", "hybrid", "ocr", "formula", "picture"],
        default="fast",
        help="Conversion mode (default: fast)",
    )
    parser.add_argument(
        "-f", "--format",
        default="markdown,json",
        help="Output formats, comma-separated (default: markdown,json)",
    )
    parser.add_argument(
        "--image-output",
        choices=["external", "embedded", "off"],
        default="external",
        help="Image output mode (default: external)",
    )
    parser.add_argument(
        "--image-format",
        choices=["jpeg", "png"],
        default="jpeg",
        help="Image format (default: jpeg)",
    )
    parser.add_argument(
        "--no-struct-tree",
        action="store_true",
        help="Disable PDF structure tree usage",
    )
    parser.add_argument(
        "--sanitize",
        action="store_true",
        help="Sanitize suspicious data/text",
    )

    args = parser.parse_args()
    sys.exit(convert(args))


if __name__ == "__main__":
    main()
