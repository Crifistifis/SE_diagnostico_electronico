"""
Ajuste de la confianza de las reglas con la retroalimentación de los usuarios.

La confianza inicial de cada regla la fijó el «experto» (reglas.py). Con cada
diagnóstico marcado como acertado o no, esa confianza se mezcla con lo que se
observa en la práctica:

                    aciertos  +  K × confianza_experto
    confianza  =  ─────────────────────────────────────
                        evaluados  +  K

- «evaluados» = diagnósticos marcados como correcto o incorrecto (el «no sé» no cuenta).
- K es el peso del experto, expresado como «casos imaginarios». Con K = 10, el valor
  del experto pesa como 10 casos: con pocos datos casi no se mueve, y a medida que
  se acumulan casos reales los datos van pesando más.

Protecciones:
- Hasta no tener MIN_CASOS evaluados, se mantiene el valor del experto.
- Las reglas de seguridad (R01 quemado, R10 batería hinchada) tienen valor fijo y
  siempre se muestran primero: no deben bajar de prioridad por la opinión de nadie.
- El resultado se mantiene entre LIMITE_INF y LIMITE_SUP.
"""

K = 10
MIN_CASOS = 5
LIMITE_INF = 0.05
LIMITE_SUP = 0.99
REGLAS_FIJAS = {"R01", "R10"}


def confianza_ajustada(base, correctos, incorrectos, k=K, minimo=MIN_CASOS):
    """Confianza de una regla dada su confianza inicial y su historial."""
    evaluados = correctos + incorrectos
    if evaluados < minimo:
        return base
    valor = (correctos + k * base) / (evaluados + k)
    return min(LIMITE_SUP, max(LIMITE_INF, valor))


def ajustar(resultados, conteos):
    """Ajusta la confianza de una lista de diagnósticos y la reordena.

    resultados: lista de dicts con 'regla', 'confianza' y 'urgente'.
    conteos:    {regla: (correctos, incorrectos)} tomado de la base de datos.

    A cada diagnóstico se le agregan:
      'confianza_base'  el valor original del experto
      'casos'           cuántos casos evaluados respaldan a la regla
      'estado'          'fija' (seguridad), 'ajustada' o 'inicial'
    """
    for h in resultados:
        correctos, incorrectos = conteos.get(h["regla"], (0, 0))
        base = h["confianza"]
        h["confianza_base"] = base
        h["casos"] = correctos + incorrectos

        if h["regla"] in REGLAS_FIJAS or h.get("urgente"):
            h["estado"] = "fija"
        elif h["casos"] >= MIN_CASOS:
            h["estado"] = "ajustada"
            h["confianza"] = confianza_ajustada(base, correctos, incorrectos)
        else:
            h["estado"] = "inicial"

    # Lo urgente siempre primero; luego, de mayor a menor confianza.
    resultados.sort(key=lambda h: (bool(h.get("urgente")), h["confianza"]), reverse=True)
    return resultados
