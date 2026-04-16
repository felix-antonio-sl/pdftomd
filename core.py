"""pdftomd core — conversion engine and backend lifecycle."""

import os
import shlex
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
PID_FILE = BASE_DIR / ".hybrid_backend.pid"
LOG_FILE = BASE_DIR / "hybrid_backend.log"
CONVERT_LOG = BASE_DIR / ".convert.log"
PYTHON_BIN = VENV_DIR / "bin" / "python"
ODL_HYBRID_BIN = VENV_DIR / "bin" / "opendataloader-pdf-hybrid"

DEFAULT_PORT = 5002


def ensure_dirs() -> None:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def python_bin() -> str:
    return str(PYTHON_BIN) if PYTHON_BIN.exists() else sys.executable


def venv_ok() -> bool:
    return PYTHON_BIN.exists()


def odl_available() -> bool:
    return (VENV_DIR / "bin" / "opendataloader-pdf").exists()


def hybrid_available() -> bool:
    return ODL_HYBRID_BIN.exists()


# --- Backend lifecycle ---


def _read_pid() -> Optional[int]:
    try:
        return int(PID_FILE.read_text().strip())
    except Exception:
        return None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def backend_status() -> tuple[bool, Optional[int]]:
    """Returns (running, pid). Cleans stale PID files."""
    pid = _read_pid()
    if pid and _pid_alive(pid):
        return True, pid
    if pid:
        PID_FILE.unlink(missing_ok=True)
    return False, None


def _backend_healthy(port: int = DEFAULT_PORT) -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3)
        return True
    except Exception:
        return False


def start_backend(
    mode: str = "hybrid",
    port: int = DEFAULT_PORT,
    wait: bool = True,
    timeout: int = 120,
    ocr_lang: str = "",
    on_progress: Optional[Callable[[str], None]] = None,
) -> tuple[bool, str]:
    """Start hybrid backend. Returns (success, message).

    mode: hybrid|ocr|formula|picture — controls backend flags.
    on_progress(msg): optional callback for status updates during wait.
    """
    if not ODL_HYBRID_BIN.exists():
        return False, "opendataloader-pdf-hybrid no encontrado. Instala: pip install 'opendataloader-pdf[hybrid]'"

    running, pid = backend_status()
    if running:
        if _backend_healthy(port):
            return True, f"Backend ya activo (PID {pid})"
        return True, f"Backend activo (PID {pid}), esperando health check..."

    cmd = [str(ODL_HYBRID_BIN), "--port", str(port)]
    if mode == "ocr":
        cmd += ["--force-ocr"]
        if ocr_lang.strip():
            cmd += ["--ocr-lang", ocr_lang.strip()]
    elif mode == "formula":
        cmd += ["--enrich-formula"]
    elif mode == "picture":
        cmd += ["--enrich-picture-description"]

    with open(LOG_FILE, "a", encoding="utf-8") as logf:
        logf.write(f"\n===== START {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        logf.write(f"CMD: {shlex.join(cmd)}\n")
        proc = subprocess.Popen(
            cmd, cwd=str(BASE_DIR), stdout=logf, stderr=logf,
            start_new_session=True, text=True,
        )

    PID_FILE.write_text(str(proc.pid))

    if not wait:
        time.sleep(2)
        if _pid_alive(proc.pid):
            return True, f"Backend iniciado (PID {proc.pid})"
        PID_FILE.unlink(missing_ok=True)
        return False, "Backend no arrancó. Revisa hybrid_backend.log"

    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(3)
        if not _pid_alive(proc.pid):
            PID_FILE.unlink(missing_ok=True)
            return False, "Backend se detuvo inesperadamente. Revisa hybrid_backend.log"
        if _backend_healthy(port):
            return True, f"Backend listo (PID {proc.pid}, puerto {port})"
        if on_progress:
            elapsed = int(time.time() - (deadline - timeout))
            on_progress(f"Cargando modelos ML... ({elapsed}s)")

    return False, f"Backend no respondió en {timeout}s. Puede necesitar más tiempo."


def stop_backend() -> tuple[bool, str]:
    pid = _read_pid()
    if not pid:
        return True, "No hay backend activo"
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except Exception:
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
    PID_FILE.unlink(missing_ok=True)
    return True, f"Backend detenido (PID {pid})"


# --- Conversion ---


def convert(
    input_paths: list[str],
    output_dir: str,
    mode: str = "fast",
    fmt: str = "markdown",
    image_output: str = "external",
    image_format: str = "jpeg",
    use_struct_tree: bool = True,
    sanitize: bool = False,
) -> subprocess.CompletedProcess:
    """Run opendataloader-pdf conversion as a subprocess."""
    kwargs = {
        "input_path": input_paths,
        "output_dir": output_dir,
        "format": fmt,
        "use_struct_tree": use_struct_tree,
        "image_output": image_output,
        "image_format": image_format,
        "sanitize": sanitize,
    }
    if mode != "fast":
        kwargs["hybrid"] = "docling-fast"

    kwargs_repr = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
    script = f"import opendataloader_pdf; opendataloader_pdf.convert({kwargs_repr})"

    return subprocess.run(
        [python_bin(), "-c", script],
        cwd=str(BASE_DIR), text=True, capture_output=True,
    )


def needs_backend(mode: str) -> bool:
    return mode != "fast"


# --- Page counting ---


# Pages per second by mode — CPU-only estimates (no GPU on this server).
# Benchmarks say 2 pág/s but that's GPU/Apple Silicon. CPU is much slower.
# Calibrated from actual runs: 96-page doc in picture mode took 2270s.
SPEED_PPS = {"fast": 60.0, "hybrid": 0.5, "ocr": 0.3, "formula": 0.3, "picture": 0.05}


def count_pages(path: str) -> int:
    """Count pages in a PDF using pypdfium2. Returns 0 on error."""
    try:
        import pypdfium2
        doc = pypdfium2.PdfDocument(path)
        n = len(doc)
        doc.close()
        return n
    except Exception:
        return 0


def count_pages_batch(paths: list[str]) -> dict[str, int]:
    """Count pages for multiple files/directories. Returns {filepath: pages}."""
    result = {}
    for p in paths:
        pp = Path(p)
        if pp.is_file() and pp.suffix.lower() == ".pdf":
            result[str(pp)] = count_pages(str(pp))
        elif pp.is_dir():
            for f in sorted(pp.rglob("*.pdf")):
                result[str(f)] = count_pages(str(f))
    return result


def estimate_seconds(total_pages: int, mode: str) -> float:
    """Estimate conversion time in seconds."""
    speed = SPEED_PPS.get(mode, 2.0)
    return total_pages / speed if speed > 0 else 0.0


# --- Async conversion (for progress monitoring) ---


def convert_async(
    input_paths: list[str],
    output_dir: str,
    mode: str = "fast",
    fmt: str = "markdown",
    image_output: str = "external",
    image_format: str = "jpeg",
    use_struct_tree: bool = True,
    sanitize: bool = False,
) -> subprocess.Popen:
    """Start conversion as a non-blocking subprocess. Returns the Popen object.

    Redirects stdout+stderr to CONVERT_LOG to avoid pipe buffer deadlock
    (torch/docling produce massive stderr output that fills the 64KB pipe buffer).
    After proc.wait(), read CONVERT_LOG for error messages.
    """
    kwargs = {
        "input_path": input_paths,
        "output_dir": output_dir,
        "format": fmt,
        "use_struct_tree": use_struct_tree,
        "image_output": image_output,
        "image_format": image_format,
        "sanitize": sanitize,
    }
    if mode != "fast":
        kwargs["hybrid"] = "docling-fast"

    kwargs_repr = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
    script = f"import opendataloader_pdf; opendataloader_pdf.convert({kwargs_repr})"

    logf = open(CONVERT_LOG, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [python_bin(), "-c", script],
        cwd=str(BASE_DIR), text=True,
        stdout=logf, stderr=logf,
    )
    proc._logfile = logf  # prevent GC from closing the fd
    return proc


def read_convert_log() -> str:
    """Read the conversion log (stderr/stdout from last convert_async run)."""
    try:
        return CONVERT_LOG.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


# Lines to filter from live log (noisy, no value)
_LOG_NOISE = ("pin_memory", "Loading weights:", "UserWarning", "super().__init__")


def read_convert_log_tail(n: int = 8) -> list[str]:
    """Last N relevant lines from the conversion log, filtering noise."""
    try:
        text = CONVERT_LOG.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    lines = text.strip().split("\n")
    relevant = [l for l in lines if not any(noise in l for noise in _LOG_NOISE)]
    return relevant[-n:]


# --- Output tracking ---


def output_snapshot() -> dict[str, float]:
    """Snapshot of output dir: {path_str: mtime}."""
    result = {}
    if OUTPUT_DIR.exists():
        for p in OUTPUT_DIR.rglob("*"):
            if p.is_file():
                result[str(p)] = p.stat().st_mtime
    return result


def new_outputs(before: dict[str, float]) -> list[Path]:
    """Files created or modified since snapshot."""
    result = []
    if OUTPUT_DIR.exists():
        for p in OUTPUT_DIR.rglob("*"):
            if p.is_file():
                key = str(p)
                if key not in before or p.stat().st_mtime > before[key]:
                    result.append(p)
    return sorted(result)


def count_completed_files(before: dict[str, float], expected_ext: str = ".md") -> int:
    """Count output files with given extension created since snapshot."""
    count = 0
    if OUTPUT_DIR.exists():
        for p in OUTPUT_DIR.iterdir():
            if p.is_file() and p.suffix.lower() == expected_ext:
                key = str(p)
                if key not in before or p.stat().st_mtime > before[key]:
                    count += 1
    return count
