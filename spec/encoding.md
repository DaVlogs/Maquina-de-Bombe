# Codificación y formato de cintas (Contratos 1, 2 y 3)

Versión 1.0 · Etapa 1. Fuente de verdad en código: `spec/alphabet.py` y `spec/mtm_schema.json`.
Si este documento y el código discrepan, es un error: se corrige el que esté mal y se actualiza la prueba
`tests/test_contrato.py`.

## 1. Alfabetos

| Conjunto | Definición | Tamaño |
|---|---|---|
| Σ (entrada) | {A,…,Z} ∪ {1,…,5} ∪ {#, ;} | 33 |
| Γ (cinta) | Σ ∪ {a,…,z} ∪ {_, ⊢, ⊣, ✓, ✗} | 64 |

- Σ ⊂ Γ y el blanco `_` ∈ Γ ∖ Σ.
- **Cambio respecto al Workpath (aprobado en la Etapa 0):** Σ incluye los dígitos 1–5, porque la
  configuración inicial κ₀ es parte de la entrada y contiene identificadores de rotor.
- Letra mayúscula = valor mod 26: A=0, B=1, …, Z=25. Sumar d a una posición es aritmética sobre letras.
- Dígitos 1–5 = rotores I–V. Reflector: letra `B` o `C`.
- Minúsculas: la misma letra marcada (ya procesada, o posición de un cabezal virtual). `a` marca a `A`, etc.
- Símbolos Unicode: `⊢` U+22A2, `⊣` U+22A3, `✓` U+2713, `✗` U+2717. **Todos los archivos se leen y escriben
  en UTF-8 explícito** (`open(..., encoding="utf-8")`), porque en Windows la codificación por omisión es cp1252.

## 2. Entrada de la máquina global

La entrada es una sola palabra x ∈ Σ*, escrita en **T2** a partir de la celda 0, con las demás cintas en blanco:

```
x = κ₀ # c # w
κ₀ = ROT # REF # POS # ANI # PLUG      (los 5 campos de T1, sin ⊢ ⊣)
c  = texto cifrado, c ∈ {A..Z}+
w  = crib,          w ∈ {A..Z}+,  |w| ≤ |c|
```

Ejemplo: `123#B#AAA#AAA#AB;CD#QWERTYUIOP#WETTER`. Con plugboard vacío el campo queda vacío:
`123#B#AAA#AAA##QWERTY#WET`.

La primera fase de la máquina (`ctl_load`, transiciones ordinarias, O(|x|) pasos) reparte la entrada:
copia κ₀ a T1 entre `⊢ ⊣`, copia w a T4 entre `⊢ ⊣`, y deja en T2 solo `⊢ c ⊣` (las celdas de κ₀ y w
quedan en blanco). En el nivel M, POS de κ₀ es la posición donde empieza la enumeración (normalmente `AAA`).

## 3. Contenido de cada cinta

| Cinta | Contenido | Formato |
|---|---|---|
| T1 | Configuración candidata actual | `⊢ROT#REF#POS#ANI#PLUG⊣` |
| T2 | Texto cifrado (solo lectura tras la carga) | `⊢c⊣` |
| T3 | Descifrado tentativo de T2 con la configuración de T1 | `⊢p⊣`, \|p\| = \|c\| |
| T4 | Crib (solo lectura tras la carga) | `⊢w⊣` |
| T5 | Registro de resultados | ver §5 |

Los espacios que aparecen en el Workpath (`⊢ 123 # B # …`) son solo de presentación: **en la cinta no hay espacios**.

### 3.1 T1: posiciones fijas de celda

Las celdas de T1 tienen desplazamiento fijo hasta el plugboard, lo que permite que las subrutinas
lleguen a cada campo con un número constante de movimientos:

| Celda | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15… |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Contenido | ⊢ | rot. izq. | rot. medio | rot. der. | # | reflector | # | pos. izq. | pos. medio | pos. der. | # | anillo izq. | anillo medio | anillo der. | # | plugboard… ⊣ |

PLUG = pares de letras separados por `;` (`AB;CD;EF`), o vacío. Cada letra aparece a lo sumo una vez
(el plugboard es una involución). Máximo 13 pares.

Ejemplo real (vector base): `⊢123#B#AAA#AAA#⊣`.

## 4. Convención de valores y aritmética

- Desplazamiento efectivo de un rotor: d = (posición − anillo) mod 26.
- Rotor hacia adelante: y = ρ((x + d) mod 26) − d mod 26. Hacia atrás: y = ρ⁻¹((x + d) mod 26) − d mod 26.
- Avance: ocurre **antes** de cifrar cada letra; muescas según la letra visible en la ventana (posición),
  independientes del anillo. Regla exacta en `enigma/enigma_ref.py::step`.

## 5. Formato de T5

T5 = `⊢` registros `⊣`. Un registro de coincidencia empieza con `✓`:

```
✓ ROT#REF#POS#ANI#PLUG # AL # N
```

- ROT…PLUG: copia de la configuración de T1 que produjo la coincidencia.
- AL: alineación (índice i, 0-based, del crib dentro de c) en base 26 con dos letras, la más significativa
  primero: `AA`=0, `AB`=1, …, `ZZ`=675. Limita |c| a 676 letras.
- N: número de configuraciones probadas hasta esa (incluida), en base 26 con cinco letras
  (`AAAAA`=0, máximo 26⁵−1 = 11 881 375 ≥ 1 054 560 del nivel F).
- Un registro tiene exactamente 7 campos separados por `#`; el `;` solo aparece dentro de PLUG, así que
  no hay ambigüedad. El siguiente registro empieza en el siguiente `✓`.

Si el espacio se agota sin coincidencia, T5 = `⊢✗N⊣`, con N el total de configuraciones probadas.

Los conteos de **pasos** y **celdas visitadas** no se escriben en cinta: los mide el motor
(`engine/mtm.py`) y se reportan aparte (decisión de la Etapa 0, punto 4).

Modo principal: acepta en el primer registro `✓` (como pide el profesor). Modo exhaustivo (para medir
falsos positivos): escribe un registro por coincidencia, no se detiene, y al final acepta si hubo al menos uno.

## 6. Formato de máquina (.mtm.json) y reglas de composición

- Esquema: `spec/mtm_schema.json` (JSON Schema 2020-12).
- δ determinista: a lo sumo una transición por par (q, símbolos leídos). Ausente = rechazo implícito.
- **Comodín `*` (cambio de la Etapa 2).** Una regla con `*` en la posición i de `read` vale para *cualquier*
  símbolo de Γ en la cinta i; un `*` en `write` deja ese símbolo sin cambio. Formalmente una regla es una
  abreviatura del conjunto de transiciones que se obtiene al sustituir cada `*` por cada símbolo de Γ, así que
  δ sigue siendo una función ordinaria Q × Γᵏ → Q × Γᵏ × {L,R,S}ᵏ. Sin comodín sería inviable: una
  transición que solo mira T1 tendría que enumerar 64⁴ ≈ 1.68 × 10⁷ combinaciones de las otras cuatro cintas.
- Determinismo con comodines: dos reglas del mismo estado no pueden coincidir en ninguna tupla. El motor lo
  comprueba exactamente: dos reglas chocan si y solo si coinciden en todas las cintas donde ambas fijan símbolo.
- El motor reporta dos tamaños: |reglas| (líneas del archivo) y |δ| (pares (q, a₁…aₖ) donde δ está definida,
  contando la expansión de comodines).
- Los nombres de estado empiezan con `enc_`, `bmb_` o `ctl_` (Contrato 2).
- En una **submáquina**, `accept` son sus puntos de salida (retorno); solo la máquina global usa
  `ctl_acc` y `ctl_rej` como q_acc y q_rej.
- `call` en `engine/compose.py` es expansión en línea (copia de la submáquina con estados renombrados y
  un estado de retorno). No hay pila: el resultado sigue siendo una MTM ordinaria.
