"""Ejecuta los casos de demostración con la Bombe-MTM completa y guarda las
métricas MEDIDAS en results/nivel_m.json (las usa el reporte).

Uso: python -m demo.run_cases [accept reject falso falso_exh]
Cada caso se verifica contra la búsqueda de referencia (T5 y T3 idénticos).
"""

from __future__ import annotations

import json
import platform
import sys
import time
from pathlib import Path

from bombe.bombe import expected_t5, load_machine, run_bombe_mtm, search_reference
from demo.casos import CASOS, CIFRADO, CLAVE_REAL, KAPPA0, TEXTO_CLARO

RESULTS = Path(__file__).resolve().parent.parent / "results"


def correr(nombre: str) -> dict:
    caso = CASOS[nombre]
    load_machine(caso.variante)  # carga fuera de la medición de tiempo
    t0 = time.perf_counter()
    ref = search_reference(KAPPA0, CIFRADO, caso.crib, exhaustive=caso.exhaustivo)
    t_ref = time.perf_counter() - t0
    r = run_bombe_mtm(KAPPA0, CIFRADO, caso.crib, variant=caso.variante)
    ok = r.t5 == expected_t5(ref) and r.t3 == "⊢" + ref.last_plain + "⊣"
    recs = r.parsed.get("records", [])
    out = {
        "caso": nombre,
        "descripcion": caso.descripcion,
        "crib": caso.crib,
        "maquina": caso.variante,
        "estado": r.status,
        "pasos": r.steps,
        "segundos": round(r.seconds, 2),
        "pasos_por_segundo": round(r.steps / r.seconds),
        "celdas_por_cinta": r.cells,
        "celdas_total": sum(r.cells),
        "configuraciones_probadas": r.parsed.get("N"),
        "pasos_por_configuracion": round(r.steps / max(1, r.parsed.get("N", 1))),
        "alineaciones_permitidas": r.parsed.get("mask", "").count("✓"),
        "alineaciones_totales": len(r.parsed.get("mask", "")),
        "registros": [{"t1": t1, "alineacion": al} for t1, al in recs],
        "clave_real_encontrada": bool(recs) and recs[0][0] == CLAVE_REAL.to_t1(),
        "t5": r.t5,
        "t3": r.t3,
        "coincide_con_referencia": ok,
        "segundos_referencia_python": round(t_ref, 2),
    }
    if caso.exhaustivo:
        verdaderas = sum(1 for t1, _ in recs if t1 == CLAVE_REAL.to_t1())
        out["falsos_positivos"] = len(recs) - verdaderas
    return out


def main(nombres: list[str]) -> None:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / "nivel_m.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data["_entorno"] = {
        "python": platform.python_version(),
        "implementacion": platform.python_implementation(),
        "sistema": platform.platform(),
        "mensaje_claro": TEXTO_CLARO,
        "cifrado": CIFRADO,
        "clave_real": CLAVE_REAL.to_t1(),
        "kappa0": KAPPA0.to_t1(),
    }
    for n in nombres:
        print(f"== {n}: {CASOS[n].descripcion}", flush=True)
        res = correr(n)
        data[n] = res
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"   {res['estado']}  pasos={res['pasos']:,}  t={res['segundos']} s  "
            f"N={res['configuraciones_probadas']}  T5={res['t5']}  ok={res['coincide_con_referencia']}",
            flush=True,
        )


if __name__ == "__main__":
    main(sys.argv[1:] or list(CASOS))
