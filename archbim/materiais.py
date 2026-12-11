# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela da lista de materiais (madeira, telhas e metro linear), com exportação em CSV."""
from __future__ import annotations

import csv

from PySide6.QtWidgets import (QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .escadas import DENSIDADE_ACO

COLUNAS = ("Item", "Seção (cm)", "Comprimento (m)", "Quantidade", "Total (m)", "Volume (m³)")


def _n(valor, casas=2):
    return f"{valor:.{casas}f}".replace(".", ",")


def linhas(cortes, totais, telhas, lineares=(), escadas=(), perda=0.0):
    """As linhas da tabela, já em texto. ``lineares``: ver ``elementos.lineares``."""
    def secao(b, h):
        return f"{_n(b * 100, 1)} x {_n(h * 100, 1)}"

    telhado = bool(cortes or totais or telhas)
    saida = [["PEÇAS PARA CORTE (sem perda)"]] if telhado else []
    saida += [[peca.capitalize(), secao(b, h), _n(c), str(n), _n(c * n), _n(c * n * b * h, 3)]
              for peca, b, h, c, n in cortes]
    if telhado:
        saida.append(["TOTAL DE MADEIRA (com perda)"])
    saida += [[peca.capitalize(), secao(b, h), "", "", _n(m), _n(v, 3)] for peca, b, h, m, v in totais]
    if totais:
        saida.append(["Soma", "", "", "", _n(sum(t[3] for t in totais)), _n(sum(t[4] for t in totais), 3)])
    if telhado:
        saida.append(["TELHAS (com perda)"])
    for nome, area, n, capas, rincao in telhas:
        saida.append([f"Telha {nome}", "", "", str(n)])
        saida.append([f"Área inclinada: {_n(area)} m²"])
        if capas:
            saida.append(["Capa de cumeeira e espigão", "", "", str(capas)])
        if rincao > 0.01:
            saida.append(["Calha de rincão", "", "", "", _n(rincao)])
    if escadas:
        saida.append(["ESCADAS (volume do material, com perda; sem o guarda-corpo)"])
        for material, quantas, degraus, volume, area in escadas:
            nome, total = material.capitalize(), volume * (1 + perda / 100)
            saida.append([f"{nome}: {degraus} degraus", "", "", str(quantas), "", _n(total, 3)])
            saida.append([f"{nome}: pisos e patamares {_n(area)} m²"])
            if material == "aço":
                saida.append([f"Aço: massa aproximada {_n(total * DENSIDADE_ACO, 0)} kg"])
    if lineares:
        saida.append(["METRO LINEAR (comprimento: sem perda; total: com perda)"])
        saida += [[item, secao(*sec), _n(metros), str(n), _n(metros * (1 + perda / 100))]
                  for item, sec, metros, n in lineares]
    return [linha + [""] * (len(COLUNAS) - len(linha)) for linha in saida]


def gravar_csv(caminho, tabela):
    """Ponto e vírgula e BOM: abre direto no Excel em português."""
    with open(caminho, "w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(COLUNAS)
        escritor.writerows(tabela)


class DialogoMateriais(QDialog):
    def __init__(self, dono, calcular):
        super().__init__(dono)
        self.setWindowTitle("Lista de materiais")
        self.resize(760, 600)
        self.calcular = calcular
        self.tabela = QTableWidget(0, len(COLUNAS))
        self.tabela.setHorizontalHeaderLabels(COLUNAS)
        self.tabela.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabela.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.perda = QDoubleSpinBox()
        self.perda.setRange(0, 100)
        self.perda.setValue(10)
        self.perda.setSuffix(" %")
        topo = QHBoxLayout()
        topo.addWidget(QLabel("Perda:"))
        topo.addWidget(self.perda)
        topo.addStretch(1)
        for rotulo, fn in (("Exportar CSV…", self.exportar), ("Fechar", self.reject)):
            botao = QPushButton(rotulo)
            botao.clicked.connect(lambda _=False, f=fn: f())
            topo.addWidget(botao)
        caixa = QVBoxLayout(self)
        caixa.addWidget(self.tabela)
        caixa.addWidget(QLabel("Quantidades tiradas do modelo; medidas das telhas são de referência."))
        caixa.addLayout(topo)
        self.preencher()
        self.perda.valueChanged.connect(self.preencher)

    def preencher(self, *_):
        self.linhas = linhas(*self.calcular(self.perda.value()), perda=self.perda.value())
        self.tabela.clearSpans()
        self.tabela.setRowCount(len(self.linhas))
        for i, linha in enumerate(self.linhas):
            for j, texto in enumerate(linha):
                self.tabela.setItem(i, j, QTableWidgetItem(texto))
            if not any(linha[1:]):
                self.tabela.setSpan(i, 0, 1, len(COLUNAS))
        self.tabela.resizeRowsToContents()

    def exportar(self):
        caminho, _ = QFileDialog.getSaveFileName(self, "Exportar lista", "lista_materiais.csv", "CSV (*.csv)")
        if not caminho:
            return
        try:
            gravar_csv(caminho, self.linhas)
        except OSError as erro:
            QMessageBox.warning(self, "ArchBIM", f"Não foi possível gravar: {erro}")
