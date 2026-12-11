# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela dos modelos de rodapé e rodateto: o perfil desenhado, com as medidas."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from . import elementos as E
from . import molduras as M

PEGAR_PX = 9


class Desenho(QWidget):
    """O perfil em milímetros: parede à esquerda, piso embaixo ou teto em cima.

    Arrastar move um ponto, clicar numa linha cria um ponto e o botão direito apaga.
    """
    mudou = Signal()

    def __init__(self):
        super().__init__()
        self.pontos, self.onde, self.passo = [], "rodapé", 1.0
        self._arrasto = None
        self._vista = None                  # (escala, x do zero, y do zero); parada durante o arrasto
        self.setMinimumSize(380, 380)
        self.setAccessibleName("Desenho do perfil")

    def definir(self, pontos, onde):
        self.pontos, self.onde, self._vista = [list(p) for p in pontos], onde, None
        self.update()

    # ---- coordenadas -----------------------------------------------------
    def vista(self):
        if self._vista is None:
            largura = max([p[0] for p in self.pontos] + [20])
            altura = max([p[1] for p in self.pontos] + [40])
            escala = min((self.width() - 185) / largura, (self.height() - 130) / altura)
            self._vista = (max(escala, 0.05), 55.0, self.height() - 65.0)
        return self._vista

    def tela(self, p):
        escala, x0, y0 = self.vista()
        return QPointF(x0 + p[0] * escala, y0 - p[1] * escala)

    def mm(self, pos):
        escala, x0, y0 = self.vista()
        x, y = (pos.x() - x0) / escala, (y0 - pos.y()) / escala
        return [max(0.0, round(x / self.passo) * self.passo), max(0.0, round(y / self.passo) * self.passo)]

    def resizeEvent(self, ev):
        self._vista = None
        super().resizeEvent(ev)

    # ---- edição ------------------------------------------------------------
    def _vertice(self, pos):
        for i, p in enumerate(self.pontos):
            q = self.tela(p)
            if math.hypot(q.x() - pos.x(), q.y() - pos.y()) <= PEGAR_PX:
                return i
        return None

    def _linha(self, pos):
        for i, p in enumerate(self.pontos):
            a, b = self.tela(p), self.tela(self.pontos[(i + 1) % len(self.pontos)])
            dx, dy = b.x() - a.x(), b.y() - a.y()
            t = max(0.0, min(1.0, ((pos.x() - a.x()) * dx + (pos.y() - a.y()) * dy) / ((dx * dx + dy * dy) or 1)))
            if math.hypot(a.x() + dx * t - pos.x(), a.y() + dy * t - pos.y()) <= PEGAR_PX:
                return i
        return None

    def mousePressEvent(self, ev):
        pos = ev.position()
        i = self._vertice(pos)
        if ev.button() == Qt.RightButton:
            if i is not None and len(self.pontos) > 3:
                del self.pontos[i]
                self.update()
                self.mudou.emit()
            return
        if i is None:
            k = self._linha(pos)
            if k is None:
                return
            i = k + 1
            self.pontos.insert(i, self.mm(pos))
            self.mudou.emit()
        self._arrasto = i
        self.update()

    def mouseMoveEvent(self, ev):
        if self._arrasto is not None:
            self.pontos[self._arrasto] = self.mm(ev.position())
            self.update()
            self.mudou.emit()

    def mouseReleaseEvent(self, _ev):
        self._arrasto, self._vista = None, None
        self.update()

    # ---- pintura -------------------------------------------------------------
    def paintEvent(self, _ev):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.fillRect(self.rect(), QColor("#ffffff"))
        if not self.pontos:
            return
        largura, altura = M.medidas(self.pontos)
        x0, x1 = min(p[0] for p in self.pontos), max(p[0] for p in self.pontos)
        y0, y1 = min(p[1] for p in self.pontos), max(p[1] for p in self.pontos)
        # parede, e o piso ou o teto
        parede = self.tela((0, 0))
        topo = self.tela((0, y1))
        solto = self.onde == "corrimão"
        g.setPen(Qt.NoPen)
        g.setBrush(Qt.NoBrush if solto else QBrush(QColor("#9a9da1"), Qt.BDiagPattern))
        g.drawRect(QRectF(parede.x() - 26, topo.y() - 26, 26, parede.y() - topo.y() + 52))
        base = topo.y() - 26 if self.onde == "rodateto" else parede.y()
        g.drawRect(QRectF(parede.x(), base, self.tela((x1, 0)).x() - parede.x() + 40, 26))
        g.setPen(Qt.NoPen if solto else QPen(QColor("#2b2f33"), 1.5))
        g.drawLine(QPointF(parede.x(), topo.y() - 26), QPointF(parede.x(), parede.y() + 26))
        linha = topo.y() if self.onde == "rodateto" else parede.y()
        g.drawLine(QPointF(parede.x() - 26, linha), QPointF(self.tela((x1, 0)).x() + 40, linha))
        g.drawText(QPointF(parede.x() + 4, linha - 8 if self.onde == "rodateto" else linha + 16),
                   "" if solto else "teto" if self.onde == "rodateto" else "piso")
        # perfil
        g.setPen(QPen(QColor("#2f6fb3"), 2))
        g.setBrush(QColor(47, 111, 179, 55))
        g.drawPolygon(QPolygonF([self.tela(p) for p in self.pontos]))
        # medida de cada lado
        g.setPen(QColor("#555b61"))
        for i, p in enumerate(self.pontos):
            q = self.pontos[(i + 1) % len(self.pontos)]
            a, b = self.tela(p), self.tela(q)
            if math.hypot(b.x() - a.x(), b.y() - a.y()) >= 34:
                g.drawText(QPointF((a.x() + b.x()) / 2 + 4, (a.y() + b.y()) / 2 - 3), f"{math.dist(p, q):.0f}")
        # pontos numerados
        for i, p in enumerate(self.pontos):
            q = self.tela(p)
            g.setPen(QPen(QColor("#2f6fb3"), 1.5))
            g.setBrush(QColor("#ffffff"))
            g.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
            g.setPen(QColor("#c2571a"))
            g.drawText(QPointF(q.x() + 6, q.y() + 12), str(i + 1))
        # cotas gerais
        g.setPen(QPen(QColor("#1f2327"), 1))
        y = self.height() - 22
        a, b = self.tela((x0, 0)).x(), self.tela((x1, 0)).x()
        g.drawLine(QPointF(a, y), QPointF(b, y))
        for x in (a, b):
            g.drawLine(QPointF(x, y - 5), QPointF(x, y + 5))
        g.drawText(QPointF((a + b) / 2 - 24, y - 5), f"{largura:.0f} mm")
        x = self.tela((x1, 0)).x() + 56
        c, d = self.tela((0, y0)).y(), self.tela((0, y1)).y()
        g.drawLine(QPointF(x, c), QPointF(x, d))
        for yy in (c, d):
            g.drawLine(QPointF(x - 5, yy), QPointF(x + 5, yy))
        g.drawText(QPointF(x + 7, (c + d) / 2), f"{altura:.0f} mm")


class DialogoMolduras(QDialog):
    """Escolher, desenhar e aplicar modelos. ``casca`` aplica; ``elemento`` é o selecionado, se houver."""

    def __init__(self, dono, casca, elemento=None, modelo=None):
        super().__init__(dono)
        self.casca, self.elemento = casca, elemento
        self.setWindowTitle("Rodapés e rodatetos - modelos")
        self.resize(1000, 600)
        self._enchendo = False

        self.lista = QListWidget()
        self.lista.setMaximumWidth(210)
        self.lista.currentItemChanged.connect(self._escolher)
        self.desenho = Desenho()
        self.desenho.mudou.connect(self._do_desenho)

        self.nome = QLineEdit()
        self.onde = QComboBox()
        self.onde.addItems(M.ONDE)
        self.onde.currentTextChanged.connect(self._mudar_onde)
        self.passo = QComboBox()
        for v in (1, 5, 10):
            self.passo.addItem(f"{v} mm", float(v))
        self.passo.currentIndexChanged.connect(lambda _: setattr(self.desenho, "passo", self.passo.currentData()))
        self.altura, self.saliencia = QDoubleSpinBox(), QDoubleSpinBox()
        for c in (self.altura, self.saliencia):
            c.setRange(1, 1000)
            c.setDecimals(1)
            c.setSuffix(" mm")
            c.setKeyboardTracking(False)
            c.valueChanged.connect(self._esticar)
        self.tabela = QTableWidget(0, 2)
        self.tabela.setHorizontalHeaderLabels(["X (mm)", "Y (mm)"])
        self.tabela.cellChanged.connect(self._da_tabela)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet("color: #a33;")

        def botao(rotulo, fn, onde):
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False: fn())
            onde.addWidget(b)
            return b

        form = QFormLayout()
        form.addRow("Nome:", self.nome)
        form.addRow("Tipo:", self.onde)
        form.addRow("Altura:", self.altura)
        form.addRow("Saliência:", self.saliencia)
        form.addRow("Passo do desenho:", self.passo)
        direita = QVBoxLayout()
        direita.addLayout(form)
        direita.addWidget(self.tabela, 1)
        pontos = QHBoxLayout()
        botao("Inserir ponto", self.inserir_ponto, pontos)
        botao("Apagar ponto", self.apagar_ponto, pontos)
        direita.addLayout(pontos)
        modelos = QHBoxLayout()
        botao("Novo", self.novo, modelos)
        self.salvar_botao = botao("Salvar modelo", self.salvar, modelos)
        self.excluir_botao = botao("Excluir", self.excluir, modelos)
        direita.addLayout(modelos)

        meio = QHBoxLayout()
        meio.addWidget(self.lista)
        meio.addWidget(self.desenho, 1)
        meio.addLayout(direita)
        acoes = QHBoxLayout()
        acoes.addWidget(QLabel("Arraste os pontos, clique numa linha para criar outro; botão direito apaga."), 1)
        if elemento is not None:
            botao("Aplicar na seleção", self.aplicar_na_selecao, acoes)
        botao("Clicar no ambiente", lambda: self.usar("por ambiente"), acoes)
        botao("Desenhar encadeado", lambda: self.usar("encadeada"), acoes)
        botao("Em todos os ambientes", self.em_todos, acoes)
        botao("Fechar", self.close, acoes)
        v = QVBoxLayout(self)
        v.addLayout(meio, 1)
        v.addWidget(self.aviso)
        v.addLayout(acoes)

        self._encher_lista((elemento or {}).get("modelo") or modelo)
        if elemento is not None:                       # mostra o que está aplicado, já nas medidas dele
            perfil = M.em_metros(elemento["perfil_pontos"], elemento["altura_perfil"], elemento["saliencia"])
            self._mostrar(elemento["modelo"], elemento["onde"], [[round(x * 1000, 1), round(y * 1000, 1)]
                                                                 for x, y in perfil])

    # ---- lista e campos -----------------------------------------------------
    def _encher_lista(self, escolher=None):
        todos = M.modelos()
        escolher = escolher if escolher in todos else next(iter(todos))
        self.lista.blockSignals(True)
        self.lista.clear()
        for nome, (onde, _p) in sorted(todos.items(), key=lambda kv: M.ONDE.index(kv[1][0])):
            item = QListWidgetItem(f"{nome}  ·  {onde}")
            item.setData(Qt.UserRole, nome)
            item.setToolTip(onde)
            self.lista.addItem(item)
            if nome == escolher:
                self.lista.setCurrentItem(item)
        self.lista.blockSignals(False)
        self._mostrar(escolher, *todos[escolher])

    def _escolher(self, item, _antes=None):
        if item is not None:
            nome = item.data(Qt.UserRole)
            self._mostrar(nome, *M.modelos()[nome])

    def _mostrar(self, nome, onde, pontos):
        self._enchendo = True
        self.nome.setText(nome)
        self.onde.setCurrentText(onde)
        self._enchendo = False
        self.desenho.definir(pontos, onde)
        self.excluir_botao.setEnabled(nome not in M.PRONTOS)
        self._do_desenho()

    def _do_desenho(self):
        """O desenho mandou: atualiza a tabela, as medidas e o aviso."""
        self._enchendo = True
        pts = self.desenho.pontos
        self.tabela.setRowCount(len(pts))
        for i, p in enumerate(pts):
            for j in range(2):
                self.tabela.setItem(i, j, QTableWidgetItem(f"{p[j]:g}"))
        saliencia, altura = M.medidas(pts)
        self.altura.setValue(altura)
        self.saliencia.setValue(saliencia)
        self._enchendo = False
        try:
            M.validar(pts)
            self.aviso.setText("")
        except ValueError as erro:
            self.aviso.setText(str(erro))

    def _da_tabela(self, linha, coluna):
        if self._enchendo:
            return
        try:
            valor = float(self.tabela.item(linha, coluna).text().replace(",", "."))
            if not 0 <= valor < 2000:
                raise ValueError
        except ValueError:
            self._do_desenho()
            self.aviso.setText("use um número de 0 a 2000 mm")
            return
        self.desenho.pontos[linha][coluna] = valor
        self.desenho.definir(self.desenho.pontos, self.desenho.onde)
        self._do_desenho()

    def _esticar(self, _valor=None):
        if self._enchendo:
            return
        pts = self.desenho.pontos
        saliencia, altura = M.medidas(pts)
        if saliencia <= 0 or altura <= 0:
            return
        fx, fy = self.saliencia.value() / saliencia, self.altura.value() / altura
        self.desenho.definir([[round(x * fx, 2), round(y * fy, 2)] for x, y in pts], self.desenho.onde)
        self._do_desenho()

    def _mudar_onde(self, onde):
        if not self._enchendo:
            self.desenho.definir(self.desenho.pontos, onde)

    def inserir_ponto(self):
        """No meio do lado que começa no ponto escolhido na tabela."""
        pts = self.desenho.pontos
        i = max(self.tabela.currentRow(), 0)
        a, b = pts[i], pts[(i + 1) % len(pts)]
        pts.insert(i + 1, [round((a[0] + b[0]) / 2, 1), round((a[1] + b[1]) / 2, 1)])
        self.desenho.definir(pts, self.desenho.onde)
        self._do_desenho()

    def apagar_ponto(self):
        i = self.tabela.currentRow()
        if 0 <= i < len(self.desenho.pontos) and len(self.desenho.pontos) > 3:
            del self.desenho.pontos[i]
            self.desenho.definir(self.desenho.pontos, self.desenho.onde)
            self._do_desenho()

    # ---- modelos ----------------------------------------------------------------
    def novo(self):
        self.lista.setCurrentItem(None)
        onde = self.onde.currentText()
        self._mostrar(self._nome_livre("meu " + onde), onde, [[0, 0], [20, 0], [20, 80], [0, 80]])
        self.excluir_botao.setEnabled(False)
        self.nome.setFocus()
        self.nome.selectAll()

    @staticmethod
    def _nome_livre(base):
        nomes, nome, n = M.modelos(), base, 2
        while nome in nomes:
            nome, n = f"{base} {n}", n + 1
        return nome

    def salvar(self):
        """Guarda o desenho com o nome do campo; devolve o nome, ou None se não deu."""
        nome = self.nome.text().strip()
        if nome in M.PRONTOS:                       # modelo do programa não se altera: vira uma cópia
            nome = self._nome_livre(nome + " (meu)")
        try:
            M.salvar_modelo(nome, self.onde.currentText(), self.desenho.pontos)
        except (ValueError, OSError) as erro:
            self.aviso.setText(f"Não foi possível salvar: {erro}")
            return None
        E.atualizar_modelos()
        self._encher_lista(nome)
        self.casca.modelos_mudaram()
        return nome

    def excluir(self):
        nome = self.nome.text().strip()
        try:
            M.excluir_modelo(nome)
        except OSError as erro:
            self.aviso.setText(f"Não foi possível excluir: {erro}")
            return
        E.atualizar_modelos()
        self._encher_lista()
        self.casca.modelos_mudaram()

    def modelo_pronto(self):
        """O nome de um modelo guardado igual ao desenho na tela, salvando se foi alterado."""
        try:
            desenho = M.validar(self.desenho.pontos)
        except ValueError as erro:
            self.aviso.setText(str(erro))
            return None
        guardado = M.modelos().get(self.nome.text().strip())
        if guardado and guardado[0] == self.onde.currentText() and M.validar(guardado[1]) == desenho:
            return self.nome.text().strip()
        return self.salvar()

    # ---- aplicar ------------------------------------------------------------------
    def usar(self, metodo):
        nome = self.modelo_pronto()
        if nome:
            self.casca.usar_modelo(nome, metodo)
            self.close()

    def em_todos(self):
        nome = self.modelo_pronto()
        if nome and self.casca.moldura_em_todos(nome):
            self.close()

    def aplicar_na_selecao(self):
        nome = self.modelo_pronto()
        if nome:
            self.casca.aplicar_modelo_na_selecao(nome)
            self.close()
