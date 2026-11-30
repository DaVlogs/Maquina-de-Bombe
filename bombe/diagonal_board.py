"""Modo Bombe real (nivel B): hipótesis de clavija, tablero diagonal de
Welchman, contradicciones y paradas.

Modelo eléctrico (26 registros × 26 cables = 676 nodos):
- El nodo (L, x) significa la hipótesis "S(L) = x".
- Arista del menú (a, b, t): (a, x) ↔ (b, Z_t(x)) para toda x, porque
  b = E_t(a) = S Z_t S(a) ⇒ S(b) = Z_t(S(a)). Z_t es involución.
- Tablero diagonal: (L, x) ↔ (x, L), porque S es involución.
Se energiza (T, h) — la hipótesis S(T) = h para la letra de prueba T — y se
calcula todo lo conectado. Si en el registro T quedan los 26 cables vivos,
todas las hipótesis de esa posición son contradictorias: no hay parada.
Si no, hay una PARADA: los cables no encendidos (o el único encendido) son
candidatos y se comprueban (ningún registro con dos cables vivos).

Ventaja frente a la fuerza bruta: no enumera el plugboard (≈1.5 × 10¹⁴
tableros con 10 cables); prueba las 17,576 posiciones de un orden.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from bombe.fast import ALL_POSITIONS, scrambler_tables
from bombe.menu import Menu
from enigma.enigma_ref import EnigmaConfig, encrypt
from spec.alphabet import letter_value, value_letter

N_NODES = 26 * 26


def _find(parent: list[int], x: int) -> int:
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def _union(parent: list[int], a: int, b: int) -> None:
    ra, rb = _find(parent, a), _find(parent, b)
    if ra != rb:
        parent[ra] = rb


def _diagonal_parent() -> list[int]:
    """Particiones del tablero diagonal solo: (L, x) ~ (x, L)."""
    parent = list(range(N_NODES))
    for L in range(26):
        for x in range(L + 1, 26):
            _union(parent, L * 26 + x, x * 26 + L)
    return parent


@dataclass
class Stop:
    position: str  # posición inicial (letras en las ventanas)
    steckers: dict[str, str]  # clavijas deducidas S(L) = x (solo letras del menú)
    lit_in_test: int  # cables vivos en el registro de prueba al energizar (T, h)
    verified: bool = False  # el crib se reproduce con las clavijas deducidas
    true_stop: bool = False  # coincide con la clave real (si se conoce)


@dataclass
class BombeRun:
    menu: Menu
    positions_tested: int
    seconds: float
    stops: list[Stop] = field(default_factory=list)

    @property
    def false_stops(self) -> int:
        return sum(not s.true_stop for s in self.stops)


def _consistent(parent: list[int], root: int) -> dict[str, str] | None:
    """Clavijas implicadas por la componente `root`; None si hay contradicción
    (algún registro con dos cables vivos)."""
    st: dict[str, str] = {}
    for L in range(26):
        lit = [x for x in range(26) if _find(parent, L * 26 + x) == root]
        if len(lit) > 1:
            return None
        if lit:
            st[value_letter(L)] = value_letter(lit[0])
    return st


def run_bombe(
    cfg: EnigmaConfig,
    cipher: str,
    crib: str,
    menu: Menu,
    *,
    hypothesis: str = "A",
    true_key: EnigmaConfig | None = None,
) -> BombeRun:
    """Recorre las 17,576 posiciones del orden de `cfg` (anillos y reflector de
    `cfg`; el plugboard de `cfg` se ignora: es lo desconocido)."""
    base = EnigmaConfig(cfg.rotors, cfg.reflector, "AAA", cfg.rings)
    offsets = sorted({t for _, _, t in menu.edges})
    col = {t: k for k, t in enumerate(offsets)}
    t0 = time.perf_counter()
    Z = scrambler_tables(base, offsets).tolist()  # (posición, arista, x) → Z_t(x)
    diag = _diagonal_parent()
    T = letter_value(menu.test_letter)
    h = letter_value(hypothesis)
    edges = [(letter_value(a) * 26, letter_value(b) * 26, col[t]) for a, b, t in menu.edges]
    run = BombeRun(menu, len(Z), 0.0)
    for p, zp in enumerate(Z):
        parent = diag[:]
        for a26, b26, k in edges:
            z = zp[k]
            for x in range(26):
                _union(parent, a26 + x, b26 + z[x])
        rh = _find(parent, T * 26 + h)
        lit = [x for x in range(26) if _find(parent, T * 26 + x) == rh]
        if len(lit) == 26:
            continue  # todas las hipótesis contradictorias: sin parada
        candidates = [h] if len(lit) == 1 else [x for x in range(26) if x not in lit]
        pos_txt = "".join(value_letter(v) for v in ALL_POSITIONS[p])
        for c in candidates:
            st = _consistent(parent, _find(parent, T * 26 + c))
            if st is None:
                continue
            stop = Stop(pos_txt, st, len(lit))
            stop.verified = _verify(base.with_positions(tuple(ALL_POSITIONS[p])), cipher, crib, menu, st)
            if true_key is not None:
                real = dict(true_key.plugboard) | {b: a for a, b in true_key.plugboard}
                stop.true_stop = pos_txt == true_key.positions and all(
                    real.get(L, L) == x for L, x in st.items()
                )
            run.stops.append(stop)
    run.seconds = time.perf_counter() - t0
    return run


def _verify(cfg: EnigmaConfig, cipher: str, crib: str, menu: Menu, st: dict[str, str]) -> bool:
    """¿El crib se reproduce con las clavijas deducidas? (letras fuera del
    menú se suponen sin clavija; todas las del crib alineado están en el menú)."""
    pairs = {tuple(sorted((a, b))) for a, b in st.items() if a != b}
    used = [ch for p in pairs for ch in p]
    if len(used) != len(set(used)):
        return False
    test = EnigmaConfig(cfg.rotors, cfg.reflector, cfg.positions, cfg.rings, tuple(pairs))
    i = menu.edges[0][2]
    return encrypt(cipher, test)[i : i + len(crib)] == crib
