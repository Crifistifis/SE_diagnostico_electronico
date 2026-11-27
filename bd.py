"""
Base de datos (SQLite) del sistema experto.

Guarda tres cosas:
  - consultas:     qué dispositivo, qué texto escribió el usuario y qué síntomas hubo
  - diagnosticos:  qué fallas mostró el sistema, con qué regla y qué confianza
  - feedback:      si el usuario dijo que el diagnóstico fue acertado o no

Con esto, en el siguiente paso se podrá recalcular la confianza de cada regla.

Ejecutar este archivo directamente muestra un resumen:  python bd.py
"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

RUTA = Path(__file__).with_name("diagnosticos.db")

RESULTADOS = ("correcto", "incorrecto", "no_se")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS consultas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha       TEXT NOT NULL,
    dispositivo TEXT NOT NULL,
    texto       TEXT,
    sintomas    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS diagnosticos (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    consulta_id        INTEGER NOT NULL REFERENCES consultas(id) ON DELETE CASCADE,
    regla              TEXT NOT NULL,
    falla              TEXT NOT NULL,
    confianza_mostrada REAL NOT NULL,
    posicion           INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback (
    diagnostico_id INTEGER PRIMARY KEY REFERENCES diagnosticos(id) ON DELETE CASCADE,
    resultado      TEXT NOT NULL CHECK (resultado IN ('correcto', 'incorrecto', 'no_se')),
    falla_real     TEXT,
    fecha          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS no_catalogados (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha       TEXT NOT NULL,
    dispositivo TEXT NOT NULL,
    frase       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_diagnosticos_regla ON diagnosticos(regla);
"""


def _conectar():
    con = sqlite3.connect(RUTA)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _ahora():
    return datetime.now().isoformat(timespec="seconds")


def inicializar():
    """Crea el archivo y las tablas si todavía no existen."""
    with closing(_conectar()) as con:
        con.executescript(ESQUEMA)


def guardar_consulta(dispositivo, texto, sintomas, diagnosticos):
    """Guarda una consulta y los diagnósticos mostrados.

    sintomas:     lista de ids de síntomas presentes.
    diagnosticos: lista de dicts con 'regla', 'falla' y 'confianza' (en el orden
                  en que se mostraron).
    Devuelve la lista de ids de diagnóstico, en el mismo orden.
    """
    with closing(_conectar()) as con, con:   # `con` como contexto = una transacción
        cur = con.execute(
            "INSERT INTO consultas (fecha, dispositivo, texto, sintomas) VALUES (?, ?, ?, ?)",
            (_ahora(), dispositivo, (texto or "").strip() or None,
             json.dumps(sintomas, ensure_ascii=False)))
        consulta_id = cur.lastrowid
        ids = []
        for posicion, d in enumerate(diagnosticos, 1):
            cur = con.execute(
                "INSERT INTO diagnosticos "
                "(consulta_id, regla, falla, confianza_mostrada, posicion) "
                "VALUES (?, ?, ?, ?, ?)",
                (consulta_id, d["regla"], d["falla"], d["confianza"], posicion))
            ids.append(cur.lastrowid)
    return ids


def guardar_feedback(diagnostico_id, resultado, falla_real=None):
    """Registra si un diagnóstico fue acertado. Si se llama de nuevo, lo corrige."""
    if resultado not in RESULTADOS:
        raise ValueError(f"resultado inválido: {resultado!r}")
    falla_real = (falla_real or "").strip() or None
    with closing(_conectar()) as con, con:
        con.execute(
            "INSERT OR REPLACE INTO feedback (diagnostico_id, resultado, falla_real, fecha) "
            "VALUES (?, ?, ?, ?)",
            (diagnostico_id, resultado, falla_real, _ahora()))


def resumen_reglas():
    """Por regla: veces mostrada y cuántas fueron marcadas correcta / incorrecta / no sé."""
    sql = """
        SELECT d.regla, d.falla,
               COUNT(*)                                       AS mostrados,
               COALESCE(SUM(f.resultado = 'correcto'), 0)     AS correctos,
               COALESCE(SUM(f.resultado = 'incorrecto'), 0)   AS incorrectos,
               COALESCE(SUM(f.resultado = 'no_se'), 0)        AS no_se
        FROM diagnosticos d
        LEFT JOIN feedback f ON f.diagnostico_id = d.id
        GROUP BY d.regla, d.falla
        ORDER BY mostrados DESC, d.regla
    """
    with closing(_conectar()) as con:
        return con.execute(sql).fetchall()


def conteos_por_regla():
    """{regla: (correctos, incorrectos)} solo con diagnósticos que tienen opinión.

    Las respuestas «no sé» no cuentan: no dicen si la regla acertó o falló.
    """
    sql = """
        SELECT d.regla,
               COALESCE(SUM(f.resultado = 'correcto'), 0),
               COALESCE(SUM(f.resultado = 'incorrecto'), 0)
        FROM diagnosticos d
        JOIN feedback f ON f.diagnostico_id = d.id
        GROUP BY d.regla
    """
    with closing(_conectar()) as con:
        return {regla: (ok, mal) for regla, ok, mal in con.execute(sql)}


def total_consultas():
    with closing(_conectar()) as con:
        return con.execute("SELECT COUNT(*) FROM consultas").fetchone()[0]


def guardar_no_catalogados(dispositivo, frases):
    """Guarda frases mencionadas por el usuario que no están en el catálogo."""
    limpias = [f.strip() for f in (frases or []) if isinstance(f, str) and f.strip()]
    if not limpias:
        return
    ahora = _ahora()
    with closing(_conectar()) as con, con:
        con.executemany(
            "INSERT INTO no_catalogados (fecha, dispositivo, frase) VALUES (?, ?, ?)",
            [(ahora, dispositivo, f) for f in limpias],
        )


def fallas_frecuentes(limite=15):
    """Top de fallas diagnosticadas: (regla, falla, mostrados, correctos, incorrectos)."""
    sql = """
        SELECT d.regla, d.falla,
               COUNT(*)                                     AS mostrados,
               COALESCE(SUM(f.resultado = 'correcto'), 0)   AS correctos,
               COALESCE(SUM(f.resultado = 'incorrecto'), 0) AS incorrectos
        FROM diagnosticos d
        LEFT JOIN feedback f ON f.diagnostico_id = d.id
        GROUP BY d.regla, d.falla
        ORDER BY mostrados DESC, correctos DESC, d.regla
        LIMIT ?
    """
    with closing(_conectar()) as con:
        return con.execute(sql, (limite,)).fetchall()


def reglas_que_mas_fallan(limite=15):
    """Reglas ordenadas por mayor porcentaje de fallos entre las evaluadas."""
    sql = """
        SELECT d.regla, d.falla,
               COUNT(*) AS evaluados,
               SUM(f.resultado = 'incorrecto') AS incorrectos,
               CAST(SUM(f.resultado = 'incorrecto') AS REAL) / COUNT(*) AS tasa_fallo
        FROM diagnosticos d
        JOIN feedback f ON f.diagnostico_id = d.id
        WHERE f.resultado IN ('correcto', 'incorrecto')
        GROUP BY d.regla, d.falla
        HAVING incorrectos > 0
        ORDER BY tasa_fallo DESC, incorrectos DESC, d.regla
        LIMIT ?
    """
    with closing(_conectar()) as con:
        return con.execute(sql, (limite,)).fetchall()


def frases_no_catalogadas(limite=30):
    """Frases no catalogadas agrupadas por texto y dispositivo."""
    sql = """
        SELECT dispositivo, MIN(frase) AS frase, COUNT(*) AS veces, MAX(fecha) AS ultima
        FROM no_catalogados
        GROUP BY dispositivo, LOWER(frase)
        ORDER BY veces DESC, ultima DESC
        LIMIT ?
    """
    with closing(_conectar()) as con:
        return con.execute(sql, (limite,)).fetchall()


if __name__ == "__main__":
    inicializar()
    print(f"Base de datos: {RUTA}")
    print(f"Consultas guardadas: {total_consultas()}\n")
    filas = resumen_reglas()
    if not filas:
        print("Todavía no hay diagnósticos guardados.")
    else:
        print(f"{'Regla':<6}{'Mostrados':>10}{'Acertó':>8}{'Falló':>7}{'No sé':>7}  Falla")
        for regla, falla, mostrados, ok, mal, ns in filas:
            print(f"{regla:<6}{mostrados:>10}{ok:>8}{mal:>7}{ns:>7}  {falla}")
