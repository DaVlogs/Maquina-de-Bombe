"""Casos de demostración (nivel M: orden, reflector, anillos y plugboard
conocidos; posiciones iniciales desconocidas → 26³ = 17,576 candidatas).

Un mismo mensaje interceptado sirve para los tres casos:
- aceptación: crib WETTERBERICHT (13 letras) → encuentra la clave real.
- rechazo: crib KEINEBESONDERENEREIGNISSE (25 letras), ausente del mensaje
  → recorre todo el espacio y rechaza.
- falso positivo: crib REG (3 letras) → acepta una configuración que NO es
  la real; el modo exhaustivo cuenta cuántas coincidencias hay en total.
"""

from __future__ import annotations

from dataclasses import dataclass

from enigma.enigma_ref import EnigmaConfig, encrypt

PLUGS = tuple(tuple(p) for p in ["AV", "BS", "CG", "DL", "FU"])
CLAVE_REAL = EnigmaConfig("253", "B", "QEV", "BUL", PLUGS)
TEXTO_CLARO = "ANXWETTERBERICHTXNORDSEEXREGEN"  # 30 letras
CIFRADO = encrypt(TEXTO_CLARO, CLAVE_REAL)
# κ0: lo conocido (orden, reflector, anillos, plugboard) y la posición donde
# empieza el odómetro.
KAPPA0 = EnigmaConfig("253", "B", "AAA", "BUL", PLUGS)


@dataclass(frozen=True)
class Caso:
    nombre: str
    crib: str
    variante: str  # máquina: bombe_main o bombe_main_exh
    exhaustivo: bool
    descripcion: str


CASOS = {
    "accept": Caso(
        "accept",
        "WETTERBERICHT",
        "bombe_main",
        False,
        "Crib largo presente en el mensaje: la Bombe-MTM acepta con la clave real.",
    ),
    "reject": Caso(
        "reject",
        "KEINEBESONDERENEREIGNISSE",
        "bombe_main",
        False,
        "Crib ausente: recorre las 17,576 configuraciones y rechaza.",
    ),
    "falso": Caso(
        "falso",
        "REG",
        "bombe_main",
        False,
        "Crib de 3 letras: acepta una configuración equivocada (falso positivo).",
    ),
    "falso_exh": Caso(
        "falso_exh",
        "REG",
        "bombe_main_exh",
        True,
        "Mismo crib corto en modo exhaustivo: cuenta todas las coincidencias.",
    ),
}
