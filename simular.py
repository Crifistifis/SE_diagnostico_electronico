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
    total = len(ESCENARIOS)
    for idx, (tipo, sintomas) in enumerate(ESCENARIOS, 1):
        print(f"\rSimulando escenarios... {idx}/{total}", end="", flush=True)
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
    print("\r" + " " * 35 + "\r", end="", flush=True)
    return base


def mostrar(base):
    conteos = bd.conteos_por_regla()
    print(f"\nDATOS SINTÉTICOS · {bd.total_consultas()} consultas simuladas")
    print(f"Fórmula: (aciertos + {confianza.K} × experto) / (evaluados + {confianza.K})\n")
    print("COMPARATIVA POR REGLA: ANTES (EXPERTO) VS. DESPUÉS (AJUSTADA)")
    print(f"{'Regla':<6}{'Antes':>7}{'Casos':>7}{'Acierto':>9}{'Después':>9}"
          f"{'Cambio':>8}  {'Estado':<11} Falla")
    print("-" * 88)

    errores_antes = []
    errores_despues = []

    for regla in sorted(conteos, key=lambda r: int(r[1:])):
        ok, mal = conteos[regla]
        total = ok + mal
        acierto = ok / total
        inicial, falla = base[regla]
        if regla in confianza.REGLAS_FIJAS:
            nueva = inicial
            estado = "fija"
        else:
            nueva = confianza.confianza_ajustada(inicial, ok, mal)
            errores_antes.append(abs(inicial - acierto))
            errores_despues.append(abs(nueva - acierto))
            diff = nueva - inicial
            if abs(diff) < 0.005:
                estado = "sin cambio"
            elif diff > 0:
                estado = "subió"
            else:
                estado = "bajó"
        delta = f"{(nueva - inicial):+.0%}"
        print(f"{regla:<6}{inicial:>7.0%}{total:>7}{acierto:>9.0%}{nueva:>9.0%}"
              f"{delta:>8}  {estado:<11} {falla}")

    if errores_antes:
        mae_antes = sum(errores_antes) / len(errores_antes)
        mae_despues = sum(errores_despues) / len(errores_despues)
        print("-" * 88)
        print(f"Error promedio respecto al acierto observado (sin reglas fijas): "
              f"Antes {mae_antes:.1%}  →  Después {mae_despues:.1%}")


def comparar_escenarios():
    """Muestra ejemplos concretos de diagnóstico antes y después del ajuste."""
    print("\nEJEMPLOS DE EVALUACIÓN: DIAGNÓSTICO ANTES VS. DESPUÉS")
    print("=" * 88)
    for tipo, sintomas in ESCENARIOS:
        c = Consulta(tipo, sintomas)
        while not c.terminada():
            c.responder("no_se")
        antes = c.diagnosticar(usar_bd=False)[:3]
        despues = c.diagnosticar(usar_bd=True)[:3]
        por_regla_antes = {h["regla"]: (pos, h["confianza"])
                           for pos, h in enumerate(antes, 1)}

        cambios = [h for h in despues
                   if abs(h["confianza"] - por_regla_antes.get(h["regla"], (0, h["confianza"]))[1]) >= 0.01]
        if not cambios and [h["regla"] for h in antes] == [h["regla"] for h in despues]:
            continue

        print(f"\nEscenario: {tipo} | síntomas={', '.join(sintomas)}")
        print(f"  {'Pos':<12}{'Regla':<6}{'Antes':>8}{'Después':>10}{'Cambio':>9}  Falla")
        for pos, h in enumerate(despues, 1):
            pos_a, conf_a = por_regla_antes.get(h["regla"], (pos, h["confianza"]))
            marca_pos = f"{pos}" if pos == pos_a else f"{pos} (antes {pos_a})"
            delta = h["confianza"] - conf_a
            print(f"  {marca_pos:<12}{h['regla']:<6}{conf_a:>8.0%}{h['confianza']:>10.0%}"
                  f"{delta:>+9.0%}  {h['falla']}")

    print("\nAbre la interfaz con estos datos:  python app.py --demo")


if __name__ == "__main__":
    random.seed(42)
    if bd.RUTA.exists():
        bd.RUTA.unlink()
    bd.inicializar()
    mostrar(generar())
    comparar_escenarios()
