"""Motor de Máquinas de Turing Multicinta (MTM) deterministas.

Implementa la definición formal del reporte (sección 2):

    M = (Q, Σ, Γ, δ, q0, A, R),  δ : Q × Γ^k → Q × Γ^k × {L, R, S}^k  (parcial)

- k cintas infinitas hacia ambos lados (se extienden con blancos al moverse).
- δ determinista y parcial: una transición ausente es rechazo implícito.
- Reglas con comodín `*` (abreviatura formal de un conjunto de transiciones;
  ver spec/encoding.md §6). El determinismo se verifica de forma exacta.
- Métricas: pasos T_M y celdas visitadas S_M (por cinta y en total).

Uso típico:

    m = MTM.load("bombe/bombe_main.mtm.json")
    r = m.run(["", "123#B#AAA#AAA##QWE#WE", "", "", ""], max_steps=10**8)
    r.status, r.steps, r.tape(2)
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from spec.alphabet import BLANK, GAMMA, MOVES, STATE_PREFIXES

WILDCARD = "*"
_DELTA = {"L": -1, "R": 1, "S": 0}
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "spec" / "mtm_schema.json"
# Mismo patrón que spec/mtm_schema.json ($defs.state): prefijo + [A-Za-z0-9_]
STATE_RE = re.compile("^(" + "|".join(STATE_PREFIXES) + ")[A-Za-z0-9_]+$")


class MTMError(ValueError):
    """Máquina mal formada (estados, símbolos, longitudes o no determinismo)."""


@dataclass(frozen=True)
class Rule:
    """Una línea de δ (posiblemente con comodines)."""

    q: str
    read: tuple[str, ...]
    q2: str
    write: tuple[str, ...]
    move: tuple[str, ...]

    def to_json(self) -> dict[str, Any]:
        return {
            "q": self.q,
            "read": list(self.read),
            "q2": self.q2,
            "write": list(self.write),
            "move": list(self.move),
        }


@dataclass
class RunResult:
    """Resultado de una ejecución."""

    status: str  # "accept" | "reject" | "timeout"
    state: str  # estado final
    steps: int  # T_M: transiciones ejecutadas
    tapes: list[list[str]]  # contenido final (listas de símbolos)
    heads: list[int]  # posición de cada cabezal (índice en la lista)
    origin: list[int]  # índice en la lista de la celda 0 original
    visited: list[tuple[int, int]]  # (mín, máx) de celdas visitadas, coordenadas absolutas
    reason: str = ""  # explicación del rechazo/paro

    @property
    def accepted(self) -> bool:
        return self.status == "accept"

    def cells_visited(self) -> list[int]:
        """S_M por cinta. Los cabezales se mueven de a una celda, así que las
        celdas visitadas forman un intervalo [mín, máx]."""
        return [hi - lo + 1 for lo, hi in self.visited]

    def tape(self, i: int, strip: bool = True) -> str:
        """Contenido de la cinta i como texto (sin blancos en los extremos)."""
        text = "".join(self.tapes[i])
        return text.strip(BLANK) if strip else text

    def head_abs(self, i: int) -> int:
        """Posición absoluta del cabezal i (celda 0 = inicio de la entrada)."""
        return self.heads[i] - self.origin[i]

    def window(self, i: int, radius: int = 12) -> str:
        """Vista de la cinta i alrededor del cabezal, con el cabezal entre []."""
        t, h = self.tapes[i], self.heads[i]
        left = "".join(t[max(0, h - radius) : h])
        right = "".join(t[h + 1 : h + 1 + radius])
        return f"{left}[{t[h]}]{right}"


class MTM:
    """Máquina de Turing multicinta determinista, cargada desde el Contrato 1."""

    def __init__(self, data: dict[str, Any], *, validate: bool = True, schema: bool = False):
        self.name: str = data["name"]
        self.k: int = int(data["k"])
        self.states: list[str] = list(data["states"])
        self.start: str = data["start"]
        self.accept: list[str] = list(data["accept"])
        self.reject: list[str] = list(data["reject"])
        self.blank: str = data.get("blank", BLANK)
        self.description: str = data.get("description", "")
        self.meta: dict[str, Any] = dict(data.get("meta", {}))
        self.rules: list[Rule] = [
            Rule(t["q"], tuple(t["read"]), t["q2"], tuple(t["write"]), tuple(t["move"]))
            for t in data["delta"]
        ]
        if schema:
            validate_schema(data)
        if validate:
            self.validate()
        self._compiled = False

    # ------------------------------------------------------------------ E/S
    @classmethod
    def load(cls, path: str | Path, **kwargs: Any) -> "MTM":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f), **kwargs)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "name": self.name,
            "k": self.k,
            "states": self.states,
            "start": self.start,
            "accept": self.accept,
            "reject": self.reject,
            "blank": self.blank,
        }
        if self.description:
            d["description"] = self.description
        if self.meta:
            d["meta"] = self.meta
        d["delta"] = [r.to_json() for r in self.rules]
        return d

    def save(self, path: str | Path) -> None:
        save_machine(self.to_dict(), path)

    # ------------------------------------------------------------ validación
    def validate(self) -> None:
        """Verifica estados, símbolos, longitudes y determinismo (exacto)."""
        k = self.k
        states = set(self.states)
        if len(states) != len(self.states):
            raise MTMError(f"{self.name}: estados repetidos")
        for s in self.states:
            if not STATE_RE.match(s):
                raise MTMError(f"{self.name}: estado sin prefijo válido o con caracteres no permitidos: {s}")
        for s in [self.start, *self.accept, *self.reject]:
            if s not in states:
                raise MTMError(f"{self.name}: estado no declarado: {s}")
        if set(self.accept) & set(self.reject):
            raise MTMError(f"{self.name}: un estado no puede aceptar y rechazar")
        halting = set(self.accept) | set(self.reject)
        allowed = GAMMA | {WILDCARD}
        for n, r in enumerate(self.rules):
            where = f"{self.name}, regla {n} ({r.q})"
            if r.q not in states or r.q2 not in states:
                raise MTMError(f"{where}: estado no declarado")
            if r.q in halting:
                raise MTMError(f"{where}: un estado de paro no puede tener transiciones")
            if not (len(r.read) == len(r.write) == len(r.move) == k):
                raise MTMError(f"{where}: read/write/move deben tener longitud k={k}")
            bad = (set(r.read) | set(r.write)) - allowed
            if bad:
                raise MTMError(f"{where}: símbolos fuera de Γ: {sorted(bad)}")
            if any(m not in MOVES for m in r.move):
                raise MTMError(f"{where}: movimiento inválido {r.move}")
        self._check_determinism()

    def _check_determinism(self) -> None:
        """Dos reglas del mismo estado chocan si coinciden en todas las cintas
        donde ambas fijan símbolo. Se agrupa por máscara de cintas fijadas."""
        by_state: dict[str, dict[tuple[int, ...], dict[tuple[str, ...], Rule]]] = defaultdict(dict)
        for r in self.rules:
            mask = tuple(i for i, s in enumerate(r.read) if s != WILDCARD)
            key = tuple(r.read[i] for i in mask)
            group = by_state[r.q].setdefault(mask, {})
            if key in group:
                raise MTMError(f"{self.name}: no determinista en {r.q} leyendo {r.read}")
            group[key] = r
        for q, groups in by_state.items():
            masks = list(groups)
            for a in range(len(masks)):
                for b in range(a + 1, len(masks)):
                    ma, mb = masks[a], masks[b]
                    inter = [i for i in ma if i in mb]
                    pa = {tuple(k[ma.index(i)] for i in inter) for k in groups[ma]}
                    pb = {tuple(k[mb.index(i)] for i in inter) for k in groups[mb]}
                    common = pa & pb
                    if common:
                        raise MTMError(
                            f"{self.name}: no determinista en {q}: reglas con máscaras "
                            f"{ma} y {mb} coinciden en {next(iter(common))}"
                        )

    # ------------------------------------------------------------- métricas
    def size(self) -> dict[str, int]:
        """|Q|, número de reglas y |δ| exacto (pares del dominio donde δ está definida)."""
        g = len(GAMMA)
        expanded = sum(g ** r.read.count(WILDCARD) for r in self.rules)
        return {"states": len(self.states), "rules": len(self.rules), "delta": expanded}

    # ----------------------------------------------------------- compilación
    def _compile(self) -> None:
        """Traduce las reglas a tablas indexadas para la ejecución rápida."""
        idx = {s: n for n, s in enumerate(self.states)}
        self._idx = idx
        halting = [0] * len(self.states)
        for s in self.accept:
            halting[idx[s]] = 1
        for s in self.reject:
            halting[idx[s]] = 2
        self._halting = halting
        groups: list[dict[tuple[int, ...], dict[Any, tuple]]] = [dict() for _ in self.states]
        for r in self.rules:
            mask = tuple(i for i, s in enumerate(r.read) if s != WILDCARD)
            key: Any = tuple(r.read[i] for i in mask)
            if len(mask) == 1:
                key = key[0]
            writes = tuple(
                (i, w)
                for i, w in enumerate(r.write)
                if w != WILDCARD and not (r.read[i] == w)
            )
            moves = tuple((i, _DELTA[m]) for i, m in enumerate(r.move) if m != "S")
            groups[idx[r.q]].setdefault(mask, {})[key] = (idx[r.q2], writes, moves)
        # Lista de (máscara, tabla) por estado; máscaras de 1 cinta primero.
        self._lookup = [
            tuple(sorted(g.items(), key=lambda kv: len(kv[0]))) for g in groups
        ]
        self._compiled = True

    # -------------------------------------------------------------- ejecución
    def run(
        self,
        tapes: Sequence[str | Sequence[str]],
        heads: Sequence[int] | None = None,
        *,
        max_steps: int = 10_000_000,
        observer: Callable[[int, str, list[list[str]], list[int], list[int]], None] | None = None,
        every: int = 1,
    ) -> RunResult:
        """Ejecuta la máquina.

        tapes: contenido inicial de cada cinta a partir de la celda 0.
        heads: posición inicial de cada cabezal (por omisión 0).
        observer: función llamada antes de cada paso (para trazas); hace la
            ejecución más lenta, así que solo se usa en demostraciones.
        every: con observer, llamarlo solo cada `every` pasos (vista en vivo).
        """
        if not self._compiled:
            self._compile()
        k, blank = self.k, self.blank
        if len(tapes) != k:
            raise MTMError(f"se esperaban {k} cintas, se dieron {len(tapes)}")
        tl: list[list[str]] = [list(t) if len(t) else [blank] for t in tapes]
        hd = list(heads) if heads is not None else [0] * k
        for i in range(k):
            while hd[i] >= len(tl[i]):
                tl[i].append(blank)
        origin = [0] * k
        lo = list(hd)
        hi = list(hd)
        st = self._idx[self.start]
        halting, lookup, names = self._halting, self._lookup, self.states
        steps = 0
        reason = ""
        status = "timeout"
        while True:
            h = halting[st]
            if h:
                status = "accept" if h == 1 else "reject"
                reason = "estado de aceptación" if h == 1 else "estado de rechazo"
                break
            if steps >= max_steps:
                reason = f"se alcanzó max_steps={max_steps}"
                break
            if observer is not None and steps % every == 0:
                observer(steps, names[st], tl, hd, origin)
            tr = None
            for mask, table in lookup[st]:
                n = len(mask)
                if n == 1:
                    i = mask[0]
                    tr = table.get(tl[i][hd[i]])
                elif n == 2:
                    i, j = mask
                    tr = table.get((tl[i][hd[i]], tl[j][hd[j]]))
                else:
                    tr = table.get(tuple(tl[i][hd[i]] for i in mask))
                if tr is not None:
                    break
            if tr is None:
                status = "reject"
                read = tuple(tl[i][hd[i]] for i in range(k))
                reason = f"sin transición en {names[st]} leyendo {read} (rechazo implícito)"
                break
            st, writes, moves = tr
            for i, s in writes:
                tl[i][hd[i]] = s
            for i, d in moves:
                p = hd[i] + d
                if p < 0:  # extender a la izquierda
                    tl[i].insert(0, blank)
                    origin[i] += 1
                    p = 0
                elif p == len(tl[i]):
                    tl[i].append(blank)
                hd[i] = p
                a = p - origin[i]
                if a < lo[i]:
                    lo[i] = a
                elif a > hi[i]:
                    hi[i] = a
            steps += 1
        return RunResult(
            status=status,
            state=names[st],
            steps=steps,
            tapes=tl,
            heads=hd,
            origin=origin,
            visited=list(zip(lo, hi)),
            reason=reason,
        )


# ---------------------------------------------------------------------------
# Utilidades de archivo y esquema
# ---------------------------------------------------------------------------


def save_machine(data: dict[str, Any], path: str | Path) -> None:
    """Guarda una máquina en UTF-8 con una transición por línea (legible y diff-able)."""
    head = {k: v for k, v in data.items() if k != "delta"}
    lines = [json.dumps(t, ensure_ascii=False, separators=(",", ":")) for t in data["delta"]]
    text = json.dumps(head, ensure_ascii=False, indent=2)[:-2]
    text += ',\n  "delta": [\n    ' + ",\n    ".join(lines) + "\n  ]\n}\n"
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def validate_schema(data: dict[str, Any]) -> None:
    """Valida contra spec/mtm_schema.json (requiere jsonschema)."""
    from jsonschema import Draft202012Validator

    with open(SCHEMA_PATH, encoding="utf-8") as f:
        Draft202012Validator(json.load(f)).validate(data)


def initial_tapes(k: int, contents: Iterable[str] = ()) -> list[str]:
    """Lista de k cintas con los contenidos dados y el resto en blanco."""
    t = list(contents)
    return t + [""] * (k - len(t))
