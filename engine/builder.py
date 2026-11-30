"""Constructor de máquinas (.mtm.json) para los generadores de δ.

Permite escribir una regla indicando solo las cintas que importan; las
demás quedan con comodín `*` (leer cualquier símbolo, no escribir) y
movimiento S. Así cada regla corresponde a una línea legible de δ.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from engine.mtm import WILDCARD
from spec.alphabet import BLANK

T1, T2, T3, T4, T5 = range(5)  # índices de cinta (0-based) para k = 5


class Builder:
    """Acumula estados y reglas de una máquina y produce el diccionario del Contrato 1."""

    def __init__(self, name: str, k: int = 5, description: str = ""):
        self.name = name
        self.k = k
        self.description = description
        self._states: dict[str, None] = {}  # conserva orden de inserción
        self.start: str | None = None
        self.accept: list[str] = []
        self.reject: list[str] = []
        self.rules: list[dict[str, Any]] = []
        self.meta: dict[str, Any] = {}

    # --------------------------------------------------------------- estados
    def state(self, s: str) -> str:
        self._states.setdefault(s, None)
        return s

    def set_start(self, s: str) -> str:
        self.start = self.state(s)
        return s

    def add_accept(self, s: str) -> str:
        if s not in self.accept:
            self.accept.append(self.state(s))
        return s

    def add_reject(self, s: str) -> str:
        if s not in self.reject:
            self.reject.append(self.state(s))
        return s

    # ---------------------------------------------------------------- reglas
    def rule(
        self,
        q: str,
        q2: str,
        read: Mapping[int, str] | None = None,
        write: Mapping[int, str] | None = None,
        move: Mapping[int, str] | None = None,
    ) -> None:
        """Agrega δ(q, read) = (q2, write, move); cintas no mencionadas: *, *, S."""
        r = [WILDCARD] * self.k
        w = [WILDCARD] * self.k
        m = ["S"] * self.k
        for i, s in (read or {}).items():
            r[i] = s
        for i, s in (write or {}).items():
            w[i] = s
        for i, d in (move or {}).items():
            m[i] = d
        self.state(q)
        self.state(q2)
        self.rules.append({"q": q, "read": r, "q2": q2, "write": w, "move": m})

    def walk(self, q_from: str, q_to: str, tape: int, n: int, direction: str, tag: str) -> None:
        """Mueve el cabezal de `tape` n celdas sin leer ni escribir (n ≥ 1).

        Crea los estados intermedios `{tag}_1 … {tag}_{n-1}`.
        """
        if n <= 0:
            raise ValueError("walk necesita n ≥ 1")
        prev = q_from
        for j in range(1, n):
            nxt = f"{tag}_{j}"
            self.rule(prev, nxt, move={tape: direction})
            prev = nxt
        self.rule(prev, q_to, move={tape: direction})

    def walk_tapes(self, q_from: str, q_to: str, moves: Mapping[int, str], n: int, tag: str) -> None:
        """Como walk, pero moviendo varias cintas a la vez (moves: cinta → L/R)."""
        if n <= 0:
            raise ValueError("walk_tapes necesita n ≥ 1")
        prev = q_from
        for j in range(1, n):
            nxt = f"{tag}_{j}"
            self.rule(prev, nxt, move=moves)
            prev = nxt
        self.rule(prev, q_to, move=moves)

    def scan(
        self,
        q: str,
        q_stop: str,
        tape: int,
        direction: str,
        stop: Iterable[str],
        alphabet: Iterable[str],
        stop_move: str = "S",
    ) -> None:
        """Mueve el cabezal mientras lea símbolos de `alphabet` que no estén en
        `stop`; al leer uno de `stop` pasa a q_stop (con movimiento stop_move)."""
        stop = set(stop)
        for s in sorted(set(alphabet) - stop):
            self.rule(q, q, read={tape: s}, move={tape: direction})
        for s in sorted(stop):
            self.rule(q, q_stop, read={tape: s}, move={tape: stop_move})

    # ------------------------------------------------------------- resultado
    def build(self) -> dict[str, Any]:
        if self.start is None:
            raise ValueError(f"{self.name}: falta el estado inicial")
        states = [self.start] + [s for s in self._states if s != self.start]
        d: dict[str, Any] = {
            "name": self.name,
            "k": self.k,
            "states": states,
            "start": self.start,
            "accept": list(self.accept),
            "reject": list(self.reject),
            "blank": BLANK,
        }
        if self.description:
            d["description"] = self.description
        if self.meta:
            d["meta"] = dict(self.meta)
        d["delta"] = list(self.rules)
        return d
