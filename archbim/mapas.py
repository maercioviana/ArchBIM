# SPDX-License-Identifier: GPL-3.0-or-later
"""Mapa de vistas e livro de layouts do navegador, sobre as cenas salvas e as pranchas da base."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QGridLayout, QInputDialog, QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from core.composition import PAPER_SIZES_MM, Composicion, MarcoVista
from core.history import AddSceneCommand, DeleteScenesCommand, UpdateSceneCommand
from core.saved_views import RenameSceneCommand, SavedView

from . import aba_passeio

ESCALAS = ("20", "25", "50", "75", "100", "125", "200", "500")


def _painel(arvore, botoes):
    painel = QWidget(objectName="info")
    v = QVBoxLayout(painel)
    v.setContentsMargins(2, 2, 2, 2)
    v.setSpacing(2)
    v.addWidget(arvore)
    grade = QGridLayout()
    grade.setSpacing(2)
    for i, (rotulo, fn) in enumerate(botoes):
        b = QPushButton(rotulo)
        b.clicked.connect(lambda _=False, f=fn: QTimer.singleShot(0, f))
        grade.addWidget(b, i // 2, i % 2)
    v.addLayout(grade)
    return painel


class Mapas:
    def __init__(self, casca):
        self.casca = casca
        self.vistas, self.livro = QTreeWidget(), QTreeWidget()
        for arvore in (self.vistas, self.livro):
            arvore.setHeaderHidden(True)
        self.vistas.itemClicked.connect(lambda i, _c=0: self.mostrar_vista(i.data(0, Qt.UserRole)))
        self.livro.itemDoubleClicked.connect(lambda i, _c=0: self.abrir_layout(i.data(0, Qt.UserRole)))
        self.painel_vistas = _painel(self.vistas, (
            ("Salvar vista…", self.pedir_vista), ("Atualizar", self.atualizar_vista),
            ("Renomear…", self.pedir_nome), ("Excluir", self.excluir_vista)))
        self.painel_livro = _painel(self.livro, (
            ("Novo layout…", self.pedir_layout), ("Colocar vista…", self.pedir_colocacao),
            ("Abrir", self.abrir_layout), ("Excluir", self.excluir_layout)))

    @property
    def cena(self):
        return self.casca.cena

    # ---- listas -----------------------------------------------------------
    def encher(self):
        atual_v, atual_l = self.vista_atual(), self.layout_atual()
        self.vistas.clear()
        for vista in self.cena.saved_views:
            item = QTreeWidgetItem(self.vistas, [vista.name])
            item.setData(0, Qt.UserRole, vista.name)
            if atual_v is vista:
                self.vistas.setCurrentItem(item)
        self.livro.clear()
        for i, folha in enumerate(self.cena.compositions):
            item = QTreeWidgetItem(self.livro, [f"{folha.name}  ({folha.paper})"])
            item.setData(0, Qt.UserRole, i)
            for quadro in folha.frames:
                nome = quadro.view_key.removeprefix("scene:") if quadro.view_key.startswith("scene:") else "vista atual"
                filho = QTreeWidgetItem(item, [f"{nome}  1:{quadro.scale_n:g}"])
                filho.setData(0, Qt.UserRole, i)
            item.setExpanded(True)
            if atual_l is folha:
                self.livro.setCurrentItem(item)

    def vista_atual(self):
        item = self.vistas.currentItem()
        nome = item.data(0, Qt.UserRole) if item else None
        return next((v for v in self.cena.saved_views if v.name == nome), None)

    def layout_atual(self):
        item = self.livro.currentItem()
        i = item.data(0, Qt.UserRole) if item else None
        return self.cena.compositions[i] if i is not None and i < len(self.cena.compositions) else None

    def _mudou(self):
        marcar = getattr(self.casca.janela, "set_dirty", None)
        if marcar:
            marcar()
        compositor = getattr(self.casca.janela, "_composer", None)
        if compositor is not None:
            if compositor.comp not in self.cena.compositions and self.cena.compositions:
                compositor.comp = self.cena.compositions[0]
            compositor._reload_comp_combo()
            compositor._rebuild_canvas()
        self.encher()

    # ---- vistas -----------------------------------------------------------
    def _livre(self, nome):
        nome = nome.strip()
        if not nome or any(v.name == nome for v in self.cena.saved_views):
            raise ValueError("dê um nome de vista que ainda não exista")
        return nome

    def salvar_vista(self, nome):
        vp = self.casca.janela.viewport
        vista = SavedView.capture(self._livre(nome), self.cena, vp.camera)
        self.casca.historia.execute(AddSceneCommand(vista))
        self.encher()
        return vista

    def pedir_vista(self):
        sugestao = f"Vista {len(self.cena.saved_views) + 1}"
        nome, ok = QInputDialog.getText(self.casca.janela, "Salvar vista", "Nome da vista:", text=sugestao)
        if ok:
            try:
                self.salvar_vista(nome)
            except ValueError as erro:
                self.casca._avisar(str(erro))

    def mostrar_vista(self, nome):
        vista = next((v for v in self.cena.saved_views if v.name == nome), None)
        if vista is None:
            return
        aba_passeio.sair(self.casca)
        vp = self.casca.janela.viewport
        vista.apply_state(self.cena)
        vp.set_projection("perspective" if vista.perspective else "parallel")
        vista.apply_camera(vp.camera)
        self.cena.version += 1
        vp.update()

    def atualizar_vista(self):
        vista = self.vista_atual()
        if vista is None:
            return self.casca.janela.viewport.flash_status("Escolha uma vista na lista", 4000)
        self.casca.historia.execute(UpdateSceneCommand(vista, self.casca.janela.viewport.camera))
        self.casca.janela.viewport.flash_status(f"Vista «{vista.name}» atualizada", 4000)

    def pedir_nome(self):
        vista = self.vista_atual()
        if vista is None:
            return
        nome, ok = QInputDialog.getText(self.casca.janela, "Renomear vista", "Nome:", text=vista.name)
        if ok and nome.strip() != vista.name:
            if not self.casca.historia.execute(RenameSceneCommand(vista, nome.strip())):
                self.casca._avisar("Esse nome não pode ser usado")
            self.encher()

    def excluir_vista(self):
        vista = self.vista_atual()
        if vista is not None:
            self.casca.historia.execute(DeleteScenesCommand([vista]))      # Ctrl+Z desfaz
            self.encher()

    # ---- layouts ----------------------------------------------------------
    def novo_layout(self, nome, papel="A3", paisagem=True):
        nome = nome.strip()
        if not nome:
            raise ValueError("dê um nome ao layout")
        folha = Composicion(name=nome, paper=papel, landscape=paisagem)
        folha.cajetin = folha.default_cajetin()
        self.cena.compositions.append(folha)
        self._mudou()
        return folha

    def colocar_vista(self, folha, vista, escala=100.0):
        """Um quadro da vista no layout, em grade de 2 colunas acima do carimbo."""
        largura, altura = folha.page_size_mm()
        m = folha.margin_mm
        w, h = (largura - 3 * m) / 2, (altura - 3 * m - 40) / 2
        n = len(folha.frames) % 4
        quadro = MarcoVista(x_mm=m + (n % 2) * (w + m), y_mm=m + (n // 2) * (h + m), w_mm=w, h_mm=h,
                            view_key=f"scene:{vista}", scale_n=float(escala), show_title=True)
        folha.frames.append(quadro)
        self._mudou()
        return quadro

    def pedir_layout(self):
        nome, ok = QInputDialog.getText(self.casca.janela, "Novo layout", "Nome:",
                                        text=f"A-{len(self.cena.compositions) + 1:02d}")
        if not (ok and nome.strip()):
            return
        papel, ok = QInputDialog.getItem(self.casca.janela, "Novo layout", "Papel:", list(PAPER_SIZES_MM), 1, False)
        if ok:
            self.novo_layout(nome, papel)

    def pedir_colocacao(self):
        folha = self.layout_atual()
        nomes = [v.name for v in self.cena.saved_views]
        if folha is None or not nomes:
            self.casca._avisar("Escolha um layout no livro e salve pelo menos uma vista no mapa de vistas.")
            return
        atual = self.vista_atual()
        vista, ok = QInputDialog.getItem(self.casca.janela, "Colocar vista", "Vista:", nomes,
                                         nomes.index(atual.name) if atual else 0, False)
        if not ok:
            return
        escala, ok = QInputDialog.getItem(self.casca.janela, "Colocar vista", "Escala 1:", list(ESCALAS), 4, False)
        if ok:
            self.colocar_vista(folha, vista, float(escala))

    def abrir_layout(self, indice=None):
        if indice is None:
            folha = self.layout_atual()
            if folha is None:
                return self.casca.menus["Arquivo/Compositor de folhas"].trigger()
            indice = self.cena.compositions.index(folha)
        compositor = self.casca.janela._ensure_composer()
        compositor._reload_comp_combo()
        compositor.show_sheet(indice)

    def excluir_layout(self):
        folha = self.layout_atual()
        if folha is None:
            return
        if QMessageBox.question(self.casca.janela, "Excluir layout",
                                f"Excluir o layout «{folha.name}»? Esta ação não tem Desfazer.") == QMessageBox.Yes:
            self.cena.compositions.remove(folha)
            self._mudou()
