# SPDX-License-Identifier: GPL-3.0-or-later
"""Integração do ArchBIM com o EletricaBIM, o TubulacaoBIM, o EstrutCALC e o ClashBIM.

Cada programa é achado pelo registro de desinstalação do Windows e lançado como processo à parte. O modelo
vai por uma «pasta de troca» (Documentos\\ArchBIM\\Troca), no formato que o programa de destino abre:

* ClashBIM: IFC (e os outros .ifc da pasta, para comparar modelos);
* TubulacaoBIM: .igz (o formato do IngeTrazo);
* EletricaBIM e EstrutCALC: planta em DXF (eles importam a base DWG/DXF pela própria tela; não aceitam arquivo
  na linha de comando, então o programa abre e o caminho do arquivo é copiado para a área de transferência).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from . import elementos as E

PROGRAMAS = {
    "EletricaBIM": {"exe": "EletricaBIM.exe", "formato": "dxf", "linha_de_comando": False,
                    "papel": "projeto elétrico (usa a planta como base)"},
    "TubulacaoBIM": {"exe": "TubulacaoBIM.exe", "formato": "igz", "linha_de_comando": True,
                     "papel": "tubulação industrial (abre o modelo 3D)"},
    "EstrutCALC": {"exe": "EstrutCALC.exe", "formato": "dxf", "linha_de_comando": False,
                   "papel": "cálculo estrutural (usa a planta como base)"},
    "ClashBIM": {"exe": "ClashBIM.exe", "formato": "ifc", "linha_de_comando": True,
                 "papel": "detecção de interferências (abre o IFC)"},
}
#: camada do DXF de cada tipo de elemento da planta
CAMADAS_DXF = {"parede": "PAREDES", "pilar": "PILARES", "viga": "VIGAS", "laje": "LAJES", "escada": "ESCADAS", "rampa": "RAMPAS", "luminaria": "LUMINARIAS",
               "porta": "PORTAS", "janela": "JANELAS", "janela_canto": "JANELAS", "cortina": "PAREDES",
               "divisa": "DIVISA", "ambiente": "AMBIENTES", "estacionamento": "VAGAS", "massa": "MASSAS"}


def nome_de_arquivo(nome: str) -> str:
    limpo = re.sub(r"[^\w\- ]", "_", nome or "").strip()
    return limpo or "projeto"


def pasta_de_troca(raiz: Path | None = None) -> Path:
    base = Path(raiz) if raiz else Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents" / "ArchBIM" / "Troca"
    base.mkdir(parents=True, exist_ok=True)
    return base


def executavel(programa: str) -> Path | None:
    """Onde o programa está instalado, ou None: primeiro pelo registro, depois pela pasta padrão do usuário."""
    exe = PROGRAMAS[programa]["exe"]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{programa}") as k:
            achado = Path(winreg.QueryValueEx(k, "InstallLocation")[0]) / exe
            if achado.is_file():
                return achado
    except (ImportError, OSError):
        pass
    padrao = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / programa / exe
    return padrao if padrao.is_file() else None


def situacao() -> list:
    """[(programa, papel, caminho ou None)] de todos os parceiros."""
    return [(nome, info["papel"], executavel(nome)) for nome, info in PROGRAMAS.items()]


def _segmentos_do_contorno(geom):
    saida = []
    partes = getattr(geom, "geoms", [geom])
    for g in partes:
        if g.is_empty or g.geom_type != "Polygon":
            continue
        for anel in (g.exterior, *g.interiors):
            pts = list(anel.coords)
            saida += [(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
    return saida


def planta_dxf(cena, destino: Path) -> int:
    """Planta de todos os elementos BIM em DXF, uma camada por tipo; devolve quantas linhas foram escritas."""
    from PySide6.QtGui import QMatrix4x4
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    from formats import dxf_out
    por_camada = {}
    for g, d in E.todos(cena):
        if g.hidden:
            continue
        m = g.xform if g.xform is not None else QMatrix4x4()
        poligonos = []
        for f in g.mesh.faces:
            pts = [m.map(v) for v in f.vertices]
            if len(pts) < 3:
                continue
            area = sum(a.x() * b.y() - b.x() * a.y() for a, b in zip(pts, pts[1:] + pts[:1]))
            if abs(area) < 1e-6:                      # face vertical: some na planta
                continue
            p = Polygon([(q.x(), q.y()) for q in pts]).buffer(0)
            if not p.is_empty:
                poligonos.append(p)
        if poligonos:
            camada = CAMADAS_DXF.get(d["tipo"], d["tipo"].upper())
            por_camada.setdefault(camada, []).extend(_segmentos_do_contorno(unary_union(poligonos)))
    if not por_camada:
        raise ValueError("não há elementos BIM para enviar")
    return dxf_out.save_dxf_layers(destino, sorted(por_camada.items()))


def exportar(cena, programa: str, nome_projeto: str, pasta: Path | None = None) -> Path:
    """Grava na pasta de troca o arquivo que o programa abre e devolve o caminho."""
    if programa not in PROGRAMAS:
        raise ValueError(f"programa desconhecido: {programa}")
    pasta = pasta_de_troca(pasta)
    base = nome_de_arquivo(nome_projeto)
    formato = PROGRAMAS[programa]["formato"]
    destino = pasta / f"{base}-{programa}.{formato}"
    if formato == "ifc":
        from formats import ifc
        ifc.save_ifc(cena, destino, nome_projeto or "ArchBIM")
    elif formato == "igz":
        from formats import igz
        igz.save_scene(cena, destino)
    else:
        planta_dxf(cena, destino)
    return destino


def comando(programa: str, arquivos=()) -> list:
    """A linha de comando que abre o programa (com os arquivos, se ele os aceita)."""
    exe = executavel(programa)
    if exe is None:
        raise ValueError(f"o {programa} não está instalado neste computador")
    return [str(exe), *(str(a) for a in arquivos)] if PROGRAMAS[programa]["linha_de_comando"] else [str(exe)]


def abrir(programa: str, arquivos=()):
    return subprocess.Popen(comando(programa, arquivos))


def outros_modelos(pasta: Path, excluindo: Path | None = None) -> list:
    """Os .ifc da pasta de troca (de outros programas ou de outras versões), para comparar no ClashBIM."""
    return sorted(p for p in Path(pasta).glob("*.ifc") if excluindo is None or p.resolve() != Path(excluindo).resolve())
