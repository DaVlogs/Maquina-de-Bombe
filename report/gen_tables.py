"""Genera report/generated/datos.tex a partir de las cifras MEDIDAS
(results/*.json y results/pytest_*.xml). El reporte no contiene cifras
escritas a mano: todas vienen de aquí.

Uso: python -m report.gen_tables
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
OUT = Path(__file__).resolve().parent / "generated" / "datos.tex"


def n(x: float | int) -> str:
    """Número con separador de miles (coma), como en el enunciado."""
    if isinstance(x, float) and not x.is_integer():
        return f"{x:,.2f}"
    return f"{int(x):,}"


def tex(s: str) -> str:
    """Escapa texto para LaTeX (⊢ ⊣ ✓ ✗ los resuelve newunicodechar)."""
    rep = {"#": r"\#", "_": r"\_", "&": r"\&", "%": r"\%", "$": r"\$", "{": r"\{", "}": r"\}"}
    return "".join(rep.get(c, c) for c in s)


def sci(x: float, digits: int = 2) -> str:
    """1.28\\times 10^{11} (para usar dentro de modo matemático)."""
    mant, exp = f"{x:.{digits}e}".split("e")
    return f"{mant}\\times 10^{{{int(exp)}}}"


def tt(s: str) -> str:
    """\\texttt que permite cortar línea entre caracteres si la cadena es larga."""
    if len(s) <= 16:
        return r"\texttt{" + tex(s) + "}"
    return r"\texttt{" + r"\allowbreak{}".join(tex(c) for c in s) + "}"


def cmd(name: str, value: str) -> str:
    return f"\\newcommand{{\\{name}}}{{{value}\\xspace}}\n"


def junit(path: Path) -> dict:
    if not path.exists():
        return {}
    root = ET.parse(path).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    a = {k: int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")}
    a["time"] = float(suite.get("time", 0))
    return a


def tabla(cols: str, header: list[str], rows: list[list[str]], caption: str, label: str) -> str:
    """Escribe la tabla en generated/tab_<nombre>.tex (se incluye con \\input) y devuelve ''."""
    texto = _tabla(cols, header, rows, caption, label)
    (OUT.parent / f"tab_{label.split(':')[1]}.tex").write_text(texto, encoding="utf-8")
    return ""


def _tabla(cols: str, header: list[str], rows: list[list[str]], caption: str, label: str) -> str:
    out = [r"\begin{table}[H]\centering\small", f"\\caption{{{caption}}}\\label{{{label}}}",
           (r"\resizebox{\linewidth}{!}{" if len(cols) >= 7 else "") + f"\\begin{{tabular}}{{{cols}}}",
           r"\toprule", " & ".join(header) + r" \\", r"\midrule"]
    out += [" & ".join(r) + r" \\" for r in rows]
    out += [r"\bottomrule", r"\end{tabular}" + ("}" if len(cols) >= 7 else ""), r"\end{table}", ""]
    return "\n".join(out)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    m = json.loads((RES / "nivel_m.json").read_text(encoding="utf-8"))
    e = json.loads((RES / "eficiencia.json").read_text(encoding="utf-8"))
    s = ["% Generado por report/gen_tables.py — no editar a mano.\n"]

    # --- Pruebas -------------------------------------------------------------------
    d, l = junit(RES / "pytest_normal.xml"), junit(RES / "pytest_lento.xml")
    s.append(cmd("PruebasNormales", n(d.get("tests", 0) - d.get("skipped", 0))))
    s.append(cmd("PruebasNormalesFallas", n(d.get("failures", 0) + d.get("errors", 0))))
    s.append(cmd("PruebasNormalesSeg", f"{d.get('time', 0):.0f}"))
    s.append(cmd("PruebasLentas", n(l.get("tests", 0) - l.get("skipped", 0))))
    s.append(cmd("PruebasLentasFallas", n(l.get("failures", 0) + l.get("errors", 0))))
    s.append(cmd("PruebasLentasSeg", f"{l.get('time', 0):.0f}"))

    # --- Entorno y mensaje -------------------------------------------------------
    env = m["_entorno"]
    s.append(cmd("PyVersion", tex(env["python"])))
    s.append(cmd("Sistema", tex(env["sistema"])))
    s.append(cmd("MsgClaro", tt(env["mensaje_claro"])))
    s.append(cmd("MsgCifrado", tt(env["cifrado"])))
    s.append(cmd("ClaveReal", tt(env["clave_real"])))
    s.append(cmd("KappaCero", tt(env["kappa0"])))
    s.append(cmd("VelMotor", n(e["velocidad_motor"]["pasos_por_segundo"])))

    # --- Nivel M -----------------------------------------------------------------
    nombres = {"accept": "Aceptación", "falso": "Falso positivo", "reject": "Rechazo",
               "falso_exh": "Falso positivo (exhaustivo)"}
    rows = []
    for k in ("accept", "falso", "reject", "falso_exh"):
        c = m[k]
        rows.append([nombres[k], tt(c["crib"]), "acepta" if c["estado"] == "accept" else "rechaza",
                     n(c["configuraciones_probadas"]), n(c["pasos"]), f"{c['segundos']:.1f}",
                     n(c["pasos_por_configuracion"]), n(c["celdas_total"]),
                     "sí" if c["coincide_con_referencia"] else "NO"])
        pref = {"accept": "Acc", "falso": "Fal", "reject": "Rej", "falso_exh": "Exh"}[k]
        s.append(cmd(f"Pasos{pref}", n(c["pasos"])))
        s.append(cmd(f"Seg{pref}", f"{c['segundos']:.1f}"))
        s.append(cmd(f"N{pref}", n(c["configuraciones_probadas"])))
        s.append(cmd(f"TCinco{pref}", tt(c["t5"])))
        s.append(cmd(f"TTres{pref}", tt(c["t3"])))
        s.append(cmd(f"Celdas{pref}", ", ".join(map(n, c["celdas_por_cinta"]))))
        s.append(cmd(f"PasosConf{pref}", n(c["pasos_por_configuracion"])))
        s.append(cmd(f"Alin{pref}", f"{c['alineaciones_permitidas']} de {c['alineaciones_totales']}"))
    s.append(cmd("FalsosExh", n(m["falso_exh"]["falsos_positivos"])))
    # Estimación (NO medida): la MTM recorriendo todo el nivel F a la velocidad medida
    pasos_conf = m["reject"]["pasos"] / m["reject"]["configuraciones_probadas"]
    horas = pasos_conf * 60 * 26**3 / m["reject"]["pasos_por_segundo"] / 3600
    s.append(cmd("EstimFHoras", f"{horas:.1f}"))
    s.append(cmd("EstimFPasos", f"{pasos_conf * 60 * 26**3:.2e}".replace("e+", r"\times 10^{") + "}"))
    s.append(cmd("VelNivelM", n(m["reject"]["pasos_por_segundo"])))
    s.append(cmd("RegistrosExh", n(len(m["falso_exh"]["registros"]))))
    s.append(cmd("FalsoConf", tt(m["falso"]["registros"][0]["t1"])))
    s.append(tabla("llcrrrrrc", ["Caso", "Crib", "Resultado", "Config.", "Pasos $T_M$", "Seg.",
                                 "Pasos/config.", "Celdas $S_M$", "= oráculo"], rows,
                   "Nivel M ejecutado transición por transición con la Bombe-MTM completa (cifras medidas).",
                   "tab:nivelm"))

    # --- Tamaños -------------------------------------------------------------------
    keep = ["enc_shift_fwd_r", "enc_perm_fwd_r", "enc_rotor_fwd_r", "enc_rotorfus_fwd_r", "enc_reflect",
            "enc_plug", "enc_step", "enc_letter", "enc_letter_comp", "bombe_main", "bombe_main_exh",
            "bombe_main_ord"]
    t = {r["maquina"]: r for r in e["tamanos"]}
    rows = [[tt(k), n(t[k]["states"]), n(t[k]["rules"]), "$" + sci(t[k]["delta"]) + "$"]
            for k in keep]
    s.append(tabla("lrrr", ["Máquina", "$|Q|$", "Reglas", "$|\\delta|$ expandida"], rows,
                   "Tamaño de las máquinas generadas: estados, reglas del archivo y pares $(q,a_1\\dots a_5)$ "
                   "donde $\\delta$ está definida al expandir los comodines.", "tab:tamanos"))
    s.append(cmd("QBombe", n(t["bombe_main"]["states"])))
    s.append(cmd("ReglasBombe", n(t["bombe_main"]["rules"])))
    s.append(cmd("QLetter", n(t["enc_letter"]["states"])))
    s.append(cmd("ReglasLetter", n(t["enc_letter"]["rules"])))

    # --- Pasos por subrutina ----------------------------------------------------------
    rows = []
    for k, v in e["pasos_subrutinas"].items():
        rows.append([tex(k), n(v["min"]), n(v["media"]) if isinstance(v["media"], int) else f"{v['media']:.1f}", n(v["max"])])
    s.append(tabla("lrrr", ["Subrutina", "mín.", "media", "máx."], rows,
                   "Pasos por ejecución de cada subrutina (300 configuraciones aleatorias).", "tab:subrutinas"))
    ps = e["pasos_subrutinas"]
    s.append(cmd("PasosLetraFus", n(ps["enc_letter un barrido, 0 cables"]["media"])))
    s.append(cmd("PasosLetraComp", n(ps["enc_letter compuesto, 0 cables"]["media"])))

    # --- Nivel F ----------------------------------------------------------------------
    nf = e["nivel_f"]
    rows = [[nombres[c["caso"]], "sí" if c["igual"] else "NO", f"{c['segundos_MTM']:.1f}",
             f"{c['segundos_F']:.3f}", n(c["aceleracion"])] for c in nf["cosimulacion_F_vs_M"]]
    s.append(tabla("lcrrr", ["Caso (nivel M)", "F = MTM", "Seg. MTM", "Seg. F", "Aceleración"], rows,
                   "Co-simulación: el motor acelerado reproduce estado, $N$ y registros de cada corrida de la MTM.",
                   "tab:cosimF"))
    s.append(cmd("FAccN", n(nf["F_accept"]["configuraciones_probadas"])))
    s.append(cmd("FAccSeg", f"{nf['F_accept']['segundos']:.2f}"))
    s.append(cmd("FRejN", n(nf["F_reject"]["configuraciones_probadas"])))
    s.append(cmd("FRejSeg", f"{nf['F_reject']['segundos']:.2f}"))
    s.append(cmd("FAccClave", tt(nf["F_accept"]["registros"][0][0])))
    rows = [[str(r["m"]), tt(r["crib"]), str(r["alineaciones_permitidas"]), n(r["coincidencias"]),
             n(r["falsos_positivos"]), n(r["estimacion_falsos"]), n(r["estimacion_workpath_26"])]
            for r in nf["falsos_positivos_F"]]
    s.append(tabla("rlrrrrr", ["$m$", "Crib", "$A$", "Coincid.", "Falsos (medido)",
                               "Estim. $1/25$", "Estim. $1/26$"], rows,
                   "Falsos positivos MEDIDOS sobre las 1,054,560 configuraciones del nivel F (modo exhaustivo), "
                   "frente a las estimaciones. $A$ = alineaciones permitidas tras la poda.", "tab:falsos"))

    # --- Bombe real ---------------------------------------------------------------------
    rows = [[str(r["longitud_crib"]), str(r["letras"]), str(r["componentes"]), str(r["ciclos"]),
             tt(r["letra_prueba"]), str(r["paradas"]), str(r["paradas_verdaderas"]), str(r["paradas_falsas"]),
             f"{r['segundos']:.1f}"] for r in e["bombe_real"]]
    s.append(tabla("rrrrcrrrr", ["$|w|$", "Letras", "Comp.", "Ciclos", "Prueba", "Paradas", "Verd.", "Falsas",
                                 "Seg."], rows,
                   "Modo Bombe real (plugboard de 10 cables desconocido, 17,576 posiciones de un orden).",
                   "tab:bomber"))
    ver = e["bombe_real"][-1]["clavijas_deducidas_parada_verdadera"] or {}
    pares = sorted({"".join(sorted((a, b))) for a, b in ver.items() if a != b})
    s.append(cmd("ClavijasDeducidas", tt(" ".join(pares))))

    # --- Una cinta ------------------------------------------------------------------------
    rows = [[tt(r["maquina"]), str(r["n"]), n(r["pasos_k"]), n(r["pasos_1"]), f"{r['factor']:.2f}",
             n(r["celdas_1"]), "sí" if r["igual"] else "NO"] for r in e["multi2single"]]
    s.append(tabla("lrrrrrc", ["Máquina", "$n$", "$t_k$", "$t_1$", "$t_1/t_k$", "Celdas", "Igual"], rows,
                   "Simulación con una sola cinta (construcción de pistas): pasos medidos.", "tab:una"))

    # --- Espacio de claves (A4) ------------------------------------------------------------
    plug10 = math.factorial(26) // (math.factorial(6) * math.factorial(10) * 2**10)
    total = 60 * 26**3 * plug10
    s.append(cmd("PlugDiez", n(plug10)))
    s.append(cmd("KTotal", n(total)))
    s.append(cmd("KTotalSci", f"{total:.3e}".replace("e+", r"\times 10^{") + "}"))
    s.append(cmd("KAnillos", f"{total * 676:.3e}".replace("e+", r"\times 10^{") + "}"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(s), encoding="utf-8")
    print("escrito", OUT)


if __name__ == "__main__":
    main()
