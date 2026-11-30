"""Generador de la Bombe-MTM (Etapa 4): búsqueda de clave con k = 5 cintas.

Flujo (Anexo C.1 del Workpath, con las decisiones de la Etapa 0):

  ctl_load      reparte la entrada x = κ0 # c # w de T2 en T1, T2 y T4
  bmb_init      escribe ⊢ en T3 y el encabezado de T5: ⊢AAAAA#AAA#AA#
  bmb_prune     poda por no autocifrado: máscara de alineaciones en T5
  ┌► bmb_save    copia POS de T1 a T5 (posición inicial) y N ← N + 1
  │  bmb_decrypt mientras T2 lea letra: enc_letter (T2 → T3, avanza T1)
  │  bmb_restore restaura POS de T1 desde T5
  │  bmb_crib    compara T3 con T4 en cada alineación permitida
  │     ├─ coincide → bmb_record (escribe ✓ cfg # AL en T5) → ctl_acc
  │     └─ no       → bmb_odometer: siguiente configuración en T1
  └──────────────── siguiente │ agotado → bmb_final (✗) → ctl_rej

Modo `exhaustive=True` (para medir falsos positivos): registra todas las
coincidencias y acepta al final si hubo al menos una.
Opción `orders=True`: el odómetro también recorre los 60 órdenes de rotores.

Posición "casa" de los cabezales entre fases: T1, T3, T4, T5 en la celda 0
(⊢); T2 sobre su ⊢ (después de la carga queda donde estaba el último #).

Ejecutar: python -m bombe.gen_bombe_mtm   → escribe bombe/*.mtm.json
"""

from __future__ import annotations

from itertools import permutations
from pathlib import Path
from typing import Any

from engine.builder import T1, T2, T3, T4, T5, Builder
from engine.compose import call, link, loop_while
from engine.mtm import save_machine
from enigma.gen_enigma_mtm import CELL_POS, T1_SYMBOLS, enc_letter
from spec.alphabet import (
    BLANK,
    CHECK,
    CROSS,
    FIELD_SEP,
    LEFT_END,
    RECORD_SEP,
    RIGHT_END,
    ROTOR_DIGITS,
    UPPER,
    value_letter,
)

OUT = Path(__file__).resolve().parent
Machine = dict[str, Any]

MARK = "x"  # marca temporal (minúscula: "posición de cabezal virtual", Contrato 3)
T2_SYMBOLS = UPPER + (LEFT_END, RIGHT_END, BLANK)
T4_SYMBOLS = UPPER + (LEFT_END, RIGHT_END)
T5_SYMBOLS = UPPER + ROTOR_DIGITS + (FIELD_SEP, RECORD_SEP, LEFT_END, RIGHT_END, CHECK, CROSS, MARK)

# Encabezado de T5 (encoding.md §5): celdas fijas.
T5_N = (1, 2, 3, 4, 5)  # configuraciones probadas, base 26
T5_S = (7, 8, 9)  # posición inicial de la candidata actual
T5_AL = (11, 12)  # alineación (se calcula al registrar)
T5_MASK = 14  # primera celda de la máscara de poda
HEADER = LEFT_END + "AAAAA" + FIELD_SEP + "AAA" + FIELD_SEP + "AA" + FIELD_SEP

ORDERS = ["".join(p) for p in permutations(ROTOR_DIGITS, 3)]  # 60, orden lexicográfico


def _scan(b: Builder, q: str, q_stop: str, read_tape: int, moves: dict[int, str],
          stop: tuple[str, ...], alphabet: tuple[str, ...], stop_moves: dict[int, str] | None = None) -> None:
    """Mientras la cinta `read_tape` no lea un símbolo de `stop`, mover las
    cintas de `moves`; al leerlo, pasar a q_stop (moviendo `stop_moves`)."""
    for s in dict.fromkeys(alphabet + stop):  # los símbolos de paro siempre tienen regla
        if s in stop:
            b.rule(q, q_stop, read={read_tape: s}, move=stop_moves or {})
        else:
            b.rule(q, q, read={read_tape: s}, move=moves)


def _home(b: Builder, q: str, done: str, tape: int, alphabet: tuple[str, ...], tag: str) -> None:
    """Lleva el cabezal de `tape` a la izquierda hasta ⊢."""
    _scan(b, q, done, tape, {tape: "L"}, (LEFT_END,), alphabet)


# ---------------------------------------------------------------------------
# Carga e inicialización
# ---------------------------------------------------------------------------


def ctl_load() -> Machine:
    """Reparte x = κ0 # c # w (en T2 desde la celda 0).

    T1 ← ⊢κ0⊣; T2 ← ⊢c⊣ (las celdas de κ0 y w quedan en blanco); T4 ← ⊢w⊣.
    Rechaza si el crib w es vacío.
    """
    b = Builder("ctl_load", description="Reparte la entrada κ0#c#w en T1, T2 y T4")
    p = "ctl_load"
    q0 = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    rej = b.add_reject(f"{p}_rej")
    b.rule(q0, f"{p}_k0", write={T1: LEFT_END}, move={T1: "R"})
    body = UPPER + ROTOR_DIGITS + (RECORD_SEP,)
    for i in range(5):
        for s in body:
            b.rule(f"{p}_k{i}", f"{p}_k{i}", read={T2: s}, write={T1: s, T2: BLANK}, move={T1: "R", T2: "R"})
        if i < 4:
            b.rule(f"{p}_k{i}", f"{p}_k{i + 1}", read={T2: FIELD_SEP},
                   write={T1: FIELD_SEP, T2: BLANK}, move={T1: "R", T2: "R"})
        else:  # el 5.º # cierra κ0 y se vuelve el ⊢ de T2
            b.rule(f"{p}_k4", f"{p}_c", read={T2: FIELD_SEP}, write={T1: RIGHT_END, T2: LEFT_END}, move={T2: "R"})
    for s in UPPER:
        b.rule(f"{p}_c", f"{p}_c", read={T2: s}, move={T2: "R"})
    b.rule(f"{p}_c", f"{p}_w0", read={T2: FIELD_SEP}, write={T2: RIGHT_END, T4: LEFT_END}, move={T2: "R", T4: "R"})
    b.rule(f"{p}_w0", rej, read={T2: BLANK})  # crib vacío
    for s in UPPER:
        for st in (f"{p}_w0", f"{p}_w"):
            b.rule(st, f"{p}_w", read={T2: s}, write={T4: s, T2: BLANK}, move={T2: "R", T4: "R"})
    b.rule(f"{p}_w", f"{p}_h4", read={T2: BLANK}, write={T4: RIGHT_END})
    _home(b, f"{p}_h4", f"{p}_h2", T4, T4_SYMBOLS, f"{p}_h4")
    _home(b, f"{p}_h2", f"{p}_h1", T2, T2_SYMBOLS, f"{p}_h2")
    _home(b, f"{p}_h1", done, T1, T1_SYMBOLS, f"{p}_h1")
    return b.build()


def bmb_init() -> Machine:
    """T3 ← ⊢ ; T5 ← ⊢AAAAA#AAA#AA# (cabezal de T5 queda en la celda 14)."""
    b = Builder("bmb_init", description="Marca T3 y escribe el encabezado de T5")
    p = "bmb_init"
    q = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    b.rule(q, f"{p}_h0", write={T3: LEFT_END})
    for j, s in enumerate(HEADER):
        nxt = done if j == len(HEADER) - 1 else f"{p}_h{j + 1}"
        b.rule(f"{p}_h{j}", nxt, write={T5: s}, move={T5: "R"})
    return b.build()


def bmb_prune() -> Machine:
    """Máscara de poda en T5 (una celda por alineación i = 0, 1, …):
    ✓ si c[i+j] ≠ w[j] para todo j; ✗ si alguna letra coincide (E(x) ≠ x
    hace imposible esa alineación). Termina con # y ⊣ y regresa a casa."""
    b = Builder("bmb_prune", description="Poda por no autocifrado: máscara de alineaciones")
    p = "bmb_prune"
    q = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    scan, rew, adv, end = f"{p}_scan", f"{p}_rew", f"{p}_adv", f"{p}_fin1"
    b.rule(q, scan, move={T2: "R", T4: "R"})
    b.rule(scan, rew, read={T4: RIGHT_END}, write={T5: CHECK}, move={T5: "R"})  # cabe sin conflicto
    conf = f"{p}_conf"  # hubo conflicto: falta confirmar que la alineación cabe
    b.rule(conf, rew, read={T4: RIGHT_END}, write={T5: CROSS}, move={T5: "R"})  # cabe: ✗
    for w in UPPER:
        b.rule(scan, end, read={T2: RIGHT_END, T4: w})  # ya no cabe: fin de la máscara
        b.rule(conf, end, read={T2: RIGHT_END, T4: w})
        for c in UPPER:
            b.rule(conf, conf, read={T2: c, T4: w}, move={T2: "R", T4: "R"})
            if c == w:
                b.rule(scan, conf, read={T2: c, T4: w}, move={T2: "R", T4: "R"})
            else:
                b.rule(scan, scan, read={T2: c, T4: w}, move={T2: "R", T4: "R"})
    # regresar T2 y T4 juntos hasta que T4 lea ⊢, y avanzar a la siguiente alineación
    _scan(b, rew, adv, T4, {T2: "L", T4: "L"}, (LEFT_END,), T4_SYMBOLS, {T2: "R", T4: "R"})
    b.rule(adv, scan, move={T2: "R"})
    b.rule(end, f"{p}_fin2", write={T5: FIELD_SEP}, move={T5: "R"})
    b.rule(f"{p}_fin2", f"{p}_h2", write={T5: RIGHT_END})
    _home(b, f"{p}_h2", f"{p}_h4", T2, T2_SYMBOLS, f"{p}_h2")
    _home(b, f"{p}_h4", f"{p}_h5", T4, T4_SYMBOLS, f"{p}_h4")
    _home(b, f"{p}_h5", done, T5, T5_SYMBOLS, f"{p}_h5")
    return b.build()


# ---------------------------------------------------------------------------
# Ciclo por candidata
# ---------------------------------------------------------------------------


def _copy_pos(name: str, src: int, dst: int, increment_n: bool) -> Machine:
    """Copia las 3 celdas POS (7..9) de `src` a `dst` (T1 ↔ T5) y regresa."""
    b = Builder(name)
    p = name
    q = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    b.walk_tapes(q, f"{p}_c0", {T1: "R", T5: "R"}, CELL_POS[0], f"{p}_ir")
    for j in range(3):
        nxt = f"{p}_c{j + 1}"
        for s in UPPER:
            b.rule(f"{p}_c{j}", nxt, read={src: s}, write={dst: s}, move={T1: "R", T5: "R"})
    if not increment_n:
        b.walk_tapes(f"{p}_c3", done, {T1: "L", T5: "L"}, CELL_POS[2] + 1, f"{p}_reg")
        return b.build()
    # N ← N + 1 (base 26, celdas 1..5 de T5, la más significativa a la izquierda)
    b.walk_tapes(f"{p}_c3", f"{p}_t1", {T1: "L", T5: "L"}, CELL_POS[2] + 1 - T5_N[-1], f"{p}_reg")
    b.walk(f"{p}_t1", f"{p}_inc", T1, T5_N[-1], "L", f"{p}_r1")
    for v in range(26):
        if v == 25:
            b.rule(f"{p}_inc", f"{p}_inc", read={T5: "Z"}, write={T5: "A"}, move={T5: "L"})
        else:
            b.rule(f"{p}_inc", f"{p}_h5", read={T5: value_letter(v)}, write={T5: value_letter(v + 1)})
    b.rule(f"{p}_inc", done, read={T5: LEFT_END})  # desbordamiento (no ocurre con |K| < 26⁵)
    _home(b, f"{p}_h5", done, T5, T5_SYMBOLS, f"{p}_h5")
    return b.build()


def bmb_save() -> Machine:
    m = _copy_pos("bmb_save", T1, T5, increment_n=True)
    m["description"] = "S ← POS de T1 (posición inicial de la candidata) y N ← N + 1"
    return m


def bmb_restore() -> Machine:
    m = _copy_pos("bmb_restore", T5, T1, increment_n=False)
    m["description"] = "POS de T1 ← S (deshace el avance de rotores del descifrado)"
    return m


def bmb_decrypt(fused: bool = True) -> Machine:
    """T3 ← E(T2) letra por letra con enc_letter; luego ⊣ en T3 y a casa."""
    b = Builder("bmb_dec_ini")
    b.set_start("bmb_dec_ini_q0")
    b.add_accept("bmb_dec_ini_fin")
    b.rule("bmb_dec_ini_q0", "bmb_dec_ini_fin", move={T2: "R", T3: "R"})
    ini = b.build()
    letter = call(enc_letter(fused), "enc_L")
    loop = loop_while("bmb_dec_loop", letter, T2, UPPER, [RIGHT_END])
    b = Builder("bmb_dec_fin")
    q = b.set_start("bmb_dec_fin_q0")
    done = b.add_accept("bmb_dec_fin_fin")
    b.rule(q, "bmb_dec_fin_rew", write={T3: RIGHT_END})
    _scan(b, "bmb_dec_fin_rew", done, T2, {T2: "L", T3: "L"}, (LEFT_END,), T2_SYMBOLS)
    fin = b.build()
    return link(
        "bmb_decrypt",
        [ini, loop, fin],
        start=ini["start"],
        wiring={ini["accept"][0]: loop["start"], loop["accept"][0]: fin["start"]},
        accept=fin["accept"],
        description="Descifra T2 completo hacia T3 con enc_letter (la Enigma como subautómata)",
    )


def bmb_crib() -> Machine:
    """Compara T3 con T4 en cada alineación con ✓ en la máscara de T5.

    Salidas: bmb_crib_match (T5 queda sobre la celda de la alineación que
    coincidió; los demás cabezales en casa) y bmb_crib_fail (todos en casa).
    """
    b = Builder("bmb_crib", description="Comparador de crib con poda (máscara de T5)")
    p = "bmb_crib"
    q = b.set_start(f"{p}_q0")
    match = b.add_accept(f"{p}_match")
    fail = b.add_accept(f"{p}_fail")
    mask, cmp_, rew, adv = f"{p}_mask", f"{p}_cmp", f"{p}_rew", f"{p}_adv"
    b.rule(q, f"{p}_ir", move={T2: "R", T3: "R", T4: "R"})
    b.walk(f"{p}_ir", mask, T5, T5_MASK, "R", f"{p}_ir5")
    b.rule(mask, mask, read={T5: CROSS}, move={T2: "R", T3: "R", T5: "R"})  # alineación podada
    b.rule(mask, cmp_, read={T5: CHECK})
    b.rule(mask, f"{p}_f2", read={T5: FIELD_SEP})  # fin de la máscara: no hubo coincidencia
    b.rule(cmp_, f"{p}_m2", read={T4: RIGHT_END})  # todo el crib coincidió
    for w in UPPER:
        for x in UPPER:
            if x == w:
                b.rule(cmp_, cmp_, read={T3: x, T4: w}, move={T2: "R", T3: "R", T4: "R"})
            else:
                b.rule(cmp_, rew, read={T3: x, T4: w})
    _scan(b, rew, adv, T4, {T2: "L", T3: "L", T4: "L"}, (LEFT_END,), T4_SYMBOLS, {T2: "R", T3: "R", T4: "R"})
    b.rule(adv, mask, move={T2: "R", T3: "R", T5: "R"})
    # regreso a casa: en coincidencia T5 se queda en su celda de la máscara
    for tag, last in (("m", match), ("f", fail)):
        _scan(b, f"{p}_{tag}2", f"{p}_{tag}4", T2, {T2: "L", T3: "L"}, (LEFT_END,), T2_SYMBOLS)
        nxt = last if tag == "m" else f"{p}_f5"
        _home(b, f"{p}_{tag}4", nxt, T4, T4_SYMBOLS, f"{p}_{tag}4")
    _home(b, f"{p}_f5", fail, T5, T5_SYMBOLS, f"{p}_f5")
    return b.build()


def bmb_record() -> Machine:
    """Escribe el registro ✓ ROT#REF#POS#ANI#PLUG # AL al final de T5.

    Entrada: T5 sobre la celda i de la máscara (la alineación que coincidió).
    1) AL ← i: se marca la celda con x y la marca se desplaza a la izquierda
       una celda por vuelta, incrementando AL (celdas 11-12) en cada vuelta;
       el símbolo original bajo la marca viaja en el estado (✓ o ✗).
    2) Copia T1 (ya restaurada: es la configuración inicial) al final de T5.
    3) Copia AL al final (cada letra viaja en el estado) y restablece AL = AA.
    """
    b = Builder("bmb_record", description="Registro de la configuración ganadora en T5")
    p = "bmb_record"
    q = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    mask_syms = (CHECK, CROSS)
    nm = {CHECK: "ok", CROSS: "no"}  # nombres ASCII para los estados (Contrato 2)
    # 1) Conteo con marca móvil. Estado en la marca: f"{p}_en{nm[o]}" con o = original.
    b.rule(q, f"{p}_en{nm[CHECK]}", write={T5: MARK})
    for o in mask_syms:
        b.rule(f"{p}_en{nm[o]}", f"{p}_izq", write={T5: o}, move={T5: "L"})
    for s in mask_syms:  # la celda de la izquierda pasa a tener la marca
        b.rule(f"{p}_izq", f"{p}_vi{nm[s]}", read={T5: s}, write={T5: MARK}, move={T5: "L"})
        # viaje al encabezado: pasar ✓/✗ hasta el # de la celda 13, luego a la celda 12
        _scan(b, f"{p}_vi{nm[s]}", f"{p}_al{nm[s]}", T5, {T5: "L"}, (FIELD_SEP,), mask_syms, {T5: "L"})
        for v in range(26):  # AL ← AL + 1
            if v == 25:
                b.rule(f"{p}_al{nm[s]}", f"{p}_al{nm[s]}", read={T5: "Z"}, write={T5: "A"}, move={T5: "L"})
            else:
                b.rule(f"{p}_al{nm[s]}", f"{p}_vd{nm[s]}", read={T5: value_letter(v)}, write={T5: value_letter(v + 1)})
        _scan(b, f"{p}_vd{nm[s]}", f"{p}_en{nm[s]}", T5, {T5: "R"}, (MARK,), UPPER + (FIELD_SEP,) + mask_syms + (MARK,))
    b.rule(f"{p}_izq", f"{p}_fin_cnt", read={T5: FIELD_SEP})  # la marca llegó al inicio: AL = i
    # 2) Al final de T5: ✓ y copia de T1.
    _scan(b, f"{p}_fin_cnt", f"{p}_w0", T5, {T5: "R"}, (RIGHT_END,), T5_SYMBOLS)
    b.rule(f"{p}_w0", f"{p}_cp", write={T5: CHECK}, move={T5: "R", T1: "R"})
    for s in T1_SYMBOLS:
        if s == RIGHT_END:
            b.rule(f"{p}_cp", f"{p}_t1h", read={T1: s}, write={T5: FIELD_SEP})
        elif s != LEFT_END:
            b.rule(f"{p}_cp", f"{p}_cp", read={T1: s}, write={T5: s}, move={T1: "R", T5: "R"})
    _home(b, f"{p}_t1h", f"{p}_d0", T1, T1_SYMBOLS, f"{p}_t1h")
    # 3) Copiar AL (celdas 11 y 12) al final; el final es el primer blanco.
    t5_all = T5_SYMBOLS + (BLANK,)
    for j, cell in enumerate(T5_AL):
        _home(b, f"{p}_d{j}", f"{p}_g{j}", T5, T5_SYMBOLS, f"{p}_d{j}")
        b.walk(f"{p}_g{j}", f"{p}_rd{j}", T5, cell, "R", f"{p}_g{j}w")
        nxt = f"{p}_d{j + 1}" if j == 0 else f"{p}_reset"
        for v in UPPER:
            carry = f"{p}_lleva{j}{v}"
            b.rule(f"{p}_rd{j}", carry, read={T5: v}, move={T5: "R"})
            _scan(b, carry, f"{p}_esc{j}{v}", T5, {T5: "R"}, (BLANK,), t5_all)
            b.rule(f"{p}_esc{j}{v}", nxt, write={T5: v})  # sin moverse: queda sobre la letra
    b.rule(f"{p}_reset", f"{p}_rs0", move={T5: "R"})
    b.rule(f"{p}_rs0", f"{p}_rs", write={T5: RIGHT_END})
    _home(b, f"{p}_rs", f"{p}_rs1", T5, T5_SYMBOLS, f"{p}_rs")
    b.walk(f"{p}_rs1", f"{p}_rs2", T5, T5_AL[0], "R", f"{p}_rsw")
    b.rule(f"{p}_rs2", f"{p}_rs3", write={T5: "A"}, move={T5: "R"})
    b.rule(f"{p}_rs3", f"{p}_rs4", write={T5: "A"})
    _home(b, f"{p}_rs4", done, T5, T5_SYMBOLS, f"{p}_rs4")
    return b.build()


def bmb_odometer(orders: bool = False) -> Machine:
    """Siguiente configuración en T1: POS + 1 en base 26 (derecho = menos
    significativo). Si POS vuelve a AAA: con orders=False el espacio está
    agotado; con orders=True se pasa al siguiente de los 60 órdenes de rotores
    (orden lexicográfico) y se agota después de 543."""
    name = "bmb_odometer_ord" if orders else "bmb_odometer"
    b = Builder(name, description="Odómetro: siguiente configuración candidata en T1")
    p = name
    q = b.set_start(f"{p}_q0")
    nxt = b.add_accept(f"{p}_sig")
    exhausted = b.add_accept(f"{p}_agotado")
    b.walk(q, f"{p}_inc", T1, CELL_POS[2], "R", f"{p}_ir")
    for v in range(25):
        b.rule(f"{p}_inc", f"{p}_h", read={T1: value_letter(v)}, write={T1: value_letter(v + 1)})
    b.rule(f"{p}_inc", f"{p}_inc", read={T1: "Z"}, write={T1: "A"}, move={T1: "L"})
    b.rule(f"{p}_inc", f"{p}_vuelta", read={T1: FIELD_SEP})  # POS dio la vuelta: ZZZ → AAA
    _home(b, f"{p}_h", nxt, T1, T1_SYMBOLS, f"{p}_h")
    if not orders:
        _home(b, f"{p}_vuelta", exhausted, T1, T1_SYMBOLS, f"{p}_hv")
        return b.build()
    _home(b, f"{p}_vuelta", f"{p}_o0", T1, T1_SYMBOLS, f"{p}_hv")
    b.rule(f"{p}_o0", f"{p}_o", move={T1: "R"})
    for d1 in ROTOR_DIGITS:  # leer el orden actual (3 dígitos) al estado
        b.rule(f"{p}_o", f"{p}_o{d1}", read={T1: d1}, move={T1: "R"})
        for d2 in ROTOR_DIGITS:
            if d2 == d1:
                continue
            b.rule(f"{p}_o{d1}", f"{p}_o{d1}{d2}", read={T1: d2}, move={T1: "R"})
            for d3 in ROTOR_DIGITS:
                if d3 in (d1, d2):
                    continue
                k = ORDERS.index(d1 + d2 + d3)
                if k == len(ORDERS) - 1:
                    b.rule(f"{p}_o{d1}{d2}", f"{p}_ha", read={T1: d3})
                    continue
                new = ORDERS[k + 1]
                b.rule(f"{p}_o{d1}{d2}", f"{p}_w{new}2", read={T1: d3}, write={T1: new[2]}, move={T1: "L"})
    for new in ORDERS[1:]:
        b.rule(f"{p}_w{new}2", f"{p}_w{new}1", write={T1: new[1]}, move={T1: "L"})
        b.rule(f"{p}_w{new}1", f"{p}_h", write={T1: new[0]})
    _home(b, f"{p}_ha", exhausted, T1, T1_SYMBOLS, f"{p}_ha")
    return b.build()


def bmb_final(exhaustive: bool) -> Machine:
    """Espacio agotado. Modo normal: escribe ✗ al final de T5 y rechaza.
    Modo exhaustivo: acepta si hay al menos un registro ✓; si no, ✗ y rechaza."""
    b = Builder("bmb_final", description="Fin de la enumeración")
    p = "bmb_final"
    q = b.set_start(f"{p}_q0")
    acc = b.add_accept(f"{p}_acc")
    rej = b.add_accept(f"{p}_rej")
    if exhaustive:
        b.walk(q, f"{p}_mask", T5, T5_MASK, "R", f"{p}_ir")
        _scan(b, f"{p}_mask", f"{p}_tras", T5, {T5: "R"}, (FIELD_SEP,), (CHECK, CROSS, FIELD_SEP), {T5: "R"})
        b.rule(f"{p}_tras", f"{p}_ha", read={T5: CHECK})
        b.rule(f"{p}_tras", f"{p}_x", read={T5: RIGHT_END})
        _home(b, f"{p}_ha", acc, T5, T5_SYMBOLS, f"{p}_ha")
    else:
        _scan(b, q, f"{p}_x", T5, {T5: "R"}, (RIGHT_END,), T5_SYMBOLS)
    b.rule(f"{p}_x", f"{p}_x2", write={T5: CROSS}, move={T5: "R"})
    b.rule(f"{p}_x2", f"{p}_hr", write={T5: RIGHT_END})
    _home(b, f"{p}_hr", rej, T5, T5_SYMBOLS, f"{p}_hr")
    return b.build()


# ---------------------------------------------------------------------------
# Ensamble
# ---------------------------------------------------------------------------


def bombe_main(exhaustive: bool = False, orders: bool = False, fused: bool = True) -> Machine:
    """MTM completa de la Bombe (k = 5)."""
    name = "bmb_main" + ("_exh" if exhaustive else "") + ("_ord" if orders else "")
    load, init, prune = ctl_load(), bmb_init(), bmb_prune()
    save, dec, restore = bmb_save(), bmb_decrypt(fused), bmb_restore()
    crib, record, odo, final = bmb_crib(), bmb_record(), bmb_odometer(orders), bmb_final(exhaustive)
    parts = [load, init, prune, save, dec, restore, crib, record, odo, final]
    acc, rej = "ctl_acc", "ctl_rej"
    wiring = {
        load["accept"][0]: init["start"],
        init["accept"][0]: prune["start"],
        prune["accept"][0]: save["start"],
        save["accept"][0]: dec["start"],
        dec["accept"][0]: restore["start"],
        restore["accept"][0]: crib["start"],
        "bmb_crib_match": record["start"],
        "bmb_crib_fail": odo["start"],
        record["accept"][0]: odo["start"] if exhaustive else acc,
        odo["accept"][0]: save["start"],  # siguiente
        odo["accept"][1]: final["start"],  # agotado
        "bmb_final_acc": acc,
        "bmb_final_rej": rej,
        load["reject"][0]: rej,  # crib vacío → el único estado de rechazo
    }
    m = link(
        name,
        parts,
        start=load["start"],
        wiring=wiring,
        accept=[acc],
        reject=[rej],
        extra_states=[acc, rej],
        description=(
            "Bombe-MTM de 5 cintas: T1 configuración, T2 cifrado, T3 descifrado tentativo, "
            "T4 crib, T5 registro. "
            + ("Modo exhaustivo. " if exhaustive else "Acepta en la primera coincidencia. ")
            + ("Recorre órdenes y posiciones." if orders else "Recorre posiciones (nivel M).")
        ),
    )
    m["meta"].update({"exhaustive": exhaustive, "orders": orders, "fused": fused})
    return m


def main() -> None:
    from engine.mtm import MTM

    files = {
        "odometer.mtm.json": bmb_odometer(False),
        "odometer_ord.mtm.json": bmb_odometer(True),
        "crib.mtm.json": bmb_crib(),
        "prune.mtm.json": bmb_prune(),
        "record.mtm.json": bmb_record(),
        "load.mtm.json": ctl_load(),
        "bombe_main.mtm.json": bombe_main(),
        "bombe_main_exh.mtm.json": bombe_main(exhaustive=True),
        "bombe_main_ord.mtm.json": bombe_main(orders=True),
    }
    print(f"{'archivo':<26}{'|Q|':>7}{'reglas':>9}{'|δ| expandida':>22}")
    for fname, m in files.items():
        save_machine(m, OUT / "machines" / fname)
        s = MTM(m).size()
        print(f"{fname:<26}{s['states']:>7}{s['rules']:>9}{s['delta']:>22,}")


if __name__ == "__main__":
    main()
