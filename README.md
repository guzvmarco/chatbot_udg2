# Chatbot UDG — Asistente Normativo sobre Documentos PDF/TXT

Aplicación de escritorio en **Python + PySide6 (Qt)** que permite iniciar sesión, cargar reglamentos o documentos (`.pdf` / `.txt`), realizar preguntas contextuales asistidas por IA (**Google Gemini** o **Groq** como respaldo) basadas únicamente en el archivo cargado, guardar el historial en **SQLite** y exportar conversaciones a **JSON** o **XML**.

---

## Estructura del Proyecto

```text
chatbot_udg2/
├── archivos/                   # Reglamentos UDG de ejemplo en PDF
│   ├── Ingreso_Alumnos.pdf
│   ├── evaluacion_promocion.pdf
│   ├── posgrado.pdf
│   ├── revalidaciones_equivalencias_acreditacion.pdf
│   └── titulacion.pdf
├── back_end/
│   ├── chat_controller.py      # Orquestador de sesión, consultas y telemetría JSONL
│   ├── db.py                   # Persistencia SQLite (usuarios, conversaciones, mensajes)
│   ├── export.py               # Exportación de conversaciones a JSON y XML
│   ├── file_manager.py         # Extracción de texto desde archivos .pdf (PyMuPDF) y .txt
│   ├── llm.py                  # Cliente Gemini / Groq con selección de fragmentos relevantes
│   └── .env.example            # Plantilla de variables de entorno (ubicación: back_end/.env)
├── front_End/
│   ├── main.py                 # Punto de entrada de la app de escritorio (PySide6)
│   ├── Login.ui                # Interfaz gráfica de inicio de sesión y registro
│   ├── Chat.ui                 # Interfaz gráfica del chat e historial
│   └── main.spec               # Especificación de empaquetado PyInstaller
└── requirements.txt            # Dependencias Python del proyecto
```

---

## Requisitos Previos

- **Python 3.10+**
- Al menos una clave API configurada:
  - **`GEMINI_API_KEY`** (Google AI Studio), o
  - **`GROQ_API_KEY`** (Groq Cloud).

---

## Cómo Instalar y Ejecutar

### 1. Clonar el repositorio e instalar dependencias

```bash
git clone https://github.com/guzvmarco/chatbot_udg2.git
cd chatbot_udg2
python -m venv .venv
```

**Windows (PowerShell):**
```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configurar las claves API (`back_end/.env`)

El módulo `back_end/llm.py` carga automáticamente las variables desde **`back_end/.env`** (no desde la raíz). Copia la plantilla y agrega tu clave:

```bash
# Windows (PowerShell):
Copy-Item back_end\.env.example back_end\.env

# macOS / Linux:
cp back_end/.env.example back_end/.env
```

Edita `back_end/.env` con al menos una API Key:
```env
GEMINI_API_KEY=tu_api_key_de_gemini
GROQ_API_KEY=tu_api_key_de_groq
```

### 3. Ejecutar la aplicación

Desde la raíz del proyecto (`chatbot_udg2/`):

```bash
python front_End/main.py
```

---

## Uso Rápido

1. **Registro / Inicio de Sesión:** Crea un usuario nuevo o inicia sesión en la ventana de `Login`.
2. **Cargar Documento:** Selecciona cualquiera de los PDFs en `archivos/` o cualquier `.pdf`/`.txt` propio.
3. **Consultar:** Escribe tus preguntas en el chat; el sistema selecciona los fragmentos más relevantes si el documento es extenso y responde sin inventar información fuera del archivo.
4. **Historial y Exportación:** Consulta conversaciones previas almacenadas en `conversations.db` o expórtalas en formato **JSON** o **XML**.
