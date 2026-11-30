"""Cableados de la Enigma I (Wehrmacht/Luftwaffe), Anexo B del Workpath.

Cada cableado se escribe como la imagen de A..Z. Las muescas son la letra que
se ve en la ventana cuando el rotor provoca el avance del vecino izquierdo
en la siguiente pulsación.

Verificados contra una segunda implementación independiente (py-enigma) en
tests/test_enigma_diferencial.py.
"""

from __future__ import annotations

from dataclasses import dataclass

from spec.alphabet import UPPER, letter_value


@dataclass(frozen=True)
class RotorSpec:
    """Rotor: permutación ρ (como lista de valores), su inversa y la muesca."""

    name: str
    forward: tuple[int, ...]  # ρ(x)
    backward: tuple[int, ...]  # ρ⁻¹(x)
    notch: int  # valor de la letra de muesca


def _perm(wiring: str) -> tuple[int, ...]:
    """Convierte 'EKMF...' en (4, 10, 12, 5, ...) y valida que sea permutación."""
    if sorted(wiring) != list(UPPER):
        raise ValueError(f"no es una permutación de A-Z: {wiring}")
    return tuple(letter_value(ch) for ch in wiring)


def _inverse(perm: tuple[int, ...]) -> tuple[int, ...]:
    inv = [0] * 26
    for x, y in enumerate(perm):
        inv[y] = x
    return tuple(inv)


def _rotor(name: str, wiring: str, notch: str) -> RotorSpec:
    fwd = _perm(wiring)
    return RotorSpec(name, fwd, _inverse(fwd), letter_value(notch))


# Clave: dígito de T1 ('1'..'5') -> rotor I..V.
ROTORS: dict[str, RotorSpec] = {
    "1": _rotor("I", "EKMFLGDQVZNTOWYHXUSPAIBRCJ", "Q"),
    "2": _rotor("II", "AJDKSIRUXBLHWTMCQGZNPYFVOE", "E"),
    "3": _rotor("III", "BDFHJLCPRTXVZNYEIWGAKMUSQO", "V"),
    "4": _rotor("IV", "ESOVPZJAYQUIRHXLNFTGKDCMWB", "J"),
    "5": _rotor("V", "VZBRGITYUPSDNHLXAWMJQOFECK", "Z"),
}

# Clave: letra de T1 -> reflector (involución sin puntos fijos).
REFLECTORS: dict[str, tuple[int, ...]] = {
    "B": _perm("YRUHQSLDPXNGOKMIEBFZCWVJAT"),
    "C": _perm("FVPJIAOYEDRZXWGCTKUQSBNMHL"),
}


def _check_reflector(name: str, u: tuple[int, ...]) -> None:
    for x in range(26):
        if u[x] == x:
            raise ValueError(f"reflector {name}: punto fijo en {x}")
        if u[u[x]] != x:
            raise ValueError(f"reflector {name}: no es involución en {x}")


for _name, _u in REFLECTORS.items():
    _check_reflector(_name, _u)
