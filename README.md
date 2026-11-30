# bombe-mtm — Máquina de Turing Multicinta que reproduce la Bombe (con una Enigma abstracta)

Proyecto final de **Lenguajes Formales y Autómatas** (FES Aragón, UNAM). Una MTM determinista de
**5 cintas** busca la clave de una Enigma I por fuerza bruta guiada por un *crib*, con la Enigma
modelada como subautómata dentro de la función de transición. Todo se genera, se ejecuta y se verifica
con código en Python.

| Cinta | Contenido |
|---|---|
| T1 | Configuración candidata `⊢ROT#REF#POS#ANI#PLUG⊣` (orden izq→der # reflector # posiciones # anillos # plugboard) |
| T2 | Texto cifrado interceptado |
| T3 | Descifrado tentativo (salida de la Enigma) |
| T4 | Crib (palabra esperada) |
| T5 | Registro: contador de configuraciones, máscara de poda y configuración ganadora |

## Requisitos

- Python 3.11 o superior (probado con 3.13).
- `pip install -r requirements.txt` (jsonschema, pytest, numpy no es obligatorio salvo para el nivel F y la Bombe real; py-enigma es opcional, solo para la prueba diferencial).
- Opcional: Graphviz (`dot`) para los diagramas y LaTeX para compilar el reporte (o súbelo a Overleaf).

> **Windows:** no hace falta `make`. Usa `python tasks.py <tarea>`. La consola muestra ⊢ ⊣ ✓ ✗ porque la CLI fuerza UTF-8; si ves signos raros, usa Windows Terminal.

## Uso rápido

```bash
python tasks.py setup          # instalar dependencias
python tasks.py test           # pruebas normales (~1 min)
python tasks.py demo accept    # caso de aceptación con las 5 cintas en vivo (~1 min)
python tasks.py demo reject    # recorre las 17,576 configuraciones y rechaza (~2 min)
python tasks.py demo falso     # falso positivo con crib corto (segundos)
python tasks.py trace reject   # traza JSON Lines de los primeros 20,000 pasos
python tasks.py test-lento     # pruebas largas: máquinas grandes + nivel M completo (~6 min)
python tasks.py medir          # volver a medir todo (results/*.json)
python tasks.py report         # tablas + figuras + PDF del reporte
```
Con `make`: `make test`, `make demo CASE=accept`, `make trace CASE=reject`, `make report`.

Otros comandos de la CLI:

```bash
python -m demo.cli rapido WETTERBERICHT   # nivel F: 60 órdenes × 17,576 posiciones con el motor acelerado
python -m demo.cli bombe --largo 33       # modo Bombe real: menú + tablero diagonal, plugboard desconocido
python -m demo.cli info                   # tamaños de las máquinas
```

## Estructura

```
spec/      alphabet.py (Σ, Γ), mtm_schema.json (Contrato 1), encoding.md (cintas y formatos)
enigma/    wirings.py, enigma_ref.py (oráculo), gen_enigma_mtm.py, machines/enc_*.mtm.json
engine/    mtm.py (simulador), compose.py, trace.py, builder.py, multi2single.py, examples/
bombe/     gen_bombe_mtm.py, machines/*.mtm.json (bombe_main…), bombe.py (controlador + búsqueda
           de referencia), fast.py (nivel F), menu.py y diagonal_board.py (modo Bombe real), eficiencia.py
tests/     contrato, vectores, propiedades, diferencial, motor, unitarias enc_*, co-simulación, extras
demo/      casos.py, run_cases.py, cli.py
results/   cifras medidas (nivel_m.json, eficiencia.json, pytest_*.xml)
report/    main.tex + sec01…sec09, gen_tables.py, make_figures.py, figuras/, generated/
```

## Decisiones de diseño (resumen; detalle en `spec/encoding.md` y en el reporte)

1. Σ = {A..Z} ∪ {1..5} ∪ {#, ;}: la configuración inicial κ0 es parte de la entrada.
2. Entrada única `x = κ0#c#w` en T2; `ctl_load` la reparte en T1, T2 y T4.
3. Comodín `*` en las reglas de δ (abreviatura formal de un conjunto de transiciones). El motor verifica el determinismo de forma exacta.
4. Acepta en la primera coincidencia (como pide el enunciado); la variante `bombe_main_exh` cuenta todas las coincidencias (falsos positivos).
5. Los pasos y las celdas los mide el motor; no se escriben en cinta.
6. La Bombe usa `enc_rotorfus` (un barrido, 238 pasos/letra) en lugar de `enc_rotor` compuesto (406); ambas son equivalentes y están verificadas.

## Resultados (medidos; ver `results/` y la sección 7 del reporte)

- Nivel M con la MTM completa: aceptación (WETTERBERICHT) en ~96 millones de pasos; rechazo tras las 17,576 configuraciones en ~153 millones; falso positivo con el crib REG.
- La Bombe-MTM completa coincide exactamente con la búsqueda de referencia (contenido de T5 y T3).
- Nivel F: 1,054,560 configuraciones en segundos con el motor acelerado, co-simulado contra la MTM.
