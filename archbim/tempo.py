# SPDX-License-Identifier: GPL-3.0-or-later
"""Controle de tempo: cronômetro por trabalho e tarefa, com a folha de horas num arquivo CSV que o Excel abre."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from core import general_settings

CABECALHO = ("Trabalho", "Tarefa", "Início", "Fim", "Horas")
_CHAVE = "archbim/folha_de_horas"


def arquivo():
    """A folha de horas em uso; por padrão, nos Documentos."""
    pasta = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
    return Path(str(general_settings.value(_CHAVE, "") or Path(pasta) / "ArchBIM - folha de horas.csv"))


def ler(caminho):
    if not Path(caminho).exists():
        return []
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        return [r for r in list(csv.reader(f, delimiter=";"))[1:] if len(r) == len(CABECALHO)]


def anotar(caminho, trabalho, tarefa, inicio, fim):
    """Mais uma linha no fim da folha; o que já estava escrito não é tocado."""
    caminho = Path(caminho)
    novo = not caminho.exists() or caminho.stat().st_size == 0
    horas = (fim - inicio).total_seconds() / 3600
    with open(caminho, "a", encoding="utf-8-sig" if novo else "utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(CABECALHO)
        w.writerow([trabalho, tarefa, f"{inicio:%d/%m/%Y %H:%M:%S}", f"{fim:%d/%m/%Y %H:%M:%S}", f"{horas:.3f}".replace(".", ",")])
    return horas


def total(linhas, trabalho):
    return sum(float(r[4].replace(",", ".")) for r in linhas if r[0] == trabalho)


def relogio(horas):
    s = round(horas * 3600)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


class JanelaTempo(QDialog):
    """Fica aberta ao lado; fechar a janela com o relógio andando para e anota."""

    def __init__(self, casca, trabalho=""):
        super().__init__(casca.janela, Qt.Tool)
        self.inicio, self.caminho = None, arquivo()
        self.setWindowTitle("Controle de tempo")
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.trabalho, self.tarefa = QComboBox(), QComboBox()
        for w in (self.trabalho, self.tarefa):
            w.setEditable(True)
            w.setMinimumWidth(240)
        f.addRow("Trabalho:", self.trabalho)
        f.addRow("Tarefa:", self.tarefa)
        linha = QHBoxLayout()
        self.onde = QLineEdit(str(self.caminho))
        self.onde.setReadOnly(True)
        trocar = QPushButton("…")
        trocar.clicked.connect(self.escolher)
        linha.addWidget(self.onde)
        linha.addWidget(trocar)
        f.addRow("Folha de horas:", linha)
        v.addLayout(f)
        self.mostrador = QLabel("00:00:00")
        self.mostrador.setAlignment(Qt.AlignCenter)
        self.mostrador.setStyleSheet("font-size: 28px;")
        v.addWidget(self.mostrador)
        self.resumo = QLabel()
        v.addWidget(self.resumo)
        self.botao = QPushButton("Iniciar")
        self.botao.clicked.connect(self.alternar)
        v.addWidget(self.botao)
        self.tique = QTimer(self)
        self.tique.setInterval(1000)
        self.tique.timeout.connect(self._mostrar)
        self._encher(trabalho)
        self.trabalho.currentTextChanged.connect(self._resumir)

    def _encher(self, trabalho=""):
        linhas = ler(self.caminho)
        for w, k, atual in ((self.trabalho, 0, trabalho or self.trabalho.currentText()), (self.tarefa, 1, self.tarefa.currentText())):
            w.clear()
            w.addItems(sorted({r[k] for r in linhas if r[k]}))
            w.setCurrentText(atual)
        self._resumir()

    def _resumir(self, *_):
        t = self.trabalho.currentText().strip()
        self.resumo.setText(f"Total em «{t}»: {relogio(total(ler(self.caminho), t))}" if t else "Escreva o nome do trabalho.")

    def _mostrar(self):
        self.mostrador.setText(relogio((datetime.now() - self.inicio).total_seconds() / 3600 if self.inicio else 0))

    def escolher(self):
        caminho, _ = QFileDialog.getSaveFileName(self, "Folha de horas", str(self.caminho), "CSV (*.csv)",
                                                 options=QFileDialog.DontConfirmOverwrite)
        if caminho:
            self.caminho = Path(caminho)
            general_settings.set_value(_CHAVE, caminho)
            self.onde.setText(caminho)
            self._encher()

    def alternar(self, *_):
        t = self.trabalho.currentText().strip()
        if self.inicio is None:
            if not t:
                self._resumir()
                return
            self.inicio = datetime.now()
            self.tique.start()
        else:
            try:
                anotar(self.caminho, t, self.tarefa.currentText().strip(), self.inicio, datetime.now())
            except OSError as erro:                         # aberto no Excel: o relógio continua, nada se perde
                self.resumo.setText(f"Não consegui gravar a folha (feche-a no Excel e pare de novo): {erro.strerror}")
                return
            self.inicio = None
            self.tique.stop()
            self._mostrar()
            self._encher()
        andando = self.inicio is not None
        self.botao.setText("Parar e anotar" if andando else "Iniciar")
        self.trabalho.setEnabled(not andando)
        self.tarefa.setEnabled(not andando)

    def reject(self):
        if self.inicio is not None:
            self.alternar()
            if self.inicio is not None:
                return
        super().reject()

    def closeEvent(self, ev):
        self.reject()
        ev.setAccepted(self.inicio is None)
