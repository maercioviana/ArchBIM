# SPDX-License-Identifier: GPL-3.0-or-later
"""Faixa de opções (ribbon): os comandos do ArchBIM em abas e grupos de ícones, no alto da janela."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSettings, QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QTabWidget, QToolButton, QVBoxLayout, QWidget

RECOLHIDA = "archbim/faixa_recolhida"
ALTURA = 120


class Faixa(QTabWidget):
    """``abas``: [(aba, [(grupo, [QAction])])]; o texto curto do botão é o ``iconText`` da ação."""

    def __init__(self, abas):
        super().__init__()
        self.setObjectName("faixa")
        self.setDocumentMode(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for titulo, grupos in abas:
            self.addTab(self._pagina(grupos), titulo)
        self.tabBar().setToolTip("Dois cliques recolhem ou abrem a faixa")
        self.tabBarDoubleClicked.connect(lambda _i: self.recolher(not self.recolhida))
        self.tabBarClicked.connect(self._clicada)
        self.recolher(str(QSettings().value(RECOLHIDA, "0")) == "1")

    def _pagina(self, grupos):
        pagina = QWidget(objectName="faixa_pagina")
        h = QHBoxLayout(pagina)
        h.setContentsMargins(4, 2, 4, 0)
        h.setSpacing(4)
        for titulo, acoes in grupos:
            grupo = QWidget()
            v = QVBoxLayout(grupo)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(0)
            linha = QHBoxLayout()
            linha.setSpacing(1)
            for a in acoes:
                b = QToolButton()
                b.setDefaultAction(a)
                if a.menu() is not None:
                    b.setPopupMode(QToolButton.InstantPopup)
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setIconSize(QSize(28, 28))
                b.setAutoRaise(True)
                b.setFixedHeight(68)
                b.setMinimumWidth(56)
                linha.addWidget(b)
            v.addLayout(linha)
            v.addWidget(QLabel(titulo, objectName="faixa_grupo", alignment=Qt.AlignCenter))
            h.addWidget(grupo)
            risco = QFrame()
            risco.setFrameShape(QFrame.VLine)
            risco.setObjectName("faixa_risco")
            h.addWidget(risco)
        h.addStretch(1)
        rolagem = QScrollArea()                 # em janela estreita a faixa rola, em vez de alargar a janela
        rolagem.setWidget(pagina)
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.NoFrame)
        rolagem.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rolagem.viewport().installEventFilter(self)
        return rolagem

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Wheel:           # a roda do mouse anda de lado na faixa
            barra = obj.parent().horizontalScrollBar()
            barra.setValue(barra.value() - ev.angleDelta().y() // 2)
            return True
        return super().eventFilter(obj, ev)

    def recolher(self, sim):
        self.recolhida = sim
        self.setFixedHeight(self.tabBar().sizeHint().height() if sim else ALTURA)
        QSettings().setValue(RECOLHIDA, "1" if sim else "0")

    def _clicada(self, i):
        if self.recolhida and i != self.currentIndex():
            self.recolher(False)
