"""
ImportaCR · Sistema de gestión de importaciones para Costa Rica
Ejecutar con:  streamlit run app.py
"""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import arancel
import bccr
import intercambio
import repositorio
from casos import demostraciones, documentos_de, nuevo
from catalogo import (APERTURAS, ESPECIFICO_ALCOHOL, tarifa_alcohol_desactualizada, tipo_sugerido, tramo_alcohol, ETAPAS, FUENTES, NORMATIVA, PAISES, PUERTOS, RIESGOS,
                      TICA_URL, TIPOS)
from motor import calcular, colones, costo_bodega, desgravacion_cafta, pct

st.set_page_config(page_title="ImportaCR", layout="wide", initial_sidebar_state="expanded")

AZUL, MARINO, NARANJA, VERDE, GRIS = "#1f7fb5", "#10223a", "#ff7a1a", "#0a7d4f", "#9fb0c4"

st.markdown("""
<style>
.block-container{padding-top:1.6rem;max-width:1240px}
h1,h2,h3{letter-spacing:-.01em}
.cab{border-bottom:2px solid #10223a;padding-bottom:.6rem;margin-bottom:.4rem}
.cab h1{font-size:2.1rem;margin:0;line-height:1.15}
.cab p{margin:.2rem 0 .5rem;color:#4a5b70}
.chip{display:inline-block;font-size:.8rem;font-weight:600;padding:2px 10px;border-radius:999px;margin:0 6px 6px 0;background:#e6f2fa;color:#10223a;white-space:nowrap}
.chip.ok{background:#d5f2e3;color:#0a5a38}.chip.alerta{background:#ffe6d0;color:#8a3a00}.chip.demo{background:#10223a;color:#fff}
.fuente{font-size:.8rem;color:#5a6b80;margin:-.3rem 0 .8rem}
.total{font-size:2.3rem;font-weight:700;color:#ff7a1a;line-height:1.1;white-space:nowrap}
.etq{font-size:.85rem;color:#5a6b80}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:.6rem;margin:.4rem 0 1rem}
.kpi{background:#f1f6fb;border-radius:8px;padding:.6rem .8rem}
.kpi .v{font-size:1.35rem;font-weight:700;color:#10223a;white-space:nowrap}
.kpi .v.ok{color:#0a7d4f}.kpi .v.mal{color:#a24a00}
.kpi .s{font-size:.78rem;color:#5a6b80}
table.t{width:100%;border-collapse:collapse;font-size:.9rem;margin:.2rem 0 .6rem}
table.t th{text-align:left;font-size:.78rem;color:#5a6b80;font-weight:600;border-bottom:1px solid #d8e3ee;padding:6px 8px}
table.t td{border-bottom:1px solid #e6edf3;padding:7px 8px;vertical-align:top}
table.t td.n,table.t th.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
table.t td small{display:block;color:#5a6b80;font-size:.78rem}
table.t tr.sum td{font-weight:700;border-top:2px solid #10223a}
.reco{border:2px solid #1f7fb5;border-radius:10px;padding:.9rem 1.1rem;margin:.4rem 0 .8rem;background:#f1f6fb}
.reco .t{font-size:.78rem;font-weight:700;color:#1f7fb5;text-transform:none}
.reco .c{font-size:1.5rem;font-weight:700;color:#10223a;margin:.1rem 0}
.reco .m{font-size:.85rem;color:#4a5b70}
.nivel{display:inline-block;min-width:1.8rem;text-align:center;font-weight:700;border-radius:6px;padding:1px 6px;color:#10223a}
</style>""", unsafe_allow_html=True)

# ------------------------------------------------------------------ estado
if "expedientes" not in st.session_state:
    st.session_state.expedientes = demostraciones()
    st.session_state.activo = st.session_state.expedientes[0]["id"]

exps = st.session_state.expedientes


def selector_apertura(codigo10, clave, actual=None):
    """Pide los dígitos 11 y 12 (apertura nacional) y devuelve el inciso completo de 12 dígitos.
    Prioridad: aperturas consultadas en el TICA (con descripción) → catálogo del INEC (2018) → escritura manual."""
    base = "".join(ch for ch in str(codigo10) if ch.isdigit())[:10]
    tica = APERTURAS.get(base)
    if tica:
        opciones = tica["opciones"]
        codigos = [o[0] for o in opciones]
        i = st.selectbox("Inciso nacional de 12 dígitos (TICA)", range(len(opciones)),
                         index=codigos.index(actual) if actual in codigos else len(opciones) - 1,
                         format_func=lambda n: f"{arancel.formato_codigo(base + opciones[n][0])} · {opciones[n][1]}",
                         key=clave)
        st.caption(f"Aperturas nacionales de esta línea según el arancel integrado del TICA "
                   f"(consulta del {tica['fecha']}).")
        return arancel.formato_codigo(base + opciones[i][0])

    inec = arancel.aperturas_inec(base)
    aviso_tica = "Confírmelo en el TICA: en «Desde Partida» escriba los primeros 6 dígitos y revise las líneas de 12 dígitos."
    if inec:
        OTRO = "Otro código (escribir)"
        textos = dict(inec)
        opciones = [c for c, _ in inec] + [OTRO]
        codigos = opciones[:-1]
        defecto = actual if actual in codigos else codigos[-1]
        elegido = st.selectbox("Inciso nacional de 12 dígitos", opciones, index=opciones.index(defecto),
                               format_func=lambda o: o if o == OTRO else (
                                   arancel.formato_codigo(base + o) + (f" · {textos[o]}" if textos.get(o) else "")),
                               key=clave)
        if elegido == OTRO:
            dig = st.text_input("Últimos 2 dígitos", value=actual or "", max_chars=2, key=f"{clave}.otro")
            dig = "".join(ch for ch in dig if ch.isdigit()).zfill(2)[:2]
        else:
            dig = elegido
        texto = ("La línea no tiene apertura nacional" if codigos == ["00"] else
                 f"{len(codigos)} incisos de 12 dígitos para esta línea")
        st.caption(f"{texto} según el catálogo de incisos del INEC (2018), con descripciones del Manual CUCI "
                   f"Rev. 4 para Costa Rica (SA 2012). Puede haber aperturas nuevas o eliminadas. {aviso_tica}")
        return arancel.formato_codigo(base + dig)

    dig = st.text_input("Últimos 2 dígitos del inciso nacional (TICA)", value=actual or "00", max_chars=2, key=clave,
                        help="Costa Rica abre algunas líneas de 10 dígitos en incisos de 12. Si la línea no tiene "
                             "apertura, deje 00.")
    dig = "".join(ch for ch in dig if ch.isdigit()).zfill(2)[:2]
    st.caption(f"Inciso nacional: {arancel.formato_codigo(base + dig)}. La línea no está en el catálogo del INEC. "
               f"{aviso_tica}")
    return arancel.formato_codigo(base + dig)


def reiniciar_tablas_docs(exp):
    """Las tablas de documentos guardan las ediciones; se reinician cuando la app cambia un estado por su cuenta."""
    for prefijo in ("p", "d", "x"):
        st.session_state.pop(f"{exp['id']}.docs.{prefijo}", None)


def cambiar_identificacion(exp, archivo_id, nombres_a_clave):
    elegido = st.session_state.get(f"{exp['id']}.arch.{archivo_id}")
    a = next((x for x in exp.get("archivos", []) if x["id"] == archivo_id), None)
    if a is None:
        return
    anterior = a["clave"]
    a["clave"], a["auto"] = nombres_a_clave.get(elegido), False
    a["motivo"] = "Asignado manualmente."
    docs = intercambio.estado_docs(exp)
    cambio = repositorio.marcar_recibido(docs, a["clave"], exp)
    if anterior != a["clave"] and repositorio.liberar(exp, docs, anterior):
        cambio = True
    if cambio:
        reiniciar_tablas_docs(exp)


def quitar_archivo(exp, archivo_id):
    a = next((x for x in exp.get("archivos", []) if x["id"] == archivo_id), None)
    exp["archivos"] = [x for x in exp.get("archivos", []) if x["id"] != archivo_id]
    if a and a.get("clave"):
        docs = intercambio.estado_docs(exp)
        nuevo = repositorio.liberar(exp, docs, a["clave"])
        if nuevo:
            reiniciar_tablas_docs(exp)
            nombre = dict((k, n) for k, n, _ in intercambio.documentos(exp)).get(a["clave"], a["clave"])
            st.session_state[f"{exp['id']}.resumen_subida"] = [
                ("info", f"Se quitó {a['nombre']}. «{nombre}» ya no tiene archivos y volvió a "
                         f"{intercambio.etiqueta(nuevo)}.")]


def dolares(x):
    """Monto en dólares con el formato de Costa Rica: US$3 000,00."""
    return "US$" + f"{x:,.2f}".replace(",", " ").replace(".", ",")


def activo():
    return next(e for e in exps if e["id"] == st.session_state.activo)


def formato_num(x, dec=2):
    """Número con el formato de Costa Rica: 180 000,00."""
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")


def leer_num(texto):
    """
    Interpreta lo que escribe la persona: 180000, 180 000, 180.000, 180,000.50, 180 000,50, ₡180 000 o US$2,750.
    Con un solo separador seguido de 1 o 2 cifras, ese separador es el decimal (447,41 o 447.41); con 3 cifras
    es de miles (1.300 = 1300). Devuelve None si no es un número.
    """
    t = (texto or "").strip()
    for quitar in ("US$", "₡", "¢", "$", " ", "\u00a0", "\u202f", "'"):
        t = t.replace(quitar, "")
    if not t:
        return None
    if "," in t and "." in t:
        decimal = "," if t.rfind(",") > t.rfind(".") else "."
        miles = "." if decimal == "," else ","
        t = t.replace(miles, "").replace(decimal, ".")
    else:
        for sep in (",", "."):
            if sep in t:
                partes = t.split(sep)
                if len(partes) == 2 and 1 <= len(partes[1]) <= 2:
                    t = t.replace(sep, ".")
                else:
                    t = t.replace(sep, "")
    try:
        return float(t)
    except ValueError:
        return None


def _normalizar_num(key, dec, minimo):
    """Al salir del campo: vuelve a escribir el número con separador de miles o, si no es válido, restaura el anterior."""
    valor = leer_num(st.session_state.get(key))
    if valor is None or valor < minimo:
        st.session_state[key + "#err"] = st.session_state.get(key, "")
        st.session_state[key] = formato_num(st.session_state[key + "#ok"], dec)
    else:
        valor = round(valor, dec)
        st.session_state[key + "#ok"] = valor
        st.session_state[key] = formato_num(valor, dec)


def entrada_num(etiqueta, key, valor, dec=2, minimo=0.0, help=None):
    """Campo de texto para montos y cantidades que muestra el separador de miles (180 000,00)."""
    if key not in st.session_state or key + "#ok" not in st.session_state:
        st.session_state[key + "#ok"] = float(valor)
        st.session_state[key] = formato_num(float(valor), dec)
    st.text_input(etiqueta, key=key, on_change=_normalizar_num, args=(key, dec, minimo), help=help)
    malo = st.session_state.pop(key + "#err", None)
    if malo is not None:
        st.caption(f":red[«{malo}» no es una cantidad válida" + (f" (mínimo {formato_num(minimo, dec)})" if minimo else "")
                   + "; se mantuvo el valor anterior.]")
    return st.session_state[key + "#ok"]


def campo_monto(exp, clave, etiqueta, ruta=None, dec=2, minimo=0.0, help=None):
    """Monto o cantidad ligada al expediente, con separador de miles."""
    destino = exp if ruta is None else exp[ruta]
    destino[clave] = entrada_num(etiqueta, f"{exp['id']}.{ruta or ''}.{clave}#t", destino[clave], dec, minimo, help)
    return destino[clave]


def campo(exp, clave, etiqueta, ruta=None, **kw):
    """Campo numérico ligado al expediente."""
    destino = exp if ruta is None else exp[ruta]
    k = f"{exp['id']}.{ruta or ''}.{clave}"
    if k in st.session_state:   # el valor ya lo fijó la sesión (por ejemplo, la consulta al BCCR)
        destino[clave] = st.number_input(etiqueta, key=k, **kw)
    else:
        destino[clave] = st.number_input(etiqueta, value=float(destino[clave]), key=k, **kw)
    return destino[clave]


def estado_tarifas(exp):
    v = exp["verificacion"]
    if v["fecha"]:
        quien = f" por {v['responsable']}" if v["responsable"] else ""
        return "ok", f"Tarifas verificadas en el TICA el {v['fecha'].strftime('%d/%m/%Y')}{quien}"
    if exp["referencia_tarifas"]:
        return "ok", "Tarifas de referencia oficial"
    return "alerta", "Tarifas pendientes de verificar en el TICA"


def token_bccr():
    """Token de la API del BCCR guardado en los Secrets de Streamlit ([bccr] token = "...")."""
    try:
        tok = str(st.secrets["bccr"]["token"]).strip()
        return tok or None
    except Exception:
        return None


@st.cache_data(ttl=3600, show_spinner=False)
def tc_bccr(fecha, token):
    return bccr.tipo_cambio_venta(fecha, token)


def aplicar_tc_bccr(exp, fecha=None):
    """Consulta el BCCR y actualiza el tipo de cambio del expediente."""
    fecha = fecha or st.session_state.get(f"{exp['id']}.tc_fecha") or date.today()
    tok = token_bccr()
    if not tok:
        return False
    try:
        valor, fecha_dato = tc_bccr(fecha, tok)
    except bccr.TokenInvalido:
        st.session_state["bccr_error"] = "token"
        return False
    except Exception:
        st.session_state["bccr_error"] = "servicio"
        return False
    st.session_state.pop("bccr_error", None)
    exp["tc"] = valor
    exp["tc_fuente"] = {"fecha": fecha_dato, "valor": valor, "consulta": fecha}
    st.session_state[f"{exp['id']}..tc#t#ok"] = float(valor)
    st.session_state[f"{exp['id']}..tc#t"] = formato_num(float(valor))
    return True


# Al abrir la aplicación, los expedientes toman el tipo de cambio vigente del BCCR.
if not st.session_state.get("tc_inicial"):
    st.session_state.tc_inicial = True
    for _e in exps:
        aplicar_tc_bccr(_e, date.today())


def kpis(items):
    """items: (etiqueta, valor, nota, clase)"""
    html = "".join(f'<div class="kpi"><div class="s">{e}</div><div class="v {c}">{v}</div>'
                   f'{f"<div class=s>{n}</div>" if n else ""}</div>' for e, v, n, c in items)
    st.markdown(f'<div class="kpis">{html}</div>', unsafe_allow_html=True)


def tabla(cabecera, filas, numericas=(), suma=False):
    th = "".join(f'<th class="{"n" if i in numericas else ""}">{h}</th>' for i, h in enumerate(cabecera))
    trs = []
    for j, fila in enumerate(filas):
        cls = ' class="sum"' if suma and j == len(filas) - 1 else ""
        tds = "".join(f'<td class="{"n" if i in numericas else ""}">{v}</td>' for i, v in enumerate(fila))
        trs.append(f"<tr{cls}>{tds}</tr>")
    st.markdown(f'<table class="t"><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table>',
                unsafe_allow_html=True)


CORTO = {"pref": "Preferencial", "dai": "DAI", "sc": "Selectivo", "l6946": "Ley 6946", "inder": "INDER",
         "ifam": "IFAM", "esp": "Específico", "caldera": "Caldera", "otros": "Otros", "iva": "IVA"}


# ------------------------------------------------------------------ nuevo expediente
@st.dialog("Nuevo expediente de importación", width="large")
def dialogo_nuevo(inciso_inicial=""):
    st.markdown("**1. Clasificación arancelaria**")
    st.caption("Todo el expediente parte del inciso: de él dependen las tarifas, los permisos y el trato preferencial.")
    consulta = st.text_input("Buscar la mercancía por nombre o código", value=inciso_inicial, key="nuevo_q",
                             placeholder="Ej.: whisky, sérum, envasadora, 3304")
    filas12, reco, motivo, linea_reco = arancel.buscar12(consulta) if consulta.strip() else ([], None, "", None)
    fila, inciso12 = None, None
    if filas12:
        def etiqueta(n):
            r = filas12[n]
            pre = "★ " if r is reco else ("☆ " if reco is None and linea_reco and r["codigo"] == linea_reco["codigo"] else "")
            texto = r["desc12"]
            genericas = ("otros", "otras", "los demás", "las demás")
            if texto.lower().startswith(genericas) and not r["descripcion"].lower().startswith(genericas):
                linea = r["descripcion"]
                texto += f" ({linea[:70]}…)" if len(linea) > 70 else f" ({linea})"
            return f"{pre}{arancel.formato_codigo(r['codigo12'])} · {texto}"
        i = st.selectbox("Inciso arancelario (12 dígitos)", range(len(filas12)), format_func=etiqueta,
                         index=filas12.index(reco) if reco in filas12 else None, key=f"nuevo_sel.{consulta}",
                         placeholder="Elija el inciso que corresponde a la mercancía")
        if i is not None:
            fila = filas12[i]
            inciso12 = arancel.formato_codigo(fila["codigo12"])
    if fila is not None and "fuente_ap" in fila:
        detalle = [f"Línea CAFTA-DR {arancel.formato_codigo(fila['codigo'])}: {fila['descripcion']}. "
                   f"Capítulo {fila['capitulo']:02d}, {fila['capitulo_nombre']}."]
        if fila is reco and motivo:
            detalle.insert(0, f"★ Recomendado: {motivo}")
        detalle.append({"TICA": "Apertura según el TICA.", "INEC": "Apertura según el catálogo del INEC (2018): "
                        "confírmela en el TICA.", None: "Línea sin apertura registrada en la app: confirme los dígitos "
                        "11 y 12 en el TICA."}[fila["fuente_ap"]])
        st.caption(" ".join(detalle))
    elif consulta.strip() and not filas12:
        st.warning("No se encontraron líneas en la lista. Pruebe con otra palabra o con los primeros dígitos del código.")
    with st.expander("¿El inciso no aparece en la lista? Escríbalo"):
        manual = st.text_input("Inciso de 12 dígitos según el TICA", key="nuevo_manual", placeholder="3304.99.00.00.90")
        dig = "".join(ch for ch in manual if ch.isdigit())
        if dig:
            linea = arancel.obtener(dig[:10]) if len(dig) == 12 else None
            if linea:
                fila, inciso12 = {**linea, "codigo12": dig}, arancel.formato_codigo(dig)
                st.caption(f"Se usará {inciso12} (línea {arancel.formato_codigo(dig[:10])}: {linea['descripcion']}).")
            else:
                st.warning("Escriba los 12 dígitos de un inciso cuya línea de 10 dígitos exista en la lista del CAFTA-DR.")

    st.markdown("**2. Datos del expediente**")
    c1, c2 = st.columns(2)
    nombre = c1.text_input("Nombre del producto", placeholder="Café tostado colombiano", key="nuevo_nombre")
    tipos = list(TIPOS)
    sugerido = tipo_sugerido(fila["codigo"]) if fila else "Otra mercancía"
    tipo = c2.selectbox("Tipo de mercancía", tipos, index=tipos.index(sugerido), key=f"nuevo_tipo.{sugerido}",
                        help="Se sugiere según el capítulo del inciso; determina los permisos del expediente.")
    origen = c1.selectbox("País de origen", list(PAISES), key="nuevo_origen")
    puerto = c2.selectbox("Aduana de ingreso", list(PUERTOS), key="nuevo_puerto")
    with c1:
        unidades = int(entrada_num("Unidades a importar", "nuevo_unidades#t", 1, dec=0, minimo=1))

    tratado = PAISES.get(origen)
    st.caption(f"Tratado aplicable: {tratado}." if tratado else
               f"{origen} no tiene tratado comercial vigente con Costa Rica: se aplica el DAI general.")
    if fila:
        for nivel_nota, nota in arancel.notas_cafta(fila["codigo"], origen):
            (st.warning if nivel_nota == "bloquea" else st.info)(nota)
    if TIPOS[tipo].get("nota"):
        st.caption(TIPOS[tipo]["nota"])

    if st.button("Crear expediente", type="primary", disabled=fila is None, use_container_width=True):
        inciso = inciso12
        nombre_auto = consulta.strip().capitalize() if any(ch.isalpha() for ch in consulta) else fila["descripcion"]
        exp = nuevo(nombre.strip() or nombre_auto, tipo, origen, inciso, puerto, unidades)
        if tratado == "CAFTA-DR":
            d = desgravacion_cafta(fila["categoria"], fila["base"], date.today().year)
            bloqueo = any(t == "bloquea" for t, _ in arancel.notas_cafta(fila["codigo"], origen))
            if d["aplica"] and not bloqueo:
                exp["tasas"]["pref"] = d["tasa"]
        aplicar_tc_bccr(exp, date.today())
        exps.append(exp)
        st.session_state.activo = st.session_state.activo_forzado = exp["id"]
        st.session_state.pop("buscador_q", None)
        for k in [k for k in st.session_state if str(k).startswith("nuevo_")]:
            del st.session_state[k]
        st.rerun()
    if fila is None:
        st.caption("Elija el inciso arancelario para poder crear el expediente.")


# ------------------------------------------------------------------ barra lateral
with st.sidebar:
    st.markdown("## ImportaCR")
    st.caption("Sistema de gestión de importaciones · Costa Rica")
    ids = [e["id"] for e in exps]
    # El selector tiene clave propia: así cada clic cambia el expediente a la primera. Cuando el código cambia el
    # expediente activo (nuevo o eliminado), lo pide por medio de "activo_forzado" antes de dibujar el selector.
    if "activo_forzado" in st.session_state:
        st.session_state.activo_sel = st.session_state.pop("activo_forzado")
    if st.session_state.get("activo_sel") not in ids:
        st.session_state.activo_sel = st.session_state.activo if st.session_state.activo in ids else ids[0]
    st.session_state.activo = st.selectbox(
        "Expediente", ids, key="activo_sel",
        format_func=lambda i: next(e["nombre"] for e in exps if e["id"] == i))
    if st.button("Nuevo expediente", type="primary", use_container_width=True):
        dialogo_nuevo()
    with st.expander("Abrir expediente recibido"):
        archivo = st.file_uploader("Expediente de ImportaCR (.json)", type=["json"], key="archivo_exp",
                                   label_visibility="collapsed")
        if archivo is not None and st.session_state.get("archivo_leido") != archivo.file_id:
            st.session_state.archivo_leido = archivo.file_id
            try:
                recibido = intercambio.importar(archivo.getvalue())
            except ValueError as e:
                st.error(str(e))
            else:
                exps.append(recibido)
                st.session_state.activo = st.session_state.activo_forzado = recibido["id"]
                st.rerun()
        st.caption("Abre un expediente que otra parte descargó desde la pestaña Intercambio.")
    exp = activo()
    st.divider()
    st.markdown("**Verificación de tarifas**")
    ver = exp["verificacion"]
    ver["responsable"] = st.text_input("Responsable", value=ver["responsable"], key=f"{exp['id']}.vr",
                                       placeholder="Nombre de quien verifica")
    if ver["fecha"]:
        st.success(f"Verificadas en el TICA el {ver['fecha'].strftime('%d/%m/%Y')}"
                   + (f" por {ver['responsable']}" if ver["responsable"] else "") + ".")
        st.link_button("Abrir el arancel integrado (TICA)", TICA_URL, use_container_width=True)
        if st.button("Quitar verificación", use_container_width=True, key=f"{exp['id']}.vquitar"):
            ver["fecha"] = None
            st.rerun()
    else:
        st.warning("Tarifas pendientes de verificar en el TICA.")
        st.caption("Abra el arancel integrado, compare las tarifas del inciso con las de la pestaña Liquidación "
                   "y luego márquelas como verificadas.")
        st.link_button("1. Abrir el arancel integrado (TICA)", TICA_URL, use_container_width=True)
        if st.button("2. Marcar tarifas como verificadas", type="primary", use_container_width=True,
                     key=f"{exp['id']}.vmarcar"):
            ver["fecha"] = date.today()
            st.rerun()
    if not exp["demo"] and st.button("Eliminar expediente", use_container_width=True):
        exps.remove(exp)
        st.session_state.activo = st.session_state.activo_forzado = exps[0]["id"]
        st.rerun()
    st.divider()
    st.caption("Prototipo desarrollado como propuesta de investigación del curso Procesos de Importaciones, "
               "Universidad San Marcos. No sustituye la declaración aduanera del agente aduanero.")

# ------------------------------------------------------------------ cabecera
exp = activo()
liq = calcular(exp)
nivel, texto_estado = estado_tarifas(exp)
chips = [f"Inciso {exp['inciso']}", f"Origen: {exp['origen']}",
         exp["tratado"] or "Sin tratado comercial", f"{exp['transporte']} · {exp['puerto']}"]
html_chips = "".join(f'<span class="chip">{c}</span>' for c in chips)
html_chips += f'<span class="chip {nivel}">{texto_estado}</span>'
if exp["demo"]:
    html_chips = '<span class="chip demo">Expediente de demostración</span>' + html_chips
st.markdown(f'<div class="cab"><h1>{exp["nombre"]}</h1><p>{exp["descripcion"]}</p>{html_chips}</div>',
            unsafe_allow_html=True)

(t_buscar, t_clasif, t_liq, t_log, t_perm, t_riesgos, t_costos, t_colab, t_fuentes) = st.tabs(
    ["Buscador arancelario", "Clasificación", "Liquidación", "Logística", "Permisos", "Riesgos", "Costos",
     "Intercambio", "Fuentes"])

# ================================================================== 2. Liquidación
with t_liq:
    izq, der = st.columns([1, 1.25], gap="large")
    with izq:
        st.subheader("Valor aduanero")
        INCOTERMS = ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]
        c1, c2 = st.columns([1, 2])
        exp["incoterm"] = c1.selectbox("Incoterm 2020", INCOTERMS,
                                       index=INCOTERMS.index(exp["incoterm"]) if exp.get("incoterm") in INCOTERMS else 3,
                                       key=f"{exp['id']}.incoterm")
        exp["lugar_incoterm"] = c2.text_input("Lugar convenido", value=exp.get("lugar_incoterm", ""),
                                              key=f"{exp['id']}.lugar_incoterm",
                                              placeholder="Ej.: almacén del consolidador, Greenock")
        campo_monto(exp, "fob", f"Precio de la mercancía · {exp['incoterm']} (US$)",
              help="Precio pactado según el Incoterm. El valor aduanero suma el flete y el seguro hasta la aduana de "
                   "ingreso cuando el Incoterm no los incluye.")
        if exp["incoterm"] in ("FAS", "FOB", "CFR", "CIF") and exp.get("transporte") != "Marítimo":
            st.warning(f"{exp['incoterm']} es un Incoterm solo para transporte marítimo. Para carga "
                       f"{ {'Aéreo': 'aérea', 'Terrestre': 'terrestre'}.get(exp.get('transporte', ''), '')} corresponde FCA, CPT o CIP "
                       "(Incoterms 2020).")
        if exp["incoterm"] in ("CFR", "CIF", "CPT", "CIP"):
            st.caption("Con este Incoterm el precio ya incluye el flete" +
                       (" y el seguro" if exp["incoterm"] in ("CIF", "CIP") else "") +
                       " hasta destino: no los vuelva a sumar abajo.")
        elif exp["incoterm"] in ("DAP", "DPU", "DDP"):
            st.caption("Con este Incoterm el precio incluye costos posteriores a la llegada, que no forman parte del "
                       "valor aduanero: descuéntelos del precio.")
        campo_monto(exp, "flete", "Flete internacional (US$)")
        campo_monto(exp, "seguro", "Seguro (US$)")
        c1, c2 = st.columns([1.4, 1])
        with c1:
            campo_monto(exp, "tc", "Tipo de cambio de venta (¢ por US$)",
                  help="Tipo de cambio de referencia de venta del BCCR a la fecha de aceptación del DUA.")
        with c2:
            st.date_input("Fecha del tipo de cambio", value=date.today(), max_value=date.today(),
                          key=f"{exp['id']}.tc_fecha", format="DD/MM/YYYY",
                          on_change=aplicar_tc_bccr, args=(exp,),
                          help="Al cambiar la fecha, la aplicación consulta el BCCR automáticamente.")
        hay_token = token_bccr() is not None
        st.button("Actualizar tipo de cambio del BCCR", on_click=aplicar_tc_bccr, args=(exp,),
                  disabled=not hay_token, use_container_width=True)
        fuente_tc = exp.get("tc_fuente")
        if fuente_tc and abs(exp["tc"] - fuente_tc["valor"]) < 1e-9:
            dia = fuente_tc["fecha"].strftime("%d/%m/%Y")
            nota = ("" if fuente_tc["fecha"] == fuente_tc.get("consulta", fuente_tc["fecha"]) else
                    f" (último dato publicado antes del {fuente_tc['consulta'].strftime('%d/%m/%Y')})")
            st.markdown(f'<p class="fuente">Fuente: Banco Central de Costa Rica, tipo de cambio de referencia de venta '
                        f'(indicador 318) del {dia}{nota}, consultado en línea.</p>', unsafe_allow_html=True)
        elif exp["tc"] <= 0:
            st.markdown('<p class="fuente">Consulte el tipo de cambio del BCCR o ingréselo manualmente.</p>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<p class="fuente">Tipo de cambio ingresado manualmente.</p>', unsafe_allow_html=True)
        error = st.session_state.get("bccr_error")
        if error == "token":
            st.warning("El BCCR rechazó el token. Puede estar vencido o mal copiado: genere uno nuevo en el sitio de "
                       "Indicadores Económicos y actualícelo en los Secrets de la aplicación. Mientras tanto, puede "
                       "ingresar el tipo de cambio manualmente.")
        elif error == "servicio":
            st.warning("No fue posible consultar el servicio del BCCR en este momento. Puede ingresar el tipo de "
                       "cambio manualmente o intentar de nuevo más tarde.")
        elif not hay_token:
            st.caption("La consulta automática requiere el token de la API del BCCR en los Secrets de la aplicación "
                       "(ver README).")

        st.subheader("Tarifas del inciso")
        c1, c2, c3 = st.columns(3)
        with c1:
            campo(exp, "dai", "DAI (%)", ruta="tasas", min_value=0.0, step=1.0)
            campo(exp, "inder", "INDER (%)", ruta="tasas", min_value=0.0, step=1.0)
        with c2:
            campo(exp, "sc", "Selectivo (%)", ruta="tasas", min_value=0.0, step=1.0)
            campo(exp, "ifam", "IFAM (%)", ruta="tasas", min_value=0.0, step=1.0)
        with c3:
            campo(exp, "l6946", "Ley 6946 (%)", ruta="tasas", min_value=0.0, step=1.0)
            campo(exp, "iva", "IVA (%)", ruta="tasas", min_value=0.0, step=1.0)
        if exp["referencia_tarifas"] and not exp["verificacion"]["fecha"]:
            st.markdown(f'<p class="fuente">Fuente: {exp["referencia_tarifas"]}.</p>', unsafe_allow_html=True)
        else:
            st.markdown(f'<p class="fuente">Fuente: arancel integrado del TICA · {texto_estado[0].lower() + texto_estado[1:]}.</p>',
                        unsafe_allow_html=True)

        if exp["tratado"]:
            exp["usa_pref"] = st.toggle(f"Aplicar trato preferencial ({exp['tratado']})", value=exp["usa_pref"],
                                        key=f"{exp['id']}.pref_on")
            campo(exp, "pref", "Tasa preferencial (%) · sustituye DAI y Ley 6946", ruta="tasas", min_value=0.0, step=0.5)
            fila = arancel.obtener(exp["inciso"])
            if exp["tratado"] == "CAFTA-DR" and fila:
                d = desgravacion_cafta(fila["categoria"], fila["base"], date.today().year)
                st.markdown(f'<p class="fuente">Fuente: Lista de Costa Rica, Anexo 3.3 del CAFTA-DR · categoría '
                            f'{d["categoria"]}, tasa {date.today().year}: {pct(d.get("tasa", 0), 1)}.</p>', unsafe_allow_html=True)
            else:
                st.markdown('<p class="fuente">Fuente: lista de desgravación del tratado y arancel integrado del TICA.</p>',
                            unsafe_allow_html=True)
        else:
            exp["usa_pref"] = False

        if exp["alcohol"]:
            st.subheader("Impuesto específico")
            c1, c2 = st.columns(2)
            with c1:
                campo_monto(exp, "cajas", "Cajas", ruta="alcohol", dec=0)
                campo_monto(exp, "ml", "Mililitros por unidad", ruta="alcohol", dec=0)
            with c2:
                campo_monto(exp, "por_caja", "Unidades por caja", ruta="alcohol", dec=0)
                campo(exp, "grado", "Grado alcohólico (% vol.)", ruta="alcohol", min_value=0.0, step=1.0)
            alc = exp["alcohol"]
            alc.setdefault("auto", False)
            alc["auto"] = st.toggle("Usar la tarifa vigente según el grado alcohólico", value=alc["auto"],
                                    key=f"{exp['id']}.alcohol.auto")
            tarifa_vig, tramo_txt = tramo_alcohol(alc["grado"])
            if alc["auto"]:
                exp["tasas"]["esp"] = tarifa_vig
                st.markdown(f"**Tarifa aplicada:** {colones(tarifa_vig)} por ml de alcohol absoluto · tramo "
                            f"{tramo_txt.lower()}")
            else:
                campo(exp, "esp", "Tarifa (¢ por ml de alcohol absoluto)", ruta="tasas", min_value=0.0, step=0.01)
                if abs(exp["tasas"]["esp"] - tarifa_vig) > 0.005:
                    st.info(f"La tarifa vigente para el tramo {tramo_txt.lower()} es {colones(tarifa_vig)}. "
                            "Se está usando un valor manual.")
            ea = ESPECIFICO_ALCOHOL
            st.markdown(f'<p class="fuente">Fuente: resolución {ea["resolucion"]} de la Dirección General de '
                        f'Hacienda, vigente desde el {ea["vigente_desde"].strftime("%d/%m/%Y")} '
                        f'(Ley 7972, art. 1).</p>', unsafe_allow_html=True)
            if tarifa_alcohol_desactualizada():
                st.warning("La tarifa se actualiza cada trimestre según el IPC y ya pasó un trimestre desde la última "
                           "resolución registrada. Confirme el monto vigente antes de liquidar.")
            with st.expander("Tramos del impuesto específico"):
                tabla(["Grado alcohólico", "¢ por ml de alcohol absoluto"],
                      [(texto, colones(tarifa)) for _, tarifa, texto in ea["tramos"]], numericas=(1,))

        st.subheader("Ingreso al país")
        c1, c2 = st.columns(2)
        puertos = list(PUERTOS)
        exp["puerto"] = c1.selectbox("Aduana de ingreso", puertos, index=puertos.index(exp["puerto"]),
                                     key=f"{exp['id']}.puerto")
        exp["transporte"] = PUERTOS[exp["puerto"]][0]
        with c2:
            campo_monto(exp, "kilos", "Peso bruto (kg)")
        campo_monto(exp, "otros_cargos", "Otros cargos de la declaración (¢)")

    liq = calcular(exp)
    with der:
        if liq["va"] <= 0:
            st.info("Para generar la liquidación se necesitan el precio de la mercancía, el flete, el seguro y el tipo de cambio. "
                    "Use el botón «Actualizar tipo de cambio del BCCR» o ingrese el valor manualmente.")
        else:
            st.markdown('<div class="etq">Obligación tributaria estimada</div>'
                        f'<div class="total">{colones(liq["obligacion"])}</div>'
                        f'<div class="etq">Equivale al {pct(liq["obligacion"] / liq["va"] * 100, 1)} del valor aduanero '
                        f'({dolares(liq["va_usd"])} × {colones(liq["tc"])}).</div>', unsafe_allow_html=True)

            # Cascada: cada tributo se apila sobre el valor aduanero hasta llegar al total.
            nombres = ["Valor aduanero"] + [CORTO[k] for k, *_ in liq["lineas"]] + ["Total"]
            alturas, bases, colores, acumulado = [liq["va"]], [0], [GRIS], liq["va"]
            for *_, v in liq["lineas"]:
                alturas.append(v); bases.append(acumulado); colores.append(AZUL); acumulado += v
            alturas.append(acumulado); bases.append(0); colores.append(NARANJA)
            fig = go.Figure(go.Bar(x=nombres, y=alturas, base=bases, marker_color=colores,
                                   hovertemplate="%{x}: ¢%{y:,.2f}<extra></extra>"))
            fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), showlegend=False, bargap=0.25,
                              separators=", ",
                              plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                              yaxis=dict(tickformat=",.0f", gridcolor="#e6edf3"))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            filas = [(f"Valor aduanero en colones<small>{dolares(liq['va_usd'])} × {colones(liq['tc'])}</small>", colones(liq["va"]))]
            filas += [(f"{n}<small>{f}</small>", colones(v)) for _, n, f, v in liq["lineas"]]
            filas += [("Total de tributos", colones(liq["obligacion"]))]
            tabla(["Concepto y base de cálculo", "Monto"], filas, numericas=(1,), suma=True)
            csv = pd.DataFrame([("Valor aduanero en colones", liq["va"])] + [(n, v) for _, n, _, v in liq["lineas"]] +
                               [("Total de tributos", liq["obligacion"])], columns=["Concepto", "Monto (CRC)"])
            st.caption(f"Base imponible del IVA: {colones(liq['base_iva'])}. Procedimiento del Instructivo de cálculo de la "
                       "obligación tributaria de la Dirección General de Aduanas (2023).")

            if exp["tratado"]:
                sin = calcular(exp, preferencial=False)["obligacion"]
                con = calcular(exp, preferencial=True)["obligacion"]
                st.markdown("##### Efecto del tratado comercial")
                kpis([("Sin trato preferencial", colones(sin), None, ""), ("Con trato preferencial", colones(con), None, ""),
                      ("Ahorro", colones(max(0, sin - con)), None, "ok" if sin > con else "")])
                if sin - con <= 0:
                    st.caption("Con la tasa preferencial registrada el tratado no reduce la carga tributaria.")
                st.caption("El trato preferencial exige una prueba de origen válida conforme a las reglas de origen del tratado.")

            st.download_button("Descargar liquidación (CSV)", csv.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"liquidacion_{exp['nombre'].replace(' ', '_')}.csv", mime="text/csv")

# ================================================================== 1. Clasificación del expediente
with t_clasif:
    st.subheader("Clasificación del expediente")
    fila_exp = arancel.obtener(exp["inciso"])
    if fila_exp:
        ap_exp = arancel.apertura(exp["inciso"])
        inc = next((r for r in arancel.incisos12(fila_exp) if ap_exp and r["codigo12"].endswith(ap_exp)), None)
        desc12 = inc["desc12"] if inc else fila_exp["descripcion"]
        fuente_ap = {"TICA": "apertura según el TICA", "INEC": "apertura según el catálogo del INEC (2018)"}.get(
            inc["fuente_ap"] if inc else None, "apertura no registrada en la app")
        st.markdown(
            f'<div class="reco"><div class="t">Inciso arancelario de {exp["nombre"]}</div>'
            f'<div class="c">{exp["inciso"]}</div><div>{desc12}</div>'
            f'<div class="m">Línea CAFTA-DR {arancel.formato_codigo(fila_exp["codigo"])}: {fila_exp["descripcion"]} · '
            f'Capítulo {fila_exp["capitulo"]:02d}, {fila_exp["capitulo_nombre"]} · {fuente_ap}.</div></div>',
            unsafe_allow_html=True)
        c1, c2 = st.columns([1.2, 1])
        with c1:
            if exp["tratado"] == "CAFTA-DR":
                d = desgravacion_cafta(fila_exp["categoria"], fila_exp["base"], date.today().year)
                if d["aplica"]:
                    kpis([(f"Tasa preferencial CAFTA-DR en {date.today().year}", pct(d["tasa"], 1),
                           "Anexo 3.3, categoría " + d["categoria"], "")])
            st.caption(f"Tasa base de la lista CAFTA-DR: {pct(fila_exp['base'], 0)} · categoría {fila_exp['categoria']}. "
                       "La tasa base es el arancel de nación más favorecida al 1 de enero de 2003, no el DAI actual.")
            for nivel_nota, nota in arancel.notas_cafta(fila_exp["codigo"], exp["origen"]):
                (st.warning if nivel_nota == "bloquea" else st.info)(nota)
        with c2:
            st.code("".join(ch for ch in exp["inciso"] if ch.isdigit()), language=None)
            st.link_button("Verificar en el TICA", TICA_URL, use_container_width=True)
        st.caption("Para cambiar la línea arancelaria, búsquela en la pestaña «Buscador arancelario» y use el botón "
                   f"«Usar en el expediente «{exp['nombre']}»». Los dígitos 11 y 12 se cambian aquí abajo.")
    else:
        st.warning("El expediente no tiene un inciso válido de la lista. Búsquelo en la pestaña «Buscador arancelario» "
                   "y use el botón «Usar en el expediente».")
    st.divider()
    st.subheader("Ficha normativa")
    if fila_exp:
        sin_apertura = arancel.apertura(exp["inciso"]) is None
        with st.expander("Completar el inciso nacional de 12 dígitos" if sin_apertura else
                         "Cambiar el inciso nacional de 12 dígitos", expanded=sin_apertura):
            nuevo_inciso = selector_apertura(fila_exp["codigo"], f"{exp['id']}.apertura",
                                             actual=arancel.apertura(exp["inciso"]))
            if nuevo_inciso != exp["inciso"] and st.button(f"Usar {nuevo_inciso} en el expediente",
                                                           key=f"{exp['id']}.apertura_ok"):
                exp["inciso"] = nuevo_inciso
                st.rerun()
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Mercancía:** {exp['descripcion']}  \n**Inciso:** {exp['inciso']}  \n"
                    f"**Origen:** {exp['origen']}  \n**Tratado:** {exp['tratado'] or 'Sin tratado comercial'}  \n"
                    f"**Incoterm:** {intercambio.incoterm(exp)}")
    with c2:
        t = exp["tasas"]
        vigentes = [("DAI", t["dai"]), ("Selectivo de consumo", t["sc"]), ("Ley 6946", t["l6946"]),
                    ("INDER", t["inder"]), ("IFAM", t["ifam"]), ("IVA", t["iva"])]
        st.markdown("**Tarifas aplicadas:** " + ", ".join(f"{n} {pct(v, 2)}" for n, v in vigentes if v) +
                    (f", específico {colones(t['esp'])} por ml" if exp["alcohol"] else ""))
        if exp.get("no_aplican"):
            st.markdown("**Tributos del inciso que no aplican al caso:** " +
                        "; ".join(f"{n} ({m})" for n, m in exp["no_aplican"]) + ".")
        st.markdown(f'<span class="chip {nivel}">{texto_estado}</span>', unsafe_allow_html=True)
    st.markdown("**Obligaciones del importador:** autodeterminación de los tributos, declaración correcta del valor "
                "aduanero, transmisión del DUA por medio de un agente aduanero y cumplimiento de los requisitos no "
                "arancelarios antes del levante.")


# ================================================================== 0. Buscador arancelario (consulta general)
with t_buscar:
    st.subheader("Buscador arancelario")
    st.caption("Consulta general, independiente del expediente abierto. Busque por palabra, nombre comercial o código: "
               "los resultados provienen de la Lista de Costa Rica del CAFTA-DR (Anexo 3.3) con sus incisos nacionales "
               "de 12 dígitos, y las tarifas vigentes se confirman en el arancel integrado del TICA. Desde aquí puede "
               "crear un expediente nuevo o cambiar el inciso del expediente abierto.")
    consulta = st.text_input("Producto o código", placeholder="Ej.: whisky, maquillaje, 8422, café", key="buscador_q",
                             label_visibility="collapsed")
    filas12, reco, motivo, linea_reco = arancel.buscar12(consulta) if consulta else ([], None, "", None)
    if consulta and not filas12:
        st.warning("No se encontraron líneas. Pruebe con otra palabra, con el singular o con los primeros dígitos "
                   "del código; también puede buscar por descripción en el arancel integrado del TICA.")
    if filas12:
        if reco:
            st.markdown(
                f'<div class="reco"><div class="t">Clasificación recomendada</div>'
                f'<div class="c">{arancel.formato_codigo(reco["codigo12"])}</div>'
                f'<div>{reco["desc12"]} · Línea {arancel.formato_codigo(reco["codigo"])}: {reco["descripcion"]} · '
                f'Capítulo {reco["capitulo"]:02d}, {reco["capitulo_nombre"]}</div>'
                f'<div class="m">{motivo}</div></div>', unsafe_allow_html=True)
        elif linea_reco:
            st.markdown(
                f'<div class="reco"><div class="t">Línea recomendada</div>'
                f'<div class="c">{arancel.formato_codigo(linea_reco["codigo"])}</div>'
                f'<div>{linea_reco["descripcion"]} · Capítulo {linea_reco["capitulo"]:02d}, '
                f'{linea_reco["capitulo_nombre"]}</div>'
                f'<div class="m">{motivo} La línea tiene varios incisos de 12 dígitos: elija en la tabla el que '
                f'corresponde a la mercancía (marcados con ★).</div></div>', unsafe_allow_html=True)
        else:
            st.info("La búsqueda corresponde a varias líneas posibles. Revise las descripciones y las características "
                    "del producto (material, uso, presentación) para elegir la correcta.")

        def marca(r):
            if r is reco:
                return "★"
            return "☆" if reco is None and linea_reco and r["codigo"] == linea_reco["codigo"] else ""

        fuente_txt = {"TICA": "TICA", "INEC": "INEC (2018)", None: "Sin apertura registrada"}
        st.markdown("**Incisos para elegir**")
        df = pd.DataFrame([{"": marca(r), "Inciso (12 dígitos)": arancel.formato_codigo(r["codigo12"]),
                            "Descripción del inciso": r["desc12"], "Línea CAFTA-DR": r["descripcion"],
                            "Capítulo": f'{r["capitulo"]:02d} · {r["capitulo_nombre"]}',
                            "Tasa base (%)": r["base"], "Categoría": r["categoria"],
                            "Apertura": fuente_txt[r["fuente_ap"]]} for r in filas12])
        sel = st.dataframe(df, hide_index=True, use_container_width=True, on_select="rerun",
                           selection_mode="single-row", height=min(420, 38 + 35 * len(df)),
                           key=f"tabla12.{consulta}")
        filas_sel = sel.selection.rows if sel and sel.selection else []
        st.caption(f"{len(filas12)} incisos, incluido el resto de la partida para dejar las opciones abiertas. "
                   "Seleccione una fila para ver su detalle y crear el expediente con ese inciso. Los dígitos 11 y 12 "
                   "vienen del TICA cuando están registrados; si no, del catálogo del INEC (2018): confírmelos en el TICA.")

        f = filas12[filas_sel[0]] if filas_sel else (reco or (next((r for r in filas12 if linea_reco and
                                                                     r["codigo"] == linea_reco["codigo"]), None)))
        if f:
            st.markdown(f"#### Detalle de {arancel.formato_codigo(f['codigo12'])}")
            st.write(f"{f['desc12']}  \nLínea de la lista CAFTA-DR {arancel.formato_codigo(f['codigo'])}: "
                     f"{f['descripcion']}")
            if f["fuente_ap"] is None:
                st.caption("Esta línea no tiene aperturas registradas en la app: los dígitos 11 y 12 quedan en 00. "
                           "Confírmelos en el TICA; se pueden cambiar después en la ficha normativa.")
            c1, c2 = st.columns([1.2, 1])
            with c1:
                anio = st.number_input("Año de importación", min_value=2006, max_value=2040,
                                       value=date.today().year, step=1)
                d = desgravacion_cafta(f["categoria"], f["base"], int(anio))
                if d["aplica"]:
                    kpis([(f"Tasa preferencial CAFTA-DR en {int(anio)}", pct(d["tasa"], 1), "Anexo 3.3, categoría " + d["categoria"], "")])
                    st.caption(f"Tasa base {pct(f['base'], 0)} · categoría {d['categoria']} · año {d['anio_tratado']} del Tratado · "
                               f"libre de arancel desde {d['libre_desde']}.")
                else:
                    st.info(d["detalle"])
                if len(f["categoria"]) > 1:
                    st.caption(f"Nota de la lista: {f['categoria']}.")
                for nivel_nota, nota in arancel.notas_cafta(f["codigo"], exp["origen"]):
                    (st.warning if nivel_nota == "bloquea" else st.info)(nota)
            with c2:
                st.code(f["codigo12"], language=None)
                st.link_button("Verificar en el TICA", TICA_URL, use_container_width=True)
                if st.button("Crear expediente con este inciso", type="primary", use_container_width=True):
                    dialogo_nuevo(arancel.formato_codigo(f["codigo12"]))
                inciso_sel = arancel.formato_codigo(f["codigo12"])
                if inciso_sel != exp["inciso"] and st.button(f"Usar en el expediente «{exp['nombre']}»",
                                                             use_container_width=True, key="buscador_usar"):
                    exp["inciso"] = inciso_sel
                    exp["verificacion"]["fecha"] = None   # el inciso cambió: hay que volver a verificar las tarifas
                    st.session_state.pop(f"{exp['id']}.apertura", None)
                    st.rerun()
            st.caption("La recomendación orienta la búsqueda; la clasificación definitiva se determina con las Reglas "
                       "Generales de Interpretación del Sistema Armonizado y la confirma el agente aduanero. La tasa base "
                       "corresponde al arancel de nación más favorecida vigente al 1 de enero de 2003, no al DAI actual.")

# ================================================================== 3. Logística
with t_log:
    etapas = exp.get("etapas", ETAPAS)
    opt = exp.get("dias_opt")
    total_dias = sum(exp["dias"])
    titulo = (f"Ruta de la importación · {total_dias} días en el escenario inicial, {sum(opt)} optimizado"
              if opt else f"Ruta de la importación · {total_dias} días estimados")
    st.subheader(titulo)
    st.caption(f"Transporte {exp['transporte'].lower()} con ingreso por {exp['puerto']}. "
               + ("Etapas y plazos del informe del caso; son estimaciones editables." if "etapas" in exp else
                  "Las etapas siguen el flujo del despacho en el TICA; los plazos son estimaciones editables."))
    if opt:
        ahorro = total_dias - sum(opt)
        kpis([("Escenario inicial", f"{total_dias} días", "", ""),
              ("Escenario optimizado", f"{sum(opt)} días", "", ""),
              ("Reducción", f"{ahorro} días", f"{pct(ahorro / total_dias * 100, 2)} del plazo inicial" if total_dias else "", "")])
    c1, c2 = st.columns([1, 1.6], gap="large")
    with c1:
        datos = {"Etapa": etapas, "Días": exp["dias"]} if not opt else \
                {"Etapa": etapas, "Inicial": exp["dias"], "Optimizado": opt}
        numcol = st.column_config.NumberColumn(min_value=0, step=1)
        editado = st.data_editor(pd.DataFrame(datos), hide_index=True, disabled=["Etapa"],
                                 use_container_width=True, key=f"{exp['id']}.dias",
                                 column_config={k: numcol for k in datos if k != "Etapa"})
        if opt:
            exp["dias"] = [int(x or 0) for x in editado["Inicial"]]
            exp["dias_opt"] = opt = [int(x or 0) for x in editado["Optimizado"]]
        else:
            exp["dias"] = [int(x or 0) for x in editado["Días"]]
        total_dias = sum(exp["dias"])
    with c2:
        def serie(dias, nombre, color):
            inicio, bases = 0, []
            for d in dias:
                bases.append(inicio)
                inicio += d
            return go.Bar(y=etapas[::-1], x=dias[::-1], base=bases[::-1], orientation="h", name=nombre,
                          marker_color=color, text=[f"{d} d" for d in dias][::-1], textposition="outside")
        fig = go.Figure([serie(exp["dias"], "Inicial", AZUL)] + ([serie(opt, "Optimizado", VERDE)] if opt else []))
        fig.update_layout(height=380 if not opt else 440, margin=dict(l=10, r=30, t=10, b=10),
                          xaxis_title="Días desde el inicio", barmode="group", showlegend=bool(opt),
                          legend=dict(orientation="h", y=1.08, x=0),
                          plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                          xaxis=dict(gridcolor="#e6edf3"))
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    if exp.get("nota_logistica"):
        st.info(exp["nota_logistica"])
    elif total_dias:
        mayor = etapas[exp["dias"].index(max(exp["dias"]))]
        st.info(f"La etapa más larga es «{mayor.lower()}» ({max(exp['dias'])} días, "
                f"{max(exp['dias']) / total_dias:.0%} del total). Tramitar las notas técnicas en paralelo con la "
                "producción evita que el permiso detenga la mercancía en el depósito fiscal.")

# ================================================================== 4. Permisos
with t_perm:
    items = intercambio.documentos(exp)
    docs = intercambio.estado_docs(exp)
    encabezado = st.container()

    st.markdown("##### Repositorio de documentos")
    st.caption("Suba los documentos que vaya recibiendo y elija qué documento es, o deje que ImportaCR lo identifique "
               "por el nombre del archivo y, si es un PDF con texto, por su contenido en español o en inglés. El "
               "documento pasa a 🔵 Recibido; validarlo sigue siendo una revisión suya.")
    AUTO = "Identificar automáticamente"
    nombres_docs = [n for _, n, _ in items]
    tipo_subida = st.selectbox("¿Qué documento va a subir?", [AUTO] + nombres_docs, key=f"{exp['id']}.tipo_subida",
                               help="Elija el documento si el archivo no tiene un nombre claro o es un escaneo o una "
                                    "foto. Con «Identificar automáticamente», ImportaCR lo reconoce por el nombre y "
                                    "el contenido.")
    clave_elegida = None if tipo_subida == AUTO else dict((n, k) for k, n, _ in items)[tipo_subida]
    n_subida = st.session_state.get(f"{exp['id']}.n_subida", 0)
    subidos = st.file_uploader(f"Archivos · {tipo_subida.lower() if clave_elegida is None else tipo_subida}",
                               accept_multiple_files=True, key=f"{exp['id']}.subir.{n_subida}",
                               type=["pdf", "jpg", "jpeg", "png", "docx", "xlsx", "txt"])
    if subidos:
        resumen = []
        for f in subidos:
            entrada = repositorio.registrar(exp, items, f.name, f.getvalue(), clave_elegida)
            if entrada is None:
                resumen.append(("info", f"{f.name}: ya estaba en el repositorio."))
                continue
            if entrada["clave"]:
                nombre_doc = dict((k, n) for k, n, _ in items)[entrada["clave"]]
                cambio = repositorio.marcar_recibido(docs, entrada["clave"], exp)
                resumen.append(("ok", f"{f.name} → {nombre_doc}" + (" · ahora 🔵 Recibido" if cambio else "")))
            else:
                resumen.append(("alerta", f"{f.name}: sin identificar. {entrada['motivo']} Elíjalo en la lista "
                                          "de archivos, más abajo."))
        reiniciar_tablas_docs(exp)
        st.session_state[f"{exp['id']}.resumen_subida"] = resumen
        st.session_state[f"{exp['id']}.n_subida"] = n_subida + 1   # vacía el cargador
        st.session_state.pop(f"{exp['id']}.tipo_subida", None)       # vuelve a «Identificar automáticamente»
        st.rerun()
    for nivel_r, texto_r in st.session_state.pop(f"{exp['id']}.resumen_subida", []):
        {"ok": st.success, "alerta": st.warning, "info": st.info}[nivel_r](texto_r)
    st.caption("Cada documento tiene una parte responsable y un estado. Se cuenta como completo cuando está "
               "validado. Los contactos de cada parte se registran en la pestaña Intercambio.")
    secciones = (("p", "Requisitos no arancelarios"), ("d", "Documentos del despacho"), ("x", "Documentos recomendados"))
    for prefijo, titulo in secciones:
        filas = [(k, n, d) for k, n, d in items if k.startswith(prefijo)]
        if not filas:
            continue
        st.markdown(f"**{titulo}**")
        df = pd.DataFrame([{"Documento": n, "Quién lo emite o tramita": d, "Responsable": docs[k]["resp"],
                            "Estado": intercambio.etiqueta(docs[k]["estado"])} for k, n, d in filas])
        editado = st.data_editor(
            df, hide_index=True, use_container_width=True, key=f"{exp['id']}.docs.{prefijo}",
            disabled=["Documento", "Quién lo emite o tramita"],
            column_config={"Responsable": st.column_config.SelectboxColumn(options=intercambio.roles(exp), required=True),
                           "Estado": st.column_config.SelectboxColumn(options=intercambio.ETIQUETAS, required=True),
                           "Quién lo emite o tramita": st.column_config.TextColumn(width="large")})
        for (k, _, _), (_, fila) in zip(filas, editado.iterrows()):
            docs[k] = {"resp": fila["Responsable"], "estado": intercambio.estado_de(fila["Estado"])}
    obligatorios = [k for k, *_ in items if not k.startswith("x")]
    listos = sum(1 for k in obligatorios if docs[k]["estado"] == "Validado")
    with encabezado:
        st.subheader(f"Permisos y documentos · {listos} de {len(obligatorios)} validados")
        st.progress(listos / len(obligatorios))
        conteo = {e: sum(1 for k, *_ in items if docs[k]["estado"] == e) for e in intercambio.ESTADOS}
        st.markdown("  ·  ".join(f"{intercambio.COLOR[e]} **{conteo[e]}** {e.lower()}" for e in intercambio.ESTADOS))
        pend = intercambio.pendientes_por_parte(exp)
        if pend:
            st.markdown("**Pendientes por parte:** " + " · ".join(
                f"{rol}: {len(v)}" for rol, v in sorted(pend.items())))
    archivos = exp.get("archivos", [])
    if archivos:
        st.markdown(f"##### Archivos del expediente · {len(archivos)}")
        opciones_doc = ["Sin identificar"] + [n for _, n, _ in items]
        nombres_a_clave = {n: k for k, n, _ in items}
        clave_a_nombre = {k: n for k, n, _ in items}
        for a in archivos:
            c1, c2, c3, c4 = st.columns([2.2, 2.4, 0.9, 0.8], vertical_alignment="center")
            with c1:
                st.markdown(f"**{a['nombre']}**  \n<small>{repositorio.tamano(a['tamano'])} · {a['fecha']}</small>",
                            unsafe_allow_html=True)
            with c2:
                actual = clave_a_nombre.get(a.get("clave"), "Sin identificar")
                st.selectbox("Documento", opciones_doc, index=opciones_doc.index(actual),
                             key=f"{exp['id']}.arch.{a['id']}", label_visibility="collapsed",
                             on_change=cambiar_identificacion, args=(exp, a["id"], nombres_a_clave))
                estado_a = docs[a["clave"]]["estado"] if a.get("clave") in docs else None
                st.caption(("Identificado automáticamente: " if a.get("auto") else "") + a.get("motivo", "") +
                           (f" Estado: {intercambio.etiqueta(estado_a)}." if estado_a else ""))
            with c3:
                if a.get("datos"):
                    st.download_button("Descargar", a["datos"], file_name=a["nombre"], key=f"{exp['id']}.dl.{a['id']}",
                                       use_container_width=True)
                else:
                    st.caption("Archivo no incluido")
            with c4:
                st.button("Quitar", key=f"{exp['id']}.rm.{a['id']}", on_click=quitar_archivo, args=(exp, a["id"]),
                          use_container_width=True)
        st.caption("Si un archivo quedó mal identificado o sin identificar, elija el documento correcto en la lista. "
                   "Si quita el último archivo de un documento que estaba en Recibido, vuelve a su estado anterior "
                   "(un documento Validado no cambia). Los archivos se conservan mientras la "
                   "aplicación esté abierta; descárguelos o compártalos desde la pestaña Intercambio.")

    st.caption("Las notas técnicas asociadas a cada inciso se consultan en el arancel integrado del TICA y se tramitan "
               "ante la institución rectora, en la mayoría de los casos por medio de la VUCE.")

# ================================================================== 5. Riesgos
with t_riesgos:
    st.subheader("Riesgos y mitigación")
    c1, c2 = st.columns([1, 1.2], gap="large")
    with c1:
        st.markdown("**Simulador cambiario**")
        var = st.slider("Variación del tipo de cambio (%)", -15, 15, 0, key=f"{exp['id']}.fx")
        if liq["va"] > 0:
            sim = calcular(exp, tipo_cambio=exp["tc"] * (1 + var / 100))
            dif = sim["obligacion"] - liq["obligacion"]
            kpis([("Tributos actuales", colones(liq["obligacion"]), f"Tipo de cambio {colones(exp['tc'])}", ""),
                  ("Tributos simulados", colones(sim["obligacion"]), f"Tipo de cambio {colones(sim['tc'])}", ""),
                  ("Diferencia", colones(dif), None, "mal" if dif > 0 else "ok")])
            st.caption("Todos los tributos parten del valor aduanero en colones, por lo que una variación cambiaria "
                       "se traslada casi en la misma proporción a la obligación tributaria y al costo de la mercancía.")
        z = [[sum(1 for r in RIESGOS if r[1] == p and r[2] == i) for i in (1, 2, 3)] for p in (1, 2, 3)]
        etiquetas = [[" ".join(f"R{k + 1}" for k, r in enumerate(RIESGOS) if r[1] == p and r[2] == i)
                      for i in (1, 2, 3)] for p in (1, 2, 3)]
        severidad = [[p * i for i in (1, 2, 3)] for p in (1, 2, 3)]
        fig = go.Figure(go.Heatmap(z=severidad, x=["Bajo", "Medio", "Alto"], y=["Baja", "Media", "Alta"],
                                   text=etiquetas, texttemplate="%{text}", showscale=False,
                                   colorscale=[[0, "#a7e3b9"], [0.45, "#ffd36b"], [1, "#ff9a5a"]], hoverinfo="skip"))
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), xaxis_title="Impacto",
                          yaxis_title="Probabilidad", title="Matriz de probabilidad e impacto", title_font_size=14)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with c2:
        color = lambda n: "#ff9a5a" if n >= 6 else "#ffd36b" if n >= 3 else "#a7e3b9"
        tabla(["Riesgo", "Nivel", "Mitigación"],
              [(f"<b>R{k + 1}</b> {r[0]}", f'<span class="nivel" style="background:{color(r[1] * r[2])}">{r[1] * r[2]}</span>', r[3])
               for k, r in enumerate(RIESGOS)])
        st.caption("Nivel = probabilidad × impacto, en escala de 1 a 9.")

# ================================================================== 6. Costo
with t_costos:
    st.subheader("Costo puesto en bodega y rentabilidad")
    c1, c2 = st.columns([1, 1.2], gap="large")
    with c1:
        campo_monto(exp, "honorarios", "Honorarios del agente aduanero (¢)")
        campo_monto(exp, "almacenaje", "Almacenaje (¢)")
        campo_monto(exp, "transporte_local", "Transporte local (¢)")
        exp["unidades"] = int(entrada_num("Unidades", f"{exp['id']}.unid#t", exp["unidades"], dec=0, minimo=1))
        campo(exp, "margen", "Margen de ganancia (%)", min_value=0.0, step=5.0)
        exp["credito_iva"] = st.toggle("El importador recupera el IVA como crédito fiscal", value=exp["credito_iva"],
                                       key=f"{exp['id']}.cred")
        st.caption("Si el IVA pagado en aduana se acredita, no forma parte del costo del producto, aunque sí afecta la "
                   "liquidez al momento de importar.")
    with c2:
        if liq["va"] > 0:
            c = costo_bodega(exp, liq)
            kpis([("Costo por unidad", colones(c["unitario"]), f"{exp['unidades']:,} unidades".replace(",", " "), ""),
                  ("Precio de venta sugerido", colones(c["precio"]), f"Margen {pct(exp['margen'], 0)}", ""),
                  ("Peso de los tributos", pct(c["peso_tributos"], 1), "sobre el costo total", "")])
            tabla(["Concepto", "Monto"], [
                ("Mercancía (valor aduanero)", colones(c["mercancia"])),
                ("Tributos" + (" sin IVA" if exp["credito_iva"] else ""), colones(c["tributos"])),
                ("Otros cargos", colones(c["otros"])),
                ("Agente, almacenaje y transporte local", colones(c["locales"])),
                ("Costo total puesto en bodega", colones(c["total"]))], numericas=(1,), suma=True)
            if exp["tratado"]:
                ahorro = max(0, calcular(exp, preferencial=False)["obligacion"] - calcular(exp, preferencial=True)["obligacion"])
                kpis([("Ahorro por aprovechar el tratado", colones(ahorro), "Tributos sin trato preferencial menos tributos con él", "ok" if ahorro else "")])
        else:
            st.info("Complete la liquidación para calcular el costo.")

# ================================================================== 7. Expediente compartido
with t_colab:
    st.subheader("Intercambio de información entre las partes")
    st.caption("Importador, proveedor, transportista y agente aduanero trabajan sobre los mismos datos: el expediente "
               "se registra una vez y cada parte recibe lo que le corresponde.")

    st.markdown("##### 1. Partes del expediente")
    # Datos de partida fijos por expediente: el editor aplica encima las filas agregadas o cambiadas.
    base_partes = f"{exp['id']}.partes_base"
    if base_partes not in st.session_state:
        st.session_state[base_partes] = pd.DataFrame(intercambio.partes(exp))
    ed = st.data_editor(st.session_state[base_partes], hide_index=True, use_container_width=True, num_rows="dynamic",
                        key=f"{exp['id']}.partes",
                        column_config={"Correo": st.column_config.TextColumn(help="Se usa para los correos ya redactados.")})
    exp["partes"] = [{k: ("" if pd.isna(v) else str(v)) for k, v in fila.items()}
                     for fila in ed.to_dict("records") if str(fila.get("Rol") or "").strip()]

    st.markdown("##### 2. Qué le toca a cada parte y correo para enviarle")
    st.caption(f"Estados: {intercambio.LEYENDA}. El responsable y el estado de cada documento se actualizan en la "
               "pestaña Permisos.")
    remitente = st.text_input("Firma de los correos", key=f"{exp['id']}.firma",
                              value=exp["verificacion"].get("responsable", ""),
                              placeholder="Su nombre y empresa")
    pend = intercambio.pendientes_por_parte(exp)
    docs_est = intercambio.estado_docs(exp)
    for rol in intercambio.roles(exp):
        items_rol = [(n, docs_est[c]["estado"]) for c, n, _ in intercambio.documentos(exp) if docs_est[c]["resp"] == rol]
        abiertos = len(pend.get(rol, []))
        contacto = intercambio.contacto(exp, rol)
        titulo = f"{rol}" + (f" · {contacto.get('Nombre o empresa')}" if contacto.get("Nombre o empresa") else "")
        titulo += f" · {abiertos} pendiente{'s' if abiertos != 1 else ''}" if abiertos else " · al día"
        with st.expander(titulo, expanded=False):
            c1, c2 = st.columns([1, 1.6], gap="large")
            with c1:
                st.markdown("**Documentos a su cargo**")
                st.markdown("\n".join(f"- {intercambio.COLOR[e]} {n}" for n, e in items_rol) if items_rol
                            else "Ninguno asignado.")
            with c2:
                idioma = "Español"
                if rol in ("Proveedor", "Transportista o consolidador"):
                    idioma = st.radio("Idioma del correo", intercambio.IDIOMAS, horizontal=True,
                                      key=f"{exp['id']}.idioma.{rol}")
                if idioma == "English":
                    exp["nombre_en"] = st.text_input("Shipment reference (English)", value=exp.get("nombre_en", ""),
                                                     key=f"{exp['id']}.nombre_en.{rol}",
                                                     placeholder="Ej.: Scotch whisky")
                    exp["descripcion_en"] = st.text_input("Goods description (English)",
                                                          value=exp.get("descripcion_en", ""),
                                                          key=f"{exp['id']}.descripcion_en.{rol}",
                                                          placeholder="Ej.: Scotch whisky, 750 ml bottles, 40% ABV")
                    if exp.get("lugar_incoterm"):
                        exp["lugar_incoterm_en"] = st.text_input(
                            f"Incoterm place (English) · {exp['incoterm']}", value=exp.get("lugar_incoterm_en", ""),
                            key=f"{exp['id']}.lugar_en.{rol}", placeholder="Ej.: consolidator's warehouse, Greenock")
                asunto0, cuerpo0 = intercambio.plantilla(exp, rol, liq, idioma, remitente)
                # La plantilla se rehace cuando cambian los datos; lo que se edite a mano se conserva hasta entonces.
                firma_k = f"{exp['id']}.plantilla.{rol}"
                if st.session_state.get(firma_k + ".base") != (asunto0, cuerpo0):
                    st.session_state[firma_k + ".base"] = (asunto0, cuerpo0)
                    st.session_state[firma_k + ".asunto"] = asunto0
                    st.session_state[firma_k + ".cuerpo"] = cuerpo0
                asunto = st.text_input("Asunto", key=firma_k + ".asunto")
                cuerpo = st.text_area("Mensaje", key=firma_k + ".cuerpo", height=260)
                if contacto.get("Correo"):
                    st.link_button(f"Abrir en mi correo · para {contacto['Correo']}",
                                   intercambio.enlace_correo(contacto["Correo"], asunto, cuerpo),
                                   type="primary", use_container_width=True)
                    if rol == "Agente aduanero":
                        st.caption("Adjunte el paquete Excel y el expediente (.json) de la sección 4.")
                else:
                    st.caption("Agregue el correo de esta parte en la tabla de arriba para abrir el mensaje en su "
                               "programa de correo. Mientras tanto, puede copiar el texto.")

    st.markdown("##### 3. Documentos que prepara el importador")
    for nombre, texto, aplica in intercambio.guia_documentos(exp):
        with st.expander(nombre + ("" if aplica else " · no obligatorio en este expediente")):
            st.write(texto)
    st.caption("Fuente: lecturas del curso Procesos de Importaciones (módulos 2, 3 y 4) y Reglamento Centroamericano "
               "sobre la Valoración Aduanera, art. 28.")

    st.markdown("##### 4. Enviar al agente aduanero")
    st.write("El agente aduanero elabora el DUA, adjunta la documentación y lo transmite por el TICA; el importador "
             "no transmite directamente al TICA. ImportaCR le entrega al agente los datos ya ordenados:")
    c1, c2 = st.columns(2)
    nombre_archivo = "".join(ch if ch.isalnum() else "_" for ch in exp["nombre"]).strip("_") or "expediente"
    with c1:
        st.download_button("Descargar paquete para el agente (Excel)", intercambio.paquete_agente(exp, liq),
                           file_name=f"ImportaCR_{nombre_archivo}.xlsx", use_container_width=True,
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.caption("Datos del expediente, liquidación estimada, estado de los documentos y contactos.")
    with c2:
        st.download_button("Descargar expediente para compartir (.json)", intercambio.exportar(exp),
                           file_name=f"ImportaCR_{nombre_archivo}.json", mime="application/json",
                           use_container_width=True)
        st.caption("Otra persona lo abre en ImportaCR desde la barra lateral («Abrir expediente recibido») y sigue "
                   "trabajando con los mismos datos.")
    if exp.get("archivos"):
        st.download_button(f"Descargar los documentos del repositorio (.zip · {len(exp['archivos'])} archivos)",
                           repositorio.zip_documentos(exp, intercambio.documentos(exp)),
                           file_name=f"ImportaCR_{nombre_archivo}_documentos.zip", mime="application/zip",
                           use_container_width=True)
        st.caption("Los archivos van ordenados en carpetas por documento.")
    correo_agente = intercambio.mailto(exp, "Agente aduanero", liq, remitente=remitente)
    if correo_agente:
        st.link_button(f"Escribir al agente aduanero ({correo_agente[0]})", correo_agente[1], type="primary")
        st.caption("El correo se abre ya redactado; adjunte los dos archivos descargados.")

    st.markdown("##### 5. Enlaces oficiales")
    for titulo, url, uso in intercambio.ENLACES:
        st.markdown(f"[{titulo}]({url}) · {uso}")

    st.markdown("##### Hoja de ruta de integración")
    tabla(["Función", "Versión actual (prototipo)", "Versión propuesta"], [
        ("Expediente compartido", "Archivo .json que cada parte abre en ImportaCR",
         "Base de datos en línea con acceso por rol y notificaciones"),
        ("Documentos", "Responsable y estado por documento; correos ya redactados",
         "Repositorio compartido con control de versiones y carga de archivos por cada parte"),
        ("Tarifas del inciso", "Registro manual con fecha de verificación", "Consulta automática del arancel integrado del TICA"),
        ("Tipo de cambio", "Consulta automática a la API del BCCR (SDDE)", "Histórico y alertas de variación cambiaria"),
        ("Permisos", "Lista de control por tipo de mercancía", "Seguimiento del trámite en la VUCE"),
        ("Desgravación arancelaria", "CAFTA-DR (Lista de Costa Rica)", "Todos los tratados vigentes")])

# ================================================================== 8. Fuentes
with t_fuentes:
    st.subheader("Fuentes y normativa")
    for tema, ref, url in FUENTES:
        st.markdown(f"**{tema}**  \n{ref}" + (f" [{url}]({url})" if url else ""))
    st.markdown("##### Marco normativo")
    st.markdown("\n".join(f"- {n}" for n in NORMATIVA))
    st.markdown("##### Criterios de cálculo")
    st.markdown(
        "- El valor aduanero (CIF) se convierte a colones con el tipo de cambio de venta a la fecha de aceptación del DUA.\n"
        "- El DAI y la Ley 6946 se calculan sobre el valor aduanero; el selectivo de consumo suma el DAI a su base; "
        "el INDER y el IFAM acumulan los tributos anteriores; el IVA se calcula sobre el valor aduanero más todos los "
        "tributos y cargos.\n"
        "- El trato preferencial sustituye el DAI y la Ley 6946 por la tasa del tratado.\n"
        "- El impuesto específico sobre bebidas alcohólicas se calcula sobre los mililitros de alcohol absoluto "
        "(volumen × grado alcohólico) con la tarifa del tramo correspondiente, y se suma a la base del IVA.\n"
        "- En el CAFTA-DR, el año uno es 2006 (Anexo 3.3, párrafos 4 y 5) y las tasas de transición se redondean hacia "
        "abajo al décimo de punto porcentual (párrafo 3).\n"
        "- La herramienta es de planificación y verificación: la declaración y la liquidación oficial corresponden al "
        "agente aduanero por medio del TICA.")
    st.caption("Validación: el motor reproduce los ejemplos oficiales del instructivo de la DGA (2023) para whisky "
               "(sección M) y ron con trato preferencial (sección N).")
