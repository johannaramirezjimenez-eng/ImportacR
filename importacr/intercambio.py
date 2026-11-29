"""
Intercambio de información entre las partes del proceso de importación.

- Partes del expediente (importador, proveedor, agente aduanero, transportista) y sus contactos.
- Responsable y estado de cada permiso o documento (pendiente, solicitado, recibido, validado).
- Guía de los documentos que prepara el importador, con los datos del expediente.
- Correos ya redactados para cada parte.
- Expediente en archivo (.json) para compartirlo y paquete en Excel para el agente aduanero.

Fuentes de la guía: lecturas del curso Procesos de Importaciones (U. San Marcos), módulos 2, 3 y 4.
"""
import copy
import io
import json
import uuid
from datetime import date, datetime
from urllib.parse import quote

import pandas as pd

from casos import documentos_de

ROLES = ["Importador", "Proveedor", "Agente aduanero", "Transportista o consolidador"]
ESTADOS = ["Pendiente", "Solicitado", "Recibido", "Validado"]
FORMATO = "ImportaCR-expediente"
VERSION = 1

# Documentos recomendados que no son obligatorios (lectura del módulo 3: facilitan la inspección y la valoración).
EXTRAS = [("Lista de empaque (recomendada)", "Proveedor: desglose de bultos, pesos y contenido.")]

ENLACES = [
    ("Arancel integrado del TICA", "https://ticaconsultas.hacienda.go.cr/tica/hdbaranc.aspx",
     "Tarifas, notas técnicas y acuerdos del inciso."),
    ("Consulta de declarantes registrados (TICA)", "https://ticaconsultas.hacienda.go.cr/Tica/hrgdeclarantes.aspx",
     "Para confirmar si el importador ya está registrado ante la Dirección General de Aduanas."),
    ("VUCE 2.0 (PROCOMER)", "https://www.procomer.com",
     "Trámite de notas técnicas y permisos de importación ante las instituciones rectoras."),
    ("Ministerio de Hacienda · Servicio Nacional de Aduanas", "https://www.hacienda.go.cr",
     "Normativa, resoluciones y formularios aduaneros."),
    ("Indicadores económicos del BCCR", "https://sdd.bccr.fi.cr",
     "Tipo de cambio de referencia de venta."),
]


# ------------------------------------------------------------------ partes y documentos
def partes(exp):
    if not exp.get("partes"):
        exp["partes"] = [
            {"Rol": "Importador", "Nombre o empresa": "", "Correo": "", "Teléfono": ""},
            {"Rol": "Proveedor", "Nombre o empresa": "", "Correo": "", "Teléfono": ""},
            {"Rol": "Agente aduanero", "Nombre o empresa": "", "Correo": "", "Teléfono": ""},
            {"Rol": "Transportista o consolidador", "Nombre o empresa": "", "Correo": "", "Teléfono": ""},
        ]
    return exp["partes"]


def roles(exp):
    vistos = []
    for r in ROLES + [p.get("Rol", "") for p in partes(exp)]:
        if r and r not in vistos:
            vistos.append(r)
    return vistos


def documentos(exp):
    """(clave, nombre, detalle) de los permisos, documentos del despacho y documentos recomendados."""
    return documentos_de(exp) + [(f"x{i}", n, d) for i, (n, d) in enumerate(EXTRAS)]


def responsable_por_defecto(clave, nombre):
    n = nombre.lower()
    if "origen" in n or "factura" in n or "empaque" in n:
        return "Proveedor"
    if "transporte" in n:
        return "Transportista o consolidador"
    if n.startswith("declaración única") or "(dua)" in n:
        return "Agente aduanero"
    return "Importador"


def estado_docs(exp):
    """{clave: {"resp", "estado"}} para cada documento; incorpora las casillas de versiones anteriores."""
    docs = exp.setdefault("docs", {})
    for clave, nombre, _ in documentos(exp):
        if clave not in docs:
            docs[clave] = {"resp": responsable_por_defecto(clave, nombre),
                           "estado": "Validado" if exp.get("checks", {}).get(clave) else "Pendiente"}
    return docs


def pendientes_por_parte(exp):
    docs = estado_docs(exp)
    salida = {}
    for clave, nombre, _ in documentos(exp):
        d = docs[clave]
        if d["estado"] != "Validado":
            salida.setdefault(d["resp"], []).append((nombre, d["estado"]))
    return salida


# ------------------------------------------------------------------ guía de documentos del importador
def _usd(x):
    return "US$" + f"{x:,.2f}".replace(",", " ").replace(".", ",")


def guia_documentos(exp):
    """Lista de (documento, qué debe contener o cómo se obtiene, aplica en este expediente)."""
    transporte = exp.get("transporte", "")
    doc_transp = {"Marítimo": "conocimiento de embarque (B/L)", "Aéreo": "guía aérea (AWB)",
                  "Terrestre": "carta de porte"}.get(transporte, "documento de transporte")
    fob = float(exp.get("fob") or 0)
    guia = [
        ("Factura comercial original",
         f"La emite el proveedor. Debe describir con precisión la mercancía ({exp['descripcion']}), las cantidades "
         f"({exp.get('unidades', 1)} unidades), los precios unitarios y el valor total, las condiciones de venta y de "
         f"pago y el término de entrega (Incoterm {exp.get('incoterm', 'FOB')}). Si está en otro idioma, conviene "
         "adjuntar una traducción.", True),
        (f"Documento de transporte: {doc_transp}",
         "Original, a nombre del importador (titular) o con endoso o cesión a su nombre. Lo emite el transportista "
         "o el consolidador.", True),
        ("Declaración del valor aduanero",
         "Formulario sobre la transacción de compraventa, llenado y firmado por el importador bajo juramento. "
         + (f"En este expediente es obligatoria: el valor de transacción ({_usd(fob)}) supera 1 000 pesos "
            "centroamericanos." if fob > 1000 else
            f"Con un valor de transacción de {_usd(fob)} no sería obligatoria (no supera 1 000 pesos "
            "centroamericanos), salvo envíos fraccionados o que la aduana la solicite.")
         + " Fundamento: artículo 28 del Reglamento Centroamericano sobre la Valoración Aduanera.", fob > 1000),
    ]
    if exp.get("tratado"):
        guia.append(("Certificado o declaración de origen",
                     f"Necesario para el trato preferencial del {exp['tratado']}. Lo emite el exportador según las "
                     "reglas de origen del tratado; conviene revisarlo con el proveedor antes del embarque.",
                     bool(exp.get("usa_pref"))))
    permisos = [n for n, _ in exp.get("permisos", []) if "origen" not in n.lower()]
    if permisos:
        guia.append(("Permisos o notas técnicas",
                     "Requisitos no arancelarios del inciso: " + "; ".join(permisos) + ". Se tramitan ante la "
                     "institución rectora, en la mayoría de los casos por la VUCE 2.0 de PROCOMER, antes del levante.",
                     True))
    guia += [
        ("Registro como importador",
         "Registro ante la Dirección General de Aduanas, que asigna la identificación usada en el DUA. Se puede "
         "consultar en el TICA si el importador ya está registrado.", True),
        ("Lista de empaque y catálogos",
         "No son obligatorios, pero facilitan la inspección y la determinación del valor y la clasificación.", False),
    ]
    return guia


# ------------------------------------------------------------------ correos
def _resumen(exp, liq=None):
    lineas = [f"Expediente: {exp['nombre']}",
              f"Mercancía: {exp['descripcion']}",
              f"Inciso arancelario: {exp['inciso']}",
              f"Origen: {exp['origen']} · Tratado: {exp.get('tratado') or 'sin tratado'}",
              f"Ingreso: {exp.get('transporte', '')} por {exp['puerto']} · Incoterm {exp.get('incoterm', '')}",
              f"Valor FOB {_usd(exp.get('fob') or 0)} · flete {_usd(exp.get('flete') or 0)} · "
              f"seguro {_usd(exp.get('seguro') or 0)}"]
    if liq and liq.get("tc"):
        ob = f"{liq['obligacion']:,.2f}".replace(",", " ").replace(".", ",")
        lineas.append(f"Obligación tributaria estimada (ImportaCR): ¢{ob}, verificación previa al DUA")
    return lineas


def mailto(exp, rol, liq=None):
    """(correo, enlace mailto) con un mensaje ya redactado para la parte indicada, o None si no tiene correo."""
    p = next((x for x in partes(exp) if x.get("Rol") == rol and x.get("Correo")), None)
    if not p:
        return None
    pend = pendientes_por_parte(exp).get(rol, [])
    saludo = f"Hola{(' ' + p['Nombre o empresa']) if p.get('Nombre o empresa') else ''}:"
    if rol == "Agente aduanero":
        asunto = f"Expediente de importación {exp['nombre']} · inciso {exp['inciso']}"
        cuerpo = [saludo, "", "Le comparto los datos del expediente para preparar el DUA:", ""] + _resumen(exp, liq)
        estado = [f"- {n}: {d['estado']} ({d['resp']})" for (_, n, _), d in
                  zip(documentos(exp), [estado_docs(exp)[c] for c, _, _ in documentos(exp)])]
        cuerpo += ["", "Estado de los documentos:"] + estado
        cuerpo += ["", "Adjunto el paquete de ImportaCR (Excel) y el expediente (.json), que puede abrir en ImportaCR."]
    else:
        asunto = f"Documentos pendientes · importación {exp['nombre']}"
        cuerpo = [saludo, "", f"Para la importación de {exp['descripcion']} necesitamos los siguientes documentos:", ""]
        cuerpo += [f"- {n} (estado: {e.lower()})" for n, e in pend] or ["- No hay documentos pendientes a su cargo."]
        cuerpo += ["", "Datos de referencia:"] + _resumen(exp)
    cuerpo += ["", "Saludos."]
    url = f"mailto:{quote(p['Correo'])}?subject={quote(asunto)}&body={quote(chr(10).join(cuerpo))}"
    return p["Correo"], url


# ------------------------------------------------------------------ expediente en archivo
def _serializable(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    raise TypeError(f"No se puede guardar {type(o).__name__}")


def exportar(exp):
    datos = {"formato": FORMATO, "version": VERSION, "exportado": date.today().isoformat(),
             "expediente": copy.deepcopy(exp)}
    return json.dumps(datos, ensure_ascii=False, indent=1, default=_serializable).encode("utf-8")


def _fecha(v):
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def importar(contenido):
    """Devuelve el expediente leído de un archivo de ImportaCR, con un identificador nuevo. Lanza ValueError."""
    try:
        datos = json.loads(contenido.decode("utf-8") if isinstance(contenido, bytes) else contenido)
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError("El archivo no es un expediente de ImportaCR válido.") from e
    if not isinstance(datos, dict) or datos.get("formato") != FORMATO or "expediente" not in datos:
        raise ValueError("El archivo no es un expediente de ImportaCR.")
    exp = datos["expediente"]
    requeridos = {"nombre", "inciso", "origen", "puerto", "tasas", "fob", "flete", "seguro"}
    if not requeridos <= set(exp):
        raise ValueError("Al expediente le faltan datos: " + ", ".join(sorted(requeridos - set(exp))) + ".")
    exp["id"] = uuid.uuid4().hex[:8]
    exp["demo"] = False
    ver = exp.get("verificacion") or {}
    exp["verificacion"] = {"fecha": _fecha(ver.get("fecha")), "responsable": ver.get("responsable", "")}
    if exp.get("tc_fuente"):
        tf = exp["tc_fuente"]
        exp["tc_fuente"] = {"fecha": _fecha(tf.get("fecha")), "valor": tf.get("valor"),
                            "consulta": _fecha(tf.get("consulta"))}
    exp["permisos"] = [tuple(p) for p in exp.get("permisos", [])]
    exp["no_aplican"] = [tuple(p) for p in exp.get("no_aplican", [])] if exp.get("no_aplican") else None
    exp["recibido"] = datos.get("exportado")
    return exp


def paquete_agente(exp, liq):
    """Excel con los datos del expediente, la liquidación estimada, los documentos y las partes."""
    datos = [("Expediente", exp["nombre"]), ("Mercancía", exp["descripcion"]), ("Inciso arancelario", exp["inciso"]),
             ("Tipo de mercancía", exp["tipo"]), ("País de origen", exp["origen"]),
             ("Tratado", exp.get("tratado") or "Sin tratado comercial"),
             ("Trato preferencial solicitado", "Sí" if exp.get("usa_pref") else "No"),
             ("Aduana de ingreso", exp["puerto"]), ("Transporte", exp.get("transporte", "")),
             ("Incoterm", exp.get("incoterm", "")), ("Valor FOB (US$)", exp.get("fob")),
             ("Flete (US$)", exp.get("flete")), ("Seguro (US$)", exp.get("seguro")),
             ("Valor aduanero (US$)", liq.get("va_usd")), ("Tipo de cambio (¢ por US$)", liq.get("tc")),
             ("Fecha del tipo de cambio", (exp.get("tc_fuente") or {}).get("fecha")),
             ("Peso bruto (kg)", exp.get("kilos")), ("Unidades", exp.get("unidades")),
             ("Tarifas verificadas en el TICA", (exp.get("verificacion") or {}).get("fecha") or "Pendiente"),
             ("Responsable de la verificación", (exp.get("verificacion") or {}).get("responsable") or ""),
             ("Generado por ImportaCR", date.today().isoformat())]
    hojas = {
        "Expediente": pd.DataFrame(datos, columns=["Dato", "Valor"]),
        "Liquidación estimada": pd.DataFrame(
            [(n, b, v) for _, n, b, v in liq.get("lineas", [])] +
            [("Obligación tributaria estimada", "", liq.get("obligacion"))],
            columns=["Concepto", "Base de cálculo", "Monto (¢)"]),
        "Documentos": pd.DataFrame(
            [(n, d, estado_docs(exp)[c]["resp"], estado_docs(exp)[c]["estado"]) for c, n, d in documentos(exp)],
            columns=["Documento", "Detalle", "Responsable", "Estado"]),
        "Partes": pd.DataFrame(partes(exp)),
    }
    salida = io.BytesIO()
    with pd.ExcelWriter(salida, engine="openpyxl") as xl:
        for nombre, df in hojas.items():
            df.to_excel(xl, sheet_name=nombre, index=False)
            hoja = xl.sheets[nombre]
            for col in hoja.columns:
                ancho = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                hoja.column_dimensions[col[0].column_letter].width = min(70, max(12, ancho + 2))
    return salida.getvalue()
