import os
import re
import unicodedata
from pathlib import Path

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).with_name(".env"))

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_DIRECT_CHARS = 14000
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
STOPWORDS_ES = {
    "de", "la", "el", "en", "que", "y", "a", "los", "las", "un", "una",
    "por", "con", "para", "del", "al", "se", "es", "no", "si", "su",
    "como", "cual", "cuales", "que", "quien", "donde", "cuando", "cuanto",
    "cuantos", "cuantas", "sobre", "entre", "mas", "o", "pero", "este",
    "esta", "esto", "ese", "esa", "eso", "son", "fue", "ser", "hay",
}

BASE_SYSTEM_PROMPT = (
    "Eres un asistente útil que responde preguntas basándose únicamente en el contenido "
    "del archivo proporcionado. Si la respuesta no se encuentra en el documento, "
    "indícalo claramente sin inventar información."
)


class AIClient:
    def __init__(
        self,
        api_key: str | None = None,
        model_name: str = "gemini-3.8-flash",
        groq_api_key: str | None = None,
        groq_model: str = "qwen/qwen3.8-27b",
    ):
        self.gemini_key = api_key or os.getenv("GEMINI_API_KEY")
        self.groq_key = groq_api_key or os.getenv("GROQ_API_KEY")
        if not self.gemini_key and not self.groq_key:
            raise ValueError("Falta configurar GEMINI_API_KEY o GROQ_API_KEY.")

        self.client = genai.Client(api_key=self.gemini_key) if self.gemini_key else None
        self.model_name = model_name
        self.groq_model = groq_model

    @staticmethod
    def _normalizar(texto: str) -> str:
        sin_acentos = "".join(
            c for c in unicodedata.normalize("NFD", texto.lower())
            if unicodedata.category(c) != "Mn"
        )
        return sin_acentos

    @classmethod
    def _seleccionar_fragmentos_relevantes(
        cls,
        contenido_archivo: str,
        consulta: str,
        max_chars: int = MAX_DIRECT_CHARS,
    ) -> tuple[str, bool]:
        """Si el archivo excede max_chars, selecciona los fragmentos más relevantes para la pregunta."""
        if len(contenido_archivo) <= max_chars:
            return contenido_archivo, False

        chunks: list[str] = []
        step = max(CHUNK_SIZE - CHUNK_OVERLAP, 200)
        for i in range(0, len(contenido_archivo), step):
            fragmento = contenido_archivo[i : i + CHUNK_SIZE].strip()
            if fragmento:
                chunks.append(fragmento)
            if i + CHUNK_SIZE >= len(contenido_archivo):
                break

        tokens_consulta = [
            t for t in re.findall(r"[a-z0-9]+", cls._normalizar(consulta))
            if len(t) > 2 and t not in STOPWORDS_ES
        ]
        numeros_consulta = set(re.findall(r"\b\d+\b", consulta))

        puntuados: list[tuple[float, int]] = []
        for idx, chunk in enumerate(chunks):
            norm_chunk = cls._normalizar(chunk)
            score = 0.0
            for tok in set(tokens_consulta):
                cnt = norm_chunk.count(tok)
                if cnt > 0:
                    score += 2.0 + min(cnt, 5) * 0.5
            for num in numeros_consulta:
                if re.search(rf"\b{re.escape(num)}\b", norm_chunk):
                    score += 3.0
            puntuados.append((score, idx))

        # Siempre incluimos el inicio del documento (portada/índice) + los fragmentos de mayor puntaje
        seleccionados_idx = {0}
        total_chars = len(chunks[0]) if chunks else 0

        for score, idx in sorted(puntuados, key=lambda x: (-x[0], x[1])):
            if idx in seleccionados_idx:
                continue
            largo = len(chunks[idx])
            if total_chars + largo + 10 > max_chars:
                continue
            seleccionados_idx.add(idx)
            total_chars += largo + 10

        partes = [
            f"[Fragmento {idx + 1}/{len(chunks)}]\n{chunks[idx]}"
            for idx in sorted(seleccionados_idx)
        ]
        return "\n\n...\n\n".join(partes), True

    def build_prompt(
        self,
        nombre_archivo: str,
        contenido_archivo: str,
        historial_mensajes: list[dict],
        nueva_pregunta: str,
        max_doc_chars: int = MAX_DIRECT_CHARS,
    ) -> str:
        """Construye un único prompt con el documento (o sus fragmentos relevantes) y la memoria reciente."""
        contexto_memoria = ""
        if historial_mensajes:
            recientes = historial_mensajes[-6:]
            piezas = []
            for m in recientes:
                rol = "Usuario" if m["emisor"] == "usuario" else "Asistente"
                texto_m = m["texto"]
                if len(texto_m) > 600:
                    texto_m = texto_m[:600] + "..."
                piezas.append(f"{rol}: {texto_m}")
            contexto_memoria = (
                "Aquí tienes las interacciones recientes de esta conversación para contexto:\n\n"
                + "\n\n".join(piezas)
                + "\n\n"
            )

        texto_doc, fue_recortado = self._seleccionar_fragmentos_relevantes(
            contenido_archivo, nueva_pregunta, max_chars=max_doc_chars
        )
        nota_recorte = (
            " (fragmentos más relevantes seleccionados por longitud del documento)"
            if fue_recortado
            else ""
        )

        full_prompt = (
            f"--- ARCHIVO: {nombre_archivo}{nota_recorte} ---\n"
            f"{texto_doc}\n"
            f"--- FIN DEL ARCHIVO ---\n\n"
            f"{contexto_memoria}"
            f"Usuario: {nueva_pregunta}\n"
            f"Asistente:"
        )
        return full_prompt

    def _ask_gemini(self, full_prompt: str) -> str:
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=full_prompt,
            config=types.GenerateContentConfig(
                system_instruction=BASE_SYSTEM_PROMPT,
                temperature=0.2,
            ),
        )
        return (response.text or "").strip() or "(Sin respuesta del modelo.)"

    def _ask_groq(self, full_prompt: str) -> str:
        payload = {
            "model": self.groq_model,
            "messages": [
                {"role": "system", "content": BASE_SYSTEM_PROMPT},
                {"role": "user", "content": full_prompt},
            ],
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {self.groq_key}",
            "Content-Type": "application/json",
        }
        resp = httpx.post(GROQ_API_URL, json=payload, headers=headers, timeout=60.0)
        if resp.is_error:
            try:
                err_detail = resp.json().get("error", {}).get("message", resp.text)
            except Exception:
                err_detail = resp.text
            raise RuntimeError(f"HTTP {resp.status_code}: {err_detail}")
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            return "(Sin respuesta del modelo.)"
        content = (choices[0].get("message") or {}).get("content") or ""
        return content.strip() or "(Sin respuesta del modelo.)"

    def ask_llm(
        self,
        nombre_archivo: str,
        contenido_archivo: str,
        historial_mensajes: list[dict],
        nueva_pregunta: str
    ) -> str:
        """Envía el prompt a Groq (qwen/qwen3.8-27b) como primario y, si falla, hace fallback a Gemini."""
        if not nueva_pregunta.strip():
            return "No recibí ninguna pregunta."

        full_prompt = self.build_prompt(
            nombre_archivo, contenido_archivo, historial_mensajes, nueva_pregunta
        )

        groq_error: Exception | None = None
        if self.groq_key:
            try:
                return self._ask_groq(full_prompt)
            except Exception as e:
                groq_error = e

        if self.client is not None:
            try:
                return self._ask_gemini(full_prompt)
            except Exception as gemini_error:
                if groq_error is not None:
                    raise RuntimeError(
                        f"Error en Groq ({groq_error}) y en fallback Gemini ({gemini_error})."
                    )
                raise RuntimeError(f"Error al consultar la API de Gemini: {gemini_error}")

        # Lanzamos RuntimeError para que el QThread en PySide6 muestre alerta y no lo guarde como respuesta en SQLite
        raise RuntimeError(f"Error al consultar la API de Groq: {groq_error}")