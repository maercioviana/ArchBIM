# SPDX-License-Identifier: GPL-3.0-or-later
"""Arquivos vinculados: o desenho ou modelo de outra pessoa dentro do projeto, recarregado quando o arquivo muda.

O vínculo é um grupo comum com a origem anotada em ``ext``. O conteúdo fica gravado no projeto, então ele
abre mesmo sem o arquivo; recarregar troca o conteúdo e mantém posição, nome, camada e visibilidade.
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtGui import QMatrix4x4, QVector3D

from core.group import Group
from core.history import Command, CompoundCommand, DeleteGroupCommand, InsertGroupCommand
from core.image_plane import ImagePlane
from core.insert import import_document_as_component
from core.mesh import Mesh

from . import bibliotecas

CHAVE = "archbim_vinculo"
MODELOS = (".ifc", ".skp", ".igz", ".dae", ".glb", ".obj", ".stl")
CAD = (".dxf", ".dwg")
ATUAL, MUDOU, SUMIU = "Atualizado", "O arquivo mudou", "Arquivo não encontrado"
PONTOS_POR_POLEGADA = 200


def info(g) -> dict | None:
    return (getattr(g, "ext", None) or {}).get(CHAVE)


def todos(cena) -> list:
    return [(g, info(g)) for g in cena.groups if info(g)]


def achar(dado, projeto=None) -> Path | None:
    """O arquivo no lugar de origem ou, se a pasta toda foi mudada de lugar, ao lado do projeto."""
    candidatos = [Path(dado["caminho"])]
    if projeto:
        pasta = Path(projeto).parent
        if dado.get("relativo"):
            candidatos.append(pasta / dado["relativo"])
        candidatos.append(pasta / candidatos[0].name)
    return next((c for c in candidatos if c.is_file()), None)


def estado(dado, projeto=None) -> str:
    caminho = achar(dado, projeto)
    if caminho is None:
        return SUMIU
    return MUDOU if [caminho.stat().st_mtime, caminho.stat().st_size] != dado["marca"] else ATUAL


def ler(cena, caminho, escala=1.0, projeto=None) -> Group:
    """O arquivo num grupo só, na origem dele, com a procedência anotada."""
    caminho = Path(caminho).resolve()
    s = caminho.stat()                              # antes de ler: se mudar durante a leitura, aparece como mudado
    marca = [s.st_mtime, s.st_size]
    origem = bibliotecas.carregar(caminho, escala)
    miolo = import_document_as_component(cena, origem, caminho.stem)
    if miolo is None:
        raise ValueError("o arquivo não tem geometria que se possa ler")
    g = Group(Mesh(), name=caminho.name)            # sempre um grupo por fora: a posição do vínculo é só a matriz dele
    g.adopt([miolo])
    g.source = caminho.name
    relativo = None
    if projeto:
        try:
            relativo = os.path.relpath(caminho, Path(projeto).parent)
        except ValueError:                          # outro disco
            pass
    g.ext = {CHAVE: {"caminho": str(caminho), "relativo": relativo, "escala": escala, "marca": marca,
                     "deslocado": list(getattr(origem, "deslocado", (0.0, 0.0, 0.0)))}}
    return g


def _executar(historia, comando):
    if not historia.execute(comando):
        raise ValueError(historia.last_error or "não foi possível concluir")


def vincular(cena, historia, caminho, escala=1.0, z=0.0, projeto=None) -> Group:
    """Origem com origem, no nível ``z``."""
    g = ler(cena, caminho, escala, projeto)
    g.xform = QMatrix4x4()
    g.xform.translate(0.0, 0.0, z)
    _executar(historia, InsertGroupCommand(g))
    return g


def recarregar(cena, historia, g, caminho=None, projeto=None) -> Group:
    dado = info(g)
    caminho = Path(caminho) if caminho else achar(dado, projeto)
    if caminho is None:
        raise ValueError(f"o arquivo {dado['caminho']} não foi encontrado; use «Recarregar de…»")
    novo = ler(cena, caminho, dado["escala"], projeto)
    m = QMatrix4x4(g.xform) if g.xform is not None else QMatrix4x4()
    # o desenho em coordenadas UTM vem para perto da origem por um deslocamento que depende do conteúdo
    de, para = dado.get("deslocado") or [0.0] * 3, info(novo)["deslocado"]
    m.translate(*(b - a for a, b in zip(de, para)))
    novo.xform = m
    novo.name, novo.layer, novo.hidden, novo.locked, novo.uid = g.name, g.layer, g.hidden, g.locked, g.uid
    if g.name == Path(dado["caminho"]).name:
        novo.name = Path(caminho).name
    _executar(historia, CompoundCommand([DeleteGroupCommand(g), InsertGroupCommand(novo)]))
    return novo


class Mudar(Command):
    """Troca atributos simples de um grupo, com desfazer."""

    def __init__(self, g, **novos):
        self.g, self.novos = g, novos

    def do(self, scene):
        self.velhos = {k: getattr(self.g, k) for k in self.novos}
        for k, v in self.novos.items():
            setattr(self.g, k, v)

    def undo(self, scene):
        for k, v in self.velhos.items():
            setattr(self.g, k, v)


def incorporar(cena, historia, g):
    """Deixa de ser vínculo: fica como um grupo do projeto."""
    _executar(historia, Mudar(g, ext={k: v for k, v in g.ext.items() if k != CHAVE} or None))


def mostrar(cena, historia, g, sim):
    _executar(historia, Mudar(g, hidden=not sim))


def remover(cena, historia, g):
    _executar(historia, DeleteGroupCommand(g))


# ---- PDF ---------------------------------------------------------------------------------------
def paginas_do_pdf(caminho) -> list:
    """[(largura, altura)] em mm de papel."""
    from PySide6.QtPdf import QPdfDocument
    doc = QPdfDocument()
    if doc.load(str(caminho)) != QPdfDocument.Error.None_:
        raise ValueError("o PDF não pôde ser lido (protegido por senha ou danificado)")
    return [(doc.pagePointSize(i).width() * 25.4 / 72, doc.pagePointSize(i).height() * 25.4 / 72)
            for i in range(doc.pageCount())]


def pdf(cena, historia, caminho, pagina=0, escala=50.0, z=0.0) -> ImagePlane:
    """Uma página como imagem de referência, no tamanho real do desenho."""
    from PySide6.QtCore import QBuffer, QIODevice, QSize
    from PySide6.QtPdf import QPdfDocument

    from core.history import AddImagePlaneCommand
    from core.texture import cache_image
    folhas = paginas_do_pdf(caminho)
    if not 0 <= pagina < len(folhas) or not escala > 0:
        raise ValueError("página ou escala inválida")
    larg, alt = folhas[pagina]
    # shortcut: no máximo 8000 pixels no lado maior (uma A0 fica com ~170 por polegada); dividir em partes se faltar nitidez
    k = min(PONTOS_POR_POLEGADA / 25.4, 8000 / max(larg, alt))
    doc = QPdfDocument()
    doc.load(str(caminho))
    figura = doc.render(pagina, QSize(round(larg * k), round(alt * k)))
    if figura.isNull():
        raise ValueError("a página não pôde ser desenhada")
    fundo = figura.convertToFormat(figura.Format.Format_ARGB32_Premultiplied)
    from PySide6.QtGui import QColor, QImage, QPainter
    papel = QImage(fundo.size(), QImage.Format_RGB32)       # o PDF vem transparente
    papel.fill(QColor("white"))
    pintor = QPainter(papel)
    pintor.drawImage(0, 0, fundo)
    pintor.end()
    memoria = QBuffer()
    memoria.open(QIODevice.WriteOnly)
    papel.save(memoria, "PNG")
    nome = Path(caminho).stem + (f" p{pagina + 1}" if len(folhas) > 1 else "")
    arquivo = cache_image(bytes(memoria.data()), nome + ".png", "imported")
    w, h = larg * escala / 1000, alt * escala / 1000
    img = ImagePlane(str(arquivo), QVector3D(0, 0, z), QVector3D(w, 0, 0), QVector3D(0, h, 0), h / w, nome)
    _executar(historia, AddImagePlaneCommand(img))
    return img
