"""Análisis de eficiencia (D6): todas las cifras se MIDEN aquí y se guardan en
results/eficiencia.json; el reporte las lee de ese archivo.

Uso: python -m bombe.eficiencia
Requiere results/nivel_m.json (python -m demo.run_cases) para la co-simulación F ↔ M.
"""

from __future__ import annotations

import json
import platform
import random
import statistics
import time
from pathlib import Path

from bombe import gen_bombe_mtm as gb
from bombe.bombe import load_machine, parse_t5, search_reference
from bombe.diagonal_board import run_bombe
from bombe.fast import search_fast
from bombe.menu import build_menu
from demo.casos import CASOS, CIFRADO, CLAVE_REAL, KAPPA0, TEXTO_CLARO
from engine.mtm import MTM
from engine.multi2single import compare
from engine.examples import ejemplo_bucle, ejemplo_wcw
from enigma import gen_enigma_mtm as ge
from enigma.enigma_ref import EnigmaConfig, encrypt
from spec.alphabet import UPPER

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def medir_tamanos() -> list[dict]:
    filas = []
    for m in ge.all_machines():
        s = MTM(m).size()
        filas.append({"maquina": m["name"], **s})
    for nombre in ("bombe_main", "bombe_main_exh", "bombe_main_ord"):
        s = load_machine(nombre).size()
        filas.append({"maquina": nombre, **s})
    return filas


def medir_pasos_subrutinas() -> dict:
    rng = random.Random(1)
    out = {}
    specs = {
        "enc_shift_fwd_r": ge.enc_shift(2, 1),
        "enc_perm_fwd_r": ge.enc_perm(2, False),
        "enc_rotor_fwd_r (compuesto)": ge.enc_rotor(2, False),
        "enc_rotorfus_fwd_r (un barrido)": ge.enc_rotor_fused(2, False),
        "enc_reflect": ge.enc_reflect(),
        "enc_step": ge.enc_step(),
    }
    for nombre, mdict in specs.items():
        m = MTM(mdict)
        pasos = []
        for _ in range(300):
            cfg = EnigmaConfig("".join(rng.sample("12345", 3)), rng.choice("BC"),
                               "".join(rng.choices(UPPER, k=3)), "".join(rng.choices(UPPER, k=3)))
            pasos.append(m.run([cfg.to_t1(), "A", rng.choice(UPPER), "", ""]).steps)
        out[nombre] = {"min": min(pasos), "media": round(statistics.mean(pasos), 1), "max": max(pasos)}
    for cables in (0, 5, 10):
        for fused in (True, False):
            m = MTM(ge.enc_letter(fused))
            pasos = []
            for _ in range(300):
                letras = list(UPPER)
                rng.shuffle(letras)
                cfg = EnigmaConfig("".join(rng.sample("12345", 3)), "B", "".join(rng.choices(UPPER, k=3)),
                                   "AAA", tuple((letras[2 * i], letras[2 * i + 1]) for i in range(cables)))
                pasos.append(m.run([cfg.to_t1(), rng.choice(UPPER), "_", "", ""]).steps)
            clave = f"enc_letter {'un barrido' if fused else 'compuesto'}, {cables} cables"
            out[clave] = {"min": min(pasos), "media": round(statistics.mean(pasos), 1), "max": max(pasos)}
        m = MTM(ge.enc_plug())
        pasos = []
        for _ in range(300):
            letras = list(UPPER)
            rng.shuffle(letras)
            cfg = EnigmaConfig("123", "B", plugboard=tuple((letras[2 * i], letras[2 * i + 1]) for i in range(cables)))
            pasos.append(m.run([cfg.to_t1(), "A", rng.choice(UPPER), "", ""]).steps)
        out[f"enc_plug, {cables} cables"] = {"min": min(pasos), "media": round(statistics.mean(pasos), 1), "max": max(pasos)}
    return out


def medir_velocidad() -> dict:
    m = MTM(ejemplo_bucle())
    t = time.perf_counter()
    r = m.run(["", "", "", "", ""], max_steps=3_000_000)
    dt = time.perf_counter() - t
    return {"pasos": r.steps, "segundos": round(dt, 3), "pasos_por_segundo": round(r.steps / dt)}


def medir_nivel_f(nivel_m: dict) -> dict:
    out: dict = {"cosimulacion_F_vs_M": []}
    # (1) co-simulación: el motor acelerado reproduce cada corrida medida de la MTM
    for nombre, caso in CASOS.items():
        if nombre not in nivel_m:
            continue
        t = time.perf_counter()
        f = search_fast(KAPPA0, CIFRADO, caso.crib, exhaustive=caso.exhaustivo)
        dt = time.perf_counter() - t
        mt = nivel_m[nombre]
        regs = [(r["t1"], r["alineacion"]) for r in mt["registros"]]
        out["cosimulacion_F_vs_M"].append({
            "caso": nombre,
            "igual": f.status == mt["estado"] and f.tried == mt["configuraciones_probadas"] and f.records == regs,
            "segundos_F": round(dt, 3),
            "segundos_MTM": mt["segundos"],
            "aceleracion": round(mt["segundos"] / dt) if dt else None,
        })
    # (2) nivel F completo: 60 órdenes × 17,576 posiciones (orden desconocido)
    cfg0 = EnigmaConfig("123", KAPPA0.reflector, "AAA", KAPPA0.rings, KAPPA0.plugboard)
    for nombre, crib, exh in (("accept", "WETTERBERICHT", False), ("reject", "KEINEBESONDERENEREIGNISSE", False)):
        t = time.perf_counter()
        f = search_fast(cfg0, CIFRADO, crib, orders=True, exhaustive=exh)
        dt = time.perf_counter() - t
        out[f"F_{nombre}"] = {
            "crib": crib, "estado": f.status, "configuraciones_probadas": f.tried,
            "segundos": round(dt, 2), "registros": f.records,
        }
    # (3) falsos positivos medidos en todo el espacio F, contra la estimación
    filas = []
    total = 60 * 26**3
    for m in range(1, 9):
        crib = TEXTO_CLARO[3 : 3 + m]  # prefijos de WETTERBERICHT
        t = time.perf_counter()
        f = search_fast(cfg0, CIFRADO, crib, orders=True, exhaustive=True)
        dt = time.perf_counter() - t
        L = sum(f.mask)
        verdaderas = sum(1 for t1, _ in f.records if t1 == CLAVE_REAL.to_t1())
        p = 1 - (1 - 25.0 ** (-m)) ** L  # P(alguna alineación permitida coincide)
        filas.append({
            "m": m, "crib": crib, "alineaciones_permitidas": L,
            "coincidencias": len(f.records), "verdaderas": verdaderas,
            "falsos_positivos": len(f.records) - verdaderas,
            "estimacion_falsos": round(total * p, 2),
            "estimacion_workpath_26": round(total * L / 26.0**m, 2),
            "segundos": round(dt, 2),
        })
    out["falsos_positivos_F"] = filas
    return out


def medir_bombe_real() -> list[dict]:
    plugs = tuple(tuple(p) for p in "AV BS CG DL FU HZ IN KM OW RX".split())
    clave = EnigmaConfig("253", "B", "QEV", "BUL", plugs)
    claro = "WETTERBERICHTFUERDIEDEUTSCHEBUCHTXKEINEBESONDERENEREIGNISSE"
    c = encrypt(claro, clave)
    filas = []
    for m in (13, 20, 26, 33):
        crib = claro[:m]
        menu = build_menu(c, crib, 0)
        r = run_bombe(clave, c, crib, menu, true_key=clave)
        verdadera = next((s for s in r.stops if s.true_stop), None)
        filas.append({
            "longitud_crib": m, "aristas": len(menu.edges), "letras": len(menu.letters),
            "componentes": menu.components, "ciclos": menu.cycles, "letra_prueba": menu.test_letter,
            "posiciones_probadas": r.positions_tested, "paradas": len(r.stops),
            "paradas_verdaderas": sum(s.true_stop for s in r.stops), "paradas_falsas": r.false_stops,
            "segundos": round(r.seconds, 2),
            "clavijas_deducidas_parada_verdadera": verdadera.steckers if verdadera else None,
        })
    return filas


def medir_multi2single() -> list[dict]:
    filas = []
    wcw = MTM(ejemplo_wcw())
    for n in (1, 2, 4, 8, 16, 32, 64):
        w = "".join(random.Random(n).choices(UPPER, k=n))
        filas.append({"maquina": "ctl_ejemplo_wcw", "n": 2 * n + 1, **compare(wcw, [f"{w}#{w}", "", "", "", ""])})
    dec = MTM(gb.bmb_decrypt(True))
    cfg = EnigmaConfig("123", "B", "AAA", "AAA")
    for n in (1, 2, 4, 8, 16):
        filas.append({"maquina": "bmb_decrypt", "n": n,
                      **compare(dec, [cfg.to_t1(), "⊢" + "A" * n + "⊣", "⊢", "", ""])})
    for f in filas:
        f["factor"] = round(f["factor"], 2)
    return filas


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    nivel_m = json.loads((RESULTS / "nivel_m.json").read_text(encoding="utf-8"))
    data = {"entorno": {"python": platform.python_version(), "sistema": platform.platform()}}
    for clave, fn in (
        ("velocidad_motor", medir_velocidad),
        ("tamanos", medir_tamanos),
        ("pasos_subrutinas", medir_pasos_subrutinas),
        ("nivel_f", lambda: medir_nivel_f(nivel_m)),
        ("bombe_real", medir_bombe_real),
        ("multi2single", medir_multi2single),
    ):
        t = time.perf_counter()
        data[clave] = fn()
        print(f"{clave}: {time.perf_counter() - t:.1f} s", flush=True)
        (RESULTS / "eficiencia.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("escrito", RESULTS / "eficiencia.json")


if __name__ == "__main__":
    main()
