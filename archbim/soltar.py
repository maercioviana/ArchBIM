# SPDX-License-Identifier: GPL-3.0-or-later
"""Arrastar e soltar: arquivos do Windows na janela e itens da biblioteca no desenho."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, QObject, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDrag, QVector3D
from PySide6.QtWidgets import QTreeWidget

from core.group import placement_points
from views import place_drag
from views.viewport._support import _HoverEvent

#: Soltos do Windows, estes abrem como em Arquivo › Abrir; os demais entram no desenho como peça.
_ABREM = (".igz", ".ifc", ".dwg", ".dxf", ".lcf", ".libpack")
_FOLGA = 0.5                                            # entre peças soltas juntas, em metros


class Biblioteca(QTreeWidget):
    """A lista da biblioteca; cada item pode ser arrastado para o desenho."""

    def __init__(self, casca):
        super().__init__()
        self.casca = casca
        self.setHeaderHidden(True)
        self.setDragEnabled(True)

    def dados_do_arraste(self, item):
        tipo, params = (item.data(0, Qt.UserRole) if item else None) or (None, None)
        if tipo in (None, "ajuda", "revolucao"):        # a revolução abre uma janela, não é de soltar
            return None
        mime = QMimeData()
        if tipo == "arquivo":                           # só é lido depois de solto: a leitura pode abrir janelas
            mime.setUrls([QUrl.fromLocalFile(params)])
            return mime
        return place_drag.offer(mime, lambda: self.casca.criar_do_item(tipo, params))

    def startDrag(self, _acoes):  # noqa: N802 - nome do Qt
        mime = self.dados_do_arraste(self.currentItem())
        if mime is not None:
            arraste = QDrag(self)
            arraste.setMimeData(mime)
            place_drag.run(arraste, Qt.CopyAction)


class Soltar(QObject):
    """O que o desenho não aceita sozinho sobe até a janela, e é aqui que os arquivos são recebidos."""

    def __init__(self, casca, extensoes):
        super().__init__(casca.janela)
        self.casca, self.janela, self.extensoes = casca, casca.janela, extensoes
        self.janela.setAcceptDrops(True)
        self.janela.installEventFilter(self)

    def _arquivos(self, mime):
        caminhos = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []
        return [p for p in caminhos if p.suffix.lower() in self.extensoes and p.is_file()]

    def eventFilter(self, _janela, ev):  # noqa: N802 - nome do Qt
        if ev.type() not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            return False
        arquivos = self._arquivos(ev.mimeData())
        if not arquivos:
            return False
        ev.setDropAction(Qt.CopyAction)
        ev.accept()
        if ev.type() == QEvent.Drop:
            pos, da_lista = QPointF(ev.position()), ev.source() is self.casca.biblioteca
            # depois do evento: o Explorer fica preso enquanto ele não volta, e a leitura pode demorar ou perguntar
            QTimer.singleShot(0, self, lambda: self.receber(arquivos, pos, da_lista))
        return True

    def receber(self, arquivos, pos, da_lista=False):
        """Abre os documentos e põe as peças no ponto da janela em que foram soltas, uma ao lado da outra."""
        pecas = []
        for a in arquivos:
            if da_lista or a.suffix.lower() not in (*_ABREM, *self.casca.fechados):
                pecas.append(a)
            else:
                self.janela.open_path(a)
        if not pecas or (self.janela._workspace is not None and not self.janela.leave_workspace()):
            return
        # antes de ler: com a peça no cursor as barras mudam de altura e o desenho sai de baixo do ponto
        vp = self.janela.viewport
        local = vp.mapFrom(self.janela, pos)
        ctx = vp._build_ctx(_HoverEvent(local, Qt.NoModifier)) if vp.rect().contains(local.toPoint()) else None
        livre = None
        for a in pecas:
            peca = self.casca.inserir_arquivo(a)
            if peca is None:
                continue
            if ctx is None:                             # solto fora do desenho: a peça fica no cursor
                return
            if livre is None:
                vp.active_tool.on_click(ctx)
            else:
                esquerda = float(placement_points(peca)[:, 0].min())
                vp.active_tool.place_at(vp, QVector3D(livre - esquerda, ctx.world.y(), ctx.world.z()))
            livre = float(placement_points(peca)[:, 0].max()) + _FOLGA
