"""Propiedades de Enigma sobre 1,000 configuraciones y textos aleatorios (Anexo B.2)."""

from __future__ import annotations

import random

import pytest

from enigma.enigma_ref import (
    EnigmaConfig,
    decrypt,
    encrypt,
    encrypt_value,
    initial_positions,
    plugboard_map,
    step,
)
from spec.alphabet import UPPER

N_CASOS = 1000
SEMILLA = 20261125  # fija para reproducibilidad


def config_aleatoria(rng: random.Random, max_cables: int = 13) -> EnigmaConfig:
    """Configuración uniforme: orden, reflector, posiciones, anillos y 0..max_cables cables."""
    letras = list(UPPER)
    rng.shuffle(letras)
    n_cables = rng.randint(0, max_cables)
    pares = tuple((letras[2 * i], letras[2 * i + 1]) for i in range(n_cables))
    return EnigmaConfig(
        rotors="".join(rng.sample("12345", 3)),
        reflector=rng.choice("BC"),
        positions="".join(rng.choices(UPPER, k=3)),
        rings="".join(rng.choices(UPPER, k=3)),
        plugboard=pares,
    )


def casos() -> list[tuple[EnigmaConfig, str]]:
    rng = random.Random(SEMILLA)
    return [
        (config_aleatoria(rng), "".join(rng.choices(UPPER, k=rng.randint(1, 200))))
        for _ in range(N_CASOS)
    ]


CASOS = casos()


def test_reciprocidad_1000_casos() -> None:
    """decrypt(encrypt(x)) = x."""
    fallos = [(c, x) for c, x in CASOS if decrypt(encrypt(x, c), c) != x]
    assert not fallos, f"{len(fallos)} fallos; primero: {fallos[0]}"


def test_sin_autocifrado_1000_casos() -> None:
    """encrypt(x)[i] ≠ x[i] para todo i."""
    for cfg, x in CASOS:
        y = encrypt(x, cfg)
        assert len(y) == len(x)
        assert all(a != b for a, b in zip(x, y)), cfg


def test_cada_et_es_involucion_sin_puntos_fijos() -> None:
    """Propiedad más fuerte: para cada instante t, E_t es una involución sin
    puntos fijos sobre las 26 letras (no solo sobre las letras del texto)."""
    rng = random.Random(SEMILLA + 1)
    for _ in range(200):
        cfg = config_aleatoria(rng)
        plug = plugboard_map(cfg.plugboard)
        pos = initial_positions(cfg)
        for _t in range(30):
            pos = step(cfg.rotors, pos)
            imagen = [encrypt_value(x, cfg, pos, plug) for x in range(26)]
            assert sorted(imagen) == list(range(26))  # biyección
            assert all(imagen[imagen[x]] == x and imagen[x] != x for x in range(26))


def test_plugboard_es_involucion() -> None:
    rng = random.Random(SEMILLA + 2)
    for _ in range(200):
        s = plugboard_map(config_aleatoria(rng).plugboard)
        assert all(s[s[x]] == x for x in range(26))


@pytest.mark.parametrize("rotores", ["123", "542", "315"])
def test_periodo_de_posiciones(rotores: str) -> None:
    """El odómetro mecánico es periódico con periodo 26·25·26 = 16,900
    (el doble paso hace que el rotor medio salte una posición por vuelta)."""
    inicio = initial_positions(EnigmaConfig(rotores, "B", "AAA", "AAA"))
    pos = inicio
    vistos = {pos: 0}
    for t in range(1, 26**3 + 1):
        pos = step(rotores, pos)
        if pos in vistos:
            periodo = t - vistos[pos]
            break
        vistos[pos] = t
    assert periodo == 16900
