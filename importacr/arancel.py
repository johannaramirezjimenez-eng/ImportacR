"""Búsqueda en la Lista de Costa Rica del CAFTA-DR y reglas especiales de sus Notas Generales."""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from catalogo import APERTURA_RECOMENDADA, APERTURAS, CAPITULOS, RECOMENDADOS, SINONIMOS

DATA = Path(__file__).parent / "data" / "cafta_cr.json"
# Catálogo de incisos de 12 dígitos del INEC (SICCE, versión de 2018), con las descripciones del Manual CUCI
# Rev. 4, aperturas para Costa Rica (INEC, SA 2012). Formato: {línea de 10 dígitos: [[apertura, descripción], ...]}.
INEC = Path(__file__).parent / "data" / "incisos_inec.json"


def normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def formato_codigo(c):
    """Formato del código: 10 dígitos de la lista (2208.30.90.00) o 12 del inciso nacional (2208.30.90.00.30)."""
    c = "".join(ch for ch in str(c) if ch.isdigit())
    if len(c) >= 12:
        return f"{c[0:4]}.{c[4:6]}.{c[6:8]}.{c[8:10]}.{c[10:12]}"
    return f"{c[0:4]}.{c[4:6]}.{c[6:8]}.{c[8:10]}" if len(c) >= 10 else c


def apertura(inciso):
    """Últimos dos dígitos (apertura nacional) de un inciso de 12 dígitos, o None si solo tiene 10."""
    c = "".join(ch for ch in str(inciso) if ch.isdigit())
    return c[10:12] if len(c) >= 12 else None


@lru_cache(maxsize=1)
def lista():
    filas = []
    for codigo, desc, base, cat in json.load(open(DATA, encoding="utf-8")):
        cap = int(codigo[:2])
        filas.append({
            "codigo": codigo,
            "descripcion": desc.lstrip("- ").strip() or "Sin descripción en la lista",
            "base": base,
            "categoria": cat,
            "capitulo": cap,
            "capitulo_nombre": CAPITULOS.get(cap, ""),
            "_busqueda": normalizar(f"{desc} {CAPITULOS.get(cap, '')}"),
        })
    return filas


def _esta(palabra, texto):
    """Coincidencia al inicio de palabra, tolerante a plurales simples (celulares → celular,
    camarones → camaron). Exigir el inicio de palabra evita falsos positivos como "vino" en "bovino"."""
    candidatas = [palabra] + [palabra[: -len(fin)] for fin in ("es", "s")
                              if palabra.endswith(fin) and len(palabra) - len(fin) >= 3]
    return any(re.search(rf"\b{re.escape(c)}", texto) for c in candidatas)


_GENERICAS = ("otros", "otras", "los demas", "las demas", "sin descripcion")


def _puntaje(fila, palabras, frase):
    desc = normalizar(fila["descripcion"])
    p = sum(10 for w in palabras if _esta(w, desc))          # palabras presentes en la descripción
    p += sum(3 for w in palabras if not _esta(w, desc) and _esta(w, fila["_busqueda"]))  # solo en el capítulo
    if frase and frase in desc:
        p += 15                                          # la frase completa aparece tal cual
    if desc.startswith(_GENERICAS):
        p -= 6                                           # "Otros" o "Las demás" es menos específico
    return p


def buscar(consulta, limite=60):
    """Devuelve (resultados ordenados del más al menos probable, recomendación, motivo)."""
    q = normalizar(consulta).strip()
    if not q:
        return [], None, ""
    filas = lista()
    digitos = "".join(ch for ch in q if ch.isdigit())
    if digitos and len(digitos) >= 2 and not any(ch.isalpha() for ch in q):
        digitos = digitos[:10]   # un inciso de 12 dígitos se busca por su línea de 10
        res = [f for f in filas if f["codigo"].startswith(digitos)][:limite]
        exacta = next((f for f in res if f["codigo"] == digitos[:10]), None)
        if exacta:
            return res, exacta, "Coincide exactamente con el código buscado."
        if len(res) == 1:
            return res, res[0], "Es la única línea que corresponde a ese código."
        return res, None, ""

    palabras = [p for p in q.split() if len(p) >= 3]
    prefijos, recomendado, motivo = [], None, ""
    # Los términos más largos van primero, para que "vino espumoso" prevalezca sobre "vino".
    for termino, codigos in sorted(SINONIMOS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(termino)}(es|s)?\b", q):
            prefijos += codigos
            if termino in RECOMENDADOS and not recomendado:
                recomendado, motivo = RECOMENDADOS[termino]
    por_sinonimo = [f for f in filas if any(f["codigo"].startswith(p) for p in prefijos)]
    vistos = {f["codigo"] for f in por_sinonimo}
    por_texto = [f for f in filas if palabras and f["codigo"] not in vistos
                 and all(_esta(p, f["_busqueda"]) for p in palabras)]
    if palabras and not por_texto and not por_sinonimo:
        # Sin coincidencia completa: se aceptan líneas con al menos una de las palabras.
        por_texto = [f for f in filas if any(_esta(p, normalizar(f["descripcion"])) for p in palabras)]
    por_texto.sort(key=lambda f: -_puntaje(f, palabras, q))

    por_sinonimo.sort(key=lambda f: -_puntaje(f, palabras, q))
    # Opciones abiertas: además de la línea del nombre comercial, el resto de la misma partida (4 dígitos).
    partidas = {p[:4] for p in prefijos}
    vistos |= {f["codigo"] for f in por_texto}
    misma_partida = [f for f in filas if f["codigo"][:4] in partidas and f["codigo"] not in vistos]
    resultados = (por_sinonimo + por_texto + misma_partida)[:limite]
    if recomendado:
        top = next((f for f in resultados if f["codigo"] == recomendado), None)
        if top:
            resultados.remove(top)
            return [top] + resultados, top, motivo
    if len(por_sinonimo) == 1:
        return resultados, por_sinonimo[0], "Es la línea que corresponde al nombre comercial buscado."
    candidatos = por_sinonimo or por_texto
    if candidatos:
        puntajes = [_puntaje(f, palabras, q) for f in candidatos[:2]]
        if len(candidatos) == 1 or (puntajes[0] > puntajes[1] and puntajes[0] >= 10):
            return resultados, candidatos[0], "Es la descripción que mejor coincide con las palabras buscadas."
    return resultados, None, ""


@lru_cache(maxsize=1)
def _inec():
    try:
        return json.load(open(INEC, encoding="utf-8"))
    except OSError:
        return {}


def aperturas_inec(codigo):
    """Aperturas (dígitos 11 y 12, descripción) registradas por el INEC para una línea de 10 dígitos."""
    c = "".join(ch for ch in str(codigo) if ch.isdigit())[:10]
    return [tuple(x) for x in _inec().get(c, [])]


def incisos12(fila):
    """Incisos nacionales de 12 dígitos de una línea de 10, con su descripción y la fuente de la apertura.
    Prioridad: aperturas consultadas en el TICA → catálogo del INEC → línea sin apertura registrada (00)."""
    tica = APERTURAS.get(fila["codigo"])
    if tica:
        pares, fuente = tica["opciones"], "TICA"
    else:
        pares, fuente = aperturas_inec(fila["codigo"]), "INEC"
    if not pares:
        return [{**fila, "codigo12": fila["codigo"] + "00", "desc12": fila["descripcion"], "fuente_ap": None}]
    return [{**fila, "codigo12": fila["codigo"] + c, "desc12": (d or fila["descripcion"]).rstrip("."),
             "fuente_ap": fuente} for c, d in pares]


def apertura_recomendada(consulta):
    """(apertura, motivo) recomendada para el término buscado, o (None, "")."""
    q = normalizar(consulta)
    for termino in sorted(APERTURA_RECOMENDADA, key=len, reverse=True):
        if re.search(rf"\b{re.escape(termino)}(es|s)?\b", q):
            return APERTURA_RECOMENDADA[termino]
    return None, ""


def buscar12(consulta, limite=120):
    """Búsqueda al nivel de inciso de 12 dígitos.
    Devuelve (incisos ordenados, inciso recomendado o None, motivo, línea recomendada o None)."""
    resultados, recomendado, motivo = buscar(consulta)
    digitos = "".join(ch for ch in normalizar(consulta) if ch.isdigit())
    filas = []
    for f in resultados:
        filas += incisos12(f)
    reco = None
    if recomendado:
        hijos = [r for r in filas if r["codigo"] == recomendado["codigo"]]
        ap, motivo_ap = apertura_recomendada(consulta)
        if len(digitos) >= 12 and not any(ch.isalpha() for ch in normalizar(consulta)):
            ap, motivo_ap = digitos[10:12], ""
        reco = next((r for r in hijos if r["codigo12"].endswith(ap)), None) if ap else None
        if reco is None and len(hijos) == 1:
            reco = hijos[0]
        if reco is not None and motivo_ap:
            motivo = f"{motivo} Inciso de 12 dígitos: {motivo_ap.rstrip('.')}."
        # La línea recomendada va primero y, dentro de ella, el inciso recomendado.
        filas.sort(key=lambda r: (r["codigo"] != recomendado["codigo"], r is not reco))
    return filas[:limite], reco, motivo, recomendado


def subpartida(codigo):
    """Líneas hermanas de la misma subpartida, para dar contexto a descripciones como 'Otros'."""
    return [f for f in lista() if f["codigo"][:6] == codigo[:6]]


def obtener(codigo):
    c = "".join(ch for ch in str(codigo) if ch.isdigit())[:10]
    for f in lista():
        if f["codigo"] == c:
            return f
    candidatos = [f for f in lista() if f["codigo"].startswith(c[:6])] if len(c) >= 6 else []
    return candidatos[0] if len(candidatos) == 1 else None


# Notas Generales de la Lista de Costa Rica (Anexo 3.3)
_SOLO_EEUU = ("1701", "090111", "090112", "090121", "090122")
_EXCLUIDOS_RD = ("070310", "071331", "071332", "071333", "100610", "100620", "100630", "100640",
                 "2203", "2207", "2208", "240120", "240220", "240310")
_CONTINGENTES = {
    ("020311", "020312", "020319", "020321", "020322", "020329"): "carne de cerdo",
    ("02071399", "02071499"): "muslos y piernas de pollo",
    ("040210", "040221", "040229"): "leche en polvo",
    ("040510", "040520"): "mantequilla",
    ("040610", "04062090", "040630", "04069010", "04069020", "04069090"): "queso",
    ("210500",): "helados",
    ("04029990", "22029090"): "otros productos lácteos",
    ("10061090",): "arroz en granza",
    ("100620", "1006301", "100630", "100640"): "arroz pilado",
    ("070190",): "papa fresca",
    ("0703101",): "cebolla fresca",
    ("200410",): "papa prefrita congelada",
}


def notas_cafta(codigo, pais):
    notas = []
    if codigo.startswith(_SOLO_EEUU):
        txt = "Los compromisos arancelarios aplican únicamente a mercancías originarias de Estados Unidos (Nota General 6)."
        notas.append(("bloquea" if pais == "República Dominicana" else "info", txt))
    if codigo.startswith(_EXCLUIDOS_RD) and pais == "República Dominicana":
        notas.append(("bloquea", "La preferencia no aplica a esta mercancía cuando se importa directamente desde República Dominicana (Nota General 7)."))
    for prefijos, producto in _CONTINGENTES.items():
        if codigo.startswith(prefijos):
            notas.append(("info", f"Sujeto a contingente arancelario de {producto}: la tasa preferencial aplica dentro de la cuota asignada por COMEX (Apéndices I y II)."))
    return notas
