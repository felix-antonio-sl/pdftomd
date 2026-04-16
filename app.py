"""pdftomd — Streamlit UI."""

import time
from pathlib import Path

import streamlit as st

from core import (
    INPUT_DIR, OUTPUT_DIR, BASE_DIR,
    ensure_dirs, venv_ok, odl_available, hybrid_available,
    backend_status, start_backend, stop_backend, needs_backend,
    convert_async, read_convert_log, read_convert_log_tail,
    output_snapshot, new_outputs,
    count_pages_batch, estimate_seconds, count_completed_files,
    SPEED_PPS,
)

ensure_dirs()

st.set_page_config(page_title="pdftomd", layout="centered")

# --- Preflight check ---

if not venv_ok() or not odl_available():
    st.title("pdftomd")
    st.error("El entorno no está listo.")
    st.code(
        f"cd {BASE_DIR} && python3 -m venv .venv && source .venv/bin/activate\n"
        'pip install -U pip setuptools wheel "opendataloader-pdf[hybrid]" streamlit',
        language="bash",
    )
    st.info("Ejecuta los comandos de arriba y recarga esta página.")
    st.stop()

# --- Header ---

st.title("pdftomd")
st.caption("Convierte PDFs a Markdown preservando estructura, tablas e imágenes. "
           "[Manual de uso](https://github.com/felix-gore/pdftomd/blob/main/MANUAL.md)")

# --- Upload ---

files = st.file_uploader(
    "Arrastra tus PDFs aquí",
    type=["pdf"],
    accept_multiple_files=True,
    help="Acepta uno o varios archivos PDF (máx. 200 MB por archivo).",
)

# Show existing input files hint
existing_pdfs = sorted(INPUT_DIR.glob("*.pdf"))
use_existing = False

if not files:
    if existing_pdfs:
        st.info(
            f"Hay {len(existing_pdfs)} PDF(s) en `input/` de sesiones anteriores. "
            "Puedes subir nuevos archivos arriba o convertir los existentes."
        )
        use_existing = st.checkbox(
            f"Convertir los {len(existing_pdfs)} PDF(s) existentes",
            help="Usa los archivos que ya están en la carpeta input/.",
        )
        if use_existing:
            with st.expander("Archivos en input/", expanded=False):
                for p in existing_pdfs:
                    size_mb = p.stat().st_size / (1024 * 1024)
                    st.caption(f"{p.name} ({size_mb:.1f} MB)")
    else:
        st.info("Arrastra uno o más archivos PDF para comenzar.")
    if not use_existing:
        st.stop()

# --- Quality toggle ---

alta_calidad = st.toggle(
    "Alta calidad",
    value=False,
    help=(
        "**Desactivado (rápido):** extracción directa del texto digital del PDF. "
        "Ideal para documentos digitales con layout simple.\n\n"
        "**Activado:** usa OCR y reconocimiento avanzado de tablas. "
        "Necesario para PDFs escaneados, tablas complejas o fórmulas matemáticas. "
        "El motor se inicia automáticamente si no está corriendo."
    ),
)

# --- Advanced options (hidden by default) ---

mode = "hybrid" if alta_calidad else "fast"
fmt_list = ["markdown"]
image_output = "external"
image_format = "jpeg"
sanitize = False

with st.expander("Opciones avanzadas"):
    fmt_list = st.multiselect(
        "Formatos de salida",
        options=["markdown", "json", "html", "text", "pdf"],
        default=["markdown"],
        help="Markdown es el formato principal. JSON incluye metadata estructurada.",
    )
    if alta_calidad:
        mode = st.selectbox(
            "Modo de procesamiento",
            options=["hybrid", "ocr", "formula", "picture"],
            help=(
                "**hybrid:** tablas y layouts complejos. "
                "**ocr:** fuerza reconocimiento óptico (scans). "
                "**formula:** extrae fórmulas matemáticas. "
                "**picture:** describe imágenes y gráficos."
            ),
        )
    col1, col2 = st.columns(2)
    with col1:
        image_output = st.selectbox(
            "Imágenes",
            options=["external", "embedded", "off"],
            help="external: archivos separados. embedded: inline en markdown. off: sin imágenes.",
        )
    with col2:
        image_format = st.selectbox("Formato imagen", options=["jpeg", "png"])
    sanitize = st.checkbox("Sanitizar texto sospechoso", value=False)

    # Backend management
    running, pid = backend_status()
    if running:
        st.caption(f"Motor avanzado activo (PID {pid})")
        if st.button("Detener motor", type="secondary"):
            ok, msg = stop_backend()
            st.toast(msg)
            st.rerun()
    elif alta_calidad:
        st.caption("El motor avanzado se iniciará automáticamente al convertir.")

if not fmt_list:
    st.warning("Selecciona al menos un formato de salida en las opciones avanzadas.")
    st.stop()

# --- Convert button ---

if st.button("Convertir", type="primary", use_container_width=True):

    # Determine input paths
    if files:
        saved_paths = []
        for f in files:
            safe_name = Path(f.name).name  # Strip directory components (path traversal)
            if not safe_name or safe_name.startswith("."):
                st.error(f"Nombre de archivo inválido: {f.name}")
                st.stop()
            path = INPUT_DIR / safe_name
            path.write_bytes(f.getbuffer())
            saved_paths.append(path)
        input_paths = [str(p) for p in saved_paths]
        file_count = len(saved_paths)
    else:
        input_paths = [str(INPUT_DIR)]
        file_count = len(existing_pdfs)

    # Auto-start backend if needed
    if needs_backend(mode):
        running, _ = backend_status()
        if not running:
            if not hybrid_available():
                st.error(
                    "El procesamiento avanzado requiere el componente hybrid. "
                    "Instala con: `pip install 'opendataloader-pdf[hybrid]'`"
                )
                st.stop()
            with st.status("Iniciando motor de procesamiento avanzado...", expanded=True) as status:
                st.write("Cargando modelos ML. La primera vez puede tomar entre 30 y 90 segundos.")

                def progress_cb(msg):
                    st.write(msg)

                ok, msg = start_backend(mode=mode, wait=True, timeout=120, on_progress=progress_cb)
                if ok:
                    status.update(label="Motor listo", state="complete")
                else:
                    status.update(label="Error al iniciar motor", state="error")
                    st.error(msg)
                    st.stop()

    # --- Page counting & time estimation ---

    page_info = count_pages_batch(input_paths)
    total_pages = sum(page_info.values())
    est_seconds = estimate_seconds(total_pages, mode)

    if total_pages > 0:
        est_str = (
            f"{est_seconds:.0f}s" if est_seconds < 60
            else f"{est_seconds / 60:.1f} min"
        )
        st.caption(
            f"{file_count} archivo(s), {total_pages} páginas. "
            f"Tiempo estimado: ~{est_str} (modo {mode})"
        )

    # --- Conversion with real progress ---

    before = output_snapshot()

    # Track the first format as the progress indicator
    # (each completed PDF produces one file of this extension)
    track_ext = "." + fmt_list[0] if fmt_list else ".md"

    proc = convert_async(
        input_paths=input_paths,
        output_dir=str(OUTPUT_DIR),
        mode=mode,
        fmt=",".join(fmt_list),
        image_output=image_output,
        image_format=image_format,
        sanitize=sanitize,
    )

    progress_bar = st.progress(0.0)
    status_text = st.empty()
    log_display = st.empty()
    t0 = time.time()

    while proc.poll() is None:
        time.sleep(2)
        elapsed = time.time() - t0
        completed = count_completed_files(before, track_ext)

        # Calculate pages done from completed files
        completed_pages = 0
        for path_str, pg in page_info.items():
            stem = Path(path_str).stem
            candidate = OUTPUT_DIR / (stem + track_ext)
            if candidate.exists():
                key = str(candidate)
                if key not in before or candidate.stat().st_mtime > before.get(key, 0):
                    completed_pages += pg

        # ETA: recalibrated if files done, time-based countdown otherwise
        if completed_pages > 0 and elapsed > 1:
            speed = completed_pages / elapsed
            eta = (total_pages - completed_pages) / speed
        else:
            eta = max(est_seconds - elapsed, 0)

        # Progress bar: smooth time-based, with slow crawl past estimate
        if total_pages > 0:
            file_frac = completed_pages / total_pages
            if elapsed < est_seconds:
                time_frac = elapsed / est_seconds * 0.95
            else:
                over = elapsed - est_seconds
                time_frac = 0.95 + 0.04 * (1 - 1 / (1 + over / 30))
            frac = max(file_frac, time_frac)
        else:
            frac = min(elapsed / max(est_seconds, 1), 0.95)

        progress_bar.progress(min(frac, 0.99))

        # Status message
        elapsed_str = f"{elapsed:.0f}s" if elapsed < 60 else f"{elapsed / 60:.1f} min"
        if eta > 0:
            eta_str = f"{eta:.0f}s" if eta < 60 else f"{eta / 60:.1f} min"
            eta_part = f"~{eta_str} restantes"
        else:
            eta_part = "finalizando..."

        msg = f"Archivo {completed}/{file_count}"
        if completed_pages > 0:
            msg += f" — {completed_pages}/{total_pages} páginas"
        msg += f" — {elapsed_str} transcurridos — {eta_part}"
        status_text.caption(msg)

        # Live log: show last relevant lines from conversion output
        log_lines = read_convert_log_tail(6)
        if log_lines:
            log_display.code("\n".join(log_lines), language="text")

    # Process finished — collect results
    proc.wait()
    elapsed = time.time() - t0

    log_display.empty()

    if proc.returncode == 0:
        progress_bar.progress(1.0)
        elapsed_str = f"{elapsed:.0f}s" if elapsed < 60 else f"{elapsed / 60:.1f} min"
        if total_pages > 0:
            real_speed = total_pages / elapsed
            status_text.caption(
                f"Completado en {elapsed_str} — "
                f"{total_pages} páginas a {real_speed:.1f} pág/s"
            )
        else:
            status_text.caption(f"Completado en {elapsed_str}")
    else:
        progress_bar.empty()
        status_text.empty()
        st.error("Error en conversión")
        log = read_convert_log()
        err = log.strip()[-3000:] if log.strip() else "Error desconocido"
        st.code(err, language="text")
        st.stop()

    # --- Results ---

    new_files = new_outputs(before)
    doc_files = [f for f in new_files if f.suffix.lower() in (".md", ".json", ".html", ".txt", ".pdf")]
    img_dirs = {f.parent for f in new_files if f.parent.name.endswith("_images")}

    if doc_files:
        st.subheader("Resultados")
        for f in doc_files:
            size_kb = f.stat().st_size / 1024
            label = f.suffix.lstrip(".").upper()
            size_str = f"{size_kb:.0f} KB" if size_kb < 1024 else f"{size_kb / 1024:.1f} MB"

            col_info, col_dl = st.columns([4, 1])
            with col_info:
                st.markdown(f"**{f.stem}** `.{f.suffix.lstrip('.')}` — {size_str}")
            with col_dl:
                st.download_button(
                    label=label,
                    data=f.read_bytes(),
                    file_name=f.name,
                    key=f"dl_{f.name}",
                )

        if img_dirs:
            img_count = sum(1 for d in img_dirs for _ in d.iterdir() if _.is_file())
            st.caption(f"Imágenes extraídas: {img_count} archivos en `output/`")

        st.caption(
            "Los archivos también están disponibles en la carpeta `output/`. "
            "El formato Markdown se puede abrir en cualquier editor de texto."
        )
    else:
        st.warning("La conversión terminó pero no se generaron archivos nuevos. Revisa los logs.")

# --- Footer ---

st.divider()
running_now, _ = backend_status()
if running_now:
    st.caption("Motor avanzado: activo")
else:
    st.caption(
        "Modo rápido (sin motor avanzado). "
        "Activa 'Alta calidad' para PDFs escaneados o con tablas complejas."
    )

# --- Manual inline ---
manual_path = BASE_DIR / "MANUAL.md"
if manual_path.exists():
    with st.expander("Manual de uso"):
        st.markdown(manual_path.read_text(encoding="utf-8"))
