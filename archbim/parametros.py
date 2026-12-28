# SPDX-License-Identifier: GPL-3.0-or-later
"""Capturar e aplicar parâmetros como no ArchiCAD.

Alt+clique num elemento captura (a ferramenta do tipo passa a desenhar igual a ele);
Ctrl+Alt+clique aplica as definições capturadas a outro elemento do mesmo tipo.
"""
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QCursor

from tools.base import Tool, ToolContext

from . import elementos as E
from .formulario import parametros_de

#: o que é do traçado ou da identidade do elemento, e não uma definição
FORA = ("fechada", "metodo", "nome", "empenas", "inclinacoes", "espessura_fim")


def definicoes(d):
    """As definições de um elemento: tudo que se regula, menos onde e como ele foi traçado."""
    return {k: d.get(k, padrao) for k, padrao in parametros_de(d["tipo"]).items() if k not in FORA}


def mudancas(origem, grupo):
    """O que muda em ``grupo`` para ficar com as definições ``origem``."""
    d = E.dados(grupo)
    atuais = definicoes(d)
    return {k: v for k, v in origem.items() if k in atuais and v is not None and v != atuais[k]}


class FerramentaParametros(Tool):
    """O conta-gotas e a seringa como ferramentas de um clique."""

    uses_snap = False

    def __init__(self, casca, aplicar: bool) -> None:
        self.casca, self.aplicar = casca, aplicar
        self.name = "Aplicar parâmetros" if aplicar else "Capturar parâmetros"

    def on_activate(self, viewport) -> None:
        viewport.setCursor(QCursor(Qt.PointingHandCursor))
        viewport.flash_status(f"{self.name}: clique no elemento (Esc sai)", 10000)

    def on_deactivate(self, viewport) -> None:
        viewport.unsetCursor()

    def on_click(self, ctx: ToolContext) -> None:
        grupo = ctx.viewport.pick_group(ctx.screen.x(), ctx.screen.y())
        if grupo is None or not E.dados(grupo):
            ctx.viewport.flash_status(f"{self.name}: clique num elemento do ArchBIM", 5000)
            return
        if self.aplicar:
            self.casca.aplicar_parametros([grupo])
        else:
            QTimer.singleShot(0, lambda: self.casca.capturar_parametros(grupo))


class AltClique(QObject):
    """Alt+clique captura; Ctrl+Alt+clique aplica, com qualquer ferramenta."""

    def __init__(self, casca):
        super().__init__(casca.janela.viewport)
        self.casca = casca
        self.vp = casca.janela.viewport
        self.preso = False
        self.vp.installEventFilter(self)

    def eventFilter(self, _obj, ev):
        t = ev.type()
        if t == QEvent.MouseButtonRelease and self.preso:
            self.preso = False
            return True
        if t not in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) or ev.button() != Qt.LeftButton \
                or not ev.modifiers() & Qt.AltModifier:
            return False
        p = ev.position()
        grupo = self.vp.pick_group(p.x(), p.y())
        if grupo is None or not E.dados(grupo):
            return False
        self.preso = True
        if ev.modifiers() & Qt.ControlModifier:
            QTimer.singleShot(0, lambda: self.casca.aplicar_parametros([grupo]))
        else:
            QTimer.singleShot(0, lambda: self.casca.capturar_parametros(grupo))
        return True
