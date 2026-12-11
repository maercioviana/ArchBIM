# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela «Águas do telhado»: croqui com os lados numerados e a inclinação de cada um."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QLabel,
                               QScrollArea, QVBoxLayout, QWidget)

from . import telhado as T

TIPOS = ("beiral", "empena")


class Croqui(QWidget):
    """A planta do telhado com o número de cada lado; os lados em empena saem tracejados."""

    def __init__(self, lados):
        super().__init__()
        self.lados = lados
        self.setMinimumSize(320, 220)

    def paintEvent(self, _evento):
        xs = [x for a, b, _t in self.lados for x in (a[0], b[0])]
        ys = [y for a, b, _t in self.lados for y in (a[1], b[1])]
        escala = min((self.width() - 60) / (max(xs) - min(xs) or 1), (self.height() - 50) / (max(ys) - min(ys) or 1))

        def tela(p):                            # norte (y) para cima
            return QPointF(self.width() / 2 + (p[0] - (max(xs) + min(xs)) / 2) * escala,
                           self.height() / 2 - (p[1] - (max(ys) + min(ys)) / 2) * escala)

        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing)
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(QColor(190, 120, 100, 60))
        pintor.drawPolygon(QPolygonF([tela(a) for a, _b, _t in self.lados]))
        centro = QPointF(self.width() / 2, self.height() / 2)
        for i, (a, b, beiral) in enumerate(self.lados):
            pa, pb = tela(a), tela(b)
            pintor.setPen(QPen(self.palette().windowText().color(), 2, Qt.SolidLine if beiral else Qt.DashLine))
            pintor.drawLine(pa, pb)
            meio = (pa + pb) / 2
            # o número fica ao lado do traço, para fora quando dá
            dx, dy = pb.x() - pa.x(), pb.y() - pa.y()
            c = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / c, dx / c
            if nx * (meio.x() - centro.x()) + ny * (meio.y() - centro.y()) < 0:
                nx, ny = -nx, -ny
            em = QPointF(meio.x() + nx * 14, meio.y() + ny * 14)
            pintor.drawText(QRectF(em.x() - 14, em.y() - 9, 28, 18), Qt.AlignCenter, str(i + 1))
        pintor.end()


class DialogoAguas(QDialog):
    """``mudancas()`` devolve os parâmetros ``inclinacoes`` e, na planta poligonal, ``empenas``."""

    def __init__(self, dono, d):
        super().__init__(dono)
        self.setWindowTitle("Águas do telhado")
        self.d = d
        self.poligonal = len(d["pontos"]) > 2
        lados = T.lados(d)
        proprias = T.inclinacoes_por_lado(d.get("inclinacoes"), len(lados))
        self.croqui = Croqui(lados)
        pagina = QWidget()
        grade = QGridLayout(pagina)
        for coluna, titulo in enumerate(("Lado", "Comprimento", "Tipo", "Inclinação")):
            grade.addWidget(QLabel(f"<b>{titulo}</b>"), 0, coluna)
        self.campos = []
        for i, (a, b, beiral) in enumerate(lados):
            tipo = QComboBox()
            tipo.addItems(TIPOS)
            tipo.setCurrentIndex(0 if beiral else 1)
            tipo.setEnabled(self.poligonal)            # no retângulo quem manda é a «Forma»
            graus = QDoubleSpinBox()
            graus.setRange(1, 84)
            graus.setDecimals(1)
            graus.setSuffix(" °")
            graus.setValue(proprias.get(i, d["inclinacao"]))
            graus.setEnabled(beiral)
            tipo.currentIndexChanged.connect(lambda k, g=graus, n=i: self._tipo_mudou(n, k, g))
            for coluna, w in enumerate((QLabel(str(i + 1)), QLabel(f"{math.dist(a, b):.2f} m".replace(".", ",")),
                                        tipo, graus)):
                grade.addWidget(w, i + 1, coluna)
            self.campos.append((tipo, graus))
        grade.setRowStretch(len(lados) + 1, 1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(pagina)
        botoes = QDialogButtonBox()
        botoes.addButton("Aplicar", QDialogButtonBox.AcceptRole)
        botoes.addButton("Cancelar", QDialogButtonBox.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        caixa = QVBoxLayout(self)
        caixa.addWidget(self.croqui)
        caixa.addWidget(rolagem)
        caixa.addWidget(QLabel(f"Inclinação geral: {d['inclinacao']:g}°. Linha tracejada = empena."))
        caixa.addWidget(botoes)
        self.resize(430, 600)
        self.iniciais = self._valores()

    def _tipo_mudou(self, lado, indice, graus):
        a, b, _t = self.croqui.lados[lado]
        self.croqui.lados[lado] = (a, b, indice == 0)
        graus.setEnabled(indice == 0)
        self.croqui.update()

    def _valores(self):
        geral = self.d["inclinacao"]
        inclinacoes = "; ".join(f"{i + 1}={graus.value():g}" for i, (tipo, graus) in enumerate(self.campos)
                                if tipo.currentIndex() == 0 and abs(graus.value() - geral) > 0.05)
        valores = {"inclinacoes": inclinacoes}
        if self.poligonal:
            valores["empenas"] = ",".join(str(i + 1) for i, (tipo, _g) in enumerate(self.campos)
                                          if tipo.currentIndex() == 1)
        return valores

    def mudancas(self):
        return {k: v for k, v in self._valores().items() if v != self.iniciais[k]}
