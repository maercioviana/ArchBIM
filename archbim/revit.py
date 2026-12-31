# SPDX-License-Identifier: GPL-3.0-or-later
"""Famílias do Revit (.rfa): o Revit instalado lê o arquivo e o ArchBIM guarda cada tipo como peça da biblioteca.

O .rfa é fechado e não há leitor livre da geometria. O ArchBIM abre o Revit com o leitor de ``resources/revit``,
que grava as faces em JSON e fecha o Revit. As peças ficam em Documentos\\ArchBIM\\Biblioteca Revit, em .igz,
e daí em diante abrem sem o Revit, inclusive em outro computador.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from core.paths import app_root

from .integracao import nome_de_arquivo

ANO_MINIMO = 2026                  # o leitor é compilado para o Revit 2026
_ORIGEM = "origem.json"
_ID = "5f0c7a52-3c1e-4f0a-9a35-8d1f6b7e2c41"
_MANIFESTO = f"""<?xml version="1.0" encoding="utf-8"?>
<RevitAddIns><AddIn Type="Application"><Name>ArchBIM - leitor de famílias</Name><Assembly>{{dll}}</Assembly>
<FullClassName>ArchBIM.Leitor</FullClassName><ClientId>{_ID}</ClientId><VendorId>ArchBIM</VendorId>
<VendorDescription>ArchBIM</VendorDescription></AddIn></RevitAddIns>
"""


def pasta_da_biblioteca() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents" / "ArchBIM" / "Biblioteca Revit"


def instalado():
    """(ano, Revit.exe) da versão mais nova que serve, ou None."""
    base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Autodesk"
    anos = [(int(e.parent.name[6:]), e) for e in base.glob("Revit 20[0-9][0-9]/Revit.exe")]
    return max((a for a in anos if a[0] >= ANO_MINIMO), default=None)


# ---- As peças já convertidas -----------------------------------------------------
def _ficha(caminho: Path) -> dict:
    s = caminho.stat()
    return {"origem": str(caminho.resolve()), "tamanho": s.st_size, "alterado": int(s.st_mtime)}


def _pasta_da_familia(caminho: Path):
    """(pasta, ficha gravada): a desta família ou a primeira livre; outra de mesmo nome não é tocada."""
    n = 1
    while True:
        pasta = pasta_da_biblioteca() / (nome_de_arquivo(caminho.stem) + (f" ({n})" if n > 1 else ""))
        if not pasta.exists():
            return pasta, None
        try:
            ficha = json.loads((pasta / _ORIGEM).read_text(encoding="utf-8"))
            if ficha["origem"] == str(caminho.resolve()):
                return pasta, ficha
        except (OSError, ValueError, KeyError, TypeError):
            pass
        n += 1


def convertida(caminho):
    """As peças (.igz) da família, se o arquivo não mudou desde a conversão; senão None."""
    pasta, ficha = _pasta_da_familia(Path(caminho))
    if ficha is None or {k: ficha.get(k) for k in ("origem", "tamanho", "alterado")} != _ficha(Path(caminho)):
        return None
    return sorted(pasta.glob("*.igz")) or None


# ---- O Revit ---------------------------------------------------------------------
class Leitura:
    """O Revit aberto para ler ``caminhos``. Use com ``with``: na saída tira o leitor da pasta do Revit."""

    def __init__(self, caminhos):
        achado = instalado()
        if achado is None:
            raise ValueError(f"é preciso ter o Revit {ANO_MINIMO} ou mais novo neste computador")
        self.ano, self.exe = achado
        self.caminhos = [Path(c).resolve() for c in caminhos]
        self.processo = None

    def __enter__(self):
        self.pasta = Path(tempfile.mkdtemp(prefix="archbim-rfa-"))
        self.manifesto = Path(os.environ["APPDATA"]) / "Autodesk" / "Revit" / "Addins" / str(self.ano) / "ArchBIM.addin"
        try:
            self.saidas = {c: self.pasta / f"{i}.json" for i, c in enumerate(self.caminhos)}
            pedido = self.pasta / "pedido.txt"
            pedido.write_text(json.dumps([{"origem": str(c), "saida": str(s)} for c, s in self.saidas.items()]), encoding="utf-8")
            # Pasta fixa: a permissão que a pessoa dá no Revit vale para este arquivo.
            leitor = Path(os.environ["LOCALAPPDATA"]) / "ArchBIM" / "revit" / "ArchBIMRevit.dll"
            leitor.parent.mkdir(parents=True, exist_ok=True)
            novo = (app_root() / "resources" / "revit" / "ArchBIMRevit.dll").read_bytes()
            if not leitor.is_file() or leitor.read_bytes() != novo:
                leitor.write_bytes(novo)
            self.manifesto.parent.mkdir(parents=True, exist_ok=True)
            self.manifesto.write_text(_MANIFESTO.format(dll=leitor), encoding="utf-8")
            self.processo = subprocess.Popen([str(self.exe), "/nosplash"], cwd=self.pasta,
                                             env=dict(os.environ, ARCHBIM_RFA_PEDIDO=str(pedido)))
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        self.manifesto.unlink(missing_ok=True)
        shutil.rmtree(self.pasta, ignore_errors=True)

    def prontas(self) -> int:
        return sum(s.exists() for s in self.saidas.values())

    def terminou(self) -> bool:
        return self.prontas() == len(self.saidas) or self.processo.poll() is not None

    def cancelar(self):
        if self.processo.poll() is None:
            self.processo.kill()

    def resultado(self, caminho) -> dict:
        saida = self.saidas[Path(caminho).resolve()]
        if not saida.exists():
            return {"erro": "o Revit fechou antes de ler a família"}
        return json.loads(saida.read_text(encoding="utf-8"))


# ---- Do JSON para a biblioteca ---------------------------------------------------
def cena_do_tipo(tipo: dict, nome: str):
    """Uma cena com a peça, ou None se o tipo não tem sólidos."""
    from core.group import Group
    from core.materials import Material, register
    from core.scene import Scene

    from .gsm import malha_de
    cena, prontos = Scene(), {}

    def atributos(mat):
        if mat not in prontos:
            r, g, b, transparencia = tipo["materiais"].get(mat, (200, 200, 200, 0))
            m = Material(mat or "Revit (sem material)", color=(r / 255, g / 255, b / 255),
                         opacity=1 - transparencia / 100 if transparencia else None)
            m.name = register(cena.materials, m)
            prontos[mat] = m.face_attrs()
        return prontos[mat]

    alturas = [z for corpo in tipo["corpos"] for f in corpo for z in f["v"][2::3]]
    corpos, base = [], min(alturas, default=0.0) if tipo.get("pousar") else 0.0
    for corpo in tipo["corpos"]:
        faces = []
        for f in corpo:
            v, t = f["v"], f["t"]
            pontos = [(v[i], v[i + 1], v[i + 2] - base) for i in range(0, len(v), 3)]
            faces += [([[pontos[i] for i in t[k:k + 3]]], f["m"]) for k in range(0, len(t), 3)]
        corpos.append(SimpleNamespace(faces=faces))
    malha = malha_de(corpos, atributos)
    if not malha.faces:
        return None
    cena.groups.append(Group(malha, name=nome))
    return cena


def guardar(caminho, dados: dict):
    """Grava os tipos na biblioteca: (peças, avisos). Levanta ValueError se nada se aproveita."""
    from formats import igz

    caminho = Path(caminho)
    if dados.get("erro"):
        raise ValueError(dados["erro"])
    pasta, _ficha_antiga = _pasta_da_familia(caminho)
    pasta.parent.mkdir(parents=True, exist_ok=True)
    provisoria = Path(tempfile.mkdtemp(prefix=".nova-", dir=pasta.parent))
    avisos, nomes = [], set()
    try:
        for tipo in dados["tipos"]:
            rotulo = caminho.stem if tipo["nome"] in ("", caminho.stem) else f"{caminho.stem} - {tipo['nome']}"
            cena = cena_do_tipo(tipo, rotulo)
            if cena is None:
                avisos.append(f"o tipo «{tipo['nome']}» não tem geometria 3D" + (f" ({tipo['erro']})" if tipo.get("erro") else ""))
                continue
            if tipo.get("faltam"):
                avisos.append(f"o tipo «{tipo['nome']}» entrou sem estas medidas do catálogo (.txt): " + ", ".join(tipo["faltam"]))
            if tipo.get("solta"):
                avisos.append(f"o tipo «{tipo['nome']}» pode ter saído com as medidas de outro tipo; confira")
            base = nome = nome_de_arquivo(rotulo)[:100]
            n = 2
            while nome.lower() in nomes:
                nome, n = f"{base} ({n})", n + 1
            nomes.add(nome.lower())
            igz.save_scene(cena, provisoria / f"{nome}.igz")
        if not nomes:
            raise ValueError("a família não tem geometria 3D")
        if dados["total"] > len(dados["tipos"]):
            avisos.append(f"a família tem {dados['total']} tipos; entraram os {len(dados['tipos'])} primeiros")
        (provisoria / _ORIGEM).write_text(json.dumps(_ficha(caminho), ensure_ascii=False), encoding="utf-8")
        novas = sorted(a.name for a in provisoria.glob("*.igz"))
        if pasta.exists():                              # família que mudou: o resto da pasta fica como está
            for a in [*novas, _ORIGEM]:
                (provisoria / a).replace(pasta / a)
        else:
            provisoria.rename(pasta)
    finally:
        shutil.rmtree(provisoria, ignore_errors=True)
    return [pasta / n for n in novas], avisos
