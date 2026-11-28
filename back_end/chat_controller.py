import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .db import DatabaseManager
from .file_manager import FileManager
from .llm import AIClient
from .export import exportar_json, exportar_xml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = str(PROJECT_ROOT / "conversations.db")
DEFAULT_TELEMETRY_PATH = PROJECT_ROOT / "data_pipeline" / "datasets" / "raw" / "eventos_stream.jsonl"


class ChatController:
    def __init__(
        self,
        api_key: str | None = None,
        db_path: str = DEFAULT_DB_PATH,
        telemetry_path: str | Path = DEFAULT_TELEMETRY_PATH,
    ):
        self.db = DatabaseManager(db_path=db_path)
        self.ai = AIClient(api_key=api_key)
        self.telemetry_path = Path(telemetry_path)
        self.usuario_actual: dict | None = None
        self.conversacion_actual_id: int | None = None

    # =========================================================================
    # 1. AUTENTICACIÓN Y SESIÓN
    # =========================================================================
    def registrar(self, username: str, password: str) -> bool:
        return self.db.registrar_usuario(username, password)

    def iniciar_sesion(self, username: str, password: str) -> bool:
        user = self.db.autenticar_usuario(username, password)
        if user:
            self.usuario_actual = user
            return True
        return False

    def cerrar_sesion(self) -> None:
        self.usuario_actual = None
        self.conversacion_actual_id = None

    # =========================================================================
    # 2. ARCHIVOS E HISTORIAL DE CONVERSACIONES
    # =========================================================================
    def iniciar_nueva_conversacion(self, ruta_archivo: str) -> dict:
        if not self.usuario_actual:
            raise PermissionError("Debes iniciar sesión primero.")

        # 1. Extraer texto del .txt o .pdf
        nombre_archivo, contenido = FileManager.extraer_texto(ruta_archivo)

        # 2. Guardar la nueva conversación en SQLite y marcarla como activa
        conv_id = self.db.save_conversation(
            usuario_id=self.usuario_actual["id"],
            nombre_archivo=nombre_archivo,
            contenido_archivo=contenido
        )
        self.conversacion_actual_id = conv_id

        return {
            "conversacion_id": conv_id,
            "archivo": nombre_archivo
        }

    def listar_historial(self) -> list[dict]:
        if not self.usuario_actual:
            return []
        return self.db.obtener_conversaciones_usuario(self.usuario_actual["id"])

    def cargar_conversacion(self, conversacion_id: int) -> dict:
        detalle = self.db.obtener_detalle_conversacion(conversacion_id)
        if not detalle:
            raise ValueError("La conversación seleccionada no existe.")

        self.conversacion_actual_id = conversacion_id
        return detalle

    def eliminar_conversacion(self, conversacion_id: int) -> None:
        self.db.delete_conversation(conversacion_id)
        if self.conversacion_actual_id == conversacion_id:
            self.conversacion_actual_id = None

    # =========================================================================
    # 3. FLUJO DE PREGUNTAS Y RESPUESTAS CON GEMINI
    # =========================================================================
    def _emitir_telemetria(
        self,
        conversacion_id: int,
        nombre_archivo: str,
        latencia_ms: float,
        pregunta: str,
        respuesta: str,
        event_timestamp: str,
    ) -> None:
        """Registra un evento de telemetría en formato JSONL sin afectar la operación OLTP."""
        try:
            self.telemetry_path.parent.mkdir(parents=True, exist_ok=True)
            tokens_estimados = max(1, (len(pregunta) + len(respuesta)) // 4)
            evento = {
                "event_id": str(uuid.uuid4()),
                "usuario_id": self.usuario_actual["id"] if self.usuario_actual else None,
                "conversacion_id": conversacion_id,
                "nombre_archivo": nombre_archivo,
                "latencia_ms": round(latencia_ms, 2),
                "tokens_estimados": tokens_estimados,
                "event_timestamp": event_timestamp,
                "ingestion_timestamp": datetime.now(timezone.utc).isoformat(),
            }
            with self.telemetry_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(evento, ensure_ascii=False) + "\n")
        except Exception:
            # La telemetría es best-effort para no interrumpir la experiencia de escritorio.
            pass

    def enviar_pregunta(self, pregunta: str) -> dict:
        if not self.conversacion_actual_id:
            raise ValueError("Carga un archivo o selecciona una conversación primero.")

        # 1. Recuperar el contenido del archivo y los mensajes previos desde SQLite
        detalle = self.db.obtener_detalle_conversacion(self.conversacion_actual_id)
        if not detalle:
            raise ValueError("No se encontró la conversación activa.")

        # 2. Consultar a Gemini con el documento + historial previo midiendo latencia
        event_timestamp = datetime.now(timezone.utc).isoformat()
        t_inicio = time.perf_counter()
        respuesta_texto = self.ai.ask_llm(
            nombre_archivo=detalle["nombre_archivo"],
            contenido_archivo=detalle["contenido_archivo"],
            historial_mensajes=detalle["mensajes"],
            nueva_pregunta=pregunta
        )
        latencia_ms = (time.perf_counter() - t_inicio) * 1000.0

        # 3. Persistir ambos mensajes en SQLite (solo si Gemini respondió bien)
        hora_usuario = self.db.save_message(self.conversacion_actual_id, "usuario", pregunta)
        hora_modelo = self.db.save_message(self.conversacion_actual_id, "modelo", respuesta_texto)

        # 4. Emitir evento de telemetría en formato JSONL
        self._emitir_telemetria(
            conversacion_id=self.conversacion_actual_id,
            nombre_archivo=detalle["nombre_archivo"],
            latencia_ms=latencia_ms,
            pregunta=pregunta,
            respuesta=respuesta_texto,
            event_timestamp=event_timestamp,
        )

        return {
            "usuario": {
                "emisor": "usuario",
                "texto": pregunta,
                "fecha_hora": hora_usuario
            },
            "modelo": {
                "emisor": "modelo",
                "texto": respuesta_texto,
                "fecha_hora": hora_modelo
            }
        }

    # =========================================================================
    # 4. EXPORTACIÓN A JSON Y XML
    # =========================================================================
    def exportar(self, conversacion_id: int, ruta_salida: str, formato: str) -> str:
        detalle = self.db.obtener_detalle_conversacion(conversacion_id)
        if not detalle:
            raise ValueError("No existe la conversación que intentas exportar.")

        fmt = formato.strip().lower()
        if fmt == "json":
            return exportar_json(detalle, ruta_salida)
        elif fmt == "xml":
            return exportar_xml(detalle, ruta_salida)
        else:
            raise ValueError("Formato no soportado. Usa 'json' o 'xml'.")