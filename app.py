import os
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
PID_FILE = BASE_DIR / ".hybrid_backend.pid"
LOG_FILE = BASE_DIR / "hybrid_backend.log"

st.set_page_config(page_title="pdftomd — PDF Control", layout="wide")

PYTHON_BIN = VENV_DIR / "bin" / "python"
PIP_BIN = VENV_DIR / "bin" / "pip"
ODL_BIN = VENV_DIR / "bin" / "opendataloader-pdf"
ODL_HYBRID_BIN = VENV_DIR / "bin" / "opendataloader-pdf-hybrid"

MODE_HELP = {
    "fast": "PDF digital normal. Sin backend híbrido.",
    "hybrid": "Tablas complejas, layout complejo.",
    "ocr": "PDF escaneado o imagen. Fuerza OCR.",
    "formula": "Extrae fórmulas. Requiere hybrid-mode full.",
    "picture": "Describe gráficos e imágenes. Requiere hybrid-mode full.",
}


def ensure_dirs() -> None:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


ensure_dirs()


def run_command(cmd: List[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd or BASE_DIR), text=True, capture_output=True)


@st.cache_data(ttl=10)
def get_versions() -> dict:
    out = {}
    for name, cmd in {
        "python": [str(PYTHON_BIN), "--version"] if PYTHON_BIN.exists() else ["python3", "--version"],
        "java": ["java", "-version"],
    }.items():
        try:
            cp = subprocess.run(cmd, text=True, capture_output=True)
            out[name] = (cp.stdout or cp.stderr).strip().split("\n")[0]
        except FileNotFoundError:
            out[name] = "No encontrado"
    return out


def venv_ready() -> bool:
    return PYTHON_BIN.exists() and PIP_BIN.exists()


@st.cache_data(ttl=10)
def package_installed(extra_hybrid_check: bool = False) -> dict:
    if not venv_ready():
        return {"ok": False, "details": "No existe .venv", "hybrid_ok": False}
    cp = run_command([str(PYTHON_BIN), "-c", "import opendataloader_pdf; print('OK')"])
    ok = cp.returncode == 0
    details = (cp.stdout + cp.stderr).strip()
    hybrid_ok = ODL_HYBRID_BIN.exists()
    if extra_hybrid_check:
        ok = ok and hybrid_ok
        if not hybrid_ok:
            details += "\nNo existe opendataloader-pdf-hybrid en el venv."
    return {"ok": ok, "details": details or "OK", "hybrid_ok": hybrid_ok}


def hybrid_pid() -> Optional[int]:
    try:
        return int(PID_FILE.read_text().strip())
    except Exception:
        return None


def is_pid_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def hybrid_status() -> dict:
    pid = hybrid_pid()
    if not pid:
        return {"running": False, "pid": None}
    running = is_pid_running(pid)
    if not running:
        PID_FILE.unlink(missing_ok=True)
    return {"running": running, "pid": pid if running else None}


def start_hybrid_backend(mode: str, port: int, ocr_lang: str) -> tuple[bool, str]:
    if not ODL_HYBRID_BIN.exists():
        return False, "No existe opendataloader-pdf-hybrid. Instala el extra híbrido."

    status = hybrid_status()
    if status["running"]:
        return False, f"Ya hay un backend corriendo con PID {status['pid']}"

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
        logf.write(f"\n\n===== START {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        logf.write("CMD: " + shlex.join(cmd) + "\n")
        process = subprocess.Popen(
            cmd,
            cwd=str(BASE_DIR),
            stdout=logf,
            stderr=logf,
            start_new_session=True,
            text=True,
        )

    PID_FILE.write_text(str(process.pid))
    time.sleep(2)
    if is_pid_running(process.pid):
        return True, f"Backend iniciado. PID {process.pid}. Log: {LOG_FILE}"
    return False, f"El backend no quedó corriendo. Revisa {LOG_FILE}"


def stop_hybrid_backend() -> tuple[bool, str]:
    pid = hybrid_pid()
    if not pid:
        return False, "No hay PID registrado."
    try:
        os.killpg(pid, signal.SIGTERM)
        time.sleep(1)
    except Exception:
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception as e:
            return False, f"No se pudo detener: {e}"
    PID_FILE.unlink(missing_ok=True)
    return True, f"Backend detenido. PID {pid}"


def save_uploaded_files(files) -> List[Path]:
    saved = []
    for file in files:
        target = INPUT_DIR / file.name
        target.write_bytes(file.getbuffer())
        saved.append(target)
    return saved


def list_input_pdfs() -> List[Path]:
    return sorted(p for p in INPUT_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")


def list_output_files() -> List[Path]:
    return sorted(p for p in OUTPUT_DIR.rglob("*") if p.is_file())


def run_processing(
    mode: str,
    formats: List[str],
    use_struct_tree: bool,
    image_output: str,
    image_format: str,
    sanitize: bool,
) -> tuple[int, str, str]:
    if not venv_ready():
        return 1, "", "No existe .venv"
    if not package_installed(mode != "fast")["ok"]:
        return 1, "", "OpenDataLoader no está instalado correctamente en el venv."

    kwargs = {
        "input_path": [str(INPUT_DIR)],
        "output_dir": str(OUTPUT_DIR),
        "format": ",".join(formats),
        "use_struct_tree": use_struct_tree,
        "image_output": image_output,
        "image_format": image_format,
        "sanitize": sanitize,
    }
    if mode in {"hybrid", "ocr", "formula", "picture"}:
        kwargs["hybrid"] = "docling-fast"

    # Build a one-liner that calls convert() directly with kwargs
    kwargs_repr = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
    script = f"import opendataloader_pdf; opendataloader_pdf.convert({kwargs_repr})"

    cp = run_command([str(PYTHON_BIN), "-c", script], cwd=BASE_DIR)
    return cp.returncode, cp.stdout, cp.stderr


# --- UI ---

st.title("pdftomd")
st.caption("PDF to Markdown/JSON — powered by opendataloader-pdf (docling)")

versions = get_versions()
col1, col2, col3 = st.columns(3)
col1.metric("Python", versions.get("python", "?"))
col2.metric("Java", versions.get("java", "?"))
col3.metric("Venv", "OK" if venv_ready() else "No existe")

pkg = package_installed()
status = hybrid_status()

with st.sidebar:
    st.subheader("Estado")
    st.write(f"Base: `{BASE_DIR}`")
    st.write(f"Input: `{INPUT_DIR}` ({len(list_input_pdfs())} PDFs)")
    st.write(f"Output: `{OUTPUT_DIR}` ({len(list_output_files())} archivos)")
    st.write(f"OpenDataLoader: {'OK' if pkg['ok'] else 'No OK'}")
    st.caption(pkg.get("details", ""))
    st.write(f"Hybrid backend: {'Activo' if status['running'] else 'Inactivo'}")
    if status["running"]:
        st.write(f"PID: {status['pid']}")

setup_tab, backend_tab, process_tab, files_tab, logs_tab = st.tabs([
    "Instalación",
    "Backend híbrido",
    "Procesamiento",
    "Archivos",
    "Logs",
])

with setup_tab:
    st.subheader("Instalación")
    st.code(
        f"cd {BASE_DIR} && python3 -m venv .venv && source .venv/bin/activate "
        '&& pip install -U pip setuptools wheel "opendataloader-pdf[hybrid]" streamlit',
        language="bash",
    )
    if st.button("Refrescar estado de instalación"):
        st.cache_data.clear()
        st.rerun()

with backend_tab:
    st.subheader("Backend híbrido")
    backend_mode = st.selectbox(
        "Modo de backend",
        options=["hybrid", "ocr", "formula", "picture"],
        format_func=lambda x: f"{x} — {MODE_HELP[x]}",
    )
    port = st.number_input("Puerto", min_value=1, max_value=65535, value=5002, step=1)
    ocr_lang = st.text_input("OCR languages", value="spa,en", help="Solo para modo OCR")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("Iniciar backend"):
            ok, msg = start_hybrid_backend(backend_mode, port, ocr_lang)
            (st.success if ok else st.error)(msg)
    with c2:
        if st.button("Detener backend"):
            ok, msg = stop_hybrid_backend()
            (st.success if ok else st.error)(msg)

    if LOG_FILE.exists():
        st.caption(f"Log: {LOG_FILE}")

with process_tab:
    st.subheader("Procesamiento")
    uploaded = st.file_uploader("Subir PDFs", type=["pdf"], accept_multiple_files=True)
    if uploaded and st.button("Guardar PDFs en input/"):
        saved = save_uploaded_files(uploaded)
        st.success(f"Guardados {len(saved)} archivos en {INPUT_DIR}")

    process_mode = st.selectbox(
        "Modo de extracción",
        options=["fast", "hybrid", "ocr", "formula", "picture"],
        format_func=lambda x: f"{x} — {MODE_HELP[x]}",
        key="process_mode",
    )
    formats = st.multiselect(
        "Formatos de salida",
        options=["markdown", "json", "pdf", "html", "text"],
        default=["markdown", "json"],
    )
    use_struct_tree = st.checkbox("Usar structure tree del PDF si existe", value=True)
    sanitize = st.checkbox("Sanitizar datos/texto sospechoso", value=False)
    image_output = st.selectbox("image_output", options=["external", "embedded", "off"], index=0)
    image_format = st.selectbox("image_format", options=["jpeg", "png"], index=0)

    st.caption("Para OCR, fórmulas e imágenes complejas, el backend híbrido debe estar iniciado.")

    if st.button("Procesar input/"):
        if not formats:
            st.error("Debes elegir al menos un formato de salida.")
        else:
            with st.spinner("Procesando..."):
                rc, stdout, stderr = run_processing(
                    process_mode, formats, use_struct_tree, image_output, image_format, sanitize
                )
            if rc == 0:
                st.success("Procesamiento completado")
            else:
                st.error(f"Falló con código {rc}")
            if stdout:
                st.text_area("stdout", stdout, height=220)
            if stderr:
                st.text_area("stderr", stderr, height=300)

with files_tab:
    st.subheader("Input")
    input_pdfs = list_input_pdfs()
    if input_pdfs:
        for p in input_pdfs:
            size_mb = p.stat().st_size / (1024 * 1024)
            st.write(f"- {p.name} ({size_mb:.1f} MB)")
    else:
        st.info("No hay PDFs en input/")

    st.subheader("Output")
    out_files = list_output_files()
    if out_files:
        for p in out_files:
            st.write(f"- {p.relative_to(BASE_DIR)}")
    else:
        st.info("No hay archivos en output/")

with logs_tab:
    st.subheader("Logs del backend")
    if LOG_FILE.exists():
        log_content = LOG_FILE.read_text(encoding="utf-8", errors="replace")
        st.text_area("hybrid_backend.log", log_content[-20000:], height=500)
        if st.button("Limpiar log"):
            LOG_FILE.write_text("")
            st.rerun()
    else:
        st.info("Aún no existe log del backend.")

st.divider()
st.caption(
    "fast no requiere backend. hybrid/ocr/formula/picture sí lo requieren. "
    "Fórmulas e imágenes complejas son mejores con hybrid-mode full en CLI."
)
