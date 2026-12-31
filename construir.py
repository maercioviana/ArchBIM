# SPDX-License-Identifier: GPL-3.0-or-later
"""Gera o instalador: testes, PyInstaller, licenças, código-fonte, autoteste do pacote e NSIS.

Uso (nesta pasta): ..\\.venv\\Scripts\\python.exe construir.py
"""
import importlib.metadata as md
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
sys.dont_write_bytecode = True
from archbim import __version__ as VERSAO  # noqa: E402
from core.version import __version__ as BASE  # noqa: E402

OBRA, SAIDA = RAIZ.parent / "_obra", RAIZ.parent / "instalador"
PACOTE = OBRA / "dist" / "ArchBIM"
MAKENSIS = Path(r"C:\Program Files (x86)\NSIS\makensis.exe")
BIBLIOTECAS = ["PySide6", "PySide6_Essentials", "PySide6_Addons", "shiboken6", "ezdxf", "numpy", "manifold3d",
               "ifcopenshell", "shapely", "openskp", "defusedxml", "mapbox_earcut", "lark", "isodate", "python-dateutil",
               "truststore", "rhino3dm", "fonttools", "pyparsing", "typing_extensions", "pyinstaller"]
FORA_DO_ZIP = {"__pycache__", ".pytest_cache", "build", "dist", ".git"}


def rodar(*args, cwd=RAIZ):
    print(">", " ".join(str(a) for a in args[:6]), flush=True)
    r = subprocess.run([str(a) for a in args], cwd=cwd, stdin=subprocess.DEVNULL,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1"))
    if r.returncode != 0:
        sys.exit(f"FALHOU com código {r.returncode}: {args}")


def testes():
    """Em três partes ao mesmo tempo: cada arquivo de teste usa a própria pasta de dados."""
    arquivos = sorted(str(a.relative_to(RAIZ)) for a in (RAIZ / "tests_archbim").glob("test_*.py"))
    partes = [subprocess.Popen([sys.executable, "-m", "pytest", *arquivos[i::3], "-q", "-p", "no:cacheprovider"], cwd=RAIZ,
                               stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1"))
              for i in range(3)]
    if any([p.wait() for p in partes]):
        sys.exit("FALHOU: testes")


def licencas_e_fontes():
    destino = PACOTE / "licencas"
    destino.mkdir(exist_ok=True)
    for nome in ("GPL-3.0.txt", "LGPL-3.0.txt"):
        shutil.copyfile(RAIZ / "instalador_ab" / "licencas" / nome, destino / nome)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", destino / "Python.txt")
    shutil.copyfile(RAIZ / "AUTHORS", destino / "AUTORES-IngeTrazo.txt")
    shutil.copyfile(RAIZ / "vendor" / "libredwg" / "SOURCES.md", destino / "LibreDWG.md")
    linhas = [f"ArchBIM {VERSAO}: GPL-3.0-or-later (ver GPL-3.0.txt). Sem qualquer garantia.",
              f"Baseado no IngeTrazo {BASE}, (c) 2026 Marco Sumari Tellez e colaboradores.",
              "https://github.com/ingelibre/ingetrazo",
              "O código-fonte está em codigo-fonte.zip, nesta instalação.", "",
              "Bibliotecas incluídas (versão, licença declarada, página do projeto):"]
    for nome in BIBLIOTECAS:
        try:
            d = md.distribution(nome)
        except md.PackageNotFoundError:
            continue
        meta = d.metadata
        lic = meta.get("License-Expression") or (meta.get("License") or "").split("\n")[0][:80] or "ver arquivos"
        urls = meta.get_all("Project-URL") or []
        linhas.append(f"- {nome} {d.version}: {lic}. {meta.get('Home-page') or (urls[0] if urls else '')}")
        for f in d.files or []:
            if any(s in f.name.upper() for s in ("LICEN", "COPYING")) and f.suffix.lower() in ("", ".txt", ".md", ".rst"):
                origem = Path(d.locate_file(f))
                if origem.is_file():
                    shutil.copyfile(origem, destino / f"{nome}-{f.name}".replace(" ", "_"))
    linhas += ["", "Qt e PySide6 são usados sob a LGPL-3.0; as bibliotecas ficam em arquivos separados",
               "(_internal\\PySide6) e podem ser substituídas. Fontes: https://download.qt.io",
               "O IFC é lido pelo IfcOpenShell (LGPL-3.0, https://ifcopenshell.org), que inclui o OpenCASCADE (LGPL-2.1).",
               "ANTES DE DISTRIBUIR A TERCEIROS: garanta a oferta do código-fonte do Qt, do LibreDWG e das demais."]
    (destino / "LEIA-ME.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    with zipfile.ZipFile(PACOTE / "codigo-fonte.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for a in RAIZ.rglob("*"):
            if a.is_file() and a.suffix != ".pyc" and not FORA_DO_ZIP & set(a.relative_to(RAIZ).parts):
                z.write(a, a.relative_to(RAIZ))


def autoteste(exe: Path):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saida = Path(tmp) / "autoteste.txt"
        env = dict(os.environ, APPDATA=tmp, LOCALAPPDATA=tmp)
        r = subprocess.run([str(exe), "--new-window", "--autoteste", str(saida)], timeout=240, env=env, cwd=tmp,
                           stdin=subprocess.DEVNULL)
        texto = saida.read_text(encoding="utf-8") if saida.exists() else "(sem relatório)"
    print(texto)
    if r.returncode != 0 or not texto.rstrip().endswith("OK"):
        sys.exit(f"Autoteste de {exe} falhou (código {r.returncode}).")
    return texto


def main():
    if "--sem-testes" not in sys.argv:
        testes()
    rodar(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", OBRA / "dist",
          "--workpath", OBRA / "build", "archbim.spec")
    shutil.copyfile(RAIZ.parent / "LEIA-ME.txt", PACOTE / "LEIA-ME.txt")
    shutil.copyfile(RAIZ / "resources" / "icons" / "archbim.ico", PACOTE / "archbim.ico")
    licencas_e_fontes()
    autoteste(PACOTE / "ArchBIM.exe")
    SAIDA.mkdir(parents=True, exist_ok=True)
    instalador = SAIDA / f"ArchBIM-{VERSAO}-instalador.exe"
    tamanho = sum(a.stat().st_size for a in PACOTE.rglob("*") if a.is_file()) // 1024
    rodar(MAKENSIS, "/V2", "/INPUTCHARSET", "UTF8", f"/DVERSAO={VERSAO}", f"/DORIGEM={PACOTE}",
          f"/DSAIDA={instalador}", f"/DTAMANHO={tamanho}", RAIZ / "instalador_ab" / "archbim.nsi")
    print(f"\nInstalador: {instalador} ({instalador.stat().st_size / 1e6:.1f} MB; instalado {tamanho / 1024:.0f} MB)")


if __name__ == "__main__":
    main()
