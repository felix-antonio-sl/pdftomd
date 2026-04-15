# pdftomd — Manual de uso

Herramienta para convertir PDFs a Markdown, JSON y otros formatos preservando estructura, tablas, imágenes y fórmulas. Interfaz web (Streamlit) y CLI sobre [opendataloader-pdf](https://github.com/opendataloader-project/opendataloader-pdf) (motor docling).

## Inicio rápido

### Interfaz web

```bash
./run.sh
# Abre https://pdftomd.sanixai.com (o http://localhost:8501 en local)
```

1. Arrastra uno o más PDFs al área de upload
2. Pulsa **Convertir**
3. Descarga los resultados con los botones que aparecen

### Línea de comandos

```bash
# Convertir todos los PDFs en input/
python cli.py convert

# Convertir un archivo específico
python cli.py convert -i documento.pdf

# Convertir con salida a directorio personalizado
python cli.py convert -i papers/ -o resultados/
```

---

## Modos de conversión

pdftomd ofrece cinco modos. La diferencia principal es si usan el motor local (rápido, sin dependencias extra) o el backend híbrido (más lento, más preciso, carga modelos ML).

### fast (predeterminado)

Extracción directa del texto digital del PDF. No requiere backend.

- Velocidad: ~60 páginas/segundo
- Ideal para: PDFs digitales con layout simple (artículos, reportes, libros)
- Limitación: tablas sin bordes y layouts complejos pueden salir mal

```bash
python cli.py convert -m fast -i paper.pdf
```

### hybrid

Reconocimiento avanzado de tablas y layouts complejos. Requiere backend (se inicia automáticamente).

- Velocidad: ~2 páginas/segundo
- Ideal para: tablas sin bordes, documentos con columnas, layouts mixtos
- Precisión de tablas: 0.928 TEDS (vs 0.489 en modo fast)

```bash
python cli.py convert -m hybrid -i informe_tablas.pdf
```

### ocr

Fuerza reconocimiento óptico de caracteres. Requiere backend.

- Ideal para: PDFs escaneados, documentos fotografiados, imágenes
- Idiomas soportados: `en`, `es` (spa), `ko`, `ja`, `ch_sim`, `ch_tra`, `de`, `fr`, `ar`
- Resolución recomendada del scan: 300 DPI o superior

```bash
python cli.py convert -m ocr -i documento_escaneado.pdf
```

### formula

Extrae fórmulas matemáticas como LaTeX. Requiere backend.

- Ideal para: papers científicos, libros de matemáticas, documentación técnica
- La fórmula aparece como `\frac{f(x+h) - f(x)}{h}` en el JSON de salida

```bash
python cli.py convert -m formula -i paper_matematico.pdf
```

### picture

Genera descripciones textuales de imágenes y gráficos. Requiere backend.

- Usa modelo SmolVLM (256M) para describir imágenes
- Ideal para: informes con gráficos, presentaciones convertidas a PDF

```bash
python cli.py convert -m picture -i informe_graficos.pdf
```

---

## Formatos de salida

Especifica uno o varios separados por coma con `-f` (CLI) o en "Opciones avanzadas" (web).

### markdown (predeterminado)

Texto limpio preservando jerarquía de encabezados, tablas, listas e imágenes. Se abre en cualquier editor de texto o visor Markdown.

```bash
python cli.py convert -f markdown
```

### json

Salida estructurada con metadata por elemento: tipo, página, bounding box, fuente, tamaño.

```json
{
  "type": "heading",
  "id": 1,
  "page number": 1,
  "bounding box": [72.0, 700.0, 540.0, 730.0],
  "heading level": 1,
  "font": "Helvetica-Bold",
  "font size": 24.0,
  "content": "Título del documento"
}
```

Tipos de elemento: `heading`, `paragraph`, `table`, `list`, `image`, `caption`, `formula`, `picture`.

Coordenadas del bounding box: `[izquierda, abajo, derecha, arriba]` en puntos PDF (72 pt = 1 pulgada).

```bash
python cli.py convert -f json
```

### html

HTML con estilos, listo para web.

### text

Texto plano sin formato.

### pdf

PDF anotado que muestra las estructuras detectadas (debug visual). Útil para verificar qué detectó el motor.

### Múltiples formatos

```bash
python cli.py convert -f markdown,json
python cli.py convert -f markdown,json,html
```

---

## Opciones de imagen

### image-output

Controla cómo se manejan las imágenes extraídas del PDF.

| Valor | Comportamiento |
|-------|---------------|
| `external` (predeterminado) | Guarda imágenes como archivos separados en `{nombre}_images/` |
| `embedded` | Incluye imágenes como Base64 inline en el markdown/JSON |
| `off` | No extrae imágenes |

```bash
python cli.py convert --image-output external
python cli.py convert --image-output embedded  # todo en un solo archivo
python cli.py convert --image-output off        # solo texto
```

### image-format

| Valor | Uso |
|-------|-----|
| `jpeg` (predeterminado) | Menor tamaño, bueno para fotos |
| `png` | Sin pérdida, mejor para diagramas y texto en imágenes |

```bash
python cli.py convert --image-format png
```

---

## Opciones adicionales

### Structure tree

Los PDFs con tags de accesibilidad contienen un árbol de estructura nativo. Cuando existe, pdftomd lo usa para mejorar la extracción.

```bash
# Activado por defecto. Para desactivar:
python cli.py convert --no-struct-tree
```

### Sanitización

Filtra texto oculto, fuentes de tamaño cero, contenido fuera de página, emails, URLs y teléfonos sospechosos. Útil para PDFs de origen desconocido.

```bash
python cli.py convert --sanitize
```

---

## Gestión del backend

Los modos `hybrid`, `ocr`, `formula` y `picture` requieren un backend que carga modelos ML. El backend se inicia automáticamente al convertir, pero también se puede gestionar manualmente.

### Desde la interfaz web

En "Opciones avanzadas" aparece el estado del motor y un botón para detenerlo.

### Desde CLI

```bash
# Ver estado
python cli.py backend status

# Iniciar manualmente
python cli.py backend start

# Detener
python cli.py backend stop
```

### Desde systemd (servidor)

```bash
# El servicio web (Streamlit)
systemctl --user status pdftomd
systemctl --user restart pdftomd

# Logs en vivo
journalctl --user -u pdftomd -f
```

### Notas sobre el backend

- Puerto predeterminado: 5002
- Primera carga: 30-90 segundos (descarga y carga modelos ML)
- Cargas siguientes: ~10 segundos
- Sin GPU: funciona solo con CPU. Los warnings de `pin_memory` de torch son inofensivos
- El backend queda corriendo hasta que se detiene explícitamente o se reinicia el servicio

---

## Interfaz web — guía de la UI

### Pantalla principal

**Zona de upload**: arrastra PDFs o haz clic para seleccionar. Máximo 200 MB por archivo.

**Toggle "Alta calidad"**: activa el backend híbrido. Necesario para scans, tablas complejas y fórmulas. Si el backend no está corriendo, se inicia automáticamente.

**Botón "Convertir"**: procesa los archivos subidos (o los existentes en `input/`).

**Resultados**: después de convertir, aparecen botones de descarga para cada archivo generado. Los archivos también quedan en la carpeta `output/`.

### Opciones avanzadas (expander)

- **Formatos de salida**: selección múltiple (markdown, json, html, text, pdf)
- **Modo de procesamiento**: solo visible con "Alta calidad" activado (hybrid, ocr, formula, picture)
- **Imágenes**: external / embedded / off
- **Formato imagen**: jpeg / png
- **Sanitizar**: filtra contenido sospechoso
- **Motor avanzado**: muestra estado y permite detenerlo

### Archivos existentes

Si hay PDFs de sesiones anteriores en `input/`, la app ofrece convertirlos sin necesidad de subirlos de nuevo.

---

## Ejemplos de uso por caso

### Libro digital (texto simple)

```bash
python cli.py convert -i libro.pdf -f markdown
```
Modo fast, genera `output/libro.md`. Rápido y suficiente para la mayoría de libros.

### Paper científico con tablas y fórmulas

```bash
python cli.py convert -i paper.pdf -m formula -f markdown,json
```
Inicia el backend con `--enrich-formula`, extrae fórmulas como LaTeX.

### Documento escaneado en español

```bash
# El backend se inicia con --force-ocr automáticamente
python cli.py convert -i scan.pdf -m ocr -f markdown
```

### Informe con gráficos que necesitan descripción

```bash
python cli.py convert -i informe.pdf -m picture -f markdown,json
```
Genera descripciones textuales de cada gráfico e imagen.

### Lote de PDFs mixtos (conversión masiva)

```bash
# Coloca todos los PDFs en input/ y convierte de una vez
cp *.pdf ~/projects/pdftomd/input/
python cli.py convert -m hybrid -f markdown
```
Es más eficiente procesar todos juntos que uno por uno (cada invocación levanta un proceso JVM).

### Solo texto, sin imágenes (ligero)

```bash
python cli.py convert -i documento.pdf -f text --image-output off
```

### Debug: ver qué detecta el motor

```bash
python cli.py convert -i problema.pdf -m hybrid -f pdf
# Abre output/problema.pdf para ver las cajas de detección
```

---

## Rendimiento

| Modo | Velocidad | Backend |
|------|-----------|---------|
| fast | ~60 pág/s (0.015s/pág) | No |
| hybrid | ~2 pág/s (0.46s/pág) | Si |
| ocr | ~2 pág/s | Si |
| formula | ~2 pág/s | Si |
| picture | ~2 pág/s | Si |

- PDFs grandes (>200 páginas): pueden tomar 3+ minutos en modo hybrid
- Procesamiento por lotes: más eficiente que archivo por archivo
- Multi-core: el motor puede usar múltiples cores (100+ pág/s en 8+ cores con modo fast)

## Requisitos del sistema

- Python 3.12+
- Java 21 (para el motor docling)
- ~6 GB de espacio en disco (venv con modelos ML)
- Sin GPU requerida
- Para scans: resolución de 300 DPI o superior recomendada

## Estructura de archivos de salida

Dado un archivo `documento.pdf` con formato `markdown,json` e `image_output=external`:

```
output/
  documento.md              # Markdown con texto, tablas, referencias a imágenes
  documento.json            # JSON estructurado con metadata por elemento
  documento_images/         # Directorio con imágenes extraídas
    image_001.jpeg
    image_002.jpeg
    ...
```
