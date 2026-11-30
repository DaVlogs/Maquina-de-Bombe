"""Prueba diferencial: enigma_ref contra una implementación independiente.

Usa py-enigma (Brian Neal, licencia MIT; `pip install py-enigma`). Como su
paquete también se llama `enigma` y choca con el nuestro, se carga desde su
ruta con el alias `pyenigma_ext`. Si no está instalada, la prueba se omite.
"""

from __future__ import annotations

import importlib.util
import random
import sys
from importlib.metadata import PackageNotFoundError, distribution
from types import ModuleType

import pytest

from enigma.enigma_ref import EnigmaConfig, encrypt, position_trace
from spec.alphabet import UPPER
from tests.test_enigma_propiedades import SEMILLA, config_aleatoria

ROMANOS = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V"}


def _cargar_py_enigma() -> ModuleType | None:
    try:
        dist = distribution("py-enigma")
    except PackageNotFoundError:
        return None
    init = dist.locate_file("enigma/__init__.py")
    spec = importlib.util.spec_from_file_location(
        "pyenigma_ext", str(init), submodule_search_locations=[str(init.parent)]
    )
    assert spec and spec.loader
    paquete = importlib.util.module_from_spec(spec)
    sys.modules["pyenigma_ext"] = paquete
    spec.loader.exec_module(paquete)
    return importlib.import_module("pyenigma_ext.machine")


MACHINE = _cargar_py_enigma()
pytestmark = pytest.mark.skipif(MACHINE is None, reason="py-enigma no instalada")


def _maquina_externa(cfg: EnigmaConfig):
    m = MACHINE.EnigmaMachine.from_key_sheet(
        rotors=" ".join(ROMANOS[r] for r in cfg.rotors),
        reflector=cfg.reflector,
        ring_settings=" ".join(cfg.rings),
        plugboard_settings=" ".join(a + b for a, b in cfg.plugboard) or None,
    )
    m.set_display(cfg.positions)
    return m


def test_diferencial_1000_configuraciones() -> None:
    rng = random.Random(SEMILLA + 10)
    for _ in range(1000):
        cfg = config_aleatoria(rng, max_cables=10)  # py-enigma admite hasta 10
        texto = "".join(rng.choices(UPPER, k=rng.randint(1, 300)))
        assert encrypt(texto, cfg) == _maquina_externa(cfg).process_text(texto), cfg


def test_diferencial_avance_de_rotores() -> None:
    """Mismas posiciones visibles tras cada pulsación, 1,000 pulsaciones, 60 órdenes."""
    from itertools import permutations

    for orden in permutations("12345", 3):
        cfg = EnigmaConfig("".join(orden), "B", "ADU", "AAA")
        m = _maquina_externa(cfg)
        nuestras = position_trace(cfg, 1000)
        for esperado in nuestras:
            m.key_press("A")
            assert m.get_display() == esperado
