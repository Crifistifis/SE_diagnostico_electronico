"""
Simulador de retroalimentación con datos SINTÉTICOS (inventados).

Sirve para ver cómo cambia la confianza de las reglas cuando se acumulan casos.
NO toca tu base real: escribe en diagnosticos_demo.db.

    python simular.py          genera los datos y muestra la tabla
    python app.py --demo       abre la interfaz usando esos datos de prueba

Los porcentajes de PRECISION_REAL están inventados a propósito (hay reglas en que
el «experto» se pasó de optimista y otras en que se quedó corto). Los datos
sintéticos no demuestran que el sistema acierte en la vida real: solo muestran
el mecanismo de ajuste.
"""
import random

import bd

bd.RUTA = bd.RUTA.with_name("diagnosticos_demo.db")   # antes de usar la BD

import confianza
from dialogo import Consulta

REPETICIONES = 30

ESCENARIOS = [
    ("laptop",  ["sobrecalentamiento", "ventilador_ruidoso"]),
    ("laptop",  ["no_enciende", "sin_luces"]),
    ("pc",      ["no_enciende", "sin_luces"]),
    ("celular", ["no_enciende", "no_carga"]),
    ("celular", ["no_carga", "puerto_flojo"]),
    ("laptop",  ["sistema_lento", "almacenamiento_lleno"]),
    ("tablet",  ["tactil_no_responde"]),
    ("celular", ["sin_senal"]),
    ("laptop",  ["sin_wifi", "otros_conectan"]),
    ("celular", ["bateria_hinchada"]),
]

# Acierto «real» inventado de algunas reglas. Las que no aparezcan acertarán
# con la misma frecuencia que el experto esperaba.
PRECISION_REAL = {
    "R27": 0.55,   # el experto decía 75%: era optimista
    "R04": 0.70,
    "R02": 0.60,
    "R13": 0.92,   # el experto decía 85%: se quedó corto
    "R14": 0.20,   # muy genérica: casi nunca es la causa
    "R22": 0.95,
    "R21": 0.30,
    "R37": 0.35,
    "R35": 0.15,
    "R10": 0.50,   # regla de seguridad: aunque los datos digan otra cosa, no cambia
}


def generar():
    base = {}   # regla -> (confianza del experto, falla)
    for tipo, sintomas in ESCENARIOS:
        for _ in range(REPETICIONES):
            c = Consulta(tipo, sintomas)
            while not c.terminada():
                c.responder("no_se")          # no se agregan más síntomas
            resultados = c.diagnosticar(usar_bd=False)[:5]
            ids = bd.guardar_consulta(tipo, "[SINTÉTICO]", c.presentes(), resultados)
            for h, diagnostico_id in zip(resultados, ids):
                base[h["regla"]] = (h["confianza"], h["falla"])
                p = PRECISION_REAL.get(h["regla"], h["confianza"])
                bd.guardar_feedback(diagnostico_id,
                                    "correcto" if random.random() < p else "incorrecto")
    return base


def mostrar(base):
    conteos = bd.conteos_por_regla()
    print(f"\nDATOS SINTÉTICOS · {bd.total_consultas()} consultas simuladas")
    print(f"Fórmula: (aciertos + {confianza.K} × experto) / (evaluados + {confianza.K})\n")
    print(f"{'Regla':<6}{'Experto':>8}{'Casos':>7}{'Acierto':>9}{'Nueva':>8}   Falla")
    for regla in sorted(conteos, key=lambda r: int(r[1:])):
        ok, mal = conteos[regla]
        inicial, falla = base[regla]
        if regla in confianza.REGLAS_FIJAS:
            nueva, marca = inicial, " (fija)"
        else:
            nueva, marca = confianza.confianza_ajustada(inicial, ok, mal), ""
        print(f"{regla:<6}{inicial:>8.0%}{ok + mal:>7}{ok / (ok + mal):>9.0%}"
              f"{nueva:>8.0%}   {falla}{marca}")
    print("\nAbre la interfaz con estos datos:  python app.py --demo")


if __name__ == "__main__":
    random.seed(42)
    if bd.RUTA.exists():
        bd.RUTA.unlink()
    bd.inicializar()
    mostrar(generar())
