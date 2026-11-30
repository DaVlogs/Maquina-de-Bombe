"""Vectores de prueba obligatorios (Anexo B.5) y un mensaje histórico."""

from __future__ import annotations

import pytest

from enigma.enigma_ref import EnigmaConfig, encrypt, position_trace
from enigma.wirings import REFLECTORS, ROTORS


def test_vector_base_bdzgo() -> None:
    """I-II-III, reflector B, anillos AAA, posiciones AAA: AAAAA → BDZGO."""
    assert encrypt("AAAAA", EnigmaConfig("123", "B", "AAA", "AAA")) == "BDZGO"


def test_vector_base_es_reciproco() -> None:
    assert encrypt("BDZGO", EnigmaConfig("123", "B", "AAA", "AAA")) == "AAAAA"


def test_doble_paso_adu() -> None:
    """Posiciones ADU con I-II-III: ADV → AEW → BFX (el medio avanza dos veces seguidas)."""
    assert position_trace(EnigmaConfig("123", "B", "ADU", "AAA"), 3) == ["ADV", "AEW", "BFX"]


@pytest.mark.parametrize(
    ("rotores", "inicio", "esperado"),
    [
        ("123", "AAU", ["AAV", "ABW"]),  # derecho III llega a V y arrastra al medio
        (
            "123",
            "AEA",
            ["BFB", "BFC"],
        ),  # medio II en su muesca E: doble paso sin arrastre del derecho
        ("231", "AAQ", ["ABR", "ABS"]),  # derecho I en su muesca Q: arrastra al medio
        (
            "145",
            "AJZ",
            ["BKA", "BKB"],
        ),  # medio IV en J y derecho V en Z: el medio avanza solo una vez
    ],
)
def test_avance_casos_de_borde(rotores: str, inicio: str, esperado: list[str]) -> None:
    assert position_trace(EnigmaConfig(rotores, "B", inicio, "AAA"), len(esperado)) == esperado


def test_cableados_son_permutaciones_con_inversa() -> None:
    for spec in ROTORS.values():
        assert sorted(spec.forward) == list(range(26))
        assert all(spec.backward[spec.forward[x]] == x for x in range(26))


def test_reflectores_involucion_sin_puntos_fijos() -> None:
    for u in REFLECTORS.values():
        assert all(u[u[x]] == x and u[x] != x for x in range(26))


def test_mensaje_historico_barbarossa_parte_1() -> None:
    """Mensaje de la Operación Barbarossa (1941), parte 1.

    Fuente: transcripción de Frode Weierud y Geoff Sullivan (cryptocellar.com),
    reproducida en las pruebas de py-enigma. Rotores II-IV-V, reflector B,
    anillos BUL, plugboard AV BS CG DL FU HZ IN KM OW RX. Indicador: posición
    básica WXC, clave de mensaje cifrada KCH. Se omite la Kenngruppe (5 letras).
    """
    sheet = {
        "rotors": "245",
        "reflector": "B",
        "rings": "BUL",
        "plugboard": tuple(
            (p[0], p[1]) for p in ["AV", "BS", "CG", "DL", "FU", "HZ", "IN", "KM", "OW", "RX"]
        ),
    }
    msg_key = encrypt("KCH", EnigmaConfig(positions="WXC", **sheet))
    cifrado = (
        "RFUGZ EDPUD NRGYS ZRCXN UYTPO MRMBO FKTBZ REZKM LXLVE FGUEY SIOZV "
        "EQMIK UBPMM YLKLT TDEIS MDICA GYKUA CTCDO MOHWX MUUIA UBSTS LRNBZ "
        "SZWNR FXWFY SSXJZ VIJHI DISHP RKLKA YUPAD TXQSP INQMA TLPIF SVKDA "
        "SCTAC DPBOP VHJK"
    ).replace(" ", "")[5:]
    claro = (
        "AUFKL XABTE ILUNG XVONX KURTI NOWAX KURTI NOWAX NORDW ESTLX SEBEZ "
        "XSEBE ZXUAF FLIEG ERSTR ASZER IQTUN GXDUB ROWKI XDUBR OWKIX OPOTS "
        "CHKAX OPOTS CHKAX UMXEI NSAQT DREIN ULLXU HRANG ETRET ENXAN GRIFF "
        "XINFX RGTX"
    ).replace(" ", "")
    assert encrypt(cifrado, EnigmaConfig(positions=msg_key, **sheet)) == claro
