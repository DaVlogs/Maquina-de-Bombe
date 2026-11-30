"""Conversión de una MTM de k cintas a una MT de UNA cinta (construcción con pistas).

Construcción (Sipser, Teorema 3.13; HMU, Teorema 8.9), versión con 2k pistas:
cada celda de la única cinta guarda una tupla (a₁, …, a_k, marcas), donde aᵢ
es el símbolo de la cinta i en esa posición y `marcas` indica qué cabezales
virtuales están ahí. La cinta empieza con ⊳ y termina con ⊲.

Un paso de la MTM se simula así:
  1. Barrido a la derecha desde ⊳ hasta ⊲ reuniendo en el estado los k
     símbolos marcados (el estado es (q, símbolos encontrados)).
  2. En ⊲ se aplica δ de la MTM.
  3. Barrido a la izquierda hasta ⊳ escribiendo los símbolos nuevos y moviendo
     las marcas (una marca que va a la derecha obliga a dar un paso a la
     derecha y volver; si cae sobre ⊲ se extiende la cinta; si una marca
     sale por la izquierda se desplaza todo el contenido una celda).
Cada transición de la máquina de una cinta lee una celda, la reescribe y se
mueve una celda: es una MT ordinaria. Su δ₁ se define de forma constructiva
(función `delta1`) y se evalúa bajo demanda, porque el alfabeto de cinta
Γ₁ = {⊳, ⊲, ␣} ∪ (Γᵏ × 2ᵏ) tiene 64⁵ · 2⁵ ≈ 3.4 × 10¹⁰ símbolos y no se puede
enumerar. Se registran las entradas de δ₁ realmente usadas.

Si la MTM hace t pasos usando a lo sumo s celdas por cinta, cada paso
simulado cuesta O(s) ≤ O(t) pasos de una cinta: en total O(t²).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

from engine.mtm import MTM, WILDCARD

LEFT, RIGHT, BLANK1 = "⊳", "⊲", "␣"
_STEP = {"L": -1, "R": 1, "S": 0}


@dataclass
class SingleResult:
    status: str
    state: str  # estado final de la MTM simulada
    steps: int  # pasos de la MT de una cinta
    simulated_steps: int  # pasos de la MTM simulados
    tapes: list[str]  # contenido decodificado de las k pistas
    cells: int  # celdas usadas de la única cinta
    delta1_used: int  # entradas distintas de δ₁ que se usaron
    max_span: int = 0


class SingleTapeTM:
    """MT de una cinta que simula una MTM determinista de k cintas."""

    def __init__(self, mtm: MTM):
        self.m = mtm
        self.k = mtm.k
        self.blank = mtm.blank
        self.halting = {s: "accept" for s in mtm.accept} | {s: "reject" for s in mtm.reject}
        # δ de la MTM con comodines resuelto por búsqueda (igual que el motor)
        self._rules: dict[str, list[tuple[tuple[str, ...], Any]]] = {}
        for r in mtm.rules:
            self._rules.setdefault(r.q, []).append((r.read, r))

    def _delta_k(self, q: str, syms: tuple[str, ...]):
        for read, r in self._rules.get(q, ()):
            if all(a == WILDCARD or a == s for a, s in zip(read, syms)):
                return r
        return None

    # ------------------------------------------------------------- δ₁
    def delta1(self, state: tuple, sym: Any) -> tuple[tuple, Any, int]:
        """δ₁(estado, símbolo) = (estado', símbolo', movimiento ∈ {−1, +1})."""
        k = self.k
        kind = state[0]
        if kind == "scan":  # reunir símbolos marcados
            _, q, col = state
            if sym == LEFT:
                return ("scan", q, col), sym, +1
            if sym == RIGHT:
                r = self._delta_k(q, col)
                if r is None:
                    return ("halt", "reject", q), sym, -1
                return ("apply", r.q2, r.write, r.move, 0, 0), sym, -1
            syms, marks = sym
            if marks:
                col = tuple(syms[i] if marks >> i & 1 else col[i] for i in range(k))
            return ("scan", q, col), sym, +1
        if kind == "apply":  # escribir y mover marcas, hacia la izquierda
            _, q2, write, move, done, pend = state
            if sym == LEFT:
                if pend:  # una marca salió por la izquierda: desplazar todo
                    new = (tuple([self.blank] * k), pend)
                    return ("shift", q2, new), sym, +1
                return ("start", q2), sym, +1
            syms, marks = sym
            syms = list(syms)
            marks |= pend
            new_pend = 0
            right = 0
            for i in range(k):
                bit = 1 << i
                if sym[1] & bit and not done & bit:
                    if write[i] != WILDCARD:
                        syms[i] = write[i]
                    done |= bit
                    if move[i] == "L":
                        marks &= ~bit
                        new_pend |= bit
                    elif move[i] == "R":
                        marks &= ~bit
                        right |= bit
            cell = (tuple(syms), marks)
            if right:
                return ("toright", q2, write, move, done, new_pend, right), cell, +1
            return ("apply", q2, write, move, done, new_pend), cell, -1
        if kind == "toright":  # colocar marcas en la celda de la derecha
            _, q2, write, move, done, pend, right = state
            if sym == RIGHT:  # extender la cinta
                cell = (tuple([self.blank] * k), right)
                return ("extend", q2, write, move, done, pend), cell, +1
            syms, marks = sym
            return ("back", q2, write, move, done, pend), (syms, marks | right), -1
        if kind == "extend":
            _, q2, write, move, done, pend = state
            return ("back2", q2, write, move, done, pend), RIGHT, -1
        if kind == "back2":
            return ("back",) + state[1:], sym, -1
        if kind == "back":  # pasar sobre la celda ya procesada
            return ("apply",) + state[1:], sym, -1
        if kind == "shift":  # desplazar el contenido una celda a la derecha
            _, q2, carry = state
            if sym == RIGHT:
                return ("shiftend", q2), carry, +1
            return ("shift", q2, sym), carry, +1
        if kind == "shiftend":
            return ("rewind", state[1]), RIGHT, -1
        if kind == "rewind":
            if sym == LEFT:
                return ("start", state[1]), sym, +1
            return state, sym, -1
        raise ValueError(f"estado desconocido {state}")

    # ------------------------------------------------------------- ejecución
    def encode(self, tapes: Sequence[str], heads: Sequence[int] | None = None) -> list:
        k = self.k
        heads = list(heads) if heads is not None else [0] * k
        width = max([len(t) for t in tapes] + [h + 1 for h in heads] + [1])
        cells = [LEFT]
        for p in range(width):
            syms = tuple(tapes[i][p] if p < len(tapes[i]) else self.blank for i in range(k))
            marks = sum(1 << i for i in range(k) if heads[i] == p)
            cells.append((syms, marks))
        cells.append(RIGHT)
        return cells

    def decode(self, cells: list) -> list[str]:
        body = [c for c in cells if isinstance(c, tuple)]
        return ["".join(c[0][i] for c in body).strip(self.blank) for i in range(self.k)]

    def run(self, tapes: Sequence[str], heads: Sequence[int] | None = None, *, max_steps: int = 10**9) -> SingleResult:
        cells = self.encode(tapes, heads)
        pos = 0
        state: tuple = ("start", self.m.start)
        steps = simulated = 0
        used: set = set()
        while steps < max_steps:
            if state[0] == "start":  # inicio de un paso simulado (en ⊳ + 1)
                q = state[1]
                if q in self.halting:
                    return SingleResult(self.halting[q], q, steps, simulated, self.decode(cells),
                                        len(cells), len(used))
                state = ("scan", q, tuple([None] * self.k))
                simulated += 1
            if state[0] == "halt":
                return SingleResult(state[1], state[2], steps, simulated - 1, self.decode(cells),
                                    len(cells), len(used))
            sym = cells[pos] if pos < len(cells) else BLANK1
            key = (state, sym)
            state2, sym2, mv = self.delta1(state, sym)
            used.add(key)
            if pos == len(cells):
                cells.append(sym2)
            else:
                cells[pos] = sym2
            pos += mv
            state = state2
            steps += 1
        return SingleResult("timeout", "", steps, simulated, self.decode(cells), len(cells), len(used))


def compare(mtm: MTM, tapes: Sequence[str]) -> dict[str, Any]:
    """Ejecuta la MTM y su simulación de una cinta y compara resultados y pasos."""
    rk = mtm.run(tapes)
    r1 = SingleTapeTM(mtm).run(tapes)
    same = r1.status == rk.status and r1.tapes == [rk.tape(i) for i in range(mtm.k)]
    return {
        "igual": same,
        "estado": rk.status,
        "pasos_k": rk.steps,
        "pasos_1": r1.steps,
        "pasos_simulados": r1.simulated_steps,
        "celdas_1": r1.cells,
        "factor": r1.steps / max(1, rk.steps),
        "delta1_usadas": r1.delta1_used,
    }
