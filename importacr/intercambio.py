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
COLOR = {"Pendiente": "🔴", "Solicitado": "🟠", "Recibido": "🔵", "Validado": "🟢"}
ETIQUETAS = [f"{COLOR[e]} {e}" for e in ESTADOS]
LEYENDA = " · ".join(ETIQUETAS)


def etiqueta(estado):
    return f"{COLOR.get(estado, '⚪')} {estado}"


def estado_de(etiqueta_o_estado):
    """Quita el indicador de color: '🟢 Validado' → 'Validado'."""
    texto = str(etiqueta_o_estado or "").strip()
    return next((e for e in ESTADOS if texto.endswith(e)), "Pendiente")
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
         f"pago y el término de entrega (Incoterm {incoterm(exp)}). Si está en otro idioma, conviene "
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
IDIOMAS = ["Español", "English"]

# Nombres en inglés de los documentos más comunes, para escribir a proveedores y transportistas extranjeros.
EN = {"Factura comercial": "Commercial invoice", "Documento de transporte": "Transport document (bill of lading or air waybill)",
      "Certificado o declaración de origen": "Certificate or declaration of origin",
      "Lista de empaque (recomendada)": "Packing list", "Declaración del valor aduanero": "Customs value declaration",
      "Declaración Única Aduanera (DUA)": "Customs declaration (DUA)", "Registro como importador": "Importer registration",
      "Ficha técnica y manual del equipo": "Technical data sheet and equipment manual"}
EN_ESTADO = {"Pendiente": "pending", "Solicitado": "requested", "Recibido": "received", "Validado": "validated"}

PAIS_EN = {"Alemania": "Germany", "Bélgica": "Belgium", "España": "Spain", "Francia": "France", "Irlanda": "Ireland",
           "Italia": "Italy", "Países Bajos": "the Netherlands", "Portugal": "Portugal", "Reino Unido": "the United Kingdom",
           "Suiza": "Switzerland", "Noruega": "Norway", "Estados Unidos": "the United States",
           "República Dominicana": "the Dominican Republic", "México": "Mexico", "Canadá": "Canada", "Panamá": "Panama",
           "Guatemala": "Guatemala", "El Salvador": "El Salvador", "Honduras": "Honduras", "Nicaragua": "Nicaragua",
           "Chile": "Chile", "Perú": "Peru", "Colombia": "Colombia", "China": "China", "Singapur": "Singapore",
           "Corea del Sur": "South Korea", "Trinidad y Tobago": "Trinidad and Tobago", "Jamaica": "Jamaica",
           "Barbados": "Barbados", "Argentina": "Argentina", "Brasil": "Brazil", "India": "India", "Japón": "Japan",
           "Taiwán": "Taiwan", "Turquía": "Türkiye", "Vietnam": "Vietnam", "Otro país": "the country of origin"}
TRATADO_EN = {
    "Acuerdo de Asociación Centroamérica–Reino Unido": "Central America–United Kingdom Association Agreement",
    "Acuerdo de Asociación Centroamérica–Unión Europea": "EU–Central America Association Agreement",
    "CAFTA-DR": "Dominican Republic–Central America–United States Free Trade Agreement (CAFTA-DR)",
    "Mercado Común Centroamericano": "Central American Common Market",
    "TLC Centroamérica–AELC": "Central America–EFTA Free Trade Agreement",
    "TLC Centroamérica–Chile": "Central America–Chile Free Trade Agreement",
    "TLC Centroamérica–Corea": "Korea–Central America Free Trade Agreement",
    "TLC Centroamérica–México": "Mexico–Central America Free Trade Agreement",
    "TLC Centroamérica–Panamá": "Central America–Panama Free Trade Agreement",
    "TLC Costa Rica–CARICOM": "Costa Rica–CARICOM Free Trade Agreement",
    "TLC Costa Rica–Canadá": "Canada–Costa Rica Free Trade Agreement",
    "TLC Costa Rica–China": "China–Costa Rica Free Trade Agreement",
    "TLC Costa Rica–Colombia": "Colombia–Costa Rica Free Trade Agreement",
    "TLC Costa Rica–Perú": "Peru–Costa Rica Free Trade Agreement",
    "TLC Costa Rica–Singapur": "Singapore–Costa Rica Free Trade Agreement"}
PUERTO_EN = {"Moín (Limón)": "Port of Moín, Limón, Costa Rica", "Caldera": "Port of Caldera, Costa Rica",
             "Juan Santamaría (aéreo)": "Juan Santamaría International Airport, Costa Rica",
             "Peñas Blancas (terrestre)": "Peñas Blancas border crossing, Costa Rica"}
TRANSPORTE_EN = {"Marítimo": "sea freight", "Aéreo": "air freight", "Terrestre": "road freight"}


def incoterm(exp, idioma="Español"):
    """Incoterm con su lugar convenido: 'FCA (almacén del consolidador, Greenock)'."""
    lugar = exp.get("lugar_incoterm_en") if idioma == "English" and exp.get("lugar_incoterm_en") else exp.get("lugar_incoterm")
    termino = exp.get("incoterm") or "FOB"
    return f"{termino} ({lugar.strip()})" if lugar and lugar.strip() else termino


def _resumen(exp, liq=None, idioma="Español"):
    if idioma == "English":
        mercancia = exp.get("descripcion_en") or exp["descripcion"]
        lineas = [f"Goods: {mercancia}",
                  f"Costa Rica tariff code: {exp['inciso']}",
                  f"Country of origin: {PAIS_EN.get(exp['origen'], exp['origen'])}",
                  f"Destination: {PUERTO_EN.get(exp['puerto'], exp['puerto'])}, by "
                  f"{TRANSPORTE_EN.get(exp.get('transporte', ''), exp.get('transporte', ''))}",
                  f"Incoterms 2020: {incoterm(exp, 'English')}",
                  f"Goods value: US${exp.get('fob') or 0:,.2f}"]
        return lineas
    lineas = [f"Expediente: {exp['nombre']}",
              f"Mercancía: {exp['descripcion']}",
              f"Inciso arancelario: {exp['inciso']}",
              f"Origen: {exp['origen']} · Tratado: {exp.get('tratado') or 'sin tratado'}",
              f"Ingreso: {exp.get('transporte', '')} por {exp['puerto']}",
              f"Incoterm: {incoterm(exp)}",
              f"Precio de la mercancía {_usd(exp.get('fob') or 0)} · flete {_usd(exp.get('flete') or 0)} · "
              f"seguro {_usd(exp.get('seguro') or 0)}"]
    if liq and liq.get("tc"):
        ob = f"{liq['obligacion']:,.2f}".replace(",", " ").replace(".", ",")
        lineas.append(f"Obligación tributaria estimada (ImportaCR): ¢{ob}, verificación previa al DUA")
    return lineas


def contacto(exp, rol):
    return next((x for x in partes(exp) if x.get("Rol") == rol), {})


def plantilla(exp, rol, liq=None, idioma="Español", remitente=""):
    """(asunto, cuerpo) del correo para la parte indicada, con sus documentos y los datos del expediente."""
    p = contacto(exp, rol)
    nombre = (p.get("Nombre o empresa") or "").strip()
    pend = pendientes_por_parte(exp).get(rol, [])
    docs = estado_docs(exp)
    firma = remitente.strip() or ("[Su nombre]" if idioma == "Español" else "[Your name]")
    if idioma == "English":
        ref = exp.get("nombre_en") or exp.get("descripcion_en") or exp["nombre"]
        mercancia = exp.get("descripcion_en") or exp["descripcion"]
        asunto = f"Documents required · {ref} shipment to Costa Rica"
        cuerpo = [f"Dear {nombre or 'Sir or Madam'},", "",
                  f"For our shipment of {ref} to Costa Rica, we kindly ask you to send us the following documents:", ""]
        transp_en = {"Marítimo": "Bill of lading (B/L)", "Aéreo": "Air waybill (AWB)",
                     "Terrestre": "Road consignment note (CMR)"}.get(exp.get("transporte", ""))

        def nombre_en(n):
            return transp_en if n == "Documento de transporte" and transp_en else EN.get(n, n)
        cuerpo += [f"- {nombre_en(n)} (status: {EN_ESTADO[e]})" for n, e in pend] or ["- No documents pending."]
        if any("origen" in n.lower() for n, _ in pend) and exp.get("tratado"):
            cuerpo += ["", "The certificate of origin is required to claim preferential tariff treatment under the "
                       f"{TRATADO_EN.get(exp['tratado'], exp['tratado'])}."]
        cuerpo += ["", "Shipment details:"] + [f"- {x}" for x in _resumen(exp, idioma="English")]
        cuerpo += ["", "Please send the documents in PDF format to this e-mail address. Thank you in advance.", "",
                   "Kind regards,", firma]
        return asunto, "\n".join(cuerpo)

    saludo = f"Estimado(a) {nombre}:" if nombre else "Buen día:"
    if rol == "Agente aduanero":
        asunto = f"Expediente de importación {exp['nombre']} · inciso {exp['inciso']}"
        cuerpo = [saludo, "", "Le comparto los datos del expediente para preparar y transmitir el DUA:", ""]
        cuerpo += _resumen(exp, liq)
        cuerpo += ["", "Estado de los documentos:"]
        cuerpo += [f"- {COLOR[docs[c]['estado']]} {n}: {docs[c]['estado'].lower()} (responsable: {docs[c]['resp']})"
                   for c, n, _ in documentos(exp)]
        cuerpo += ["", "Adjunto el paquete de ImportaCR (Excel) con los datos, la liquidación estimada y el estado de "
                   "los documentos, el expediente (.json), que puede abrir en ImportaCR, y los documentos recibidos "
                   "(.zip, ordenados por documento).", "",
                   "Quedo atento(a) a la confirmación de las tarifas del inciso, la liquidación del DUA y el canal "
                   "de aforo asignado.", "", "Saludos cordiales,", firma]
    else:
        asunto = f"Documentos requeridos · importación {exp['nombre']}"
        cuerpo = [saludo, "", f"Para la importación de {exp['descripcion']} necesitamos que nos envíe los siguientes "
                  "documentos:", ""]
        cuerpo += [f"- {n} (estado: {e.lower()})" for n, e in pend] or ["- No hay documentos pendientes a su cargo."]
        if any("origen" in n.lower() for n, _ in pend) and exp.get("tratado"):
            cuerpo += ["", f"El certificado de origen es necesario para aplicar el trato preferencial del "
                       f"{exp['tratado']}."]
        cuerpo += ["", "Datos de referencia:"] + _resumen(exp)
        cuerpo += ["", "Le agradecemos enviarlos en PDF a este correo.", "", "Saludos cordiales,", firma]
    return asunto, "\n".join(cuerpo)


def enlace_correo(correo, asunto, cuerpo):
    return f"mailto:{quote(correo)}?subject={quote(asunto)}&body={quote(cuerpo)}"


def mailto(exp, rol, liq=None, idioma="Español", remitente=""):
    """(correo, enlace mailto) con la plantilla para la parte indicada, o None si no tiene correo."""
    p = contacto(exp, rol)
    if not p.get("Correo"):
        return None
    asunto, cuerpo = plantilla(exp, rol, liq, idioma, remitente)
    return p["Correo"], enlace_correo(p["Correo"], asunto, cuerpo)


# ------------------------------------------------------------------ expediente en archivo
def _serializable(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    raise TypeError(f"No se puede guardar {type(o).__name__}")


def exportar(exp):
    copia = copy.deepcopy(exp)
    # Los archivos del repositorio viajan aparte (.zip); en el expediente queda solo la lista.
    copia["archivos"] = [{k: v for k, v in a.items() if k != "datos"} for a in exp.get("archivos", [])]
    datos = {"formato": FORMATO, "version": VERSION, "exportado": date.today().isoformat(), "expediente": copia}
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
             ("Incoterm", incoterm(exp)), ("Precio de la mercancía (US$)", exp.get("fob")),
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
            [(n, d, estado_docs(exp)[c]["resp"], estado_docs(exp)[c]["estado"],
              ", ".join(a["nombre"] for a in exp.get("archivos", []) if a.get("clave") == c))
             for c, n, d in documentos(exp)],
            columns=["Documento", "Detalle", "Responsable", "Estado", "Archivos recibidos"]),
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
