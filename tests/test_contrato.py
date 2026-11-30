"""Pruebas de contrato: esquema de máquinas, alfabetos y formato de T1."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from enigma.enigma_ref import EnigmaConfig
from spec.alphabet import GAMMA, SIGMA, STATE_PREFIXES

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "spec" / "mtm_schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)

# Ejemplo literal del Contrato 1 del Workpath.
EJEMPLO_CONTRATO_1 = {
    "name": "enc_shift_fwd",
    "k": 5,
    "states": ["enc_q0", "enc_qf"],
    "start": "enc_q0",
    "accept": ["enc_qf"],
    "reject": [],
    "blank": "_",
    "delta": [
        {
            "q": "enc_q0",
            "read": ["A", "_", "_", "_", "_"],
            "q2": "enc_qf",
            "write": ["B", "_", "_", "_", "_"],
            "move": ["S", "S", "S", "S", "S"],
        }
    ],
}


def test_esquema_es_valido() -> None:
    Draft202012Validator.check_schema(SCHEMA)


def test_simbolos_del_esquema_igual_a_gamma() -> None:
    assert set(SCHEMA["$defs"]["symbol"]["enum"]) == GAMMA


def test_sigma_contenido_en_gamma_y_blanco_fuera_de_sigma() -> None:
    assert SIGMA < GAMMA
    assert "_" in GAMMA and "_" not in SIGMA
    assert len(SIGMA) == 33 and len(GAMMA) == 64


def test_ejemplo_del_contrato_valida() -> None:
    VALIDATOR.validate(EJEMPLO_CONTRATO_1)


@pytest.mark.parametrize(
    ("ruta", "valor"),
    [
        (("states", 0), "q0"),  # sin prefijo
        (("delta", 0, "read", 0), "@"),  # símbolo fuera de Γ
        (("delta", 0, "move", 0), "N"),  # movimiento inválido
        (("blank",), "B"),  # blanco distinto de _
    ],
)
def test_esquema_rechaza_maquinas_mal_formadas(ruta: tuple, valor: object) -> None:
    maquina = copy.deepcopy(EJEMPLO_CONTRATO_1)
    destino = maquina
    for clave in ruta[:-1]:
        destino = destino[clave]
    destino[ruta[-1]] = valor
    assert not VALIDATOR.is_valid(maquina)


def test_prefijos_del_contrato_2() -> None:
    assert STATE_PREFIXES == ("enc_", "bmb_", "ctl_")


def test_patron_de_simbolos_equivale_a_gamma_mas_comodin() -> None:
    import re

    patron = re.compile(SCHEMA["$defs"]["pattern"]["pattern"])
    for s in GAMMA | {"*"}:
        assert patron.match(s), s
    for s in ["@", "0", "6", "AB", "", "-", "]", " "]:
        assert not patron.match(s), s


# Toda máquina .mtm.json del repositorio debe validar contra el esquema y el
# motor (determinismo exacto). Las de más de 5,000 reglas tardan varios
# segundos con jsonschema y se marcan como `lento` (pytest -m lento).
MAQUINAS = sorted(p for p in ROOT.glob("**/*.mtm.json") if "lib" not in p.parts)


def _param(p: Path):
    grande = p.stat().st_size > 600_000
    return pytest.param(p, id=p.name, marks=[pytest.mark.lento] if grande else [])


@pytest.mark.parametrize("ruta", [_param(p) for p in MAQUINAS])
def test_maquinas_del_repositorio_validan(ruta: Path) -> None:
    from engine.mtm import MTM

    data = json.loads(ruta.read_text(encoding="utf-8"))
    VALIDATOR.validate(data)
    MTM(data)  # estados, longitudes y determinismo


# --- Formato de T1 (encoding.md §3.1) ---------------------------------------


def test_t1_formato_y_desplazamientos_fijos() -> None:
    cfg = EnigmaConfig("123", "B", "XYZ", "ABC", (("A", "B"), ("C", "D")))
    t1 = cfg.to_t1()
    assert t1 == "⊢123#B#XYZ#ABC#AB;CD⊣"
    assert t1[0] == "⊢" and t1[1:4] == "123" and t1[5] == "B"
    assert t1[7:10] == "XYZ" and t1[11:14] == "ABC" and t1[15:-1] == "AB;CD"
    assert all(t1[i] == "#" for i in (4, 6, 10, 14))
    assert set(t1) <= GAMMA


def test_t1_ida_y_vuelta_y_plugboard_vacio() -> None:
    for cfg in (
        EnigmaConfig(),
        EnigmaConfig("542", "C", "QEV", "ZZZ", (("Q", "W"),)),
    ):
        assert EnigmaConfig.from_t1(cfg.to_t1()) == cfg
    assert EnigmaConfig().to_t1() == "⊢123#B#AAA#AAA#⊣"


@pytest.mark.parametrize(
    "texto",
    [
        "⊢113#B#AAA#AAA#⊣",  # rotor repetido
        "⊢123#D#AAA#AAA#⊣",  # reflector inexistente
        "⊢123#B#AA#AAA#⊣",  # posiciones cortas
        "⊢123#B#AAA#AAA#AB;AC⊣",  # letra repetida en plugboard
        "⊢123#B#AAA#AAA#A⊣",  # par incompleto
        "⊢123#B#AAA#AAA⊣",  # faltan campos
    ],
)
def test_t1_invalido_se_rechaza(texto: str) -> None:
    with pytest.raises(ValueError):
        EnigmaConfig.from_t1(texto)
