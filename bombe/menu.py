"""Menú de la Bombe de Turing-Welchman (Anexo C.2).

Del crib alineado con el cifrado se construye un grafo: las letras son nodos
y cada par (letra del crib, letra del cifrado) en la posición t es una arista
etiquetada con t. Como E_t = S ∘ Z_t ∘ S (Z_t = rotores + reflector sin
plugboard), cada arista impone S(b) = Z_t(S(a)), restricción que no depende
de conocer el plugboard. Los ciclos del grafo son lo que da poder al menú.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Menu:
    edges: tuple[tuple[str, str, int], ...]  # (letra del crib, letra del cifrado, t absoluto)
    letters: tuple[str, ...]
    components: int
    cycles: int  # número ciclomático: |E| − |V| + componentes
    test_letter: str  # letra de prueba (registro de prueba de la Bombe)

    def describe(self) -> str:
        e = ", ".join(f"{a}-{b}@{t}" for a, b, t in self.edges)
        return (
            f"menú: {len(self.edges)} aristas, {len(self.letters)} letras, "
            f"{self.components} componente(s), {self.cycles} ciclo(s) independiente(s), "
            f"letra de prueba {self.test_letter}\n  {e}"
        )


def build_menu(cipher: str, crib: str, alignment: int) -> Menu:
    """Menú para el crib colocado en la posición `alignment` del cifrado."""
    if any(cipher[alignment + j] == crib[j] for j in range(len(crib))):
        raise ValueError("alineación imposible: una letra se cifraría en sí misma")
    edges = tuple((crib[j], cipher[alignment + j], alignment + j) for j in range(len(crib)))
    adj: dict[str, set[str]] = defaultdict(set)
    degree: dict[str, int] = defaultdict(int)
    for a, b, _ in edges:
        adj[a].add(b)
        adj[b].add(a)
        degree[a] += 1
        degree[b] += 1
    letters = tuple(sorted(adj))
    seen: set[str] = set()
    comps: list[set[str]] = []
    for v in letters:
        if v in seen:
            continue
        stack, comp = [v], set()
        while stack:
            x = stack.pop()
            if x in comp:
                continue
            comp.add(x)
            stack.extend(adj[x] - comp)
        seen |= comp
        comps.append(comp)
    cycles = len(edges) - len(letters) + len(comps)
    # Letra de prueba: la de mayor grado dentro de la componente más grande.
    big = max(comps, key=lambda c: (sum(degree[x] for x in c), len(c)))
    test = max(sorted(big), key=lambda x: degree[x])
    return Menu(edges, letters, len(comps), cycles, test)


def best_alignment(cipher: str, crib: str) -> tuple[int, Menu]:
    """Entre las alineaciones permitidas, la de menú con más ciclos."""
    from bombe.bombe import prune_mask

    options = [i for i, ok in enumerate(prune_mask(cipher, crib)) if ok]
    if not options:
        raise ValueError("ninguna alineación permitida")
    menus = [(i, build_menu(cipher, crib, i)) for i in options]
    return max(menus, key=lambda im: (im[1].cycles, -im[0]))
