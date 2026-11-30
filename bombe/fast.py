"""Motor acelerado (nivel F): la misma búsqueda que la Bombe-MTM, vectorizada.

Para cada orden de rotores calcula a la vez el descifrado de c bajo las
17,576 posiciones iniciales (arreglos de numpy de 17,576 entradas, una
operación por letra y por etapa de la ruta de la señal). Respeta EXACTAMENTE
la semántica de la MTM: mismo orden de enumeración (odómetro), misma poda,
primera alineación permitida y conteo N de configuraciones probadas. Por eso
se valida por co-simulación contra la MTM del nivel M y contra el oráculo.

También expone `scrambler_tables`, usado por el modo Bombe real (sin plugboard).
"""

from __future__ import annotations

import numpy as np

from bombe.bombe import ORDERS, SearchResult, base26, from_base26, prune_mask
from enigma.enigma_ref import EnigmaConfig, plugboard_map
from enigma.wirings import REFLECTORS, ROTORS
from spec.alphabet import letter_value, value_letter

N_POS = 26**3
_ALL = np.arange(N_POS)
ALL_POSITIONS = np.stack([_ALL // 676, (_ALL // 26) % 26, _ALL % 26], axis=1).astype(np.int64)


def _tables(rotors: str):
    fw = [np.array(ROTORS[r].forward) for r in rotors]
    bw = [np.array(ROTORS[r].backward) for r in rotors]
    return fw, bw, ROTORS[rotors[1]].notch, ROTORS[rotors[2]].notch


def step_vec(pos: np.ndarray, notch_m: int, notch_r: int) -> np.ndarray:
    """Avance de rotores (doble paso) para un arreglo (N, 3) de posiciones."""
    left, mid, right = pos[:, 0], pos[:, 1], pos[:, 2]
    dbl = mid == notch_m
    carry = right == notch_r
    return np.stack(
        [(left + dbl) % 26, (mid + (dbl | carry)) % 26, (right + 1) % 26], axis=1
    )


def scramble_vec(x: np.ndarray, pos: np.ndarray, rings: np.ndarray, fw, bw, u) -> np.ndarray:
    """Rotores + reflector (sin plugboard) para letras x (N,) en posiciones pos (N, 3)."""
    y = x
    for i in (2, 1, 0):
        d = (pos[:, i] - rings[i]) % 26
        y = (fw[i][(y + d) % 26] - d) % 26
    y = u[y]
    for i in (0, 1, 2):
        d = (pos[:, i] - rings[i]) % 26
        y = (bw[i][(y + d) % 26] - d) % 26
    return y


def decrypt_all_positions(cfg: EnigmaConfig, cipher: str, starts: np.ndarray) -> np.ndarray:
    """Descifra `cipher` con cada posición inicial de `starts` (N, 3). Devuelve (N, n)."""
    fw, bw, nm, nr = _tables(cfg.rotors)
    u = np.array(REFLECTORS[cfg.reflector])
    s = np.array(plugboard_map(cfg.plugboard))
    rings = np.array([letter_value(ch) for ch in cfg.rings])
    pos = starts.copy()
    out = np.empty((len(starts), len(cipher)), dtype=np.int8)
    for t, ch in enumerate(cipher):
        pos = step_vec(pos, nm, nr)
        x = np.full(len(starts), s[letter_value(ch)])
        out[:, t] = s[scramble_vec(x, pos, rings, fw, bw, u)]
    return out


def _first_alignment(plain: np.ndarray, crib: np.ndarray, allowed: list[int]) -> np.ndarray:
    """Para cada fila, la primera alineación permitida que coincide (o -1)."""
    m = len(crib)
    first = np.full(plain.shape[0], -1, dtype=np.int64)
    for i in reversed(allowed):  # al recorrer al revés, la menor gana
        hit = (plain[:, i : i + m] == crib).all(axis=1)
        first[hit] = i
    return first


def search_fast(
    cfg0: EnigmaConfig, cipher: str, crib: str, *, exhaustive: bool = False, orders: bool = False
) -> SearchResult:
    """Misma búsqueda que search_reference / la Bombe-MTM, vectorizada."""
    mask = prune_mask(cipher, crib)
    allowed = [i for i, ok in enumerate(mask) if ok]
    w = np.array([letter_value(ch) for ch in crib], dtype=np.int8)
    res = SearchResult("reject", 0, mask=mask)
    plan = [(cfg0.rotors, from_base26(cfg0.positions))]
    if orders:
        plan += [(rot, 0) for rot in ORDERS[ORDERS.index(cfg0.rotors) + 1 :]]
    for rotors, start in plan:
        cfg = EnigmaConfig(rotors, cfg0.reflector, "AAA", cfg0.rings, cfg0.plugboard)
        starts = ALL_POSITIONS[start:]
        plain = decrypt_all_positions(cfg, cipher, starts)
        first = _first_alignment(plain, w, allowed) if allowed else np.full(len(starts), -1)
        hits = np.nonzero(first >= 0)[0]
        if not exhaustive and len(hits):
            j = int(hits[0])
            res.tried += j + 1
            res.last = cfg.with_positions(tuple(starts[j]))
            res.last_plain = "".join(value_letter(v) for v in plain[j])
            res.records.append((res.last.to_t1(), int(first[j])))
            res.status = "accept"
            return res
        for j in hits:
            res.records.append((cfg.with_positions(tuple(starts[j])).to_t1(), int(first[j])))
        res.tried += len(starts)
        res.last = cfg.with_positions(tuple(starts[-1]))
        res.last_plain = "".join(value_letter(v) for v in plain[-1])
    res.status = "accept" if res.records else "reject"
    return res


def scrambler_tables(cfg: EnigmaConfig, offsets: list[int], starts: np.ndarray | None = None) -> np.ndarray:
    """Permutación de la parte sin plugboard (rotores + reflector) en cada
    instante t ∈ offsets (0-based, avance incluido), para cada posición
    inicial: arreglo (N, len(offsets), 26). Usado por el modo Bombe real."""
    if starts is None:
        starts = ALL_POSITIONS
    fw, bw, nm, nr = _tables(cfg.rotors)
    u = np.array(REFLECTORS[cfg.reflector])
    rings = np.array([letter_value(ch) for ch in cfg.rings])
    out = np.empty((len(starts), len(offsets), 26), dtype=np.int8)
    pos = starts.copy()
    want = {t: k for k, t in enumerate(offsets)}
    for t in range(max(offsets) + 1):
        pos = step_vec(pos, nm, nr)
        if t in want:
            for x in range(26):
                out[:, want[t], x] = scramble_vec(np.full(len(starts), x), pos, rings, fw, bw, u)
    return out


__all__ = ["search_fast", "decrypt_all_positions", "scrambler_tables", "base26"]
