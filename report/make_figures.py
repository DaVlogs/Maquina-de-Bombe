"""Genera los diagramas del reporte desde las máquinas (Graphviz: .dot → .pdf y .svg).

Uso: python -m report.make_figures   (requiere el programa `dot` de Graphviz)
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from bombe import gen_bombe_mtm as gb
from engine.examples import ejemplo_wcw
from engine.trace import macro_dot, to_dot
from enigma import gen_enigma_mtm as ge

OUT = Path(__file__).resolve().parent / "figuras"

FLUJO = r"""digraph flujo {
  rankdir=TB; node [shape=box, style=rounded, fontsize=10, fontname="Helvetica"];
  edge [fontsize=9, fontname="Helvetica"];
  load [label="ctl_load\nT2 → T1, T2, T4"];
  init [label="bmb_init\nT3 ← ⊢ ; encabezado de T5"];
  prune [label="bmb_prune\nmáscara de poda en T5 (E(x) ≠ x)"];
  save [label="bmb_save\nS ← POS(T1) ; N ← N+1"];
  dec [label="bmb_decrypt\nmientras T2 lea letra: enc_letter\n(T1, T2 → T3)"];
  rest [label="bmb_restore\nPOS(T1) ← S"];
  crib [label="bmb_crib\ncomparar T3 con T4 en cada\nalineación con ✓ en la máscara"];
  rec [label="bmb_record\nT5 ← ✓ configuración # AL"];
  odo [label="bmb_odometer\nsiguiente configuración en T1"];
  fin [label="bmb_final\nT5 ← ✗"];
  acc [label="ctl_acc", shape=doublecircle];
  rej [label="ctl_rej", shape=octagon];
  load -> init -> prune -> save -> dec -> rest -> crib;
  crib -> rec [label="coincide"];
  crib -> odo [label="no coincide"];
  rec -> acc [label="modo normal"];
  rec -> odo [label="modo exhaustivo", style=dashed];
  odo -> save [label="hay siguiente"];
  odo -> fin [label="agotado"];
  fin -> rej;
  load -> rej [label="crib vacío", style=dotted];
}
"""


def render(name: str, dot_text: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{name}.dot"
    p.write_text(dot_text, encoding="utf-8")
    exe = shutil.which("dot")
    if exe is None:
        print("Graphviz no instalado: solo se escribió", p)
        return
    for fmt in ("pdf", "svg"):
        subprocess.run([exe, f"-T{fmt}", str(p), "-o", str(p.with_suffix("." + fmt))], check=True)
    print("figura", p.with_suffix(".pdf"))


def main() -> None:
    render("flujo_bombe", FLUJO)
    render("ctl_ejemplo_wcw", to_dot(ejemplo_wcw()))
    render("enc_reflect", to_dot(ge.enc_reflect(), max_labels_per_edge=3))
    render("bmb_crib", to_dot(gb.bmb_crib(), max_labels_per_edge=3))
    render("bmb_odometer", to_dot(gb.bmb_odometer(False), max_labels_per_edge=3))
    render("enc_letter_bloques", macro_dot(ge.enc_letter(True)))


if __name__ == "__main__":
    main()
