"""Generador de la función δ de la Enigma como submáquinas enc_* (Etapa 3).

Convenciones comunes de todas las submáquinas (spec/encoding.md):

- T1 contiene la configuración ⊢ROT#REF#POS#ANI#PLUG⊣ con celdas fijas:
  rotor i en la celda 1+i, reflector en 5, posición i en 7+i, anillo i en
  11+i, plugboard desde 15 (i = 0 izquierdo, 1 medio, 2 derecho).
- El cabezal de T1 entra y sale en la celda 0 (⊢).
- El "registro" de trabajo es la celda de T3 bajo su cabezal: contiene la
  letra que viaja por la ruta de la señal. Cada subrutina la lee y la
  reescribe. Así ninguna subrutina necesita guardar la letra en el estado.
- La aritmética mod 26 se hace con tablas en el control finito (una regla
  por combinación de símbolos leídos), en O(1) pasos por operación.

Submáquinas generadas (todas k = 5):

  enc_shift_{fwd,back}_{l,m,r}  T3 ← T3 ± d,  d = posición − anillo del rotor
  enc_perm_{fwd,back}_{l,m,r}   T3 ← ρ(T3) o ρ⁻¹(T3) según el rotor de T1
  enc_rotor_{fwd,back}_{l,m,r}  ρ' = π₋d ∘ ρ ∘ π_d, por composición de las dos anteriores
  enc_rotorfus_*                misma función ρ' en un solo barrido (optimización)
  enc_reflect                   T3 ← U(T3) con el reflector de T1
  enc_plug                      T3 ← S(T3) recorriendo el campo de plugboard
  enc_step                      avance de rotores con muescas y doble paso
  enc_letter                    una letra de T2 a T3 con la ruta completa

Ejecutar: python -m enigma.gen_enigma_mtm   → escribe enigma/machines/*.mtm.json
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from engine.builder import T1, T2, T3, Builder
from engine.compose import call, sequence
from engine.mtm import save_machine
from enigma.wirings import REFLECTORS, ROTORS
from spec.alphabet import (
    FIELD_SEP,
    LEFT_END,
    RECORD_SEP,
    RIGHT_END,
    ROTOR_DIGITS,
    UPPER,
    value_letter,
)

OUT = Path(__file__).resolve().parent / "machines"

# Celdas fijas de T1 (encoding.md §3.1); i = 0 izq., 1 medio, 2 der.
CELL_ROTOR = (1, 2, 3)
CELL_REFLECTOR = 5
CELL_POS = (7, 8, 9)
CELL_RING = (11, 12, 13)
CELL_PLUG = 15
SIDE = "lmr"  # sufijo de nombre por rotor

# Símbolos que pueden aparecer en T1.
T1_SYMBOLS: tuple[str, ...] = UPPER + ROTOR_DIGITS + (FIELD_SEP, RECORD_SEP, LEFT_END, RIGHT_END)

Machine = dict[str, Any]


def L(v: int) -> str:
    """Letra de un valor mod 26 (abreviatura local)."""
    return value_letter(v)


def _return_home(b: Builder, q: str, done: str, cell: int, tag: str) -> None:
    """Desde la celda `cell` de T1 regresa a la celda 0 (contando celdas)."""
    if cell == 0:
        b.rule(q, done)  # ya está en ⊢: un paso sin movimiento
    else:
        b.walk(q, done, T1, cell, "L", tag)


# ---------------------------------------------------------------------------
# Desplazamientos y permutaciones
# ---------------------------------------------------------------------------


def enc_shift(r: int, sign: int) -> Machine:
    """T3 ← T3 + sign·d,  d = pos_r − anillo_r (mod 26).  22 + 2r pasos."""
    name = f"enc_shift_{'fwd' if sign > 0 else 'back'}_{SIDE[r]}"
    b = Builder(name, description=f"T3 ← T3 {'+' if sign > 0 else '−'} (posición − anillo) del rotor {SIDE[r]}")
    p = name
    q0 = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    at_pos = f"{p}_enpos"
    b.walk(q0, at_pos, T1, CELL_POS[r], "R", f"{p}_ir")
    for v in range(26):  # leer la posición: se guarda en el estado
        b.rule(at_pos, f"{p}_p{v}_0", read={T1: L(v)}, move={T1: "R"})
        b.walk(f"{p}_p{v}_0", f"{p}_p{v}_an", T1, CELL_RING[r] - CELL_POS[r] - 1, "R", f"{p}_p{v}_w")
        for u in range(26):  # leer el anillo: el estado pasa a guardar d
            b.rule(f"{p}_p{v}_an", f"{p}_d{(v - u) % 26}", read={T1: L(u)}, move={T1: "L"})
    back = f"{p}_vuelta"
    for d in range(26):  # aplicar ±d al registro de T3
        for x in range(26):
            b.rule(f"{p}_d{d}", back, read={T3: L(x)}, write={T3: L(x + sign * d)}, move={T1: "L"})
    _return_home(b, back, done, CELL_RING[r] - 2, f"{p}_reg")
    return b.build()


def enc_perm(r: int, inverse: bool) -> Machine:
    """T3 ← ρ(T3) (o ρ⁻¹) del rotor cuyo dígito está en la celda 1+r de T1."""
    name = f"enc_perm_{'back' if inverse else 'fwd'}_{SIDE[r]}"
    b = Builder(name, description=f"T3 ← ρ{'⁻¹' if inverse else ''}(T3) del rotor {SIDE[r]}")
    p = name
    q0 = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    at = f"{p}_enrot"
    b.walk(q0, at, T1, CELL_ROTOR[r], "R", f"{p}_ir")
    back = f"{p}_vuelta"
    for rid, spec in ROTORS.items():
        table = spec.backward if inverse else spec.forward
        for x in range(26):
            b.rule(at, back, read={T1: rid, T3: L(x)}, write={T3: L(table[x])}, move={T1: "L"})
    _return_home(b, back, done, CELL_ROTOR[r] - 1, f"{p}_reg")
    return b.build()


def enc_rotor(r: int, inverse: bool) -> Machine:
    """ρ'_r (o su inversa) = enc_shift_back ∘ enc_perm ∘ enc_shift_fwd (composición)."""
    name = f"enc_rotor_{'back' if inverse else 'fwd'}_{SIDE[r]}"
    return sequence(
        name,
        [
            call(enc_shift(r, +1), f"{name}_sf"),
            call(enc_perm(r, inverse), f"{name}_pm"),
            call(enc_shift(r, -1), f"{name}_sb"),
        ],
        description=f"Rotor {SIDE[r]} {'inverso' if inverse else 'directo'}: π₋d ∘ ρ{'⁻¹' if inverse else ''} ∘ π_d",
    )


def enc_rotor_fused(r: int, inverse: bool) -> Machine:
    """Misma función que enc_rotor en un solo barrido: lee posición y anillo,
    guarda d en el estado, regresa a la celda del rotor y aplica
    ρ(x + d) − d con una sola regla por (d, rotor, x)."""
    name = f"enc_rotorfus_{'back' if inverse else 'fwd'}_{SIDE[r]}"
    b = Builder(name, description=f"Rotor {SIDE[r]} {'inverso' if inverse else 'directo'} en un barrido")
    p = name
    q0 = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    at_pos = f"{p}_enpos"
    b.walk(q0, at_pos, T1, CELL_POS[r], "R", f"{p}_ir")
    for v in range(26):
        b.rule(at_pos, f"{p}_p{v}_0", read={T1: L(v)}, move={T1: "R"})
        b.walk(f"{p}_p{v}_0", f"{p}_p{v}_an", T1, CELL_RING[r] - CELL_POS[r] - 1, "R", f"{p}_p{v}_w")
        for u in range(26):
            b.rule(f"{p}_p{v}_an", f"{p}_d{(v - u) % 26}_0", read={T1: L(u)}, move={T1: "L"})
    back = f"{p}_vuelta"
    for d in range(26):
        # de la celda (anillo − 1) a la celda del rotor, llevando d en el estado
        b.walk(f"{p}_d{d}_0", f"{p}_d{d}_rot", T1, CELL_RING[r] - 1 - CELL_ROTOR[r], "L", f"{p}_d{d}_w")
        for rid, spec in ROTORS.items():
            table = spec.backward if inverse else spec.forward
            for x in range(26):
                y = (table[(x + d) % 26] - d) % 26
                b.rule(f"{p}_d{d}_rot", back, read={T1: rid, T3: L(x)}, write={T3: L(y)}, move={T1: "L"})
    _return_home(b, back, done, CELL_ROTOR[r] - 1, f"{p}_reg")
    return b.build()


# ---------------------------------------------------------------------------
# Reflector, plugboard y avance
# ---------------------------------------------------------------------------


def enc_reflect() -> Machine:
    """T3 ← U(T3), con U el reflector cuya letra está en la celda 5 de T1."""
    b = Builder("enc_reflect", description="T3 ← U(T3) (reflector B o C según T1)")
    p = "enc_reflect"
    q0 = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    at = f"{p}_enref"
    b.walk(q0, at, T1, CELL_REFLECTOR, "R", f"{p}_ir")
    back = f"{p}_vuelta"
    for ref, u in REFLECTORS.items():
        for x in range(26):
            b.rule(at, back, read={T1: ref, T3: L(x)}, write={T3: L(u[x])}, move={T1: "L"})
    _return_home(b, back, done, CELL_REFLECTOR - 1, f"{p}_reg")
    return b.build()


def enc_plug() -> Machine:
    """T3 ← S(T3): recorre los pares 'ab;cd;…' del campo de plugboard.

    Estados del recorrido (x = letra del registro, que nunca sale de T3):
      A: en la 1.ª letra a de un par. x = a → M; si no → N.  ⊣ → regresar.
      M: en la 2.ª letra b: escribe b en T3 y regresa.
      N: en b: si x = b → G (retrocede a a); si no → S.
      G: en a: escribe a en T3 y regresa.
      S: en el separador: ';' → A;  ⊣ → regresar.
    Como cada letra aparece a lo sumo una vez, basta el primer intercambio.
    """
    b = Builder("enc_plug", description="T3 ← S(T3) (plugboard como involución parcial)")
    p = "enc_plug"
    q0 = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    A, M, N, G, S, home = (f"{p}_{s}" for s in ("A", "M", "N", "G", "S", "casa"))
    b.walk(q0, A, T1, CELL_PLUG, "R", f"{p}_ir")
    b.rule(A, home, read={T1: RIGHT_END}, move={T1: "L"})
    for a in UPPER:
        for x in UPPER:
            b.rule(A, M if x == a else N, read={T1: a, T3: x}, move={T1: "R"})
    for c in UPPER:
        b.rule(M, home, read={T1: c}, write={T3: c}, move={T1: "L"})
        b.rule(G, home, read={T1: c}, write={T3: c}, move={T1: "L"})
        for x in UPPER:
            b.rule(N, G if x == c else S, read={T1: c, T3: x}, move={T1: "L" if x == c else "R"})
    b.rule(S, A, read={T1: RECORD_SEP}, move={T1: "R"})
    b.rule(S, home, read={T1: RIGHT_END}, move={T1: "L"})
    b.scan(home, done, T1, "L", stop=[LEFT_END], alphabet=T1_SYMBOLS)
    return b.build()


def enc_step() -> Machine:
    """Avance de rotores ANTES de cifrar (muescas y doble paso).

    Lee el rotor medio y el derecho (celdas 2 y 3) y guarda sus muescas en el
    estado; lee la posición del medio (celda 8): D = está en su muesca; lee la
    del derecho (celda 9): C = está en su muesca, y la incrementa siempre.
    Luego: si D, incrementa medio e izquierdo; si no y C, solo el medio.
    """
    b = Builder("enc_step", description="Avance de rotores con muescas y doble paso")
    p = "enc_step"
    q0 = b.set_start(f"{p}_q0")
    done = b.add_accept(f"{p}_fin")
    c_mid = f"{p}_enrotm"
    b.walk(q0, c_mid, T1, CELL_ROTOR[1], "R", f"{p}_ir")
    for im in ROTOR_DIGITS:
        b.rule(c_mid, f"{p}_m{im}", read={T1: im}, move={T1: "R"})
        for ir in ROTOR_DIGITS:
            s0 = f"{p}_m{im}r{ir}_0"
            b.rule(f"{p}_m{im}", s0, read={T1: ir}, move={T1: "R"})
            at = f"{p}_m{im}r{ir}_pos"
            b.walk(s0, at, T1, CELL_POS[1] - CELL_ROTOR[2] - 1, "R", f"{p}_m{im}r{ir}_w")
            for pm in range(26):
                dbl = int(pm == ROTORS[im].notch)
                b.rule(at, f"{p}_D{dbl}r{ir}", read={T1: L(pm)}, move={T1: "R"})
    inc_ml, inc_m, none = f"{p}_incML", f"{p}_incM", f"{p}_nada"
    for dbl in (0, 1):
        for ir in ROTOR_DIGITS:
            for pr in range(26):
                carry = pr == ROTORS[ir].notch
                nxt = inc_ml if dbl else (inc_m if carry else none)
                b.rule(f"{p}_D{dbl}r{ir}", nxt, read={T1: L(pr)}, write={T1: L(pr + 1)}, move={T1: "L"})
    inc_l = f"{p}_incL"
    for v in range(26):
        b.rule(inc_ml, inc_l, read={T1: L(v)}, write={T1: L(v + 1)}, move={T1: "L"})
        b.rule(inc_l, f"{p}_r6", read={T1: L(v)}, write={T1: L(v + 1)}, move={T1: "L"})
        b.rule(inc_m, f"{p}_r7", read={T1: L(v)}, write={T1: L(v + 1)}, move={T1: "L"})
    b.walk(f"{p}_r6", done, T1, CELL_POS[0] - 1, "L", f"{p}_v6")
    b.walk(f"{p}_r7", done, T1, CELL_POS[0], "L", f"{p}_v7")
    b.walk(none, done, T1, CELL_POS[1], "L", f"{p}_v8")
    return b.build()


def enc_copy() -> Machine:
    """Carga el registro: T3 ← letra de T2 bajo el cabezal."""
    b = Builder("enc_copy", description="T3 ← T2 (carga la letra cifrada en el registro)")
    q0 = b.set_start("enc_copy_q0")
    done = b.add_accept("enc_copy_fin")
    for x in UPPER:
        b.rule(q0, done, read={T2: x}, write={T3: x})
    return b.build()


def enc_advance() -> Machine:
    """Avanza T2 y T3 a la siguiente letra."""
    b = Builder("enc_advance", description="T2 y T3 a la derecha")
    q0 = b.set_start("enc_advance_q0")
    done = b.add_accept("enc_advance_fin")
    b.rule(q0, done, move={T2: "R", T3: "R"})
    return b.build()


def enc_letter(fused: bool = True) -> Machine:
    """Una letra: T3 ← E_t(T2) con avance previo, y T2, T3 avanzan.

    Ruta: copiar, avanzar rotores, S, R, M, L, U, L⁻¹, M⁻¹, R⁻¹, S.
    `fused` elige la versión de un barrido de los rotores (misma función).
    """
    rot = enc_rotor_fused if fused else enc_rotor
    name = "enc_letter" if fused else "enc_letter_comp"
    parts = [
        call(enc_copy(), f"{name}_copia"),
        call(enc_step(), f"{name}_avance"),
        call(enc_plug(), f"{name}_plug1"),
        call(rot(2, False), f"{name}_r_fwd"),
        call(rot(1, False), f"{name}_m_fwd"),
        call(rot(0, False), f"{name}_l_fwd"),
        call(enc_reflect(), f"{name}_refl"),
        call(rot(0, True), f"{name}_l_back"),
        call(rot(1, True), f"{name}_m_back"),
        call(rot(2, True), f"{name}_r_back"),
        call(enc_plug(), f"{name}_plug2"),
        call(enc_advance(), f"{name}_sig"),
    ]
    m = sequence(
        name,
        parts,
        description="E_t = S∘R⁻¹∘M⁻¹∘L⁻¹∘U∘L∘M∘R∘S con avance previo; una letra de T2 a T3",
    )
    m["meta"]["rotores"] = "un barrido (enc_rotorfus)" if fused else "compuestos (enc_rotor)"
    return m


def all_machines() -> list[Machine]:
    ms: list[Machine] = []
    for r in range(3):
        for sign in (+1, -1):
            ms.append(enc_shift(r, sign))
        for inv in (False, True):
            ms.append(enc_perm(r, inv))
            ms.append(enc_rotor(r, inv))
            ms.append(enc_rotor_fused(r, inv))
    ms += [enc_reflect(), enc_plug(), enc_step(), enc_copy(), enc_advance()]
    ms += [enc_letter(fused=True), enc_letter(fused=False)]
    return ms


def main() -> None:
    from engine.mtm import MTM

    OUT.mkdir(parents=True, exist_ok=True)
    print(f"{'máquina':<24}{'|Q|':>7}{'reglas':>9}")
    for m in all_machines():
        save_machine(m, OUT / f"{m['name']}.mtm.json")
        s = MTM(m).size()
        print(f"{m['name']:<24}{s['states']:>7}{s['rules']:>9}")


if __name__ == "__main__":
    main()
