"""Pruebas de los extras (Etapa 5): conversión a una cinta, nivel F,
modo Bombe real; y la prueba de sistema completa del nivel M (lenta)."""

from __future__ import annotations

import itertools
import random

import pytest

from bombe.bombe import expected_t5, run_bombe_mtm, search_reference
from bombe.diagonal_board import run_bombe
from bombe.fast import search_fast
from bombe.menu import best_alignment, build_menu
from engine.builder import T1, Builder
from engine.examples import ejemplo_wcw
from engine.mtm import MTM
from engine.multi2single import compare
from enigma import gen_enigma_mtm as ge
from enigma.enigma_ref import EnigmaConfig, encrypt
from spec.alphabet import UPPER
from tests.test_enigma_propiedades import config_aleatoria

# --- Conversión a una cinta ------------------------------------------------------


@pytest.mark.parametrize("entrada", ["#", "AB#AB", "ABCDEFGH#ABCDEFGH", "AB#AC", "ABC#AB", "A"])
def test_una_cinta_misma_salida_que_la_mtm(entrada: str) -> None:
    assert compare(MTM(ejemplo_wcw()), [entrada, "", "", "", ""])["igual"]


def test_una_cinta_maneja_cinta_infinita_a_la_izquierda() -> None:
    b = Builder("ctl_izq")
    b.set_start("ctl_q")
    b.add_accept("ctl_f")
    b.walk("ctl_q", "ctl_w", T1, 3, "L", "ctl_m")
    b.rule("ctl_w", "ctl_f", write={T1: "Z"})
    r = compare(MTM(b.build()), ["A", "", "", "", ""])
    assert r["igual"]


def test_una_cinta_simula_la_enigma() -> None:
    """enc_letter en una sola cinta da la misma letra que en k cintas."""
    m = MTM(ge.enc_letter(True))
    rng = random.Random(8)
    for _ in range(5):
        cfg = config_aleatoria(rng, max_cables=4)
        tapes = [cfg.to_t1(), rng.choice(UPPER), "_", "", ""]
        assert compare(m, tapes)["igual"]


def test_factor_cuadratico_en_wcw() -> None:
    """Para w#w la MTM es lineal y la simulación de una cinta crece ~ n²:
    al duplicar n, los pasos de una cinta se multiplican por ≈ 4."""
    wcw = MTM(ejemplo_wcw())
    pasos = []
    for n in (16, 32, 64):
        w = "A" * n
        pasos.append(compare(wcw, [f"{w}#{w}", "", "", "", ""])["pasos_1"])
    for a, b in itertools.pairwise(pasos):
        assert 3.5 < b / a < 4.5


# --- Nivel F: motor acelerado == oráculo == MTM ---------------------------------


def test_fast_igual_a_referencia_aleatorio() -> None:
    rng = random.Random(21)
    for k in range(30):
        verdad = config_aleatoria(rng, 8)
        plano = "".join(rng.choices(UPPER, k=rng.randint(5, 25)))
        i = rng.randrange(len(plano) - 2)
        crib = plano[i : i + rng.randint(1, 4)]
        cfg0 = EnigmaConfig(
            verdad.rotors,
            verdad.reflector,
            "".join(rng.choices(UPPER, k=3)),
            verdad.rings,
            verdad.plugboard,
        )
        c = encrypt(plano, verdad)
        for exh in (False, True):
            a = search_reference(cfg0, c, crib, exhaustive=exh)
            b = search_fast(cfg0, c, crib, exhaustive=exh)
            assert (a.status, a.tried, a.records, a.last_plain) == (
                b.status,
                b.tried,
                b.records,
                b.last_plain,
            )


def test_fast_igual_a_la_mtm_cruzando_ordenes() -> None:
    verdad = EnigmaConfig("125", "C", "AAC", "QWE", (("X", "Y"),))
    plano = "".join(random.Random(5).choices(UPPER, k=20))
    c = encrypt(plano, verdad)
    cfg0 = EnigmaConfig("124", "C", "ZZX", "QWE", (("X", "Y"),))
    f = search_fast(cfg0, c, plano[5:13], orders=True)
    r = run_bombe_mtm(cfg0, c, plano[5:13], variant="bombe_main_ord")
    assert r.t5 == expected_t5(f)


# --- Modo Bombe real ---------------------------------------------------------------

PLUGS10 = tuple(tuple(p) for p in ["AV", "BS", "CG", "DL", "FU", "HZ", "IN", "KM", "OW", "RX"])
CLAVE = EnigmaConfig("253", "B", "QEV", "BUL", PLUGS10)
CLARO = "WETTERBERICHTFUERDIEDEUTSCHEBUCHTXKEINEBESONDERENEREIGNISSE"


def test_menu_cuenta_ciclos() -> None:
    c = encrypt(CLARO, CLAVE)
    menu = build_menu(c, CLARO[:33], 0)
    assert (
        len(menu.edges) == 33
        and menu.cycles == len(menu.edges) - len(menu.letters) + menu.components
    )
    with pytest.raises(ValueError):
        build_menu("AB", "AX", 0)  # A→A: alineación imposible


def test_bombe_real_encuentra_posicion_y_clavijas_sin_enumerar_plugboard() -> None:
    c = encrypt(CLARO, CLAVE)
    menu = build_menu(c, CLARO[:33], 0)
    r = run_bombe(CLAVE, c, CLARO[:33], menu, true_key=CLAVE)
    verdaderas = [s for s in r.stops if s.true_stop]
    assert len(verdaderas) == 1 and verdaderas[0].position == "QEV" and verdaderas[0].verified
    real = dict(PLUGS10) | {b: a for a, b in PLUGS10}
    assert all(real.get(L, L) == x for L, x in verdaderas[0].steckers.items())


def test_best_alignment_respeta_la_poda() -> None:
    c = encrypt(CLARO, CLAVE)
    i, _menu = best_alignment(c, "WETTERBERICHT")
    assert all(c[i + j] != "WETTERBERICHT"[j] for j in range(13))


# --- Prueba de sistema completa del nivel M (≈ 1-2 min por caso) ------------------


@pytest.mark.lento
@pytest.mark.parametrize("nombre", ["accept", "reject", "falso"])
def test_sistema_nivel_m_completo(nombre: str) -> None:
    from demo.casos import CASOS, CIFRADO, CLAVE_REAL, KAPPA0

    caso = CASOS[nombre]
    ref = search_reference(KAPPA0, CIFRADO, caso.crib)
    r = run_bombe_mtm(KAPPA0, CIFRADO, caso.crib)
    assert r.t5 == expected_t5(ref)
    if nombre == "accept":
        assert r.status == "accept" and r.parsed["records"][0][0] == CLAVE_REAL.to_t1()
    elif nombre == "reject":
        assert r.status == "reject" and r.parsed["N"] == 26**3
    else:
        assert r.status == "accept" and r.parsed["records"][0][0] != CLAVE_REAL.to_t1()
