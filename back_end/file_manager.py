import pymupdf
from pathlib import Path
#La aplicación deberá permitir al usuario seleccionar y cargar un archivo desde el sistema de archivos. Este archivo representará la fuente de información sobre la cual se realizarán las preguntas. No es necesario mandar el archivo al modelo, en el caso de los archivos pdf se podrán convertir primero a texto y luego mandar el texto al modelo. En el caso de los txt se manda directamente el texto del archivo al modelo.
class FileManager:
    @staticmethod
    def extraer_texto(ruta_archivo: str) -> tuple[str, str]:
        path = Path(ruta_archivo)
        ext = path.suffix.lower()

        if ext == ".txt":
            texto = path.read_text(encoding="utf-8", errors="replace")
        elif ext == ".pdf":
            with pymupdf.open(str(path)) as pdf:
                texto = "\n".join(pagina.get_text("text") for pagina in pdf)
        else:
            raise ValueError(f"Formato no soportado: {ext}")

        texto_limpio = texto.strip()
        if not texto_limpio:
            raise ValueError("El archivo está vacío o no tiene texto seleccionable.")

        return path.name, texto_limpio
