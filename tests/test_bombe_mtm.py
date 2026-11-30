"""Co-simulación de la Bombe-MTM contra la referencia en Python (Etapa 4).

1. E4: la MTM de descifrado (bmb_decrypt → enc_letter) produce, letra por
   letra, lo mismo que enigma_ref.encrypt en 1,000 mensajes aleatorios.
2. La MTM completa (carga, poda, odómetro, comparador, registro) deja en T5
   exactamente lo que predice search_reference, en los tres modos.
"""

from __future__ import annotations

import random
from functools import cache

import pytest

from bombe import gen_bombe_mtm as gb
from bombe.bombe import (
    ORDERS,
    base26,
    encode_input,
    expected_t5,
    parse_t5,
    run_bombe_mtm,
    search_reference,
)
from engine.mtm import MTM
from enigma.enigma_ref import EnigmaConfig, encrypt, initial_positions, step
from spec.alphabet import UPPER
from tests.test_enigma_propiedades import config_aleatoria


@cache
def decrypt_machine(fused: bool) -> MTM:
    return MTM(gb.bmb_decrypt(fused))


def descifrar_mtm(cfg: EnigmaConfig, c: str, fused: bool = True):
    r = decrypt_machine(fused).run([cfg.to_t1(), "⊢" + c + "⊣", "⊢", "", ""], max_steps=10**7)
    assert r.accepted, r.reason
    return r


@pytest.mark.parametrize("fused, casos", [(True, 1000), (False, 200)])
def test_cosimulacion_letra_por_letra(fused: bool, casos: int) -> None:
    rng = random.Random(4242 + fused)
    for _ in range(casos):
        cfg = config_aleatoria(rng)
        c = "".join(rng.choices(UPPER, k=rng.randint(1, 40)))
        r = descifrar_mtm(cfg, c, fused)
        assert r.tape(2) == "⊢" + encrypt(c, cfg) + "⊣", cfg
        # T1 termina con las posiciones avanzadas |c| veces (estado interno)
        pos = initial_positions(cfg)
        for _ in c:
            pos = step(cfg.rotors, pos)
        assert r.tape(0) == cfg.with_positions(pos).to_t1()
        # todos los cabezales en casa
        assert r.head_abs(0) == 0 and r.head_abs(1) == 0 and r.head_abs(2) == 0


def test_pasos_por_letra_constantes_sin_plugboard() -> None:
    """Sin cables, cada letra cuesta exactamente lo mismo: T(n) es lineal en n."""
    cfg = EnigmaConfig("123", "B", "AAA", "AAA")
    pasos = [descifrar_mtm(cfg, "A" * n).steps for n in (1, 2, 10, 20)]
    por_letra = {(pasos[i] - pasos[0]) // (n - 1) for i, n in ((1, 2), (2, 10), (3, 20))}
    assert len(por_letra) == 1


# --- Odómetro ----------------------------------------------------------------


def test_odometro_recorre_las_17576_posiciones_y_termina() -> None:
    m = MTM(gb.bmb_odometer(False))
    cfg = EnigmaConfig("123", "B", "AAA")
    for n in range(1, 26**3):
        r = m.run([cfg.to_t1(), "", "", "", ""])
        assert r.state == "bmb_odometer_sig" and r.head_abs(0) == 0
        cfg = EnigmaConfig.from_t1(r.tape(0))
        assert cfg.positions == base26(n, 3)
    assert m.run([cfg.to_t1(), "", "", "", ""]).state == "bmb_odometer_agotado"


def test_odometro_con_ordenes_recorre_los_60_ordenes() -> None:
    m = MTM(gb.bmb_odometer(True))
    vistos = []
    cfg = EnigmaConfig("123", "B", "ZZZ")
    while True:
        vistos.append(cfg.rotors)
        r = m.run([cfg.to_t1(), "", "", "", ""])
        if r.state.endswith("_agotado"):
            break
        cfg = EnigmaConfig.from_t1(r.tape(0))
        assert cfg.positions == "AAA"
        cfg = EnigmaConfig(cfg.rotors, "B", "ZZZ")
    assert vistos == ORDERS


# --- Máquina completa contra el oráculo ----------------------------------------


def caso(rng: random.Random, antes: int, crib_len: int, presente: bool = True):
    """Mensaje cifrado con clave real κ y κ0 = κ retrocedida `antes` posiciones."""
    verdad = config_aleatoria(rng, max_cables=6)
    plano = "".join(rng.choices(UPPER, k=rng.randint(crib_len + 2, 30)))
    i = rng.randrange(len(plano) - crib_len + 1)
    crib = plano[i : i + crib_len] if presente else "".join(rng.choices(UPPER, k=crib_len))
    c = encrypt(plano, verdad)
    idx = sum((ord(ch) - 65) * 26**k for k, ch in enumerate(reversed(verdad.positions)))
    pos0 = base26(max(0, idx - antes), 3)
    cfg0 = EnigmaConfig(verdad.rotors, verdad.reflector, pos0, verdad.rings, verdad.plugboard)
    return cfg0, c, crib


def comparar(cfg0, c, crib, variant, exhaustive=False, orders=False):
    ref = search_reference(cfg0, c, crib, exhaustive=exhaustive, orders=orders)
    r = run_bombe_mtm(cfg0, c, crib, variant=variant)
    assert r.status == ref.status, (cfg0, c, crib)
    assert r.t5 == expected_t5(ref)
    assert r.t3 == "⊢" + ref.last_plain + "⊣"
    assert r.t4 == "⊢" + crib + "⊣"
    return r, ref


def test_bombe_completa_aceptacion_20_casos() -> None:
    rng = random.Random(9001)
    for _ in range(20):
        cfg0, c, crib = caso(rng, antes=rng.randint(0, 25), crib_len=rng.randint(6, 10))
        r, ref = comparar(cfg0, c, crib, "bombe_main")
        assert r.status == "accept"
        assert parse_t5(r.t5)["records"] == ref.records


def test_bombe_completa_rechazo_hasta_agotar() -> None:
    """κ0 cerca del final (ZY?): recorre lo que queda y termina en RECHAZO."""
    rng = random.Random(77)
    for _ in range(5):
        cfg0, c, crib = caso(rng, 0, 8, presente=False)
        cfg0 = EnigmaConfig(
            cfg0.rotors, cfg0.reflector, "ZY" + rng.choice(UPPER), cfg0.rings, cfg0.plugboard
        )
        r, _ref = comparar(cfg0, c, crib, "bombe_main")
        assert r.status == "reject" and r.t5.endswith("✗⊣")


def test_bombe_completa_modo_exhaustivo_cuenta_falsos_positivos() -> None:
    """Crib de 2 letras: varias configuraciones coinciden por azar."""
    rng = random.Random(31337)
    total = 0
    for _ in range(4):
        cfg0, c, crib = caso(rng, 0, 2)
        cfg0 = EnigmaConfig(
            cfg0.rotors, cfg0.reflector, "ZW" + rng.choice(UPPER), cfg0.rings, cfg0.plugboard
        )
        _r, ref = comparar(cfg0, c, crib, "bombe_main_exh", exhaustive=True)
        total += len(ref.records)
    assert total > 0  # hubo coincidencias registradas y la MTM las reprodujo todas


def test_bombe_completa_cruza_ordenes_de_rotores() -> None:
    """Con orders=True la enumeración pasa de un orden al siguiente."""
    rng = random.Random(5)
    verdad = EnigmaConfig("125", "C", "AAC", "QWE", (("X", "Y"),))
    plano = "".join(rng.choices(UPPER, k=20))
    c = encrypt(plano, verdad)
    cfg0 = EnigmaConfig("124", "C", "ZZX", "QWE", (("X", "Y"),))  # 3 posiciones antes del cambio
    r, ref = comparar(cfg0, c, plano[5:13], "bombe_main_ord", orders=True)
    assert r.status == "accept" and ref.found.rotors == "125"


def test_crib_vacio_se_rechaza_en_la_carga() -> None:
    r = load_crib_vacio()
    assert r.status == "reject" and r.steps < 100


def load_crib_vacio():
    from bombe.bombe import load_machine

    x = encode_input(EnigmaConfig(), "ABC", "")
    return load_machine().run(["", x, "", "", ""])


def test_entrada_y_cintas_tras_la_carga() -> None:
    """ctl_load: T1 = ⊢κ0⊣, T2 = ⊢c⊣ (con blancos a la izquierda), T4 = ⊢w⊣."""
    cfg = EnigmaConfig("542", "C", "QRS", "XYZ", (("A", "B"), ("C", "D")))
    m = MTM(gb.ctl_load())
    r = m.run(["", encode_input(cfg, "HOLA", "OL"), "", "", ""])
    assert r.accepted
    assert r.tape(0) == cfg.to_t1() and r.tape(1) == "⊢HOLA⊣" and r.tape(3) == "⊢OL⊣"
    assert r.tape(1, strip=False).startswith("_" * len(cfg.to_t1()[1:-1]))
    assert [r.tapes[i][r.heads[i]] for i in (0, 1, 3)] == ["⊢", "⊢", "⊢"]
