"""Enigma I de referencia (oráculo único del proyecto).

Modelo (Anexo B del Workpath), composición de derecha a izquierda:

    E_t = S ∘ R⁻¹ ∘ M⁻¹ ∘ L⁻¹ ∘ U ∘ L ∘ M ∘ R ∘ S

con ρ'_i = π_{-d_i} ∘ ρ_i ∘ π_{d_i}, d_i = posición_i − anillo_i (mod 26).
El avance de rotores ocurre ANTES de cifrar cada letra, con doble paso del
rotor medio.

Todo lo demás (subrutinas enc_*, MTM completa, motor acelerado del nivel F)
se valida contra este módulo.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from spec.alphabet import (
    FIELD_SEP,
    LEFT_END,
    RECORD_SEP,
    RIGHT_END,
    ROTOR_DIGITS,
    UPPER,
    letter_value,
    value_letter,
)
from enigma.wirings import REFLECTORS, ROTORS

Positions = tuple[int, int, int]  # (izquierdo, medio, derecho), valores 0..25


@dataclass(frozen=True)
class EnigmaConfig:
    """Configuración completa de una Enigma I de 3 rotores (contenido de T1)."""

    rotors: str = "123"  # dígitos izq→der, sin repetir
    reflector: str = "B"
    positions: str = "AAA"  # letras en las ventanas, izq→der
    rings: str = "AAA"  # Ringstellung, izq→der
    plugboard: tuple[tuple[str, str], ...] = ()  # pares (a, b)

    def __post_init__(self) -> None:
        if len(self.rotors) != 3 or any(r not in ROTOR_DIGITS for r in self.rotors):
            raise ValueError(f"orden de rotores inválido: {self.rotors!r}")
        if len(set(self.rotors)) != 3:
            raise ValueError(f"rotores repetidos: {self.rotors!r}")
        if self.reflector not in REFLECTORS:
            raise ValueError(f"reflector inválido: {self.reflector!r}")
        for field_name in ("positions", "rings"):
            value = getattr(self, field_name)
            if len(value) != 3 or any(ch not in UPPER for ch in value):
                raise ValueError(f"{field_name} inválido: {value!r}")
        used: set[str] = set()
        for pair in self.plugboard:
            if len(pair) != 2 or pair[0] == pair[1]:
                raise ValueError(f"par de plugboard inválido: {pair!r}")
            for ch in pair:
                if ch not in UPPER or ch in used:
                    raise ValueError(f"letra repetida o inválida en plugboard: {ch!r}")
                used.add(ch)

    # --- Serialización a/desde la cinta T1 (encoding.md §3.1) -------------
    def to_t1(self) -> str:
        """Contenido de T1: ⊢ROT#REF#POS#ANI#PLUG⊣."""
        plug = RECORD_SEP.join(a + b for a, b in self.plugboard)
        body = FIELD_SEP.join((self.rotors, self.reflector, self.positions, self.rings, plug))
        return LEFT_END + body + RIGHT_END

    @classmethod
    def from_t1(cls, text: str) -> "EnigmaConfig":
        """Inverso de to_t1. Acepta el texto con o sin ⊢ ⊣."""
        body = text.removeprefix(LEFT_END).removesuffix(RIGHT_END)
        fields = body.split(FIELD_SEP)
        if len(fields) != 5:
            raise ValueError(f"T1 debe tener 5 campos, tiene {len(fields)}: {text!r}")
        rotors, reflector, positions, rings, plug = fields
        raw_pairs = plug.split(RECORD_SEP) if plug else []
        if any(len(p) != 2 for p in raw_pairs):
            raise ValueError(f"campo de plugboard mal formado: {plug!r}")
        pairs = tuple((p[0], p[1]) for p in raw_pairs)
        return cls(rotors, reflector, positions, rings, pairs)

    def with_positions(self, pos: Positions) -> "EnigmaConfig":
        return replace(self, positions="".join(value_letter(v) for v in pos))


# --- Componentes -----------------------------------------------------------


def plugboard_map(pairs: tuple[tuple[str, str], ...]) -> tuple[int, ...]:
    """S como tabla de 26 valores (involución: identidad salvo los pares)."""
    table = list(range(26))
    for a, b in pairs:
        va, vb = letter_value(a), letter_value(b)
        table[va], table[vb] = vb, va
    return tuple(table)


def rotor_pass(x: int, rotor: str, pos: int, ring: int, inverse: bool) -> int:
    """Aplica ρ' (o ρ'⁻¹) del rotor con desplazamiento efectivo d = pos − ring."""
    spec = ROTORS[rotor]
    table = spec.backward if inverse else spec.forward
    d = (pos - ring) % 26
    return (table[(x + d) % 26] - d) % 26


def step(rotors: str, pos: Positions) -> Positions:
    """Avance de rotores (antes de cifrar cada letra), con doble paso.

    - El derecho avanza siempre.
    - El medio avanza si el derecho está en su muesca, o si el propio medio
      está en su muesca (doble paso).
    - El izquierdo avanza si el medio está en su muesca.
    """
    left, mid, right = pos
    notch_mid = ROTORS[rotors[1]].notch
    notch_right = ROTORS[rotors[2]].notch
    if mid == notch_mid:  # doble paso: avanzan medio e izquierdo
        left = (left + 1) % 26
        mid = (mid + 1) % 26
    elif right == notch_right:
        mid = (mid + 1) % 26
    right = (right + 1) % 26
    return (left, mid, right)


def encrypt_value(x: int, cfg: EnigmaConfig, pos: Positions, plug: tuple[int, ...]) -> int:
    """E_t(x) con las posiciones pos YA avanzadas (sin avanzar aquí)."""
    rings = tuple(letter_value(ch) for ch in cfg.rings)
    rotors = cfg.rotors
    y = plug[x]  # S
    for i in (2, 1, 0):  # R, M, L
        y = rotor_pass(y, rotors[i], pos[i], rings[i], inverse=False)
    y = REFLECTORS[cfg.reflector][y]  # U
    for i in (0, 1, 2):  # L⁻¹, M⁻¹, R⁻¹
        y = rotor_pass(y, rotors[i], pos[i], rings[i], inverse=True)
    return plug[y]  # S (S⁻¹ = S)


# --- API pública -----------------------------------------------------------


def initial_positions(cfg: EnigmaConfig) -> Positions:
    p = cfg.positions
    return (letter_value(p[0]), letter_value(p[1]), letter_value(p[2]))


def encrypt(text: str, cfg: EnigmaConfig) -> str:
    """Cifra (o descifra: es la misma operación) un texto de letras A-Z."""
    pos = initial_positions(cfg)
    plug = plugboard_map(cfg.plugboard)
    out: list[str] = []
    for ch in text:
        pos = step(cfg.rotors, pos)
        out.append(value_letter(encrypt_value(letter_value(ch), cfg, pos, plug)))
    return "".join(out)


decrypt = encrypt  # reciprocidad: E_t ∘ E_t = id


def position_trace(cfg: EnigmaConfig, n: int) -> list[str]:
    """Posiciones visibles después de cada una de n pulsaciones (para pruebas)."""
    pos = initial_positions(cfg)
    trace: list[str] = []
    for _ in range(n):
        pos = step(cfg.rotors, pos)
        trace.append("".join(value_letter(v) for v in pos))
    return trace
