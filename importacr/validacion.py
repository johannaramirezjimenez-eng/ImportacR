"""
Validación del motor de cálculo contra los ejemplos oficiales del
Instructivo de cálculo de la obligación tributaria (DGA, 2023)
y contra las reglas de desgravación del Anexo 3.3 del CAFTA-DR
y los tramos del impuesto específico sobre bebidas alcohólicas (Ley 7972).

Ejecutar con:  python validacion.py
"""
import bccr
import casos
from catalogo import tramo_alcohol
from motor import calcular, desgravacion_cafta

WHISKY_SECCION_M = {
    "fob": 3000.0, "flete": 0.0, "seguro": 0.0, "tc": 602.0, "kilos": 0, "puerto": "Moín (Limón)",
    "otros_cargos": 0, "usa_pref": False,
    "tasas": {"dai": 14, "sc": 10, "l6946": 1, "inder": 8, "ifam": 10, "iva": 13, "esp": 4.80, "pref": 0},
    "alcohol": {"cajas": 100, "por_caja": 12, "ml": 750, "grado": 40},
}
RON_CHILE_SECCION_N = {
    **WHISKY_SECCION_M, "usa_pref": True,
    "tasas": {"dai": 14, "sc": 10, "l6946": 1, "inder": 8, "ifam": 10, "iva": 13, "esp": 4.80, "pref": 0},
    "alcohol": {"cajas": 100, "por_caja": 12, "ml": 760, "grado": 40},
}

pruebas = [
    ("Whisky, sección M: IVA", calcular(WHISKY_SECCION_M)["iva"], 577193.16),
    ("Whisky, sección M: INDER", dict((k, v) for k, *_, v in calcular(WHISKY_SECCION_M)["lineas"])["inder"], 182622.72),
    ("Whisky, sección M: IFAM", dict((k, v) for k, *_, v in calcular(WHISKY_SECCION_M)["lineas"])["ifam"], 246540.67),
    ("Ron Chile con TLC, sección N: IVA", calcular(RON_CHILE_SECCION_N)["iva"], 534445.70),
    ("Ron Chile con TLC, sección N: total", calcular(RON_CHILE_SECCION_N)["obligacion"], 2839566.50),
    ("CAFTA-DR categoría C, año 5 (2010), base 15 %", desgravacion_cafta("C", 15, 2010)["tasa"], 7.5),
    ("CAFTA-DR categoría E, año 8 (2013), base 15 %", desgravacion_cafta("E", 15, 2013)["tasa"], 12.5),
    ("CAFTA-DR categoría A en 2026", desgravacion_cafta("A", 15, 2026)["tasa"], 0.0),
    # Tramos de la resolución MH-DGH-RES-0060-2026 (vigente desde el 1/11/2026), incluidos los límites.
    ("Específico: cerveza 4,5 % vol.", tramo_alcohol(4.5)[0], 3.67),
    ("Específico: vino 15 % vol. (límite del primer tramo)", tramo_alcohol(15)[0], 3.67),
    ("Específico: licor 15,5 % vol.", tramo_alcohol(15.5)[0], 4.37),
    ("Específico: licor 30 % vol. (límite del segundo tramo)", tramo_alcohol(30)[0], 4.37),
    ("Específico: whisky 40 % vol.", tramo_alcohol(40)[0], 5.13),
    # Gravamen de Caldera sin la Ley 4429 (derogada por la Ley 10586; MH-DGA-RES-0338-2025):
    # 1,3 t × (US$0,40 + US$0,20) × ¢447,41 + ¢1,00 × 1,3 t = 232,65 + 116,33 + 1,30.
    ("Caldera: whisky de 1 300 kg con TC ¢447,41",
     dict((k, v) for k, *_, v in calcular({**casos.demostraciones()[0], "puerto": "Caldera", "kilos": 1300.0,
                                            "tc": 447.41})["lineas"])["caldera"], 350.28),
    # Lectura de una respuesta de la API SDDE del BCCR (sin conexión): toma el valor y omite los vacíos.
    ("BCCR: lectura de la respuesta del indicador 318",
     max(bccr.interpretar({"estado": True, "datos": [{"series": [
         {"fecha": "2026-11-26T00:00:00", "valorDatoPorPeriodo": 503.41},
         {"fecha": "2026-11-27T00:00:00", "valorDatoPorPeriodo": 504.12},
         {"fecha": "2026-11-28T00:00:00", "valorDatoPorPeriodo": None}]}]}))[1], 504.12),
]

if __name__ == "__main__":
    fallas = 0
    for nombre, obtenido, esperado in pruebas:
        ok = abs(obtenido - esperado) < 0.005
        fallas += not ok
        print(f"{'OK   ' if ok else 'FALLA'} {nombre}: obtenido {obtenido:,.2f} · esperado {esperado:,.2f}")
    print("\nTodas las pruebas pasaron." if not fallas else f"\n{fallas} prueba(s) fallaron.")
