#!/usr/bin/env python3
"""pdftomd CLI — convert PDFs to Markdown/JSON via opendataloader-pdf."""

import argparse
import sys
import time
from pathlib import Path

from core import (
    INPUT_DIR, OUTPUT_DIR,
    ensure_dirs, venv_ok, odl_available, needs_backend,
    backend_status, start_backend, stop_backend,
    convert_async, read_convert_log, count_pages_batch, estimate_seconds,
    count_completed_files, output_snapshot, SPEED_PPS,
)


def _fmt_time(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f}s"
    return f"{seconds / 60:.1f}min"


def cmd_convert(args: argparse.Namespace) -> int:
    ensure_dirs()

    if not venv_ok() or not odl_available():
        print("Error: entorno no configurado. Ejecuta ./run.sh para configurar.", file=sys.stderr)
        return 1

    input_path = args.input or str(INPUT_DIR)
    output_dir = args.output or str(OUTPUT_DIR)
    mode = args.mode

    # Auto-start backend if needed
    if needs_backend(mode):
        running, _ = backend_status()
        if not running:
            print("Iniciando motor avanzado (puede tomar 30-90s)...")
            ok, msg = start_backend(
                mode=mode, wait=True, timeout=120,
                on_progress=lambda m: print(f"  {m}"),
            )
            print(f"  {msg}")
            if not ok:
                return 1

    # Count pages for estimation
    page_info = count_pages_batch([input_path])
    total_pages = sum(page_info.values())
    file_count = len(page_info)
    est = estimate_seconds(total_pages, mode)

    if total_pages > 0:
        print(f"{file_count} archivo(s), {total_pages} páginas. "
              f"Estimado: ~{_fmt_time(est)} (modo {mode})")
    else:
        print(f"Convirtiendo: {input_path} -> {output_dir} (modo: {mode})")

    # Track first format for progress
    fmt_parts = args.format.split(",")
    track_ext = "." + fmt_parts[0].strip()

    before = output_snapshot()

    proc = convert_async(
        input_paths=[input_path],
        output_dir=output_dir,
        mode=mode,
        fmt=args.format,
        image_output=args.image_output,
        image_format=args.image_format,
        use_struct_tree=not args.no_struct_tree,
        sanitize=args.sanitize,
    )

    t0 = time.time()
    last_completed = 0

    while proc.poll() is None:
        time.sleep(2)
        elapsed = time.time() - t0
        completed = count_completed_files(before, track_ext)

        if completed != last_completed:
            last_completed = completed
            # Recalibrate
            completed_pages = 0
            for path_str, pg in page_info.items():
                stem = Path(path_str).stem
                candidate = Path(output_dir) / (stem + track_ext)
                if candidate.exists():
                    key = str(candidate)
                    if key not in before or candidate.stat().st_mtime > before.get(key, 0):
                        completed_pages += pg

            remaining = total_pages - completed_pages
            speed = completed_pages / elapsed if elapsed > 0 else SPEED_PPS.get(mode, 2.0)
            eta = remaining / speed if speed > 0 else 0

            print(f"\r  [{completed}/{file_count}] "
                  f"{completed_pages}/{total_pages} pág "
                  f"({speed:.1f} pág/s) "
                  f"~{_fmt_time(eta)} restantes   ", end="", flush=True)
        else:
            # Time-based update
            if total_pages > 0 and est > 0:
                pct = min(elapsed / est * 100, 99)
                eta = max(est - elapsed, 0)
                print(f"\r  [{last_completed}/{file_count}] "
                      f"{pct:.0f}% ~{_fmt_time(eta)} restantes   ", end="", flush=True)

    proc.wait()
    elapsed = time.time() - t0
    print()  # Newline after \r progress

    log = read_convert_log()
    if log.strip():
        # Only show last 2000 chars to avoid flooding terminal with torch warnings
        relevant = log.strip()[-2000:]
        print(relevant, file=sys.stderr)

    if proc.returncode == 0:
        if total_pages > 0:
            speed = total_pages / elapsed
            print(f"Completado en {_fmt_time(elapsed)} — "
                  f"{total_pages} páginas a {speed:.1f} pág/s")
        else:
            print(f"Completado en {_fmt_time(elapsed)}")
    else:
        print(f"Error (código {proc.returncode}).", file=sys.stderr)

    return proc.returncode


def cmd_backend(args: argparse.Namespace) -> int:
    if args.action == "start":
        print("Iniciando backend...")
        ok, msg = start_backend(
            wait=True, timeout=120,
            on_progress=lambda m: print(f"  {m}"),
        )
        print(msg)
        return 0 if ok else 1
    elif args.action == "stop":
        ok, msg = stop_backend()
        print(msg)
        return 0 if ok else 1
    elif args.action == "status":
        running, pid = backend_status()
        print(f"Backend: {'activo' if running else 'inactivo'}" + (f" (PID {pid})" if pid else ""))
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="pdftomd",
        description="Convierte PDFs a Markdown/JSON (opendataloader-pdf / docling)",
    )
    sub = parser.add_subparsers(dest="command")

    # --- convert (default) ---
    p_conv = sub.add_parser("convert", help="Convertir PDFs")
    p_conv.add_argument("-i", "--input", help="Archivo o directorio de entrada")
    p_conv.add_argument("-o", "--output", help="Directorio de salida")
    p_conv.add_argument(
        "-m", "--mode",
        choices=["fast", "hybrid", "ocr", "formula", "picture"],
        default="fast",
    )
    p_conv.add_argument("-f", "--format", default="markdown,json")
    p_conv.add_argument("--image-output", choices=["external", "embedded", "off"], default="external")
    p_conv.add_argument("--image-format", choices=["jpeg", "png"], default="jpeg")
    p_conv.add_argument("--no-struct-tree", action="store_true")
    p_conv.add_argument("--sanitize", action="store_true")

    # --- backend ---
    p_back = sub.add_parser("backend", help="Gestionar motor avanzado")
    p_back.add_argument("action", choices=["start", "stop", "status"])

    args = parser.parse_args()

    if args.command is None or args.command == "convert":
        if args.command is None:
            args = p_conv.parse_args(sys.argv[1:])
        sys.exit(cmd_convert(args))
    elif args.command == "backend":
        sys.exit(cmd_backend(args))


if __name__ == "__main__":
    main()
