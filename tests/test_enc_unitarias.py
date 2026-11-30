"""Pruebas unitarias de las submáquinas enc_* contra enigma_ref (Etapa 3).

Cada subrutina se ejecuta con el motor MTM sobre cintas reales y su
resultado se compara con la función correspondiente de enigma_ref.
Además se verifica el contrato de cabezales: T1 vuelve a la celda 0 y el
registro de T3 no se mueve.
"""

from __future__ import annotations

import itertools
import random
from functools import cache

import pytest

from engine.mtm import MTM
from enigma import gen_enigma_mtm as gen
from enigma.enigma_ref import (
    EnigmaConfig,
    encrypt_value,
    initial_positions,
    plugboard_map,
    rotor_pass,
    step,
)
from enigma.wirings import REFLECTORS, ROTORS
from spec.alphabet import UPPER, letter_value, value_letter
from tests.test_enigma_propiedades import config_aleatoria

RNG_SEED = 777


@cache
def maquina(nombre: str, *args) -> MTM:
    return MTM(getattr(gen, nombre)(*args))


def ejecutar(m: MTM, cfg: EnigmaConfig, registro: str, t2: str = "A"):
    r = m.run([cfg.to_t1(), t2, registro, "", ""], max_steps=10_000)
    assert r.accepted, r.reason
    assert r.head_abs(0) == 0, "T1 debe regresar a la celda 0"
    assert r.head_abs(2) == 0, "el registro de T3 no se mueve"
    return r


# --- enc_shift: exhaustivo (26 letras × 26 posiciones × 26 anillos) ----------


@pytest.mark.parametrize("r", [0, 1, 2])
@pytest.mark.parametrize("sign", [+1, -1])
def test_shift_exhaustivo(r: int, sign: int) -> None:
    m = maquina("enc_shift", r, sign)
    pasos = set()
    for p, a, x in itertools.product(range(26), repeat=3):
        pos = ["A"] * 3
        rings = ["A"] * 3
        pos[r], rings[r] = value_letter(p), value_letter(a)
        cfg = EnigmaConfig("123", "B", "".join(pos), "".join(rings))
        res = ejecutar(m, cfg, value_letter(x))
        assert res.tape(2) == value_letter(x + sign * (p - a))
        assert res.tape(0) == cfg.to_t1()  # T1 intacta
        pasos.add(res.steps)
    assert pasos == {22 + 2 * r}  # tiempo constante, independiente de los datos


# --- enc_perm: exhaustivo (5 rotores × 26 letras) -----------------------------


@pytest.mark.parametrize("r", [0, 1, 2])
@pytest.mark.parametrize("inv", [False, True])
def test_perm_exhaustivo(r: int, inv: bool) -> None:
    m = maquina("enc_perm", r, inv)
    for rid in "12345":
        orden = ["1", "2", "3"]
        otros = [d for d in "12345" if d != rid][:2]
        orden = otros[:r] + [rid] + otros[r:]
        cfg = EnigmaConfig("".join(orden), "B")
        tabla = ROTORS[rid].backward if inv else ROTORS[rid].forward
        for x in range(26):
            assert ejecutar(m, cfg, value_letter(x)).tape(2) == value_letter(tabla[x])


# --- enc_rotor (compuesto) y enc_rotorfus: aleatorio, 3,000 casos cada uno -------


@pytest.mark.parametrize("nombre", ["enc_rotor", "enc_rotor_fused"])
@pytest.mark.parametrize("r", [0, 1, 2])
@pytest.mark.parametrize("inv", [False, True])
def test_rotor_contra_referencia(nombre: str, r: int, inv: bool) -> None:
    m = maquina(nombre, r, inv)
    rng = random.Random(RNG_SEED + r + 10 * inv)
    for _ in range(3000):
        cfg = config_aleatoria(rng)
        x = rng.randrange(26)
        pos = letter_value(cfg.positions[r])
        ring = letter_value(cfg.rings[r])
        esperado = rotor_pass(x, cfg.rotors[r], pos, ring, inverse=inv)
        assert ejecutar(m, cfg, value_letter(x)).tape(2) == value_letter(esperado)


# --- enc_reflect: exhaustivo ----------------------------------------------------


def test_reflect_exhaustivo() -> None:
    m = maquina("enc_reflect")
    for ref, u in REFLECTORS.items():
        for x in range(26):
            res = ejecutar(m, EnigmaConfig("123", ref), value_letter(x))
            assert res.tape(2) == value_letter(u[x]) and res.steps == 10


# --- enc_plug: 300 tableros aleatorios × 26 letras ------------------------------


def test_plug_contra_referencia() -> None:
    m = maquina("enc_plug")
    rng = random.Random(RNG_SEED)
    for _ in range(300):
        cfg = config_aleatoria(rng)
        s = plugboard_map(cfg.plugboard)
        for x in range(26):
            res = ejecutar(m, cfg, value_letter(x))
            assert res.tape(2) == value_letter(s[x]), (cfg.plugboard, x)
            assert res.tape(0) == cfg.to_t1()


def test_plug_vacio_es_identidad() -> None:
    m = maquina("enc_plug")
    for x in UPPER:
        assert ejecutar(m, EnigmaConfig(), x).tape(2) == x


# --- enc_step: exhaustivo en posiciones para 3 órdenes + aleatorio -------------


def _pos_txt(p: tuple[int, int, int]) -> str:
    return "".join(value_letter(v) for v in p)


@pytest.mark.parametrize("orden", ["123", "542", "314"])
def test_step_exhaustivo_17576_posiciones(orden: str) -> None:
    m = maquina("enc_step")
    for pos in itertools.product(range(26), repeat=3):
        cfg = EnigmaConfig(orden, "B", _pos_txt(pos))
        res = ejecutar(m, cfg, "A")
        esperado = EnigmaConfig(orden, "B", _pos_txt(step(orden, pos)))
        assert res.tape(0) == esperado.to_t1()


def test_step_todos_los_ordenes_aleatorio() -> None:
    m = maquina("enc_step")
    rng = random.Random(RNG_SEED)
    for orden in itertools.permutations("12345", 3):
        for _ in range(100):
            cfg = config_aleatoria(rng)
            cfg = EnigmaConfig(
                "".join(orden), cfg.reflector, cfg.positions, cfg.rings, cfg.plugboard
            )
            res = ejecutar(m, cfg, "A")
            nuevo = cfg.with_positions(step(cfg.rotors, initial_positions(cfg)))
            assert res.tape(0) == nuevo.to_t1()


def test_step_vector_doble_paso() -> None:
    m = maquina("enc_step")
    cfg = EnigmaConfig("123", "B", "ADU")
    vistos = []
    for _ in range(3):
        cfg = EnigmaConfig.from_t1(ejecutar(m, cfg, "A").tape(0))
        vistos.append(cfg.positions)
    assert vistos == ["ADV", "AEW", "BFX"]


# --- enc_letter: una letra completa (con avance), ambas variantes ----------------


@pytest.mark.parametrize("fused", [True, False])
def test_letter_contra_referencia(fused: bool) -> None:
    m = maquina("enc_letter", fused)
    rng = random.Random(RNG_SEED + fused)
    for _ in range(1500):
        cfg = config_aleatoria(rng)
        c = rng.choice(UPPER)
        res = m.run([cfg.to_t1(), c, "_", "", ""], max_steps=10_000)
        assert res.accepted
        pos = step(cfg.rotors, initial_positions(cfg))
        y = encrypt_value(letter_value(c), cfg, pos, plugboard_map(cfg.plugboard))
        assert res.tape(2) == value_letter(y)
        assert res.tape(0) == cfg.with_positions(pos).to_t1()
        assert res.head_abs(1) == 1 and res.head_abs(2) == 1  # T2 y T3 avanzan


def test_maquinas_generadas_son_deterministas() -> None:
    for mdict in gen.all_machines():
        MTM(mdict)  # estados, símbolos, longitudes y determinismo exacto
