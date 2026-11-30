"""Tareas del proyecto, multiplataforma (Windows no trae `make`).

python tasks.py setup          instala dependencias
python tasks.py gen            regenera todas las máquinas .mtm.json
python tasks.py test           pruebas normales (≈ 1-2 min)
python tasks.py test-lento     pruebas largas: máquinas grandes y nivel M completo (≈ 6-8 min)
python tasks.py demo accept    caso de demostración con T1..T5 en vivo (accept|reject|falso|falso_exh)
python tasks.py trace reject   traza JSON Lines de los primeros pasos de un caso
python tasks.py medir          vuelve a medir todo (nivel M completo + eficiencia, ≈ 6-8 min)
python tasks.py report         tablas + figuras + PDF del reporte (requiere LaTeX)
python tasks.py todo           gen, test, test-lento, medir y report
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def run(*args: str, cwd: Path = ROOT) -> None:
    print("»", " ".join(args), flush=True)
    r = subprocess.run(list(args), check=False, cwd=cwd)
    if r.returncode != 0:
        sys.exit(r.returncode)


def setup() -> None:
    run(PY, "-m", "pip", "install", "-r", "requirements.txt")


def gen() -> None:
    run(PY, "-m", "engine.examples")
    run(PY, "-m", "enigma.gen_enigma_mtm")
    run(PY, "-m", "bombe.gen_bombe_mtm")


def test() -> None:
    (ROOT / "results").mkdir(exist_ok=True)
    run(PY, "-m", "pytest", "--junitxml=results/pytest_normal.xml")


def test_lento() -> None:
    (ROOT / "results").mkdir(exist_ok=True)
    run(PY, "-m", "pytest", "-m", "lento", "--junitxml=results/pytest_lento.xml")


def demo(caso: str = "accept") -> None:
    run(PY, "-m", "demo.cli", "caso", caso)


def trace(caso: str = "reject") -> None:
    run(PY, "-m", "demo.cli", "traza", caso)


def medir() -> None:
    run(PY, "-m", "demo.run_cases")
    run(PY, "-m", "bombe.eficiencia")


def report() -> None:
    run(PY, "-m", "report.gen_tables")
    run(PY, "-m", "report.make_figures")
    latexmk = shutil.which("latexmk")
    if latexmk:
        run(
            latexmk,
            "-pdf",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "main.tex",
            cwd=ROOT / "report",
        )
    elif shutil.which("pdflatex"):
        for _ in range(2):
            run(
                "pdflatex",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "main.tex",
                cwd=ROOT / "report",
            )
    else:
        print("No hay LaTeX instalado: sube la carpeta report/ a Overleaf y compila main.tex.")


def todo() -> None:
    gen()
    test()
    test_lento()
    medir()
    report()


TAREAS = {
    "setup": setup,
    "gen": gen,
    "test": test,
    "test-lento": test_lento,
    "demo": demo,
    "trace": trace,
    "medir": medir,
    "report": report,
    "todo": todo,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in TAREAS:
        print(__doc__)
        sys.exit(1)
    TAREAS[sys.argv[1]](*sys.argv[2:])
