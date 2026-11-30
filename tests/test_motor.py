"""Pruebas del motor MTM, composición y trazas (Etapa 2)."""

from __future__ import annotations

import json
import random

import pytest

from engine.builder import T1, T2, Builder
from engine.compose import call, loop_while, sequence
from engine.examples import ejemplo_bucle, ejemplo_wcw
from engine.mtm import MTM, MTMError, save_machine
from engine.trace import render_line, run_with_trace, to_dot
from spec.alphabet import UPPER


def cintas(*contenidos: str) -> list[str]:
    return list(contenidos) + [""] * (5 - len(contenidos))


# --- Ejemplo w#w: aceptar, rechazar, tiempo lineal --------------------------

WCW = MTM(ejemplo_wcw())


@pytest.mark.parametrize("w", ["", "A", "ABC", "WETTERBERICHT"])
def test_wcw_acepta(w: str) -> None:
    r = WCW.run(cintas(f"{w}#{w}"))
    assert r.status == "accept" and r.state == "ctl_acc"


@pytest.mark.parametrize("x", ["ABC#ABD", "ABC#AB", "AB#ABC", "ABC", "#A", "A#"])
def test_wcw_rechaza(x: str) -> None:
    assert WCW.run(cintas(x)).status == "reject"


def test_wcw_rechazo_implicito_reporta_motivo() -> None:
    r = WCW.run(cintas("AB#AC"))
    assert r.status == "reject" and "rechazo implícito" in r.reason


def test_wcw_tiempo_y_espacio_lineales() -> None:
    """T(n) = 3|w| + 4 pasos exactos para la entrada w#w (n = 2|w|+1)."""
    for n in (1, 10, 100, 1000):
        w = "".join(random.Random(n).choices(UPPER, k=n))
        r = WCW.run(cintas(f"{w}#{w}"))
        assert r.accepted
        assert r.steps == 3 * n + 4
        assert r.cells_visited()[0] == 2 * n + 2  # T1: entrada + un blanco
        assert r.cells_visited()[1] == n + 2  # T2: ⊢ + copia + un blanco


def test_max_steps_detiene_un_bucle() -> None:
    r = MTM(ejemplo_bucle()).run(cintas(), max_steps=1000)
    assert r.status == "timeout" and r.steps == 1000
    assert r.cells_visited()[0] == 1001


def test_cinta_infinita_a_la_izquierda() -> None:
    b = Builder("ctl_izq")
    b.set_start("ctl_q")
    b.add_accept("ctl_f")
    b.walk("ctl_q", "ctl_w", T1, 3, "L", "ctl_m")
    b.rule("ctl_w", "ctl_f", write={T1: "Z"})
    r = MTM(b.build()).run(cintas("A"))
    assert r.accepted and r.tape(0) == "Z__A" and r.head_abs(0) == -3


# --- Validación --------------------------------------------------------------


def maquina_minima(**cambios) -> dict:
    d = {
        "name": "ctl_min",
        "k": 2,
        "states": ["ctl_q", "ctl_f"],
        "start": "ctl_q",
        "accept": ["ctl_f"],
        "reject": [],
        "blank": "_",
        "delta": [
            {
                "q": "ctl_q",
                "read": ["A", "*"],
                "q2": "ctl_f",
                "write": ["*", "*"],
                "move": ["R", "S"],
            }
        ],
    }
    d.update(cambios)
    return d


def test_valida_y_acepta_maquina_minima() -> None:
    MTM(maquina_minima(), schema=True)


@pytest.mark.parametrize(
    "delta_extra",
    [
        # misma lectura exacta
        {"q": "ctl_q", "read": ["A", "*"], "q2": "ctl_q", "write": ["*", "*"], "move": ["S", "S"]},
        # comodín que se solapa con A
        {"q": "ctl_q", "read": ["*", "B"], "q2": "ctl_q", "write": ["*", "*"], "move": ["S", "S"]},
        # todo comodín
        {"q": "ctl_q", "read": ["*", "*"], "q2": "ctl_q", "write": ["*", "*"], "move": ["S", "S"]},
    ],
)
def test_detecta_no_determinismo(delta_extra: dict) -> None:
    d = maquina_minima()
    d["delta"].append(delta_extra)
    with pytest.raises(MTMError, match="no determinista"):
        MTM(d)


def test_no_confunde_reglas_disjuntas_con_comodines() -> None:
    d = maquina_minima()
    d["delta"].append(
        {"q": "ctl_q", "read": ["B", "*"], "q2": "ctl_q", "write": ["*", "*"], "move": ["S", "S"]}
    )
    MTM(d)  # A,* y B,* no se solapan


@pytest.mark.parametrize(
    "cambio, mensaje",
    [
        ({"states": ["q", "ctl_f"], "start": "q"}, "prefijo"),
        ({"states": ["ctl_q✓", "ctl_f"], "start": "ctl_q✓"}, "no permitidos"),
        ({"accept": ["ctl_x"]}, "no declarado"),
        ({"k": 3}, "longitud"),
    ],
)
def test_errores_de_validacion(cambio: dict, mensaje: str) -> None:
    d = maquina_minima(**cambio)
    if "states" in cambio:
        d["delta"][0]["q"] = cambio["start"]
    with pytest.raises(MTMError, match=mensaje):
        MTM(d)


def test_estado_de_paro_sin_transiciones() -> None:
    d = maquina_minima()
    d["delta"].append(
        {"q": "ctl_f", "read": ["*", "*"], "q2": "ctl_f", "write": ["*", "*"], "move": ["S", "S"]}
    )
    with pytest.raises(MTMError, match="paro"):
        MTM(d)


def test_tamano_cuenta_la_expansion_de_comodines() -> None:
    assert MTM(maquina_minima()).size() == {"states": 2, "rules": 1, "delta": 64}


def test_guardar_y_cargar(tmp_path) -> None:
    p = tmp_path / "ctl_ejemplo_wcw.mtm.json"
    save_machine(ejemplo_wcw(), p)
    m = MTM.load(p, schema=True)
    assert m.run(cintas("AB#AB")).accepted
    assert json.loads(p.read_text(encoding="utf-8"))["name"] == "ctl_ejemplo_wcw"


# --- Composición -------------------------------------------------------------


def escribe(nombre: str, letra: str) -> dict:
    """Submáquina: escribe `letra` en T2 y avanza T2."""
    b = Builder(nombre)
    b.set_start(f"{nombre}_q")
    b.add_accept(f"{nombre}_f")
    b.rule(f"{nombre}_q", f"{nombre}_f", write={T2: letra}, move={T2: "R"})
    return b.build()


def test_sequence_y_call_sin_colisiones() -> None:
    sub = escribe("enc_w", "X")
    m = sequence("enc_seq", [call(sub, "enc_a"), call(sub, "enc_b"), escribe("enc_y", "Y")])
    r = MTM(m).run(cintas())
    assert r.accepted and r.tape(1) == "XXY"
    assert [c["machine"] for c in m["meta"]["components"]] == ["enc_w", "enc_w", "enc_y"]


def test_sequence_detecta_colision_de_prefijos() -> None:
    sub = escribe("enc_w", "X")
    with pytest.raises(MTMError, match="colisión"):
        sequence("enc_seq", [sub, sub])


def test_loop_while_recorre_la_entrada() -> None:
    """Mientras T1 lea una letra: copiarla a T2 (cuerpo) y avanzar T1."""
    b = Builder("enc_cuerpo")
    b.set_start("enc_c_q")
    b.add_accept("enc_c_f")
    for x in UPPER:
        b.rule("enc_c_q", "enc_c_f", read={T1: x}, write={T2: x}, move={T1: "R", T2: "R"})
    m = loop_while("enc_bucle", b.build(), T1, UPPER, ["_"])
    r = MTM(m).run(cintas("ENIGMA"))
    assert r.accepted and r.tape(1) == "ENIGMA" and r.steps == 6 * 2 + 1


# --- Trazas y diagramas ----------------------------------------------------


def test_traza_jsonl_tiene_un_paso_por_linea(tmp_path) -> None:
    p = tmp_path / "traza.jsonl"
    r = run_with_trace(WCW, cintas("AB#AB"), p)
    lineas = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
    assert len(lineas) == r.steps + 1 and lineas[-1]["fin"] == "accept"
    assert lineas[0]["q"] == "ctl_wcw_ini" and len(lineas[0]["cintas"]) == 5
    assert "T1: [A]B#AB" in render_line(lineas[0])


def test_diagrama_dot() -> None:
    dot = to_dot(ejemplo_wcw())
    assert dot.startswith('digraph "ctl_ejemplo_wcw"') and "doublecircle" in dot
