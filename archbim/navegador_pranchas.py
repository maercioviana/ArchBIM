# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba «Navegador» do compositor de pranchas: plantas, forros, elevações, cortes e vistas, arrastáveis.

Soltar um item na prancha cria um quadro de vista ali. O quadro precisa de uma cena salva: cada item
ganha a sua (pasta «ArchBIM · pranchas»), com o próprio plano de corte escondido, para que a planta
do térreo e a do 1º pavimento não dividam o mesmo plano. Arrastar de novo atualiza essa cena.
"""
from __future__ import annotations

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from core.camera import OrbitCamera
from core.history import AddSceneCommand, Command, CompoundCommand
from core.saved_views import SavedView
from core.section import SectionPlane

from . import cortes
from . import elementos as E
from . import elevacoes

PASTA = "ArchBIM · pranchas"
PLANTA, FORRO = "Planta ArchBIM", "Forro ArchBIM"
ESCALAS = ("automática", "1:20", "1:25", "1:50", "1:75", "1:100", "1:125", "1:200", "1:500")
ESCALA_PADRAO = "1:50"
VISTAS_3D = (("Perspectiva", "iso"), ("Frontal", "front"), ("Posterior", "back"), ("Esquerda", "left"),
             ("Direita", "right"))


def itens(cena):
    """[(ramo, [(rótulo, chave)])] do que se pode pôr numa prancha."""
    pavs = list(enumerate(E.projeto(cena)["pavimentos"]))[::-1]
    return [
        ("Plantas", [(p["nome"], ("planta", i)) for i, p in pavs]),
        ("Plantas de forro", [(p["nome"], ("forro", i)) for i, p in pavs]),
        ("Elevações", [(e["nome"], ("elevacao", e["id"])) for e in elevacoes.listar(cena)]),
        ("Cortes", [(s.name or f"Corte {i + 1}", ("corte", s.uid)) for i, s in enumerate(cortes.cortes(cena))]),
        ("Vistas 3D", [(n, ("3d", n)) for n, _v in VISTAS_3D]),
        ("Vistas salvas", [(v.name, ("cena", v.name)) for v in cena.saved_views if v.folder != PASTA]),
    ]


class _NovoPlano(Command):
    """Plano de corte escondido de uma vista de prancha; não vira o corte ativo da tela."""

    def __init__(self, plano):
        self.plano = plano

    def do(self, scene):
        scene.section_planes.append(self.plano)
        scene.bump_sections()

    def undo(self, scene):
        if self.plano in scene.section_planes:
            scene.section_planes.remove(self.plano)
        scene.bump_sections()


def interno(nome):
    """Plano das plantas, forros e elevações (da tela ou de prancha): fica fora da lista de cortes."""
    return any(nome == b or nome.startswith(b + " · ") for b in (PLANTA, FORRO, elevacoes.CORTE_ELEVACAO))


def _camera(cena, vista, alvo_z=None):
    cam = OrbitCamera()
    lo, hi = cena.bounds()
    if lo is not None:
        cam.target = QVector3D((lo.x() + hi.x()) / 2, (lo.y() + hi.y()) / 2,
                               (lo.z() + hi.z()) / 2 if alvo_z is None else alvo_z)
        cam.distance = max((hi - lo).length() * 1.5, 5.0)
    if isinstance(vista, str):
        cam.set_view(vista)
    else:
        cam.yaw, cam.pitch = vista
    cam.perspective = vista == "iso"
    return cam


def _plano(cena, comandos, nome, ponto, normal):
    plano = next((s for s in cena.section_planes if s.name == nome), None)
    if plano is None:
        plano = SectionPlane(ponto, normal, name=nome, hidden=True)
        comandos.append(_NovoPlano(plano))
    else:                       # arrastar de novo acompanha o pavimento ou a elevação como estão agora
        plano.point, plano.normal = ponto, normal
        cena.bump_sections()
    return plano


def cena_salva(cena, historia, chave):
    """Nome da cena salva que mostra o item ``chave`` (criada ou atualizada agora), ou None."""
    que, qual = chave
    if que == "cena":
        return qual if any(v.name == qual for v in cena.saved_views) else None
    comandos, plano = [], None
    if que in ("planta", "forro"):
        pavs = E.projeto(cena)["pavimentos"]
        if qual >= len(pavs):
            return None
        pav = pavs[qual]
        if que == "planta":
            z = pav["cota"] + E.corte_da_planta(cena)
            plano = _plano(cena, comandos, f"{PLANTA} · {pav['nome']}", QVector3D(0, 0, z), QVector3D(0, 0, 1))
            nome, cam = f"Planta · {pav['nome']}", _camera(cena, "top", z)
        else:
            z = E.cota_do_forro(cena, qual)
            plano = _plano(cena, comandos, f"{FORRO} · {pav['nome']}", QVector3D(0, 0, z), QVector3D(0, 0, -1))
            nome, cam = f"Forro · {pav['nome']}", _camera(cena, "bottom", z)
    elif que == "elevacao":
        e = elevacoes.por_id(cena, qual)
        if e is None:
            return None
        if e["a"] is not None:
            plano = _plano(cena, comandos, f"{elevacoes.CORTE_ELEVACAO} · {e['id']}",
                           QVector3D(e["a"][0], e["a"][1], 0), QVector3D(-e["f"][0], -e["f"][1], 0))
        nome, cam = e["nome"], _camera(cena, (elevacoes.guinada(e), 0.0))
    elif que == "corte":
        plano = next((s for s in cena.section_planes if s.uid == qual), None)
        if plano is None:
            return None
        nome = plano.name or "Corte"
        cam = _camera(cena, (cortes.guinada(plano), 0.0) if cortes.vertical(plano) else "top")
    else:
        nome, cam = f"3D · {qual}", _camera(cena, dict(VISTAS_3D)[qual])
    vista = SavedView.capture(nome, cena, cam)
    vista.folder = PASTA
    vista.section = {**(vista.section or {}), "active": plano.uid if plano else None}
    vista.section.pop("box", None)
    velha = next((v for v in cena.saved_views if v.name == nome), None)
    if velha is not None and velha.folder != PASTA:          # o nome é de uma cena do usuário: não mexo nela
        vista.name = nome = f"{nome} (prancha)"
        velha = next((v for v in cena.saved_views if v.name == nome), None)
    if velha is not None:
        velha.__dict__.update({k: v for k, v in vista.__dict__.items() if k != "name"})
        cena.version += 1
    else:
        comandos.append(AddSceneCommand(vista))
    if comandos:
        historia.execute(CompoundCommand(comandos) if len(comandos) > 1 else comandos[0])
    return nome


def escala(texto):
    """1:50 → 50.0; «automática» (ou texto inválido) → None: vale a que cabe no quadro."""
    try:
        n = float(str(texto).split(":")[-1].replace(",", "."))
    except ValueError:
        return None
    return n if n > 0 else None


class _Arvore(QTreeWidget):
    def __init__(self, aba):
        super().__init__()
        self.aba = aba
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QTreeWidget.DragOnly)
        self.setSelectionMode(QTreeWidget.ExtendedSelection)

    def mimeData(self, itens_):
        from views.composer import SCENE_MIME
        nomes = [n for n in (self.aba.preparar(i.data(0, Qt.UserRole)) for i in itens_
                             if i.data(0, Qt.UserRole)) if n]
        dados = QMimeData()
        dados.setData(SCENE_MIME, "\n".join(nomes).encode("utf-8"))
        return dados


class AbaNavegador(QWidget):
    def __init__(self, casca, compositor):
        super().__init__()
        self.casca, self.compositor = casca, compositor
        self.arrastados = set()         # cenas que saíram desta aba: ao soltar, ganham a escala escolhida
        v = QVBoxLayout(self)
        v.setContentsMargins(2, 2, 2, 2)
        v.addWidget(QLabel("Arraste para a prancha aberta:"))
        self.arvore = _Arvore(self)
        v.addWidget(self.arvore, 1)
        h = QHBoxLayout()
        h.addWidget(QLabel("Escala ao soltar:"))
        self.escala = QComboBox()
        self.escala.setEditable(True)
        self.escala.addItems(ESCALAS)
        self.escala.setCurrentText(ESCALA_PADRAO)
        self.escala.setToolTip("Escala do quadro novo; depois ela se edita nas propriedades do quadro.")
        h.addWidget(self.escala, 1)
        v.addLayout(h)
        carimbo = QPushButton("Editor de carimbo (ABNT)…")
        carimbo.clicked.connect(lambda: casca.editor_de_carimbo())
        v.addWidget(carimbo)

    def encher(self):
        self.arvore.clear()
        for ramo, lista in itens(self.casca.cena):
            r = QTreeWidgetItem(self.arvore, [ramo])
            r.setFlags(r.flags() & ~Qt.ItemIsDragEnabled)
            for rotulo, chave in lista:
                i = QTreeWidgetItem(r, [rotulo])
                i.setData(0, Qt.UserRole, chave)
            r.setExpanded(True)

    def showEvent(self, evento):
        self.encher()
        super().showEvent(evento)

    def preparar(self, chave):
        nome = cena_salva(self.casca.cena, self.casca.historia, tuple(chave))
        if nome:
            self.arrastados.add(nome)
        return nome

    def colocar(self, original, nome, x_mm=None, y_mm=None):
        quadro = original(nome, x_mm, y_mm)
        if quadro is not None and nome in self.arrastados:
            n = escala(self.escala.currentText())
            if n:
                quadro.scale_n = n
            # a cena em perspectiva só sai em perspectiva com o quadro marcado
            quadro.perspective = any(v.perspective for v in self.casca.cena.saved_views if v.name == nome)
            self.compositor._rebuild_canvas()
        return quadro


def instalar(casca, compositor):
    """Põe a aba «Navegador» ao lado de Layout, Itens e Propriedades (uma vez por compositor)."""
    if getattr(compositor, "archbim_navegador", None) is not None:
        return compositor.archbim_navegador
    aba = AbaNavegador(casca, compositor)
    original = compositor.place_scene_at
    compositor.place_scene_at = lambda nome, x_mm=None, y_mm=None: aba.colocar(original, nome, x_mm, y_mm)
    compositor._pages["navegador"] = aba
    compositor._page_titles["navegador"] = "Navegador"
    compositor._place_page("navegador", compositor._tabs)
    compositor.archbim_navegador = aba
    aba.encher()
    return aba
