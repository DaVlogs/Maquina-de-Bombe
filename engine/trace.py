"""Trazas de ejecución (JSON Lines) y diagramas de estados (.dot / .svg)."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any, Sequence, TextIO

from engine.mtm import MTM, RunResult, WILDCARD
from spec.alphabet import BLANK


class TraceWriter:
    """Observador para MTM.run que escribe un paso por línea (JSON Lines).

    Cada línea: {"t": paso, "q": estado, "cintas": [{"c": contenido, "h": cabezal}, ...]}
    con `h` relativo al inicio de `c`. Se detiene tras `limit` pasos para no
    generar archivos gigantes (la ejecución sigue; solo deja de registrar).
    """

    def __init__(self, out: TextIO, limit: int = 20_000, radius: int | None = None):
        self.out = out
        self.limit = limit
        self.radius = radius
        self.written = 0

    def __call__(self, t: int, q: str, tapes: list[list[str]], heads: list[int], origin: list[int]) -> None:
        if self.written >= self.limit:
            return
        cintas = []
        for tape, h in zip(tapes, heads):
            if self.radius is None:
                lo, hi = 0, len(tape)
            else:
                lo, hi = max(0, h - self.radius), min(len(tape), h + self.radius + 1)
            cintas.append({"c": "".join(tape[lo:hi]), "h": h - lo})
        self.out.write(json.dumps({"t": t, "q": q, "cintas": cintas}, ensure_ascii=False) + "\n")
        self.written += 1


def run_with_trace(
    m: MTM,
    tapes: Sequence[str],
    path: str | Path,
    *,
    max_steps: int = 1_000_000,
    limit: int = 20_000,
    radius: int | None = None,
) -> RunResult:
    """Ejecuta registrando la traza en `path` y agrega una última línea con el resultado."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        tw = TraceWriter(f, limit=limit, radius=radius)
        r = m.run(tapes, max_steps=max_steps, observer=tw)
        f.write(
            json.dumps(
                {"fin": r.status, "q": r.state, "pasos": r.steps, "celdas": r.cells_visited()},
                ensure_ascii=False,
            )
            + "\n"
        )
    return r


def render_line(rec: dict[str, Any], names: Sequence[str] | None = None) -> str:
    """Texto legible de una línea de traza: estado y cada cinta con el cabezal entre []."""
    out = [f"paso {rec['t']:>8}  estado {rec['q']}"]
    for i, c in enumerate(rec["cintas"]):
        s, h = c["c"], c["h"]
        label = names[i] if names else f"T{i + 1}"
        cell = s[h] if h < len(s) else BLANK
        out.append(f"  {label}: {s[:h]}[{cell}]{s[h + 1:]}".rstrip(BLANK))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Diagramas
# ---------------------------------------------------------------------------


def _label(rule: dict[str, Any]) -> str:
    parts = []
    for i, (r, w, mv) in enumerate(zip(rule["read"], rule["write"], rule["move"])):
        if r == WILDCARD and w == WILDCARD and mv == "S":
            continue
        parts.append(f"{i + 1}:{r}/{w},{mv}")
    return " ".join(parts) or "*"


def to_dot(machine: dict[str, Any], max_labels_per_edge: int = 4) -> str:
    """Diagrama de estados. Las reglas entre el mismo par de estados se agrupan."""
    edges: dict[tuple[str, str], list[str]] = defaultdict(list)
    for t in machine["delta"]:
        edges[(t["q"], t["q2"])].append(_label(t))
    acc, rej = set(machine["accept"]), set(machine["reject"])
    lines = [
        f'digraph "{machine["name"]}" {{',
        "  rankdir=LR; node [shape=circle, fontsize=10]; edge [fontsize=8];",
        '  __start [shape=point]; __start -> "%s";' % machine["start"],
    ]
    for s in machine["states"]:
        shape = "doublecircle" if s in acc else ("octagon" if s in rej else "circle")
        lines.append(f'  "{s}" [shape={shape}];')
    for (a, b), labels in edges.items():
        shown = labels[:max_labels_per_edge]
        if len(labels) > max_labels_per_edge:
            shown.append(f"(+{len(labels) - max_labels_per_edge} reglas)")
        text = "\\n".join(shown).replace('"', '\\"')
        lines.append(f'  "{a}" -> "{b}" [label="{text}"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


def macro_dot(machine: dict[str, Any]) -> str:
    """Diagrama de bloques de una máquina compuesta (una caja por componente)."""
    comps = machine.get("meta", {}).get("components", [])
    lines = [
        f'digraph "{machine["name"]}_bloques" {{',
        "  rankdir=TB; node [shape=box, style=rounded, fontsize=10];",
    ]
    for c in comps:
        lines.append(
            f'  "{c["instance"]}" [label="{c["instance"]}\\n({c["machine"]}: '
            f'{c["states"]} estados, {c["rules"]} reglas)"];'
        )
    for a, b in zip(comps, comps[1:]):
        lines.append(f'  "{a["instance"]}" -> "{b["instance"]}";')
    lines.append("}")
    return "\n".join(lines) + "\n"


def write_diagram(dot_text: str, path_dot: str | Path) -> Path | None:
    """Escribe el .dot y, si Graphviz está instalado, genera el .svg al lado."""
    path_dot = Path(path_dot)
    path_dot.parent.mkdir(parents=True, exist_ok=True)
    path_dot.write_text(dot_text, encoding="utf-8")
    exe = shutil.which("dot")
    if exe is None:
        return None
    svg = path_dot.with_suffix(".svg")
    subprocess.run([exe, "-Tsvg", str(path_dot), "-o", str(svg)], check=True)
    return svg
