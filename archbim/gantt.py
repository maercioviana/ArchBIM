# SPDX-License-Identifier: GPL-3.0-or-later
"""Cronograma em gráfico de Gantt: barras que se arrastam e esticam, ligadas a uma tabela editável.

Os dois lados mudam o mesmo dicionário ``ajustes`` ({chave: {dias, depois, espera, feito}}); as datas saem
sempre de ``orcamento.cronograma``, então o que depende de uma tarefa anda junto com ela.
"""
from __future__ import annotations

import copy
import datetime as dt
import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QSplitter, QTableWidget, QTableWidgetItem, QToolTip, QVBoxLayout, QWidget)

from . import orcamento as O

ALTURA, TOPO, PEGA = 26, 44, 7
COLUNAS = ("Nº", "Serviço", "Dias", "Início", "Término", "Depois de", "Espera", "Feito %")
N, SERVICO, DIAS, INICIO, FIM, DEPOIS, ESPERA, FEITO = range(8)
DICAS = ("", "", "Dias úteis de trabalho. Vazio = calculado pela quantidade e pela equipe", "dd/mm/aaaa", "dd/mm/aaaa",
         "Números das tarefas que precisam terminar antes, separados por ; (vazio = nenhuma)",
         "Dias úteis entre o fim da anterior e o começo desta; negativo = começam a se sobrepor", "De 0 a 100")
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
COR, COR_FEITO, COR_ETAPA, COR_ESCOLHIDA = "#7fa8d6", "#2f6db0", "#4a5563", "#c4561c"


class Grafico(QAbstractScrollArea):
    """Só desenha e traduz o mouse; quem muda o cronograma é o ``Painel``."""

    def __init__(self, painel):
        super().__init__(painel)
        self.p = painel
        self.px = 14.0                          # largura de um dia corrido
        self.arrasto = None                     # (tarefa, "mover"|"esticar", x do clique)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAccessibleName("Gráfico de Gantt")

    # ---- medidas ---------------------------------------------------------------------------------
    def comeco(self):
        a = min(t["inicio"] for t in self.p.tarefas)
        return a - dt.timedelta(days=a.weekday() + 7)

    def x(self, dia):
        return (dia - self.comeco()).days * self.px - self.horizontalScrollBar().value()

    def barra(self, linha):
        """Retângulo da barra da linha, em pixels da janela."""
        grupo = self.p.linhas[linha][1]
        a, b = min(t["inicio"] for t in grupo), max(t["fim"] for t in grupo)
        y = TOPO + linha * ALTURA - self.verticalScrollBar().value()
        return QRectF(self.x(a), y + 5, ((b - a).days + 1) * self.px, ALTURA - 10)

    def medir(self):
        if not self.p.tarefas:
            return
        dias = (max(t["fim"] for t in self.p.tarefas) - self.comeco()).days + 30
        largura, altura = self.viewport().width(), self.viewport().height()
        self.horizontalScrollBar().setPageStep(largura)
        self.horizontalScrollBar().setSingleStep(max(int(self.px), 5))
        self.horizontalScrollBar().setRange(0, max(0, int(dias * self.px) - largura))
        self.verticalScrollBar().setPageStep(altura)
        self.verticalScrollBar().setRange(0, max(0, len(self.p.linhas) * ALTURA + TOPO - altura))
        self.viewport().update()

    def ampliar(self, fator, em=None):
        em = self.viewport().width() / 2 if em is None else em
        dia = (self.horizontalScrollBar().value() + em) / self.px
        self.px = min(max(self.px * fator, 1.0), 60.0)
        self.medir()
        self.horizontalScrollBar().setValue(int(dia * self.px - em))

    def enquadrar(self):
        if self.p.tarefas:
            dias = (max(t["fim"] for t in self.p.tarefas) - self.comeco()).days + 10
            self.px = min(max(self.viewport().width() / dias, 1.0), 60.0)
            self.medir()
            self.horizontalScrollBar().setValue(0)

    # ---- desenho ---------------------------------------------------------------------------------
    def paintEvent(self, _e):
        q = QPainter(self.viewport())
        q.setRenderHint(QPainter.Antialiasing)
        cores = self.palette()
        texto, linha_cor = cores.text().color(), cores.mid().color()
        larg, alt = self.viewport().width(), self.viewport().height()
        q.fillRect(self.viewport().rect(), cores.base())
        if not self.p.tarefas:
            q.setPen(texto)
            q.drawText(self.viewport().rect(), Qt.AlignCenter, "Sem tarefas para mostrar")
            return
        inicio = self.comeco()
        primeiro = max(int(self.horizontalScrollBar().value() / self.px), 0)
        dias = [inicio + dt.timedelta(days=primeiro + k) for k in range(int(larg / self.px) + 2)]
        fraca = QColor(linha_cor)
        fraca.setAlpha(60)
        for d in dias:
            if d.weekday() > 4 and self.px >= 3:
                q.fillRect(QRectF(self.x(d), TOPO, self.px, alt), fraca)
        q.setPen(QPen(fraca, 1))
        for i in range(len(self.p.linhas) + 1):
            y = TOPO + i * ALTURA - self.verticalScrollBar().value()
            q.drawLine(QPointF(0, y), QPointF(larg, y))
        self._elos(q, texto)
        escolhida = self.p.tabela.currentRow()
        for i, (etapa, grupo) in enumerate(self.p.linhas):
            r = self.barra(i)
            if r.bottom() < TOPO or r.top() > alt:
                continue
            q.setPen(Qt.NoPen)
            if etapa:
                q.setBrush(QColor(COR_ETAPA))
                q.drawRect(QRectF(r.left(), r.top() + 2, r.width(), 6))
                for x, s in ((r.left(), 1), (r.right(), -1)):
                    q.drawPolygon(QPolygonF([QPointF(x, r.top() + 2), QPointF(x + 6 * s, r.top() + 2), QPointF(x, r.bottom())]))
                continue
            t = grupo[0]
            q.setBrush(QColor(COR))
            q.drawRoundedRect(r, 3, 3)
            if t["feito"]:
                q.setBrush(QColor(COR_FEITO))
                q.drawRoundedRect(QRectF(r.left(), r.top(), r.width() * t["feito"] / 100, r.height()), 3, 3)
            if i == escolhida:
                q.setBrush(Qt.NoBrush)
                q.setPen(QPen(QColor(COR_ESCOLHIDA), 2))
                q.drawRoundedRect(r, 3, 3)
            q.setPen(texto)
            rotulo = t["servico"] if self.arrasto is None or i != escolhida else \
                f"{t['inicio']:%d/%m} a {t['fim']:%d/%m} ({t['dias']} dias)"
            q.drawText(QRectF(r.right() + 8, r.top(), 400, r.height()), Qt.AlignVCenter | Qt.AlignLeft, rotulo)
        hoje = dt.date.today()
        q.setPen(QPen(QColor(COR_ESCOLHIDA), 1, Qt.DashLine))
        if dias[0] <= hoje <= dias[-1]:
            q.drawLine(QPointF(self.x(hoje), TOPO), QPointF(self.x(hoje), alt))
        self._regua(q, dias, texto, linha_cor, larg)

    def _elos(self, q, cor):
        fina = QColor(cor)
        fina.setAlpha(130)
        onde = {g[0]["chave"]: i for i, (etapa, g) in enumerate(self.p.linhas) if not etapa}
        for i, (etapa, grupo) in enumerate(self.p.linhas):
            for anterior in () if etapa else grupo[0]["depois"]:
                a, b = self.barra(onde[anterior]), self.barra(i)
                desce = 1 if b.top() > a.top() else -1
                x = b.left() + min(5, b.width() / 2)
                y0, y1 = a.center().y(), b.top() if desce > 0 else b.bottom()
                q.setPen(QPen(fina, 1))
                if x >= a.right():
                    q.drawPolyline([QPointF(a.right(), y0), QPointF(x, y0), QPointF(x, y1)])
                else:                           # começam a se sobrepor: contorna pela direita
                    meio = y0 + desce * ALTURA / 2
                    q.drawPolyline([QPointF(a.right(), y0), QPointF(a.right() + 5, y0), QPointF(a.right() + 5, meio),
                                    QPointF(x, meio), QPointF(x, y1)])
                q.setPen(Qt.NoPen)
                q.setBrush(fina)
                q.drawPolygon(QPolygonF([QPointF(x, y1), QPointF(x - 3, y1 - 5 * desce), QPointF(x + 3, y1 - 5 * desce)]))

    def _regua(self, q, dias, texto, linha_cor, larg):
        q.fillRect(QRectF(0, 0, larg, TOPO), self.palette().button())
        q.setPen(texto)
        mes = None
        for d in dias:
            x = self.x(d)
            if (d.year, d.month) != mes:
                novo = mes is not None
                mes = d.year, d.month
                if novo:
                    q.setPen(QPen(linha_cor, 1))
                    q.drawLine(QPointF(x, 0), QPointF(x, TOPO))
                    q.setPen(texto)
                resto = ((d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - d).days * self.px
                if resto > 46:
                    q.drawText(QRectF(max(x, 0) + 4, 2, resto, 18), Qt.AlignVCenter, f"{MESES[d.month - 1]}/{d.year % 100:02d}")
            if self.px >= 18 or (d.weekday() == 0 and self.px * 7 >= 20):
                q.drawText(QRectF(x, 22, self.px if self.px >= 18 else self.px * 7, 20),
                           Qt.AlignVCenter | (Qt.AlignHCenter if self.px >= 18 else Qt.AlignLeft), str(d.day))
        q.setPen(QPen(linha_cor, 1))
        q.drawLine(QPointF(0, TOPO - 0.5), QPointF(larg, TOPO - 0.5))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.medir()

    # ---- mouse -----------------------------------------------------------------------------------
    def _sob(self, pos):
        """(linha, "mover"|"esticar"|None) sob o ponto."""
        i = int((pos.y() - TOPO + self.verticalScrollBar().value()) // ALTURA)
        if pos.y() < TOPO or not 0 <= i < len(self.p.linhas):
            return None, None
        r = self.barra(i)
        if self.p.linhas[i][0] or not r.left() - 2 <= pos.x() <= r.right() + PEGA:
            return i, None
        return i, "esticar" if pos.x() > r.right() - min(PEGA, r.width() / 3) else "mover"

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or not self.p.tarefas:
            return
        i, parte = self._sob(e.position())
        if i is None:
            return
        self.p.tabela.setCurrentCell(i, SERVICO)
        if parte:
            t = self.p.linhas[i][1][0]
            self.p.comecar()
            self.arrasto = t, parte, e.position().x() + self.horizontalScrollBar().value()
        self.viewport().update()

    def mouseMoveEvent(self, e):
        if not self.p.tarefas:
            return
        if self.arrasto is None:
            i, parte = self._sob(e.position())
            self.viewport().setCursor({"mover": Qt.SizeAllCursor, "esticar": Qt.SizeHorCursor}.get(parte, Qt.ArrowCursor))
            if parte:
                t = self.p.linhas[i][1][0]
                QToolTip.showText(e.globalPosition().toPoint(), f"{t['servico']}\n{t['inicio']:%d/%m/%Y} a {t['fim']:%d/%m/%Y}, "
                                  f"{t['dias']} dia(s), {t['feito']:g}% feito\nArraste a barra para mudar a data e a ponta "
                                  "direita para mudar a duração", self.viewport())
            return
        t, parte, x0 = self.arrasto
        delta = dt.timedelta(days=round((e.position().x() + self.horizontalScrollBar().value() - x0) / self.px))
        self.p.previa(t, **({"inicio": t["inicio"] + delta} if parte == "mover" else {"fim": t["fim"] + delta}))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.arrasto:
            self.arrasto = None
            self.p.concluir()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.arrasto:
            self.arrasto = None
            self.p.cancelar()
            return
        super().keyPressEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.ampliar(1.2 if e.angleDelta().y() > 0 else 1 / 1.2, e.position().x())
        elif e.modifiers() & Qt.ShiftModifier:
            b = self.horizontalScrollBar()
            b.setValue(b.value() - (e.angleDelta().y() or e.angleDelta().x()))
        else:
            super().wheelEvent(e)


class Painel(QWidget):
    mudou = Signal()

    def __init__(self, ajustes=None, pai=None):
        super().__init__(pai)
        self.ajustes = copy.deepcopy(ajustes or {})
        self.itens, self.inicio, self.equipe = [], None, 4
        self.tarefas, self.linhas = [], []          # linhas: (nome da etapa ou None, [tarefas])
        self.passos, self._antes = [], None         # desfazer; estado no começo do arrasto
        self._enquadrado = False
        self.tabela = QTableWidget(0, len(COLUNAS))
        self.tabela.setHorizontalHeaderLabels(COLUNAS)
        for j, dica in enumerate(DICAS):
            self.tabela.horizontalHeaderItem(j).setToolTip(dica)
        self.tabela.verticalHeader().hide()
        self.tabela.verticalHeader().setDefaultSectionSize(ALTURA)
        self.tabela.verticalHeader().setMinimumSectionSize(ALTURA)
        self.tabela.horizontalHeader().setFixedHeight(TOPO)
        self.tabela.horizontalHeader().setSectionResizeMode(SERVICO, QHeaderView.Stretch)
        self.tabela.horizontalHeader().setMinimumSectionSize(34)
        for j, larg in ((N, 34), (DIAS, 44), (INICIO, 82), (FIM, 82), (DEPOIS, 72), (ESPERA, 54), (FEITO, 56)):
            self.tabela.setColumnWidth(j, larg)
        self.tabela.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabela.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tabela.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabela.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.tabela.itemChanged.connect(self._editou)
        self.grafico = Grafico(self)
        self.tabela.currentCellChanged.connect(lambda *_: self.grafico.viewport().update())
        self.grafico.verticalScrollBar().valueChanged.connect(self.tabela.verticalScrollBar().setValue)
        self.tabela.verticalScrollBar().valueChanged.connect(self.grafico.verticalScrollBar().setValue)
        divisor = QSplitter()
        divisor.addWidget(self.tabela)
        divisor.addWidget(self.grafico)
        divisor.setSizes([620, 640])
        divisor.setStretchFactor(1, 1)
        caixa = QVBoxLayout(self)
        caixa.setContentsMargins(0, 6, 0, 0)
        botoes = QHBoxLayout()
        self.botao_desfazer = None
        for rotulo, fn in (("Desfazer", self.desfazer), ("Tarefa no automático", self.automatica),
                           ("Tudo no automático", self.tudo_automatico), (None, None), ("Menos zoom", lambda: self.grafico.ampliar(1 / 1.4)),
                           ("Mais zoom", lambda: self.grafico.ampliar(1.4)), ("Ver tudo", self.grafico.enquadrar)):
            if rotulo is None:
                botoes.addStretch(1)
                continue
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            botoes.addWidget(b)
            self.botao_desfazer = self.botao_desfazer or b
        caixa.addLayout(botoes)
        caixa.addWidget(divisor, 1)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        caixa.addWidget(self.aviso)
        atalho = QShortcut(QKeySequence.Undo, self)
        atalho.setContext(Qt.WidgetWithChildrenShortcut)
        atalho.activated.connect(self.desfazer)
        self.botao_desfazer.setEnabled(False)

    # ---- cálculo -----------------------------------------------------------------------------------
    def mostrar(self, itens, inicio, equipe):
        self.itens, self.inicio, self.equipe = itens, inicio, equipe
        try:
            self._calcular()
        except ValueError as erro:
            self.avisar(erro)
        if not self._enquadrado and self.tarefas and self.grafico.viewport().width() > 100:
            self._enquadrado = True
            self.grafico.enquadrar()

    def limpar(self, motivo):
        self.tarefas, self.linhas = [], []
        self._encher()
        self.avisar(motivo)

    def avisar(self, texto=""):
        texto = str(texto)
        self.aviso.setText(f"<span style='color:#c0392b'>{texto[:1].upper() + texto[1:]}.</span>" if texto else self._resumo())

    def _resumo(self):
        if not self.tarefas:
            return ""
        a, b = min(t["inicio"] for t in self.tarefas), max(t["fim"] for t in self.tarefas)
        peso = sum(t["dias"] for t in self.tarefas)
        feito = sum(t["dias"] * t["feito"] for t in self.tarefas) / peso
        return (f"<b>Obra de {a:%d/%m/%Y} a {b:%d/%m/%Y}</b>, {O.indice_do_dia(a, b) + 1} dias úteis (segunda a sexta, sem descontar "
                f"feriados), {feito:.0f}% feito. Arraste as barras ou edite a tabela.")

    def _calcular(self):
        self.tarefas = O.cronograma(self.itens, self.inicio, self.equipe, self.ajustes)
        self.linhas = []
        for etapa in O.ETAPAS:
            grupo = [t for t in self.tarefas if t["etapa"] == etapa]
            if grupo:
                self.linhas += [(etapa, grupo), *((None, [t]) for t in grupo)]
        self._encher()
        self.avisar()

    def _encher(self):
        numero = {t["chave"]: t["numero"] for t in self.tarefas}
        self.tabela.blockSignals(True)
        self.tabela.setRowCount(len(self.linhas))
        for i, (etapa, grupo) in enumerate(self.linhas):
            t = grupo[0]
            if etapa:
                a, b = min(x["inicio"] for x in grupo), max(x["fim"] for x in grupo)
                textos = ("", etapa, O.indice_do_dia(a, b) + 1, f"{a:%d/%m/%Y}", f"{b:%d/%m/%Y}", "", "",
                          f"{sum(x['dias'] * x['feito'] for x in grupo) / sum(x['dias'] for x in grupo):.0f}")
            else:
                textos = (t["numero"], t["servico"], t["dias"], f"{t['inicio']:%d/%m/%Y}", f"{t['fim']:%d/%m/%Y}",
                          "; ".join(str(numero[c]) for c in t["depois"]), t["espera"] or "", f"{t['feito']:g}")
            for j, texto in enumerate(textos):
                celula = self.tabela.item(i, j)
                if celula is None:
                    celula = QTableWidgetItem()
                    self.tabela.setItem(i, j, celula)
                celula.setText(str(texto))
                celula.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | (Qt.ItemIsEditable if not etapa and j > SERVICO else Qt.NoItemFlags))
                fonte = celula.font()
                fonte.setBold(bool(etapa))
                celula.setFont(fonte)
                celula.setToolTip(str(texto) if j == SERVICO else DICAS[j])
        self.tabela.blockSignals(False)
        self.grafico.medir()

    # ---- mudanças ------------------------------------------------------------------------------------
    def _ajustar(self, tarefa, dias=None, inicio=None, fim=None, depois=None, espera=None, feito=None):
        """Escreve a mudança em ``ajustes``, sem recalcular. ``tarefa`` traz as datas de antes da mudança."""
        a = dict(self.ajustes.get(tarefa["chave"], {}))
        if inicio is not None:                          # a data vira espera: os vínculos continuam valendo
            espera = max(O.indice_do_dia(self.inicio, inicio), 0) - tarefa["livre"]
        if fim is not None:
            dias = max(O.indice_do_dia(self.inicio, fim + dt.timedelta(days=1)) - tarefa["posicao"], 1)
        if dias is not None:
            a["dias"] = dias
        if depois is not None:
            a["depois"], a["espera"] = depois, 0
        if espera is not None:
            a["espera"] = espera
        if feito is not None:
            a["feito"] = feito
        self.ajustes[tarefa["chave"]] = {k: v for k, v in a.items() if v or k == "depois"}

    def comecar(self):
        self._antes = copy.deepcopy(self.ajustes)

    def previa(self, tarefa, **mudanca):
        """Durante o arrasto: sempre a partir do estado do começo."""
        self.ajustes = copy.deepcopy(self._antes)
        self._ajustar(tarefa, **mudanca)
        self._calcular()

    def concluir(self):
        antes, self._antes = self._antes, None
        if antes != self.ajustes:
            self.passos.append(antes)
            self.botao_desfazer.setEnabled(True)
            self.mudou.emit()
        self.grafico.viewport().update()

    def cancelar(self):
        self.ajustes, self._antes = self._antes, None
        self._calcular()

    def mudar(self, tarefa, **mudanca):
        """Uma mudança num passo só de desfazer; com erro, nada muda."""
        self.comecar()
        try:
            self._ajustar(tarefa, **mudanca)
            self._calcular()
        except ValueError as erro:
            self.cancelar()
            self.avisar(erro)
            return False
        self.concluir()
        return True

    def desfazer(self):
        if self.passos and self.grafico.arrasto is None:
            self.ajustes = self.passos.pop()
            self.botao_desfazer.setEnabled(bool(self.passos))
            self._calcular()
            self.mudou.emit()

    def _voltar(self, chaves):
        """Tira datas, durações e vínculos digitados; o percentual feito fica."""
        self.comecar()
        for c in chaves:
            feito = self.ajustes.pop(c, {}).get("feito")
            if feito:
                self.ajustes[c] = {"feito": feito}
        try:
            self._calcular()
        except ValueError as erro:                      # o vínculo automático fecharia um círculo
            self.cancelar()
            self.avisar(erro)
            return
        self.concluir()

    def automatica(self):
        i = self.tabela.currentRow()
        if not 0 <= i < len(self.linhas):
            self.avisar("selecione uma tarefa")
            return
        self._voltar([t["chave"] for t in self.linhas[i][1]])

    def tudo_automatico(self):
        self._voltar(list(self.ajustes))

    def _editou(self, celula):
        i, j, texto = celula.row(), celula.column(), celula.text().strip()
        etapa, (t, *_resto) = self.linhas[i]
        if etapa:
            return
        try:
            mudanca = self._ler(t, j, texto)
        except ValueError as erro:
            self._encher()
            self.avisar(erro)
            return
        if self.mudar(t, **mudanca) and "inicio" in mudanca and mudanca["inicio"] < self.inicio:
            self.avisar("a tarefa não começa antes do início da obra; mude o início na aba Orçamento")

    def _ler(self, t, j, texto):
        if j in (INICIO, FIM):
            d = O.data(texto)
            if j == FIM and d < t["inicio"]:
                raise ValueError("o término não pode vir antes do início")
            return {"inicio" if j == INICIO else "fim": d}
        if j == DEPOIS:
            por_numero = {x["numero"]: x["chave"] for x in self.tarefas}
            numeros = [int(n) for n in re.findall(r"\d+", texto)]
            if re.sub(r"[\d;,\s]", "", texto) or any(n not in por_numero for n in numeros):
                raise ValueError("em «Depois de», use os números das tarefas, como 3; 5")
            if t["numero"] in numeros:
                raise ValueError("uma tarefa não pode depender dela mesma")
            return {"depois": list(dict.fromkeys(por_numero[n] for n in numeros))}
        valor = O._numero(texto) if texto else 0
        if valor is None or not math.isfinite(valor) or (j != FEITO and valor != int(valor)):
            raise ValueError("use um número inteiro")
        if j == FEITO:
            if not 0 <= valor <= 100:
                raise ValueError("o percentual feito vai de 0 a 100")
            return {"feito": valor}
        if j == DIAS and not (texto == "" or 1 <= valor <= 2000):
            raise ValueError("a duração vai de 1 a 2000 dias")
        if abs(valor) > 5000:
            raise ValueError("a espera é grande demais")
        return {"dias" if j == DIAS else "espera": int(valor)}
