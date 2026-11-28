import json
import xml.etree.ElementTree as ET
from datetime import datetime


def exportar_json(datos_conversacion: dict, ruta_salida: str) -> str:
    """Exporta la conversación completa a JSON siguiendo la estructura de la rúbrica."""
    estructura = {
        "conversacion_id": datos_conversacion["id"],
        "archivo": datos_conversacion["nombre_archivo"],
        "mensajes": [
            {
                "emisor": m["emisor"],
                "texto": m["texto"],
                "fecha_hora": m.get("fecha_hora", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            }
            for m in datos_conversacion["mensajes"]
        ]
    }
    with open(ruta_salida, "w", encoding="utf-8") as f:
        json.dump(estructura, f, ensure_ascii=False, indent=2)
    return f"Conversación exportada a {ruta_salida} en formato JSON."


def exportar_xml(datos_conversacion: dict, ruta_salida: str) -> str:
    """Exporta la conversación completa a XML siguiendo la estructura de la rúbrica."""
    root = ET.Element("conversacion", id=str(datos_conversacion["id"]))

    archivo_elem = ET.SubElement(root, "archivo")
    archivo_elem.text = datos_conversacion["nombre_archivo"]

    mensajes_elem = ET.SubElement(root, "mensajes")
    for m in datos_conversacion["mensajes"]:
        msg_elem = ET.SubElement(mensajes_elem, "mensaje", emisor=m["emisor"])

        texto_elem = ET.SubElement(msg_elem, "texto")
        texto_elem.text = m["texto"]

        fecha_elem = ET.SubElement(msg_elem, "fecha_hora")
        fecha_elem.text = m.get("fecha_hora", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    tree = ET.ElementTree(root)
    ET.indent(tree, space="    ")  # Da sangría limpia para que no quede en una sola línea
    tree.write(ruta_salida, encoding="utf-8", xml_declaration=True)
    return f"Conversación exportada a {ruta_salida} en formato XML."


if __name__ == "__main__":
    # Ejemplo de prueba con el formato exacto que devuelve DatabaseManager.obtener_detalle_conversacion()
    conversacion_prueba = {
        "id": 1,
        "nombre_archivo": "reglamento_udg.pdf",
        "mensajes": [
            {"emisor": "usuario", "texto": "¿Cuántas faltas puedo tener?", "fecha_hora": "2026-11-25 12:30:00"},
            {"emisor": "modelo", "texto": "Debes cumplir con al menos el 80% de asistencias.", "fecha_hora": "2026-11-25 12:30:02"},
        ]
    }
    print(exportar_json(conversacion_prueba, "conversacion.json"))
    print(exportar_xml(conversacion_prueba, "conversacion.xml"))