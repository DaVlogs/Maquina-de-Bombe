"""Alfabetos del proyecto (Contrato 3). Única fuente de verdad en Python.

Cualquier otro módulo (motor, generador de δ, pruebas) importa estas
constantes; nadie vuelve a escribir los símbolos a mano.
"""

from __future__ import annotations

import string

# --- Símbolos especiales --------------------------------------------------
BLANK: str = "_"  # blanco de cinta
LEFT_END: str = "⊢"  # ⊢ inicio de campo/cinta
RIGHT_END: str = "⊣"  # ⊣ fin de campo/cinta
CHECK: str = "✓"  # ✓ inicio de registro de coincidencia en T5
CROSS: str = "✗"  # ✗ marca de rechazo en T5
FIELD_SEP: str = "#"  # separa campos
RECORD_SEP: str = ";"  # separa pares del plugboard

# --- Bloques del alfabeto -------------------------------------------------
UPPER: tuple[str, ...] = tuple(string.ascii_uppercase)  # A..Z = valores 0..25
LOWER: tuple[str, ...] = tuple(string.ascii_lowercase)  # marcas de letra procesada
ROTOR_DIGITS: tuple[str, ...] = ("1", "2", "3", "4", "5")  # rotores I..V

# Σ (alfabeto de entrada). Incluye los dígitos 1-5 porque la configuración
# inicial κ0 forma parte de la entrada x = κ0 # c # w (decisión de la Etapa 0).
SIGMA: frozenset[str] = frozenset(UPPER + ROTOR_DIGITS + (FIELD_SEP, RECORD_SEP))

# Γ (alfabeto de cinta): Σ ∪ {a..z} ∪ {_, ⊢, ⊣, ✓, ✗}.
GAMMA: frozenset[str] = SIGMA | frozenset(LOWER) | frozenset(
    (BLANK, LEFT_END, RIGHT_END, CHECK, CROSS)
)

# Prefijos de estados permitidos (Contrato 2).
STATE_PREFIXES: tuple[str, ...] = ("enc_", "bmb_", "ctl_")

# Movimientos de cabezal.
MOVES: tuple[str, ...] = ("L", "R", "S")


def letter_value(ch: str) -> int:
    """Valor numérico de una letra mayúscula: A=0, ..., Z=25."""
    if ch not in UPPER:
        raise ValueError(f"no es una letra A-Z: {ch!r}")
    return ord(ch) - ord("A")


def value_letter(v: int) -> str:
    """Letra mayúscula asociada al valor v mod 26."""
    return chr(ord("A") + (v % 26))


# Invariantes del contrato (fallan al importar si alguien rompe el alfabeto).
assert BLANK in GAMMA and BLANK not in SIGMA
assert SIGMA < GAMMA
assert len(GAMMA) == 26 + 5 + 2 + 26 + 5  # = 64 símbolos
