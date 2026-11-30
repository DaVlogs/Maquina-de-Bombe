"""Composición de máquinas: call (expansión en línea), sequence y loop_while.

Todas las operaciones producen otra MTM ordinaria (sin pila ni llamadas
reales): las submáquinas se copian con estados renombrados y sus estados de
aceptación (puntos de salida) se identifican con el estado siguiente.

Reglas de seguridad:
- Los estados de las partes deben ser disjuntos (chequeo de colisiones).
- Todo estado conserva un prefijo válido (enc_, bmb_, ctl_).
- Un punto de salida no puede tener transiciones propias (es un paro).
"""

from __future__ import annotations

import copy
from typing import Any, Iterable, Mapping, Sequence

from engine.mtm import MTMError, WILDCARD
from spec.alphabet import BLANK, STATE_PREFIXES

Machine = dict[str, Any]


def _check_prefix(name: str) -> None:
    if not name.startswith(STATE_PREFIXES):
        raise MTMError(f"nombre sin prefijo válido: {name}")


def call(m: Machine, instance: str) -> Machine:
    """Copia de `m` con todos sus estados renombrados `instance__estado`.

    Es la "llamada" a una subrutina: expansión en línea, sin pila.
    """
    _check_prefix(instance)
    ren = {s: f"{instance}__{s}" for s in m["states"]}
    out = copy.deepcopy(m)
    out["name"] = instance
    out["states"] = [ren[s] for s in m["states"]]
    out["start"] = ren[m["start"]]
    out["accept"] = [ren[s] for s in m["accept"]]
    out["reject"] = [ren[s] for s in m["reject"]]
    for t in out["delta"]:
        t["q"], t["q2"] = ren[t["q"]], ren[t["q2"]]
    meta = out.setdefault("meta", {})
    meta["instance_of"] = m["name"]
    return out


def link(
    name: str,
    parts: Sequence[Machine],
    start: str,
    wiring: Mapping[str, str],
    accept: Iterable[str],
    reject: Iterable[str] = (),
    extra_rules: Iterable[Mapping[str, Any]] = (),
    extra_states: Iterable[str] = (),
    description: str = "",
) -> Machine:
    """Une partes con estados disjuntos.

    wiring: estado de salida → estado destino. Cada transición que llegaba a
    una salida se redirige al destino y la salida desaparece de Q.
    """
    _check_prefix(name)
    k = parts[0]["k"]
    owner: dict[str, str] = {}
    for p in parts:
        if p["k"] != k:
            raise MTMError(f"{name}: las partes tienen distinto número de cintas")
        for s in p["states"]:
            if s in owner:
                raise MTMError(f"{name}: colisión de estados '{s}' entre {owner[s]} y {p['name']}")
            owner[s] = p["name"]
    for s in extra_states:
        if s in owner:
            raise MTMError(f"{name}: colisión del estado nuevo '{s}'")
        owner[s] = name
    for s in owner:
        _check_prefix(s)

    def target(s: str) -> str:
        seen = set()
        while s in wiring:  # admite cadenas salida → salida → destino
            if s in seen:
                raise MTMError(f"{name}: ciclo en el cableado en {s}")
            seen.add(s)
            s = wiring[s]
        return s

    delta: list[dict[str, Any]] = []
    for p in parts:
        for t in p["delta"]:
            if t["q"] in wiring:
                raise MTMError(f"{name}: la salida {t['q']} tiene transiciones")
            t2 = dict(t)
            t2["q2"] = target(t["q2"])
            delta.append(t2)
    for t in extra_rules:
        t2 = dict(t)
        t2["q2"] = target(t2["q2"])
        delta.append(t2)
    states = [s for s in owner if s not in wiring]
    start = target(start)
    if start not in states:
        raise MTMError(f"{name}: estado inicial desconocido {start}")
    states.remove(start)
    states.insert(0, start)
    out: Machine = {
        "name": name,
        "k": k,
        "states": states,
        "start": start,
        "accept": [target(s) for s in accept],
        "reject": [target(s) for s in reject],
        "blank": BLANK,
    }
    if description:
        out["description"] = description
    out["meta"] = {
        "components": [
            {
                "instance": p["name"],
                "machine": p.get("meta", {}).get("instance_of", p["name"]),
                "states": len(p["states"]),
                "rules": len(p["delta"]),
            }
            for p in parts
        ],
        "wiring": {s: target(s) for s in wiring},
    }
    out["delta"] = delta
    return out


def sequence(name: str, parts: Sequence[Machine], description: str = "") -> Machine:
    """M1 ; M2 ; … ; Mn: cada salida de Mi continúa en el inicio de Mi+1."""
    wiring: dict[str, str] = {}
    for a, b in zip(parts, parts[1:]):
        for s in a["accept"]:
            wiring[s] = b["start"]
    return link(
        name,
        parts,
        start=parts[0]["start"],
        wiring=wiring,
        accept=parts[-1]["accept"],
        reject=[s for p in parts for s in p["reject"]],
        description=description,
    )


def loop_while(
    name: str,
    body: Machine,
    tape: int,
    continue_symbols: Iterable[str],
    exit_symbols: Iterable[str],
    description: str = "",
) -> Machine:
    """mientras (símbolo bajo el cabezal `tape` ∈ continue_symbols) ejecutar body.

    Crea el estado de prueba `{name}__test` y la salida `{name}__exit`. Un
    símbolo que no esté en ninguno de los dos conjuntos produce rechazo implícito.
    """
    k = body["k"]
    test, exit_ = f"{name}__test", f"{name}__exit"
    cont, ex = set(continue_symbols), set(exit_symbols)
    if cont & ex:
        raise MTMError(f"{name}: los símbolos de continuar y salir se intersectan")

    def r(sym: str, q2: str) -> dict[str, Any]:
        read = [WILDCARD] * k
        read[tape] = sym
        return {"q": test, "read": read, "q2": q2, "write": [WILDCARD] * k, "move": ["S"] * k}

    rules = [r(s, body["start"]) for s in sorted(cont)] + [r(s, exit_) for s in sorted(ex)]
    return link(
        name,
        [body],
        start=test,
        wiring={s: test for s in body["accept"]},
        accept=[exit_],
        reject=body["reject"],
        extra_rules=rules,
        extra_states=[test, exit_],
        description=description,
    )
