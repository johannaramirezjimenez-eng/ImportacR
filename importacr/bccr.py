"""
Tipo de cambio de referencia del Banco Central de Costa Rica (BCCR).

Usa la API del Sistema de Divulgación de Datos Económicos (SDDE) del BCCR, que
reemplazó al servicio web anterior (wsindicadoreseconomicos.asmx). La API pide
un token personal (Bearer) que se genera gratis en el sitio de Indicadores
Económicos del BCCR: Registrarse → Mi perfil → Generar token.

El token se guarda en los "Secrets" de Streamlit, nunca en el código ni en GitHub:

    [bccr]
    token = "TOKEN_GENERADO_EN_EL_SITIO_DEL_BCCR"
"""
from datetime import date, datetime, timedelta

import requests

BASE = "https://apim.bccr.fi.cr/SDDE/api/Bccr.GE.SDDE.Publico.Indicadores.API"
INDICADOR_VENTA = 318     # Tipo de cambio de referencia, venta
INDICADOR_COMPRA = 317    # Tipo de cambio de referencia, compra

# El firewall de la API rechaza el agente por defecto de la biblioteca requests.
CABECERAS = {"Accept": "application/json", "User-Agent": "ImportaCR/1.0 (proyecto academico)"}


class TokenInvalido(Exception):
    """El BCCR rechazó el token (vencido, mal copiado o cancelado)."""


class ServicioNoDisponible(Exception):
    """El servicio del BCCR no respondió o devolvió un error."""


def _consultar(indicador, inicio, fin, token):
    url = f"{BASE}/indicadoresEconomicos/{indicador}/series"
    params = {"fechaInicio": inicio.strftime("%Y/%m/%d"), "fechaFin": fin.strftime("%Y/%m/%d"), "idioma": "ES"}
    try:
        r = requests.get(url, params=params, timeout=20,
                         headers={**CABECERAS, "Authorization": f"Bearer {token.strip()}"})
    except requests.RequestException as e:
        raise ServicioNoDisponible(str(e)) from e
    if r.status_code in (401, 403):
        raise TokenInvalido(f"HTTP {r.status_code}")
    if r.status_code != 200:
        raise ServicioNoDisponible(f"HTTP {r.status_code}")
    try:
        cuerpo = r.json()
    except ValueError as e:
        raise ServicioNoDisponible("La respuesta del BCCR no es JSON.") from e
    return interpretar(cuerpo)


def interpretar(cuerpo):
    """Extrae pares (fecha, valor) de la respuesta JSON del SDDE:
    {"estado": true, "datos": [{"series": [{"fecha": "2026-11-27T00:00:00", "valorDatoPorPeriodo": 505.12}]}]}
    """
    if not cuerpo.get("estado", True):
        raise ServicioNoDisponible(cuerpo.get("mensaje") or "El BCCR devolvió un error.")
    pares = []
    for bloque in cuerpo.get("datos") or []:
        for punto in bloque.get("series") or []:
            valor = punto.get("valorDatoPorPeriodo")
            fecha = punto.get("fecha")
            if valor is None or not fecha:
                continue
            pares.append((datetime.fromisoformat(str(fecha)[:10]).date(), float(valor)))
    return pares


def tipo_cambio_venta(fecha, token):
    """
    Devuelve (valor, fecha_del_dato) del tipo de cambio de referencia de venta para la fecha indicada.
    Si ese día no tiene dato publicado, usa el último disponible de los diez días anteriores.
    Lanza TokenInvalido o ServicioNoDisponible si la consulta falla.
    """
    datos = [d for d in _consultar(INDICADOR_VENTA, fecha - timedelta(days=10), fecha, token) if d[0] <= fecha]
    if not datos:
        raise ServicioNoDisponible("El BCCR no devolvió datos para la fecha consultada.")
    fecha_dato, valor = max(datos)
    return valor, fecha_dato


if __name__ == "__main__":
    # Prueba manual en una computadora:  BCCR_TOKEN=... python bccr.py
    import os
    tok = os.environ.get("BCCR_TOKEN", "")
    print(tipo_cambio_venta(date.today(), tok) if tok else "Defina la variable BCCR_TOKEN para probar.")
