"""CLI de demostración de la Bombe-MTM.

  python -m demo.cli caso accept          # corre un caso y muestra T1..T5 en vivo
  python -m demo.cli caso reject --cada 5000000
  python -m demo.cli traza accept         # traza JSON Lines de los primeros pasos
  python -m demo.cli rapido WETTERBERICHT # nivel F (motor acelerado, 60 órdenes)
  python -m demo.cli bombe                # modo Bombe real (menú + tablero diagonal)
  python -m demo.cli info                 # tamaños de las máquinas

Los casos usan el mensaje de demo/casos.py (nivel M: posiciones desconocidas).
"""

from __future__ import annotations

import argparse
import io
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOMBRES = [
    "T1 configuración",
    "T2 cifrado     ",
    "T3 descifrado  ",
    "T4 crib        ",
    "T5 registro    ",
]


def _utf8() -> None:
    """La consola de Windows usa cp1252 por omisión: forzar UTF-8 para ⊢ ⊣ ✓ ✗."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _ventana(tape: list[str], h: int, radio: int) -> str:
    izq = "".join(tape[max(0, h - radio) : h])
    der = "".join(tape[h + 1 : h + 1 + radio])
    return f"{izq}[{tape[h]}]{der}".replace("_", "·")


def cmd_caso(args) -> None:
    from bombe.bombe import expected_t5, from_base26, run_bombe_mtm, search_reference
    from demo.casos import CASOS, CIFRADO, CLAVE_REAL, KAPPA0, TEXTO_CLARO

    caso = CASOS[args.caso]
    print(f"Caso '{caso.nombre}': {caso.descripcion}")
    print(f"  cifrado interceptado (T2): {CIFRADO}")
    print(f"  crib (T4): {caso.crib}")
    print(f"  κ0 (T1 inicial): {KAPPA0.to_t1()}   espacio: 17,576 posiciones")
    print(f"  máquina: {caso.variante}   (cargando…)")
    from bombe.bombe import load_machine

    load_machine(caso.variante)
    t0 = time.perf_counter()

    def ver(t, q, tapes, heads, origin):
        t5 = "".join(tapes[4])
        n = from_base26(t5[1:6]) if len(t5) > 6 and t5[0] == "⊢" else 0
        dt = time.perf_counter() - t0
        print(f"\n── paso {t:>12,}  ({dt:6.1f} s)  configuración #{n:,}  estado {q[:60]}")
        for i in range(5):
            print(f"   {NOMBRES[i]} {_ventana(tapes[i], heads[i], args.radio)}")

    r = run_bombe_mtm(
        KAPPA0, CIFRADO, caso.crib, variant=caso.variante, observer=ver, every=args.cada
    )
    print("\n══ RESULTADO ══")
    print(f"  estado final: {'ACEPTA' if r.status == 'accept' else 'RECHAZA'}")
    print(f"  pasos T_M: {r.steps:,}   tiempo: {r.seconds:.1f} s   celdas por cinta S_M: {r.cells}")
    print(f"  T5: {r.t5}")
    recs = r.parsed.get("records", [])
    print(f"  configuraciones probadas: {r.parsed.get('N'):,}")
    for t1, al in recs[:10]:
        marca = "CLAVE REAL" if t1 == CLAVE_REAL.to_t1() else "falso positivo"
        print(f"  ✓ {t1}  alineación {al}  ({marca})")
    if len(recs) > 10:
        print(f"  … {len(recs) - 10} registros más")
    if r.status == "accept" and not caso.exhaustivo:
        print(f"  T3 (descifrado con esa clave): {r.t3}")
        print(f"  texto claro real:               ⊢{TEXTO_CLARO}⊣")
    ok = r.t5 == expected_t5(
        search_reference(KAPPA0, CIFRADO, caso.crib, exhaustive=caso.exhaustivo)
    )
    print(f"  coincide con la búsqueda de referencia en Python: {'sí' if ok else 'NO'}")


def cmd_traza(args) -> None:
    from bombe.bombe import encode_input, load_machine
    from demo.casos import CASOS, CIFRADO, KAPPA0
    from engine.trace import render_line, run_with_trace

    caso = CASOS[args.caso]
    out = ROOT / "results" / "trazas" / f"{args.caso}.jsonl"
    m = load_machine(caso.variante)
    x = encode_input(KAPPA0, CIFRADO, caso.crib)
    r = run_with_trace(m, ["", x, "", "", ""], out, max_steps=args.pasos, limit=args.pasos)
    print(f"traza de los primeros {r.steps:,} pasos en {out}")
    import json

    with open(out, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i >= args.mostrar:
                break
            print(render_line(json.loads(line), NOMBRES))


def cmd_rapido(args) -> None:
    from bombe.fast import search_fast
    from demo.casos import CIFRADO, CLAVE_REAL, KAPPA0
    from enigma.enigma_ref import EnigmaConfig

    cfg0 = EnigmaConfig("123", KAPPA0.reflector, "AAA", KAPPA0.rings, KAPPA0.plugboard)
    t = time.perf_counter()
    r = search_fast(cfg0, CIFRADO, args.crib, orders=True, exhaustive=args.exhaustivo)
    dt = time.perf_counter() - t
    print(
        f"nivel F (60 órdenes × 17,576 posiciones), crib {args.crib}: {r.status}, "
        f"{r.tried:,} configuraciones en {dt:.2f} s"
    )
    for t1, al in r.records[:10]:
        print(f"  ✓ {t1} alineación {al} {'(clave real)' if t1 == CLAVE_REAL.to_t1() else ''}")
    if len(r.records) > 10:
        print(f"  … {len(r.records)} coincidencias en total")


def cmd_bombe(args) -> None:
    from bombe.diagonal_board import run_bombe
    from bombe.menu import build_menu
    from enigma.enigma_ref import EnigmaConfig, encrypt

    plugs = tuple(tuple(p) for p in ["AV", "BS", "CG", "DL", "FU", "HZ", "IN", "KM", "OW", "RX"])
    clave = EnigmaConfig("253", "B", "QEV", "BUL", plugs)
    claro = "WETTERBERICHTFUERDIEDEUTSCHEBUCHTXKEINEBESONDERENEREIGNISSE"
    c = encrypt(claro, clave)
    crib = claro[: args.largo]
    print(
        f"Plugboard DESCONOCIDO (10 cables). Orden II-V-III, anillos BUL conocidos.\ncifrado: {c}\ncrib: {crib}"
    )
    menu = build_menu(c, crib, 0)
    print(menu.describe())
    r = run_bombe(clave, c, crib, menu, true_key=clave)
    print(
        f"{r.positions_tested:,} posiciones en {r.seconds:.1f} s; paradas: {len(r.stops)} "
        f"(verdaderas {sum(s.true_stop for s in r.stops)}, falsas {r.false_stops})"
    )
    for s in r.stops[:8]:
        pares = sorted({tuple(sorted(p)) for p in s.steckers.items() if p[0] != p[1]})
        print(
            f"  parada {s.position}  {'VERDADERA' if s.true_stop else 'falsa'}  clavijas: "
            + " ".join(a + b for a, b in pares)
        )


def cmd_info(args) -> None:
    from bombe.bombe import load_machine

    for v in ("bombe_main", "bombe_main_exh", "bombe_main_ord"):
        s = load_machine(v).size()
        print(f"{v:<18} |Q| = {s['states']:,}   reglas = {s['rules']:,}   |δ| = {s['delta']:,}")


def main(argv=None) -> None:
    _utf8()
    p = argparse.ArgumentParser(description="Demostración de la Bombe-MTM")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("caso", help="corre un caso con la MTM completa")
    a.add_argument("caso", choices=["accept", "reject", "falso", "falso_exh"])
    a.add_argument("--cada", type=int, default=10_000_000, help="mostrar las cintas cada N pasos")
    a.add_argument("--radio", type=int, default=18)
    a.set_defaults(fn=cmd_caso)
    a = sub.add_parser("traza", help="traza JSON Lines de los primeros pasos")
    a.add_argument("caso", choices=["accept", "reject", "falso", "falso_exh"])
    a.add_argument("--pasos", type=int, default=20_000)
    a.add_argument("--mostrar", type=int, default=12)
    a.set_defaults(fn=cmd_traza)
    a = sub.add_parser("rapido", help="nivel F con el motor acelerado")
    a.add_argument("crib", nargs="?", default="WETTERBERICHT")
    a.add_argument("--exhaustivo", action="store_true")
    a.set_defaults(fn=cmd_rapido)
    a = sub.add_parser("bombe", help="modo Bombe real")
    a.add_argument("--largo", type=int, default=33)
    a.set_defaults(fn=cmd_bombe)
    a = sub.add_parser("info", help="tamaños de las máquinas")
    a.set_defaults(fn=cmd_info)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
