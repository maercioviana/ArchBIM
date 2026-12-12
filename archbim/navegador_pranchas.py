# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba «Navegador de projetos» do compositor: plantas, forros, elevações, cortes, vistas e documentos, arrastáveis.

Soltar um item na prancha cria um quadro de vista ali. O quadro precisa de uma cena salva: cada item
ganha a sua (pasta «ArchBIM · pranchas»), com o próprio plano de corte escondido, para que a planta
do térreo e a do 1º pavimento não dividam o mesmo plano. Arrastar de novo atualiza essa cena.
Os documentos (listas do projeto e índice de pranchas) viram um quadro de textos e linhas, agrupado.
"""
from __future__ import annotations

import uuid

from PySide6.QtCore import QEvent, QMimeData, Qt
from PySide6.QtGui import QFont, QFontMetricsF, QVector3D
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from core.camera import OrbitCamera
from core.composition import AddItemCommand, FormaItem, IndiceLaminas, TextoItem
from core.composition import CompoundCommand as VariosNaPrancha
from core.history import AddSceneCommand, Command, CompoundCommand
from core.saved_views import SavedView
from core.section import SectionPlane

from . import cortes
from . import documentacao as DOC
from . import elementos as E
from . import elevacoes
from . import vista as VT
from .cotagem import PREFIXOS_DA_VISTA
from .icones import icone

PASTA = "ArchBIM · pranchas"
TITULO = "Navegador de projetos"
INDICE = "Índice de pranchas"
#: prefixo do item do arrasto que é documento, não cena
DOCUMENTO = "\x1fdocumento:"
PLANTA, FORRO = "Planta ArchBIM", "Forro ArchBIM"
ESCALA_DA_VISTA = "da vista"
ESCALAS = (ESCALA_DA_VISTA, "automática", "1:20", "1:25", "1:50", "1:75", "1:100", "1:125", "1:200", "1:500")
ESCALA_PADRAO = ESCALA_DA_VISTA
ICONES = {"planta": "planta", "forro": "planta", "elevacao": "elevacao", "corte": "corte", "3d": "tres_d",
          "cena": "tres_d", "documento": "lista"}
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
        ("Documentos", [(n, ("documento", n)) for n in (*DOC.LISTAS, INDICE)]),
    ]


def itens_da_lista(nome, cabecalho, linhas, corpo=7.0):
    """(itens, largura, altura) em mm, a partir de (0, 0): título, moldura e uma coluna de texto por campo."""
    familia, s = "Arial", corpo * 0.3528 / 100.0 * 0.75          # a escala com que o compositor desenha texto
    fonte, negrito = QFont(familia), QFont(familia)
    for f in (fonte, negrito):
        f.setPixelSize(100)
    negrito.setBold(True)
    normal, forte = QFontMetricsF(fonte), QFontMetricsF(negrito)
    linhas = [[str(v).replace(".", ",") if isinstance(v, float) else str(v) for v in r] for r in linhas] \
        or [["(nenhum no projeto)"] + [""] * (len(cabecalho) - 1)]
    grupo, linha_mm, folga = uuid.uuid4().hex, forte.lineSpacing() * s, 1.2
    y_cab = linha_mm * 1.3 + 2 * folga
    y_corpo = y_cab + linha_mm + 2 * folga
    altura = y_corpo + normal.lineSpacing() * s * len(linhas) + folga
    textos, x = [], folga

    def texto(conteudo, x_, y_, larg, **extra):
        return TextoItem(x_mm=x_, y_mm=y_, w_mm=larg, text=conteudo, size_pt=corpo, family=familia, group_id=grupo, **extra)

    for i, campo in enumerate(cabecalho):
        larg = max(forte.horizontalAdvance(campo), *(normal.horizontalAdvance(r[i]) for r in linhas)) * s + 1.0
        textos.append(texto(campo, x, y_cab + folga, larg, bold=True))
        textos.append(texto("\n".join(r[i] for r in linhas), x, y_corpo, larg))
        x += larg + 2 * folga
    largura = max(x - folga, forte.horizontalAdvance(nome) * s * 1.1 + 4 * folga)
    moldura = [FormaItem(kind="rect", x_mm=0, y_mm=0, w_mm=largura, h_mm=altura, stroke_mm=0.35, fill=True,
                         fill_color="#ffffff", group_id=grupo, list_name=f"Lista · {nome}")]
    moldura += [FormaItem(kind="linea", x_mm=0, y_mm=y, w_mm=largura, h_mm=0, stroke_mm=0.2, group_id=grupo)
                for y in (y_cab, y_corpo - folga / 2)]
    titulo = texto(nome.upper(), folga, folga, largura - 2 * folga, bold=True)
    return moldura + [titulo] + textos, largura, altura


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
    # cotas automáticas e anotações: só as da própria vista, seja qual for a aba aberta
    da_vista = [c.name for c in cena.layers if c.name.startswith(PREFIXOS_DA_VISTA)]
    vista.hidden_layers = [c for c in vista.hidden_layers if c not in da_vista] + [
        c for c in da_vista if c.split(" · ", 1)[1] != nome]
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
        self.soltou = False             # acabou de soltar um item: a aba fica aberta para o próximo
        self.arrastados = {}            # cenas que saíram desta aba: ao soltar, ganham a escala escolhida
        v = QVBoxLayout(self)
        v.setContentsMargins(2, 2, 2, 2)
        dica = QLabel("Arraste para a prancha aberta (ou dê dois cliques):")
        dica.setWordWrap(True)
        v.addWidget(dica)
        self.arvore = _Arvore(self)
        self.arvore.itemDoubleClicked.connect(self.inserir)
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
                i.setIcon(0, icone(ICONES[chave[0]]))
            r.setExpanded(True)

    def showEvent(self, evento):
        self.encher()
        super().showEvent(evento)

    def preparar(self, chave):
        if chave[0] == "documento":
            return DOCUMENTO + chave[1]
        nome = cena_salva(self.casca.cena, self.casca.historia, tuple(chave))
        if nome:
            self.arrastados[nome] = tuple(chave)
        return nome

    def inserir(self, item, _coluna=0):
        """Duplo clique: o item entra na prancha aberta sem arrastar."""
        chave = item.data(0, Qt.UserRole)
        nome = self.preparar(chave) if chave else None
        if nome:
            self.compositor.place_scene_at(nome)

    def colocar_documento(self, nome, x_mm=None, y_mm=None):
        comp = self.compositor.comp
        pw, ph = comp.page_size_mm()
        if nome == INDICE:
            novos = [IndiceLaminas(title="ÍNDICE DE PRANCHAS")]
            larg, alt = novos[0].w_mm, novos[0].height_mm(len(self.casca.cena.compositions))
        else:
            novos, larg, alt = itens_da_lista(nome, *DOC.listar(self.casca.cena, nome))
        m = float(comp.margin_mm or 0.0)
        x = max(m, min((pw / 2 if x_mm is None else x_mm) - larg / 2, pw - m - larg))
        y = max(m, min((ph / 2 if y_mm is None else y_mm) - alt / 2, ph - m - alt))
        z = self.compositor._next_z()
        for i, item in enumerate(novos):
            item.x_mm, item.y_mm, item.z = item.x_mm + x, item.y_mm + y, z + i
        if nome == INDICE:
            novos[0].x_mm, novos[0].y_mm = x, y
        self.compositor.history.execute(VariosNaPrancha([AddItemCommand(comp, i) for i in novos]))
        return novos[0]

    def eventFilter(self, _obj, ev):
        if ev.type() == QEvent.MouseButtonPress:         # clicou na folha: volta a abrir as propriedades
            self.soltou = False
        return False

    def colocar(self, original, nome, x_mm=None, y_mm=None):
        if nome.startswith(DOCUMENTO) or nome in self.arrastados:
            self.soltou = True
        if nome.startswith(DOCUMENTO):
            return self.colocar_documento(nome[len(DOCUMENTO):], x_mm, y_mm)
        quadro = original(nome, x_mm, y_mm)
        if quadro is not None and nome in self.arrastados:
            escolhida = self.escala.currentText()
            que, qual = self.arrastados[nome]
            n = VT.escala(self.casca.cena, {"planta": "pavimento"}.get(que, que), qual) \
                if escolhida == ESCALA_DA_VISTA else escala(escolhida)
            if n:
                quadro.scale_n = n
            # a cena em perspectiva só sai em perspectiva com o quadro marcado
            quadro.perspective = any(v.perspective for v in self.casca.cena.saved_views if v.name == nome)
            self.compositor._rebuild_canvas()
        return quadro


def instalar(casca, compositor):
    """Põe a aba «Navegador de projetos» à frente das do compositor (uma vez por compositor)."""
    if getattr(compositor, "archbim_navegador", None) is not None:
        return compositor.archbim_navegador
    aba = AbaNavegador(casca, compositor)
    original = compositor.place_scene_at
    compositor.place_scene_at = lambda nome, x_mm=None, y_mm=None: aba.colocar(original, nome, x_mm, y_mm)
    compositor._pages["navegador"] = aba
    compositor._page_titles["navegador"] = TITULO
    por_pagina = compositor._place_page

    def por_com_icone(chave, abas, indice=None):
        """As abas fechadas do compositor mostram só o ícone: sem ele, a aba aparecia em branco."""
        por_pagina(chave, abas, indice)
        if chave == "navegador":
            abas.setTabIcon(abas.indexOf(aba), icone("navegador"))
    compositor._place_page = por_com_icone
    mostrar = compositor._show_page
    # o item novo chamaria a aba de propriedades e esconderia esta no meio da montagem da folha
    compositor._show_page = lambda chave: None if chave == "props" and aba.soltou else mostrar(chave)
    compositor._view.viewport().installEventFilter(aba)
    compositor._place_page("navegador", compositor._tabs, 0)
    compositor._tabs.setCurrentWidget(aba)
    compositor.archbim_navegador = aba
    aba.encher()
    return aba
