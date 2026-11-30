"""MTM de ejemplo que demuestran el motor (Etapa 2).

1. ctl_ejemplo_wcw: decide L = { w#w : w ∈ {A..Z}* } con dos de sus cinco
   cintas, en tiempo lineal (en una sola cinta este lenguaje necesita Ω(n²)
   pasos, lo que ilustra la ventaja de las cintas múltiples).
2. ctl_ejemplo_bucle: nunca se detiene (para probar max_steps).

Ejecutar: python -m engine.examples   → escribe engine/examples/*.mtm.json
"""

from __future__ import annotations

from pathlib import Path

from engine.builder import T1, T2, Builder
from engine.mtm import save_machine
from spec.alphabet import BLANK, LEFT_END, UPPER

OUT = Path(__file__).resolve().parent / "examples"


def ejemplo_wcw() -> dict:
    b = Builder(
        "ctl_ejemplo_wcw",
        description="Decide { w#w : w ∈ {A..Z}* }: copia w a T2, regresa T2 y compara.",
    )
    ini, copia, rew, cmp_ = "ctl_wcw_ini", "ctl_wcw_copia", "ctl_wcw_rew", "ctl_wcw_cmp"
    b.set_start(ini)
    acc, rej = b.add_accept("ctl_acc"), b.add_reject("ctl_rej")
    # Marca el inicio de T2.
    b.rule(ini, copia, write={T2: LEFT_END}, move={T2: "R"})
    for x in UPPER:  # copia w a T2
        b.rule(copia, copia, read={T1: x}, write={T2: x}, move={T1: "R", T2: "R"})
    b.rule(copia, rew, read={T1: "#"}, move={T1: "R", T2: "L"})
    b.rule(copia, rej, read={T1: BLANK})  # falta el separador: rechazo explícito
    # Regresa T2 hasta ⊢ (T1 no se mueve; su símbolo es comodín).
    b.scan(rew, cmp_, T2, "L", stop=[LEFT_END], alphabet=UPPER + (LEFT_END,), stop_move="R")
    for x in UPPER:  # compara la segunda mitad con la copia
        b.rule(cmp_, cmp_, read={T1: x, T2: x}, move={T1: "R", T2: "R"})
    b.rule(cmp_, acc, read={T1: BLANK, T2: BLANK})
    return b.build()


def ejemplo_bucle() -> dict:
    b = Builder("ctl_ejemplo_bucle", description="Se mueve a la derecha para siempre.")
    q = b.set_start("ctl_bucle")
    b.add_accept("ctl_acc")
    b.rule(q, q, move={T1: "R"})
    return b.build()


def main() -> None:
    for m in (ejemplo_wcw(), ejemplo_bucle()):
        save_machine(m, OUT / f"{m['name']}.mtm.json")
        print("escrita", OUT / f"{m['name']}.mtm.json")


if __name__ == "__main__":
    main()
