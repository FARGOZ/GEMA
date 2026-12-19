<div align="center">

<img src="app/static/gema-icon.svg" alt="GEMA Icon" width="108" height="108" />

# GEMA
### **G**estión, **E**structura y **M**etodología de **A**prendizaje

**Asistente Curricular RAG 100 % Local, Portable y Open-Source para Instructores y Docentes**

[![Versión](https://img.shields.io/badge/Versi%C3%B3n-1.0.0-059669?style=for-the-badge&logo=semanticrelease&logoColor=white)](https://github.com/FARGOZ/GEMA/releases/latest)
[![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-10b981?style=for-the-badge&logo=opensourceinitiative&logoColor=white)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12%2B-047857?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Single%20Process-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![SQLite FTS5](https://img.shields.io/badge/Motor-SQLite%20FTS5%20%2B%20NumPy-065f46?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/fts5.html)
[![Windows Portable](https://img.shields.io/badge/Windows-Portable%20x64-0284c7?style=for-the-badge&logo=windows11&logoColor=white)](https://github.com/FARGOZ/GEMA/releases/latest)

[🚀 Descargar Portable](#-descarga-e-inicio-rápido-para-instructores-windows) ·
[✨ ¿Qué genera GEMA?](#-qué-genera-gema) ·
[🧠 Arquitectura](#-arquitectura-técnica) ·
[💻 Requisitos](#-requisitos-del-equipo) ·
[🛠️ Desarrolladores](#️-instalación-para-desarrolladores) ·
[👨‍💻 Autor](#-autor-y-créditos)

</div>

---

> [!TIP]
> **¿Eres instructor y solo quieres usar GEMA en tu computador sin instalar Python ni abrir consolas?**  
> Ve directo a [**Releases → `GEMA-Portable-Windows.zip`**](https://github.com/FARGOZ/GEMA/releases/latest), descomprime en tu PC y haz doble clic en **`Iniciar_GEMA.bat`**.

---

## 💎 ¿Por qué nace GEMA?

Planear formación profesional a partir de **Diseños Curriculares extensos en PDF** suele implicar horas de búsqueda manual de Competencias, Resultados de Aprendizaje (RAP), Conocimientos de Proceso, Conocimientos del Saber y Criterios de Evaluación, con el riesgo constante de parafrasear o alterar texto normativo.

**GEMA** resuelve este flujo de punta a punta **directamente en el computador del instructor**, combinando búsqueda exacta offline (**SQLite FTS5**) + recuperación semántica vectorial (**NumPy**) + generación estructurada auditable con citas verificables `[Doc: archivo.pdf, Pág. X]`.

### Principios de diseño
- 🔒 **100 % Local y Privado:** tus PDFs, base de datos `gema.db` y API Key viven únicamente en tu equipo. No hay servidores externos intermedios ni bases de datos en la nube.
- 🎯 **Cero alucinaciones normativas:** conserva literalmente los **RAP** y **Criterios de Evaluación** extraídos del Diseño Curricular y rechaza responder si no encuentra evidencia en tus documentos.
- 🛡️ **Validador estricto de Diseños Curriculares:** verifica automáticamente que el PDF cargado corresponda a un Diseño Curricular real (rechazando facturas, hojas de vida o guías ya diligenciadas) y extrae el catálogo navegable **`Diseño Curricular → Competencia → RAP`**.
- 📄 **Exportación nativa lista para editar:** descarga borradores oficiales directamente en **Microsoft Word (`.docx`)** y **Microsoft Excel (`.xlsx`)**.
- 🌗 **Interfaz moderna y accesible:** estética *Emerald Gem* con modo claro/oscuro (*Amanecer / Anochecer*), subida animada de PDFs y flujo guiado paso a paso.

---

## ✨ ¿Qué genera GEMA?

| Paso | Entregable Pedagógico | Formato | Qué incluye automáticamente |
| :---: | :--- | :---: | :--- |
| **1** | **Proyecto Formativo 2026** | `.xlsx` | 8 secciones oficiales (información básica, planteamiento, alcance, impactos, fases, actividades, RAPs literales y presupuesto con fórmulas Excel). |
| **2** | **Planeación Pedagógica (`GFPI-F-134 V04`)** | `.xlsx` | Matriz oficial de **16 columnas (A–P)** con hojas por fase, Conocimientos del Saber, Conocimientos de Proceso, Criterios de Evaluación literales, Horas de Trabajo Directo e Independiente, Evidencias y Ambientes. |
| **3** | **Guía de Aprendizaje (`GFPI-F-135 V04`)** | `.docx` | Las **8 secciones oficiales completas**: Identificación, Presentación, 3.1 Reflexión, 3.2 Contextualización, 3.3 Apropiación, 3.4 Transferencia, 4. Tabla de Evaluación (6 columnas), 5. Glosario, 6. Referentes APA, 7. Control del Documento y 8. Control de Cambios. |
| **4** | **Rúbricas, Listas de Chequeo y Consultas Exactas** | `.docx` | Criterios de evaluación textuales, indicadores observables de verificación y citas trazables `[Doc: archivo.pdf, Pág. X]` con soporte de consulta 100 % offline. |

---

## 🔄 Flujo de Trabajo Pedagógico

```mermaid
flowchart LR
    A["📄 Diseño Curricular (.pdf)"] --> B["🛡️ Validador Estricto\n& Parser SOFIA Plus"]
    B --> C["🗂️ Catálogo Automático\nDiseño → Competencia → RAP"]
    C --> D["🔍 Motor RAG Híbrido\nSQLite FTS5 + Embeddings NumPy\n+ Expansión de Ventana Curricular"]
    D --> E1["📊 Proyecto Formativo\n(.xlsx)"]
    D --> E2["📋 Planeación GFPI-F-134\n(.xlsx)"]
    D --> E3["📝 Guía GFPI-F-135\n(.docx)"]
    D --> E4["✅ Rúbricas & Citas\n(.docx)"]
```

---

## 🚀 Descarga e Inicio Rápido para Instructores (Windows)

> [!IMPORTANT]
> **No uses el botón verde `Code → Download ZIP` si no tienes Python instalado.**  
> Descarga siempre el paquete portable listo para usar desde [**Releases → `GEMA-Portable-Windows.zip`**](https://github.com/FARGOZ/GEMA/releases/latest).

### En 4 pasos simples:
1. **Descarga y descomprime** `GEMA-Portable-Windows.zip` en una carpeta personal como `Escritorio\GEMA` o `C:\GEMA` *(evita `C:\Program Files` o carpetas dentro de OneDrive sincronizado)*.
2. **Ejecuta** doble clic en **`Iniciar_GEMA.bat`**.
   - *Primera vez en Windows:* si aparece la alerta azul de **Windows SmartScreen**, haz clic en **"Más información"** → **"Ejecutar de todas formas"**.
   - Se abrirá automáticamente tu navegador en `http://127.0.0.1:8000` *(mantén abierta la consola mientras trabajas; al cerrarla se detiene GEMA limpiamente)*.
3. **Sube tu Diseño Curricular (`.pdf`)** arrastrándolo a la Biblioteca local. GEMA extraerá automáticamente todas sus competencias y RAPs.
4. **Activa la IA gratuita (opcional para borradores):** haz clic en **"Configuración Key →"**, genera tu clave gratuita en [**Google AI Studio (`aistudio.google.com/api-keys`)**](https://aistudio.google.com/api-keys) y guárdala. Se almacena únicamente en tu archivo local `.env`.

---

## 💻 Requisitos del Equipo

<details open>
<summary><strong>Ver requisitos mínimos y notas para redes institucionales</strong></summary>

| Componente | Requisito |
| :--- | :--- |
| **Sistema Operativo** | Windows 10 o Windows 11 de **64 bits (`x64`)** |
| **Memoria RAM** | Mínimo 4 GB (recomendado 8 GB) |
| **Espacio en disco** | ~400 MB libres (incluye Python 3.12 embebido y dependencias) |
| **Navegador Web** | Google Chrome, Microsoft Edge, Mozilla Firefox o Brave |
| **Internet** | Solo requerido para generar borradores con la API gratuita de Gemini (o Groq). La indexación y búsqueda exacta FTS5 funcionan **100 % offline**. |
| **Red institucional / Firewall** | Permitir salida HTTPS (`443`) hacia `generativelanguage.googleapis.com` (o `api.groq.com`). |
| **Librerías Windows** | *Microsoft Visual C++ Redistributable 2015–2022 (x64)* — ya viene preinstalado en la mayoría de PCs Windows 10/11. |

</details>

---

## 🧠 Arquitectura Técnica

GEMA está construido como una aplicación **single-process** ultraligera: un solo proceso Python sirve simultáneamente la interfaz web moderna y la API REST, eliminando dependencias pesadas como Docker, ChromaDB o servidores externos.

```mermaid
flowchart TD
    UI["🌐 Interfaz Web Emerald\n(HTML5 + CSS3 + Vanilla JS\n0 inline styles · Modo Claro/Oscuro)"] <--> API["⚡ FastAPI + Uvicorn\n(127.0.0.1:8000 dinámico)"]
    API --> PDF["📄 PyMuPDF Parser\nValidador Estricto + Extractor\nCompetencias / RAP / Criterios"]
    API --> RAG["🔎 Motor RAG Híbrido\nSQLite FTS5 (BM25 español)\n+ Similitud Coseno NumPy\n+ Reciprocal Rank Fusion (RRF)"]
    PDF --> DB[("🗄️ SQLite Local (data/gema.db)\n5 tablas relacionales + FTS5\n+ Embeddings float32")]
    RAG --> DB
    RAG --> LLM["🤖 Cliente LLM Resiliente\nGoogle Gemini Interactions API\n(gemini-3.5-flash-lite → fallback)\n+ Groq Llama 3.3 70B"]
    API --> DOCX["📝 Exportador Word\npython-docx (GFPI-F-135 V04)"]
    API --> XLSX["📊 Exportador Excel\nopenpyxl (GFPI-F-134 V04\n& Proyecto Formativo 2026)"]
```

### Stack Tecnológico
- **Backend:** Python 3.12 · FastAPI · Uvicorn · SQLAlchemy 2.0 · Pydantic v2
- **Motor Híbrido de Búsqueda:** SQLite `FTS5` (`unicode61 remove_diacritics 2`) + `NumPy` vector search + *Curricular Window Expansion*
- **Procesamiento Documental:** `pymupdf` (PyMuPDF) · `python-docx` · `openpyxl`
- **Modelos de Lenguaje:** `google-genai` (Interactions API + `gemini-embedding-001`) con fallback automático a Groq (`llama-3.3-70b-versatile`)
- **Frontend:** HTML5 semántico + CSS3 modular (`styles.css`) + JavaScript limpio (`app.js`), sin frameworks pesados ni compilación Node.js

---

## 🛠️ Instalación para Desarrolladores

<details>
<summary><strong>Estructura del repositorio</strong></summary>

```text
GEMA/
├── app/
│   ├── __init__.py          # Versión del aplicativo
│   ├── config.py            # Configuración dinámica y persistencia local .env
│   ├── database.py          # Conexión SQLite + inicialización FTS5 y triggers
│   ├── models.py            # 5 tablas ORM (documents, chunks, queries, citations, artifacts)
│   ├── schemas.py           # Contratos Pydantic v2
│   ├── pdf_processor.py     # Parser SOFIA Plus, validador estricto y extractor Competencia→RAP
│   ├── rag_engine.py        # Búsqueda híbrida FTS5 + NumPy RRF + prompts pedagógicos
│   ├── llm_client.py        # Gemini Interactions API + embeddings + fallback Groq
│   ├── docx_exporter.py     # Generador nativo Word (.docx) GFPI-F-135 V04 y rúbricas
│   ├── xlsx_exporter.py     # Generador nativo Excel (.xlsx) GFPI-F-134 V04 y Proyecto 2026
│   ├── main.py              # API REST FastAPI y servidor de archivos estáticos
│   ├── launcher.py          # Lanzador con detección de puerto libre y apertura de navegador
│   └── static/              # Frontend limpio (index.html, styles.css, app.js, gema-icon.svg, favicon.ico)
├── scripts/
│   ├── build_portable_zip.ps1  # Generador del paquete portable Windows con Python embebido
│   └── eval_rag.py             # Harness de evaluación (Recall, Citas y Control de Abstención)
├── tests/
│   └── test_api.py          # Pruebas automatizadas end-to-end (pytest)
├── Iniciar_GEMA.bat         # Lanzador de doble clic para Windows
├── gema.ico                 # Ícono oficial multi-resolución (16px–256px)
├── requirements.txt         # Dependencias Python
├── .env.example             # Plantilla de configuración (sin claves reales)
└── LICENSE                  # Licencia MIT
```

</details>

### 1. Clonar y ejecutar desde el código fuente
```powershell
git clone https://github.com/FARGOZ/GEMA.git
cd GEMA
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m app.launcher
```

### 2. Ejecutar pruebas automatizadas y evaluación RAG
```powershell
.\.venv\Scripts\pytest -v
.\.venv\Scripts\python scripts\eval_rag.py
```

### 3. Compilar el paquete portable de Windows (para Releases)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_portable_zip.ps1
```
El script descarga Python 3.12 embebido oficial, instala únicamente las dependencias de producción (excluyendo `pytest`, `.env` y `data/gema.db`) y genera `dist\GEMA-Portable-Windows.zip`.

---

## 🔐 Privacidad y Aviso Open-Source

> [!NOTE]
> **Proyecto abierto de carácter público y comunitario.**  
> GEMA **no contiene** logos institucionales, marcas registradas, datos personales, claves API ni documentos privados en este repositorio. Cada instructor trabaja exclusivamente con los PDFs que carga en su propio computador.

---

## 👨‍💻 Autor y Créditos

<div align="center">

| Rol | Autor | Perfil |
| :--- | :--- | :--- |
| **Creador, Arquitecto Pedagógico y Desarrollador Principal** | **Farley Giovanni Gonzalez Londoño** (`FARGOZ`) | [![GitHub FARGOZ](https://img.shields.io/badge/GitHub-FARGOZ-059669?style=flat-square&logo=github)](https://github.com/FARGOZ) |

</div>

### Contribuciones
Las mejoras, reportes de errores (*Issues*) y *Pull Requests* de la comunidad docente y desarrolladora son bienvenidos. Si este proyecto te ahorra horas de planeación pedagógica, dale una ⭐ en GitHub para ayudar a que más instructores lo descubran.

---

<div align="center">

**Distribuido bajo la [Licencia MIT](LICENSE) · © 2026 Farley Giovanni Gonzalez Londoño (FARGOZ)**  
*Hecho con precisión técnica y vocación pedagógica para facilitar la labor docente.*

</div>
