# SPDX-License-Identifier: GPL-3.0-or-later
"""Linhas de chamada das cotas lineares: tipo, cor, avanço, folga e comprimento, no projeto todo ou em cada ponta.

O padrão fica em ``scene.dimension_style["chamadas"]``; o que é só de uma cota, em ``cota.chamadas`` = {"a": …, "b": …}.
"""
from __future__ import annotations

import copy
import math

from PySide6.QtCore import QLocale, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout,
                               QLabel, QPushButton, QVBoxLayout, QWidget)

from core.history import Command

PADRAO = {"visivel": True, "tipo": "contínua", "cor": "", "avanco": 0.0, "folga": 0.0, "comprimento": 0.0}
#: traço e vão, em mm no papel; na tela, a caneta do Qt
TRACOS = {"contínua": (), "tracejada": (2.0, 1.0), "pontilhada": (0.3, 0.8), "traço e ponto": (4.0, 0.8, 0.3, 0.8)}
_CANETAS = {"contínua": Qt.SolidLine, "tracejada": Qt.DashLine, "pontilhada": Qt.DotLine, "traço e ponto": Qt.DashDotLine}


def da_ponta(cota, estilo, ponta):
    return {**PADRAO, **((estilo or {}).get("chamadas") or {}), **((getattr(cota, "chamadas", None) or {}).get(ponta) or {})}


def tracos(cota, estilo, ap, bp):
    """[(de, até, configuração)] das linhas de chamada; raio e diâmetro continuam como a base desenha."""
    if getattr(cota, "kind", None) is not None:
        return [(p, q, PADRAO) for p, q in cota.extension_segments(ap, bp)]
    saida = []
    for ponta, p, q in (("a", cota.a, ap), ("b", cota.b, bp)):
        c = da_ponta(cota, estilo, ponta)
        comp = (q - p).length()
        if not c["visivel"] or comp < 1e-9:
            continue
        u = (q - p) / comp
        de = min(c["folga"], comp) if not c["comprimento"] else max(comp - c["comprimento"], 0.0)
        if comp + c["avanco"] - de > 1e-6:
            saida.append((p + u * de, q + u * c["avanco"], c))
    return saida


def caneta(c, tinta, largura=1.0):
    cor = QColor(c["cor"]) if c["cor"] else tinta
    return QPen(cor, largura, _CANETAS[c["tipo"]])


def no_papel(a, b, c, tinta):
    """As marcas do compositor para uma linha de chamada já projetada em mm."""
    if c["tipo"] == "contínua" and not c["cor"]:
        return [("line", *a, *b)]
    cor = QColor(c["cor"]).getRgb()[:3] if c["cor"] else tuple(tinta)
    comp, passo = math.dist(a, b), TRACOS[c["tipo"]]
    if not passo or comp < 1e-6:
        return [("xpoly", [a, b], 0.25, cor)]
    saida, s, i = [], 0.0, 0
    while s < comp and len(saida) < 5000:
        fim = min(s + passo[i % len(passo)], comp)
        if i % 2 == 0:
            saida.append(("xpoly", [tuple(a[k] + (b[k] - a[k]) * t / comp for k in (0, 1)) for t in (s, fim)], 0.25, cor))
        s, i = fim, i + 1
    return saida


class MudarChamadas(Command):
    """Troca a configuração de algumas cotas, ou o padrão do projeto; desfaz de uma vez."""

    keeps_paint = True

    def __init__(self, cotas, novo, padrao=False):
        self.cotas, self.novo, self.padrao, self.antes = list(cotas), novo, padrao, None

    def do(self, scene):
        self.antes = [copy.deepcopy(getattr(c, "chamadas", None)) for c in self.cotas], scene.dimension_style.get("chamadas")
        for c in self.cotas:
            c.chamadas = copy.deepcopy(self.novo) if not self.padrao else None
        if self.padrao:
            scene.dimension_style["chamadas"] = copy.deepcopy(self.novo)
        scene.version += 1

    def undo(self, scene):
        for c, velho in zip(self.cotas, self.antes[0]):
            c.chamadas = velho
        if self.padrao:
            scene.dimension_style["chamadas"] = self.antes[1] or {}
        scene.version += 1


class _Desenho(QWidget):
    """A cota de exemplo com as duas chamadas como vão ficar."""

    def __init__(self, dialogo):
        super().__init__()
        self.dialogo = dialogo
        self.setFixedSize(380, 130)

    def paintEvent(self, _e):
        q = QPainter(self)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillRect(self.rect(), QColor("#fafafa"))
        tinta = QColor(45, 55, 75)
        q.setPen(QPen(QColor("#90a4ae"), 1))
        q.setBrush(QColor("#d8c7ae"))
        q.drawRect(QRectF(70, 105, 240, 18))
        k = 70.0                                            # 1 m = 70 px; o objeto está a 0,90 m da linha de cota
        q.setPen(QPen(tinta, 1.5))
        q.drawLine(70, 42, 310, 42)
        q.drawText(QRectF(130, 20, 120, 20), Qt.AlignCenter, "3,43")
        for x, c in ((70, self.dialogo.ler("a")), (310, self.dialogo.ler("b"))):
            q.drawLine(x - 4, 46, x + 4, 38)
            if c["visivel"]:
                de = 105 - min(c["folga"], 0.9) * k if not c["comprimento"] else min(42 + c["comprimento"] * k, 105)
                q.save()
                q.setPen(caneta(c, tinta, 1.4))
                q.drawLine(x, round(de), x, round(max(42 - c["avanco"] * k, 4)))
                q.restore()
        q.end()


class DialogoChamadas(QDialog):
    """Com cotas selecionadas muda só elas, ponta por ponta; sem seleção, o padrão de todas do projeto."""

    def __init__(self, dono, cena, cotas):
        super().__init__(dono)
        self.cotas, self.campos = cotas, {}
        self.setWindowTitle("Linhas de chamada: " + (f"{len(cotas)} cota(s) selecionada(s)" if cotas else "todas as cotas do projeto"))
        v = QVBoxLayout(self)
        g = QGridLayout()
        g.addWidget(QLabel("<b>Início</b>"), 0, 1)
        g.addWidget(QLabel("<b>Fim</b>"), 0, 2)
        for i, rotulo in enumerate(("Mostrar", "Tipo de linha", "Cor", "Avanço além da linha de cota",
                                    "Folga do objeto", "Comprimento fixo (0 = até o objeto)"), 1):
            g.addWidget(QLabel(rotulo), i, 0)
        modelo = cotas[0] if cotas else None
        for coluna, ponta in enumerate("ab", 1):
            c = da_ponta(modelo, cena.dimension_style, ponta)
            campos = {"visivel": QCheckBox(), "tipo": QComboBox(), "cor": QPushButton()}
            campos["visivel"].setChecked(c["visivel"])
            campos["tipo"].addItems(list(TRACOS))
            campos["tipo"].setCurrentText(c["tipo"])
            campos["cor"].setProperty("cor", c["cor"])
            campos["cor"].clicked.connect(lambda _=False, b=campos["cor"]: self._cor(b))
            self._pintar(campos["cor"])
            campos["visivel"].toggled.connect(self._mudou)
            campos["tipo"].currentIndexChanged.connect(self._mudou)
            for chave in ("avanco", "folga", "comprimento"):
                w = campos[chave] = QDoubleSpinBox()
                w.setLocale(QLocale(QLocale.Portuguese, QLocale.Brazil))
                w.setRange(0, 1000)
                w.setDecimals(3)
                w.setSingleStep(0.05)
                w.setSuffix(" m")
                w.setValue(c[chave])
                w.valueChanged.connect(self._mudou)
            self.campos[ponta] = campos
            for i, chave in enumerate(PADRAO, 1):
                g.addWidget(campos[chave], i, coluna)
        v.addLayout(g)
        self.iguais = QCheckBox("As duas pontas iguais")
        self.iguais.setChecked(self.ler("a") == self.ler("b"))
        self.iguais.toggled.connect(self._mudou)
        self.iguais.setEnabled(bool(cotas))                 # o padrão do projeto vale para as duas pontas
        v.addWidget(self.iguais)
        self.desenho = _Desenho(self)
        v.addWidget(self.desenho)
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        v.addWidget(botoes)
        self._mudou()

    def _pintar(self, b):
        cor = b.property("cor")
        b.setText("" if cor else "a da cota")
        b.setStyleSheet(f"background: {cor};" if cor else "")

    def _cor(self, b):
        cor = QColorDialog.getColor(QColor(b.property("cor") or "#2d374b"), self, "Cor da linha de chamada")
        if cor.isValid():
            b.setProperty("cor", cor.name())
            self._pintar(b)
            self._mudou()

    def _mudou(self, *_):
        if hasattr(self, "iguais"):
            for w in self.campos["b"].values():
                w.setEnabled(not self.iguais.isChecked())
        if hasattr(self, "desenho"):
            self.desenho.update()

    def ler(self, ponta):
        c = self.campos["a" if hasattr(self, "iguais") and self.iguais.isChecked() else ponta]
        return {"visivel": c["visivel"].isChecked(), "tipo": c["tipo"].currentText(), "cor": c["cor"].property("cor") or "",
                **{k: c[k].value() for k in ("avanco", "folga", "comprimento")}}

    def comando(self):
        if self.cotas:
            return MudarChamadas(self.cotas, {p: self.ler(p) for p in "ab"})
        return MudarChamadas([], self.ler("a"), padrao=True)


def abrir(c):
    from core.dimension import Dimension
    cotas = [x for x in c.cena.selection if type(x) is Dimension and x.kind is None]
    dialogo = DialogoChamadas(c.janela, c.cena, cotas)
    if dialogo.exec():
        c.historia.execute(dialogo.comando())
        c.janela.viewport.update()
