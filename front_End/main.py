import html
import sys
from pathlib import Path

from PySide6.QtCore import QFile, Qt, QThread, Signal
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication, QFileDialog, QListWidgetItem, QMessageBox

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from back_end.chat_controller import ChatController


class LLMWorker(QThread):
    """Ejecuta la consulta al modelo de IA en segundo plano para no congelar la UI."""

    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, controller: ChatController, pregunta: str):
        super().__init__()
        self.controller = controller
        self.pregunta = pregunta

    def run(self):
        try:
            resultado = self.controller.enviar_pregunta(self.pregunta)
            self.finished_ok.emit(resultado)
        except Exception as exc:
            self.failed.emit(str(exc))


class SistemaUDG:
    def __init__(self):
        self.ui_dir = Path(__file__).resolve().parent
        try:
            self.controller = ChatController()
        except Exception as exc:
            QMessageBox.critical(
                None,
                "Error de configuración",
                f"No se pudo inicializar el backend:\n{exc}",
            )
            sys.exit(1)

        self.worker: LLMWorker | None = None

        self.ventana_login = self.cargar_interfaz("Login.ui")
        self.ventana_chat = self.cargar_interfaz("Chat.ui")

        self.conectar_eventos_login()
        self.conectar_eventos_chat()
        self.ventana_login.show()

    def cargar_interfaz(self, nombre_ui: str):
        """Abre un archivo .ui y lo convierte en una ventana funcional."""
        ruta_ui = self.ui_dir / nombre_ui
        archivo = QFile(str(ruta_ui))
        if not archivo.open(QFile.ReadOnly):
            print(f"Error: No se pudo abrir el archivo {ruta_ui}")
            sys.exit(-1)

        loader = QUiLoader()
        ventana = loader.load(archivo)
        archivo.close()
        return ventana

    # =========================================================================
    # SECCIÓN 1: LOGIN Y REGISTRO (SQLite vía ChatController)
    # =========================================================================
    def conectar_eventos_login(self):
        self.ventana_login.btn_login.clicked.connect(self.iniciar_sesion)
        self.ventana_login.btn_registrar.clicked.connect(self.registrar_usuario)
        self.ventana_login.input_contrasena.returnPressed.connect(self.iniciar_sesion)

    def registrar_usuario(self):
        usuario = self.ventana_login.input_usuario.text().strip()
        contrasena = self.ventana_login.input_contrasena.text().strip()

        if not usuario or not contrasena:
            self.ventana_login.label_mensaje.setStyleSheet("color: red;")
            self.ventana_login.label_mensaje.setText("Completa usuario y contraseña.")
            return

        if self.controller.registrar(usuario, contrasena):
            self.ventana_login.label_mensaje.setStyleSheet("color: green;")
            self.ventana_login.label_mensaje.setText(
                "¡Cuenta registrada! Ya puedes iniciar sesión."
            )
            self.ventana_login.input_usuario.clear()
            self.ventana_login.input_contrasena.clear()
        else:
            self.ventana_login.label_mensaje.setStyleSheet("color: red;")
            self.ventana_login.label_mensaje.setText("Ese usuario ya está registrado.")

    def iniciar_sesion(self):
        usuario = self.ventana_login.input_usuario.text().strip()
        contrasena = self.ventana_login.input_contrasena.text().strip()

        if not usuario or not contrasena:
            self.ventana_login.label_mensaje.setStyleSheet("color: red;")
            self.ventana_login.label_mensaje.setText("Ingresa tu usuario y contraseña.")
            return

        if self.controller.iniciar_sesion(usuario, contrasena):
            self.ventana_login.label_mensaje.clear()
            self.ventana_login.input_usuario.clear()
            self.ventana_login.input_contrasena.clear()

            self.ventana_chat.label_usuario.setText(f"Usuario: {usuario}")
            self.recargar_historial_usuario(seleccionar_primero=True)

            self.ventana_login.hide()
            self.ventana_chat.show()
        else:
            self.ventana_login.label_mensaje.setStyleSheet("color: red;")
            self.ventana_login.label_mensaje.setText("Usuario o contraseña incorrectos.")

    def cerrar_sesion(self):
        """Cierra sesión en el controlador y regresa a la ventana de login."""
        self.controller.cerrar_sesion()
        self.ventana_chat.lista_historial.clear()
        self.ventana_chat.chat_history.clear()
        self.ventana_chat.label_usuario.setText("Usuario: -")
        self.ventana_chat.label_archivo.setText("Archivo: Sin archivo cargado")
        self.ventana_chat.hide()
        self.ventana_login.show()

    # =========================================================================
    # SECCIÓN 2: CHAT, ARCHIVOS, HISTORIAL Y EXPORTACIÓN
    # =========================================================================
    def conectar_eventos_chat(self):
        self.ventana_chat.btn_nuevo_chat.clicked.connect(self.crear_nuevo_chat)
        self.ventana_chat.btn_borrar_chat.clicked.connect(self.eliminar_chat_actual)
        self.ventana_chat.btn_exportar_json.clicked.connect(
            lambda: self.exportar_conversacion("json")
        )
        self.ventana_chat.btn_exportar_xml.clicked.connect(
            lambda: self.exportar_conversacion("xml")
        )
        self.ventana_chat.btn_logout.clicked.connect(self.cerrar_sesion)
        self.ventana_chat.lista_historial.itemClicked.connect(self.cambiar_chat)

        self.ventana_chat.send_button.clicked.connect(self.enviar_mensaje)
        self.ventana_chat.message_input.returnPressed.connect(self.enviar_mensaje)

    def recargar_historial_usuario(
        self,
        seleccionar_id: int | None = None,
        seleccionar_primero: bool = False,
    ):
        """Carga las conversaciones guardadas del usuario desde SQLite."""
        lista = self.ventana_chat.lista_historial
        lista.clear()

        conversaciones = self.controller.listar_historial()
        fila_objetivo = -1

        for idx, conv in enumerate(conversaciones):
            etiqueta = f"#{conv['id']} · {conv['nombre_archivo']}\n({conv['fecha_creacion']})"
            item = QListWidgetItem(etiqueta)
            item.setData(Qt.UserRole, conv["id"])
            lista.addItem(item)

            if seleccionar_id is not None and conv["id"] == seleccionar_id:
                fila_objetivo = idx

        if fila_objetivo == -1 and seleccionar_primero and conversaciones:
            fila_objetivo = 0

        if fila_objetivo >= 0:
            lista.setCurrentRow(fila_objetivo)
            conv_id = lista.item(fila_objetivo).data(Qt.UserRole)
            self.cargar_conversacion_en_pantalla(conv_id)
        else:
            self.controller.conversacion_actual_id = None
            self.ventana_chat.label_archivo.setText("Archivo: Sin archivo cargado")
            self.ventana_chat.chat_history.clear()
            self.agregar_aviso_sistema(
                "No tienes conversaciones activas. Haz clic en 'Cargar archivo / Nuevo chat' "
                "para seleccionar un archivo .txt o .pdf y comenzar."
            )

    def cargar_conversacion_en_pantalla(self, conversacion_id: int):
        try:
            detalle = self.controller.cargar_conversacion(conversacion_id)
        except Exception as exc:
            QMessageBox.warning(self.ventana_chat, "Error", str(exc))
            return

        self.ventana_chat.label_archivo.setText(
            f"Archivo: {detalle['nombre_archivo']}"
        )
        self.ventana_chat.chat_history.clear()
        self.agregar_aviso_sistema(
            f"Conversación #{detalle['id']} cargada · Archivo: {detalle['nombre_archivo']}"
        )
        for msg in detalle["mensajes"]:
            self.agregar_burbuja(msg["emisor"], msg["texto"], msg["fecha_hora"])

    def cambiar_chat(self, item: QListWidgetItem):
        conv_id = item.data(Qt.UserRole)
        if conv_id is not None:
            self.cargar_conversacion_en_pantalla(conv_id)

    def crear_nuevo_chat(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self.ventana_chat,
            "Seleccionar archivo de contexto",
            str(PROJECT_ROOT),
            "Documentos (*.txt *.pdf)",
        )
        if not ruta:
            return

        try:
            info = self.controller.iniciar_nueva_conversacion(ruta)
        except Exception as exc:
            QMessageBox.warning(
                self.ventana_chat,
                "Error al cargar archivo",
                f"No se pudo procesar el archivo seleccionado:\n{exc}",
            )
            return

        self.recargar_historial_usuario(seleccionar_id=info["conversacion_id"])

    def eliminar_chat_actual(self):
        item = self.ventana_chat.lista_historial.currentItem()
        if not item:
            return

        conv_id = item.data(Qt.UserRole)
        if conv_id is None:
            return

        self.controller.eliminar_conversacion(conv_id)
        self.recargar_historial_usuario(seleccionar_primero=True)

    def exportar_conversacion(self, formato: str):
        conv_id = self.controller.conversacion_actual_id
        if not conv_id:
            QMessageBox.information(
                self.ventana_chat,
                "Sin conversación",
                "Selecciona o inicia una conversación antes de exportar.",
            )
            return

        ext = formato.lower()
        filtro = "Archivo JSON (*.json)" if ext == "json" else "Archivo XML (*.xml)"
        nombre_sugerido = f"conversacion_{conv_id}.{ext}"

        ruta_salida, _ = QFileDialog.getSaveFileName(
            self.ventana_chat,
            f"Exportar conversación a {ext.upper()}",
            str(PROJECT_ROOT / nombre_sugerido),
            filtro,
        )
        if not ruta_salida:
            return

        try:
            mensaje = self.controller.exportar(conv_id, ruta_salida, ext)
            QMessageBox.information(self.ventana_chat, "Exportación exitosa", mensaje)
        except Exception as exc:
            QMessageBox.critical(self.ventana_chat, "Error al exportar", str(exc))

    # =========================================================================
    # SECCIÓN 3: ENVÍO DE PREGUNTAS Y BURBUJAS DIFERENCIADAS
    # =========================================================================
    def _set_input_enabled(self, enabled: bool):
        self.ventana_chat.message_input.setEnabled(enabled)
        self.ventana_chat.send_button.setEnabled(enabled)

    def enviar_mensaje(self):
        if self.worker is not None and self.worker.isRunning():
            return

        if not self.controller.conversacion_actual_id:
            QMessageBox.warning(
                self.ventana_chat,
                "Archivo requerido",
                "Carga primero un archivo (.txt o .pdf) con el botón 'Cargar archivo / Nuevo chat'.",
            )
            return

        pregunta = self.ventana_chat.message_input.text().strip()
        if not pregunta:
            return

        self.ventana_chat.message_input.clear()
        self._set_input_enabled(False)
        self.ventana_chat.statusbar.showMessage("Consultando al modelo de IA...")

        self.worker = LLMWorker(self.controller, pregunta)
        self.worker.finished_ok.connect(self._on_respuesta_recibida)
        self.worker.failed.connect(self._on_error_respuesta)
        self.worker.start()

    def _on_respuesta_recibida(self, resultado: dict):
        u = resultado["usuario"]
        m = resultado["modelo"]
        self.agregar_burbuja(u["emisor"], u["texto"], u["fecha_hora"])
        self.agregar_burbuja(m["emisor"], m["texto"], m["fecha_hora"])
        self.ventana_chat.statusbar.clearMessage()
        self._set_input_enabled(True)
        self.ventana_chat.message_input.setFocus()

    def _on_error_respuesta(self, error_msg: str):
        self.ventana_chat.statusbar.clearMessage()
        self._set_input_enabled(True)
        QMessageBox.critical(
            self.ventana_chat,
            "Error al consultar el modelo",
            error_msg,
        )

    def agregar_aviso_sistema(self, texto: str):
        seguro = html.escape(texto)
        bloque = (
            "<div style='margin: 6px 0; text-align: center; color: #555555; "
            "font-size: 12px; font-style: italic;'>"
            f"{seguro}"
            "</div>"
        )
        self.ventana_chat.chat_history.append(bloque)

    def agregar_burbuja(self, emisor: str, texto: str, fecha_hora: str = ""):
        seguro = html.escape(texto).replace("\n", "<br>")
        hora_html = (
            f"<div style='font-size: 10px; color: #666666; margin-top: 4px;'>"
            f"{html.escape(fecha_hora)}</div>"
            if fecha_hora
            else ""
        )

        if emisor == "usuario":
            bloque = (
                "<table width='100%' cellspacing='0' cellpadding='4' style='margin: 4px 0;'>"
                "<tr><td width='20%'></td>"
                "<td width='80%' style='background-color: #d9ecff; border: 1px solid #9ec8f5; "
                "border-radius: 8px; padding: 8px;'>"
                "<div style='font-weight: bold; color: #0c4a8a; margin-bottom: 2px;'>Usuario</div>"
                f"<div style='color: #111111;'>{seguro}</div>"
                f"{hora_html}"
                "</td></tr></table>"
            )
        else:
            bloque = (
                "<table width='100%' cellspacing='0' cellpadding='4' style='margin: 4px 0;'>"
                "<tr>"
                "<td width='80%' style='background-color: #f1f3f4; border: 1px solid #d0d7de; "
                "border-radius: 8px; padding: 8px;'>"
                "<div style='font-weight: bold; color: #1f5c34; margin-bottom: 2px;'>Modelo IA</div>"
                f"<div style='color: #111111;'>{seguro}</div>"
                f"{hora_html}"
                "</td><td width='20%'></td></tr></table>"
            )

        self.ventana_chat.chat_history.append(bloque)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    sistema = SistemaUDG()
    sys.exit(app.exec())
