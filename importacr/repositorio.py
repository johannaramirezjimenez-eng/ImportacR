"""
Repositorio de documentos del expediente.

Cuando se sube un archivo, ImportaCR intenta identificar a qué documento del expediente corresponde
(factura comercial, documento de transporte, certificado de origen, lista de empaque, etc.):
1. por el nombre del archivo, y
2. si es un PDF con texto, por las expresiones que aparecen en sus primeras páginas, dando más peso al
   encabezado, donde suele estar el título del documento.
Si lo identifica, el documento pasa a "Recibido". Validarlo sigue siendo una revisión manual.

Los archivos se guardan solo en la sesión abierta (la versión gratuita de Streamlit no conserva datos).
"""
import io
import re
import unicodedata
import uuid
import zipfile
from datetime import datetime

# (palabra que identifica al documento del expediente por su nombre, expresiones que lo identifican en el archivo)
REGLAS = [
    ("factura", ["commercial invoice", "factura comercial", "invoice", "factura"]),
    ("transporte", ["bill of lading", "conocimiento de embarque", "air waybill", "airway bill", "guia aerea",
                    "carta de porte", "waybill", "b/l", "awb", "cmr", "bl"]),
    ("origen", ["certificate of origin", "certificado de origen", "declaracion de origen", "origin declaration",
                "statement on origin", "eur.1", "eur1"]),
    ("empaque", ["packing list", "lista de empaque", "packing"]),
    ("valor aduanero", ["declaracion del valor", "declaracion de valor", "customs value declaration", "dva"]),
    ("declaracion unica", ["declaracion unica aduanera", "dua"]),
    ("registro sanitario", ["registro sanitario", "notificacion sanitaria", "permiso sanitario",
                            "sanitary registration", "notificacion del producto"]),
    ("etiquetado", ["etiquetado", "etiqueta", "label", "labelling", "labeling"]),
    ("ficha tecnica", ["ficha tecnica", "datasheet", "data sheet", "technical specifications", "manual"]),
    ("registro como importador", ["registro como importador", "registro de importador", "importer registration"]),
    ("notas tecnicas", ["nota tecnica", "notas tecnicas", "technical note"]),
]
# Expresiones cortas que solo cuentan en el nombre del archivo (en el texto darían falsos positivos).
SOLO_NOMBRE = {"bl", "awb", "cmr", "dva", "dua", "manual", "label", "etiqueta", "invoice", "factura", "packing"}
ENCABEZADO = 400   # caracteres iniciales del texto que se tratan como título


def normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _esta(expresion, texto):
    return re.search(rf"(?<![a-z0-9]){re.escape(expresion)}(?![a-z0-9])", texto) is not None


def leer_texto(nombre, datos, paginas=3):
    """Texto de las primeras páginas de un PDF o de un archivo de texto; vacío si no se puede leer."""
    n = nombre.lower()
    try:
        if n.endswith(".pdf"):
            from pypdf import PdfReader
            lector = PdfReader(io.BytesIO(datos))
            return "\n".join((p.extract_text() or "") for p in lector.pages[:paginas])
        if n.endswith((".txt", ".csv")):
            return datos.decode("utf-8", errors="ignore")
    except Exception:
        return ""
    return ""


def identificar(documentos, nombre, texto):
    """
    documentos: [(clave, nombre del documento, detalle)] del expediente.
    Devuelve (clave o None, motivo legible).
    """
    nombre_n = re.sub(r"[_\-.]+", " ", normalizar(nombre))
    texto_n = re.sub(r"\s+", " ", normalizar(texto))
    titulo = texto_n[:ENCABEZADO]
    puntajes = []
    for clave, doc, _ in documentos:
        doc_n = normalizar(doc)
        for selector, expresiones in REGLAS:
            if selector not in doc_n:
                continue
            puntos, pistas = 0, []
            for e in expresiones:
                if _esta(e, nombre_n):
                    puntos += 3
                    pistas.append(f"«{e}» en el nombre del archivo")
                elif e not in SOLO_NOMBRE and _esta(e, titulo):
                    puntos += 2
                    pistas.append(f"«{e}» en el encabezado")
                elif e not in SOLO_NOMBRE and _esta(e, texto_n):
                    puntos += 1
                    pistas.append(f"«{e}» en el texto")
            if puntos:
                puntajes.append((puntos, clave, doc, pistas))
            break
    if not puntajes:
        motivo = ("No se encontró texto ni un nombre reconocible (puede ser un escaneo)." if not texto_n.strip()
                  else "El nombre y el texto no coinciden con ningún documento del expediente.")
        return None, motivo
    puntajes.sort(key=lambda x: -x[0])
    mejor = puntajes[0]
    if mejor[0] < 2:
        return None, "Coincidencia débil (" + ", ".join(mejor[3][:2]) + "): elija el documento."
    if len(puntajes) > 1 and puntajes[1][0] == mejor[0]:
        return None, f"Podría ser «{mejor[2]}» o «{puntajes[1][2]}»: elija el documento."
    return mejor[1], ", ".join(mejor[3][:3])


def registrar(exp, documentos, nombre, datos):
    """Guarda el archivo en el expediente e intenta identificarlo. Devuelve la entrada o None si ya estaba."""
    archivos = exp.setdefault("archivos", [])
    if any(a["nombre"] == nombre and a["tamano"] == len(datos) for a in archivos):
        return None
    clave, motivo = identificar(documentos, nombre, leer_texto(nombre, datos))
    entrada = {"id": uuid.uuid4().hex[:8], "nombre": nombre, "tamano": len(datos),
               "fecha": datetime.now().strftime("%d/%m/%Y %H:%M"), "clave": clave, "auto": clave is not None,
               "motivo": motivo, "datos": datos}
    archivos.append(entrada)
    return entrada


def marcar_recibido(docs, clave):
    """Pasa el documento a Recibido si estaba pendiente o solicitado. Devuelve True si cambió."""
    if clave and clave in docs and docs[clave]["estado"] in ("Pendiente", "Solicitado"):
        docs[clave]["estado"] = "Recibido"
        return True
    return False


def zip_documentos(exp, documentos):
    nombres = {c: n for c, n, _ in documentos}
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for a in exp.get("archivos", []):
            if not a.get("datos"):
                continue
            carpeta = nombres.get(a.get("clave"), "Sin identificar")
            carpeta = re.sub(r"[^\w\- ]+", "", carpeta).strip()[:60] or "Documento"
            z.writestr(f"{carpeta}/{a['nombre']}", a["datos"])
    return salida.getvalue()


def tamano(n):
    return f"{n / 1024:,.0f} KB".replace(",", " ") if n < 1024 * 1024 else f"{n / 1048576:,.1f} MB".replace(".", ",")
