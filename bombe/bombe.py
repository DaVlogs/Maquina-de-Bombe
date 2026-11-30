"""Controlador de la Bombe-MTM y búsqueda de referencia (oráculo).

- encode_input: construye la palabra de entrada x = κ0 # c # w.
- run_bombe_mtm: ejecuta la MTM completa (nivel M) y devuelve métricas medidas.
- search_reference: la MISMA búsqueda en Python sobre enigma_ref, con el mismo
  orden de enumeración y las mismas reglas de poda y aceptación. Sirve de
  oráculo para la co-simulación de la máquina completa.
- expected_t5 / parse_t5: contenido exacto de la cinta 5.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

from engine.mtm import MTM
from enigma.enigma_ref import EnigmaConfig, encrypt
from spec.alphabet import CHECK, CROSS, FIELD_SEP, LEFT_END, RIGHT_END, value_letter

MACHINES = Path(__file__).resolve().parent / "machines"
ORDERS = [a + b + c for a in "12345" for b in "12345" for c in "12345" if len({a, b, c}) == 3]


def encode_input(cfg0: EnigmaConfig, cipher: str, crib: str) -> str:
    """x = κ0 # c # w, con κ0 = contenido de T1 sin ⊢ ⊣."""
    return cfg0.to_t1()[1:-1] + FIELD_SEP + cipher + FIELD_SEP + crib


def base26(n: int, width: int) -> str:
    digits = []
    for _ in range(width):
        digits.append(value_letter(n % 26))
        n //= 26
    return "".join(reversed(digits))


def from_base26(s: str) -> int:
    n = 0
    for ch in s:
        n = 26 * n + (ord(ch) - 65)
    return n


def prune_mask(cipher: str, crib: str) -> list[bool]:
    """True = alineación permitida (ninguna letra del crib igual a la del cifrado)."""
    m = len(crib)
    return [all(cipher[i + j] != crib[j] for j in range(m)) for i in range(len(cipher) - m + 1)]


def candidates(cfg0: EnigmaConfig, orders: bool = False):
    """Orden de enumeración del odómetro: POS desde κ0 hasta ZZZ; con orders,
    luego cada orden siguiente (lexicográfico) con POS de AAA a ZZZ."""
    start = from_base26(cfg0.positions)
    for n in range(start, 26**3):
        yield replace(cfg0, positions=base26(n, 3))
    if orders:
        for rot in ORDERS[ORDERS.index(cfg0.rotors) + 1 :]:
            for n in range(26**3):
                yield replace(cfg0, rotors=rot, positions=base26(n, 3))


@dataclass
class SearchResult:
    status: str  # accept | reject
    tried: int  # N: configuraciones probadas
    records: list[tuple[str, int]] = field(default_factory=list)  # (T1, alineación)
    mask: list[bool] = field(default_factory=list)
    last: EnigmaConfig | None = None  # última candidata procesada
    last_plain: str = ""  # su descifrado (contenido final de T3)

    @property
    def found(self) -> EnigmaConfig | None:
        return EnigmaConfig.from_t1(self.records[0][0]) if self.records else None


def search_reference(
    cfg0: EnigmaConfig, cipher: str, crib: str, *, exhaustive: bool = False, orders: bool = False
) -> SearchResult:
    """Búsqueda tipo Bombe en Python puro (oráculo)."""
    mask = prune_mask(cipher, crib)
    allowed = [i for i, ok in enumerate(mask) if ok]
    m = len(crib)
    res = SearchResult("reject", 0, mask=mask)
    for cfg in candidates(cfg0, orders):
        res.tried += 1
        plain = encrypt(cipher, cfg)
        res.last, res.last_plain = cfg, plain
        for i in allowed:
            if plain[i : i + m] == crib:
                res.records.append((cfg.to_t1(), i))
                if not exhaustive:
                    res.status = "accept"
                    return res
                break  # una coincidencia por configuración (la primera alineación)
    res.status = "accept" if res.records else "reject"
    return res


def expected_t5(res: SearchResult) -> str:
    """Contenido exacto que debe quedar en T5 (encoding.md §5)."""
    head = LEFT_END + base26(res.tried, 5) + FIELD_SEP + res.last.positions + FIELD_SEP + "AA" + FIELD_SEP
    mask = "".join(CHECK if ok else CROSS for ok in res.mask)
    recs = "".join(CHECK + t1[1:-1] + FIELD_SEP + base26(i, 2) for t1, i in res.records)
    tail = CROSS if res.status == "reject" else ""
    return head + mask + FIELD_SEP + recs + tail + RIGHT_END


def parse_t5(t5: str) -> dict:
    """Interpreta T5: N, S, máscara, registros [(T1, alineación)] y rechazo."""
    assert t5[0] == LEFT_END and t5[-1] == RIGHT_END, t5
    n, s = from_base26(t5[1:6]), t5[7:10]
    end_mask = t5.index(FIELD_SEP, 14)
    mask = t5[14:end_mask]
    rest = t5[end_mask + 1 : -1]
    rejected = rest.endswith(CROSS)
    rest = rest.rstrip(CROSS)
    records = []
    for chunk in filter(None, rest.split(CHECK)):
        body, al = chunk.rsplit(FIELD_SEP, 1)
        records.append((LEFT_END + body + RIGHT_END, from_base26(al)))
    return {"N": n, "S": s, "mask": mask, "records": records, "rejected": rejected}


@lru_cache(maxsize=None)
def load_machine(variant: str = "bombe_main") -> MTM:
    """Carga una máquina generada (bombe_main, bombe_main_exh, bombe_main_ord)."""
    path = MACHINES / f"{variant}.mtm.json"
    if not path.exists():  # generarla si no existe todavía
        from bombe import gen_bombe_mtm as g

        g.main()
    return MTM.load(path)


@dataclass
class MTMRun:
    status: str
    steps: int
    seconds: float
    cells: list[int]
    t1: str
    t3: str
    t4: str
    t5: str
    parsed: dict


def run_bombe_mtm(
    cfg0: EnigmaConfig,
    cipher: str,
    crib: str,
    *,
    variant: str = "bombe_main",
    max_steps: int = 2_000_000_000,
    observer=None,
    every: int = 1,
) -> MTMRun:
    """Ejecuta la Bombe-MTM completa transición por transición."""
    m = load_machine(variant)
    x = encode_input(cfg0, cipher, crib)
    t0 = time.perf_counter()
    r = m.run(["", x, "", "", ""], max_steps=max_steps, observer=observer, every=every)
    dt = time.perf_counter() - t0
    t5 = r.tape(4)
    return MTMRun(
        status=r.status,
        steps=r.steps,
        seconds=dt,
        cells=r.cells_visited(),
        t1=r.tape(0),
        t3=r.tape(2),
        t4=r.tape(3),
        t5=t5,
        parsed=parse_t5(t5) if r.status in ("accept", "reject") and t5.endswith(RIGHT_END) else {},
    )
