# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela flutuante de edição dos itens da coluna Projeto: todos os parâmetros, por assunto, com um desenho
que mostra o que cada medida é. O campo mudado fica marcado até aplicar.
"""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)

from . import elementos as E
from .formulario import NOMES, ROTULOS, campo, campos_de
from .icones import icone
from .painel_propriedades import GRUPOS, grupo_de

MUDADO = "background: #fff3b0;"
_TRACO, _COTA, _REF = QColor("#37474f"), QColor("#1565c0"), QColor("#c62828")


def _m(v):
    return "do pavimento" if v is None else f"{v:.2f} m"


class Desenho(QWidget):
    """O esquema do elemento com as medidas atuais (as do formulário, enquanto se edita)."""

    def __init__(self, tipo, ler):
        super().__init__()
        self.tipo, self.ler = tipo, ler
        self.setMinimumHeight(210)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#fafafa"))
        v = self.ler()
        desenhar = getattr(self, "_" + self.tipo, None)
        if desenhar is None:
            p.drawPixmap(int(self.width() / 2 - 32), 20, icone(self.tipo, 64).pixmap(64, 64))
            p.setPen(_TRACO)
            linhas = [f"{ROTULOS[k]}: {_m(x)}" for k, x in v.items()
                      if isinstance(x, (int, float)) and not isinstance(x, bool) and k in ROTULOS][:4]
            p.drawText(QRectF(0, 92, self.width(), 80), Qt.AlignHCenter, "\n".join(linhas))
        else:
            desenhar(p, v)
        p.end()

    # ---- ajudantes --------------------------------------------------------
    @staticmethod
    def _cota(p, a, b, texto, lado=12):
        """Linha de cota de ``a`` a ``b`` com o texto, afastada ``lado`` pixels."""
        dx, dy = b.x() - a.x(), b.y() - a.y()
        comp = (dx * dx + dy * dy) ** 0.5 or 1
        n = QPointF(-dy / comp * lado, dx / comp * lado)
        p.setPen(QPen(_COTA, 1))
        p.drawLine(a + n, b + n)
        for q in (a, b):
            p.drawLine(q + n * 0.6, q + n * 1.3)
        meio = (a + b) / 2 + n * 1.4
        if abs(dx) < 1:                                    # cota vertical: o texto começa ao lado da linha
            esq = n.x() > 0
            p.drawText(QRectF(meio.x() - (0 if esq else 150), meio.y() - 9, 150, 18),
                       (Qt.AlignLeft if esq else Qt.AlignRight) | Qt.AlignVCenter, texto)
        else:
            meio = (a + b) / 2 + n * 2.1
            p.drawText(QRectF(meio.x() - 75, meio.y() - 9, 150, 18), Qt.AlignCenter, texto)

    @staticmethod
    def _caixa(p, r, cor="#d7ccc8"):
        p.setPen(QPen(_TRACO, 1.5))
        p.setBrush(QColor(cor))
        p.drawRect(r)
        p.setBrush(Qt.NoBrush)

    def _titulo(self, p, texto):
        p.setPen(_TRACO)
        f = QFont(p.font())
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(6, 4, self.width() - 12, 16), Qt.AlignLeft, texto)
        f.setBold(False)
        p.setFont(f)

    # ---- um esquema por tipo ---------------------------------------------
    def _parede(self, p, v):
        self._titulo(p, "Corte da parede e linha de referência")
        e, h = v.get("espessura") or 0.15, v.get("altura")
        x0, base = self.width() * 0.38, self.height() - 40
        larg, alto = 46, self.height() - 90
        r = QRectF(x0, base - alto, larg, alto)
        self._caixa(p, r)
        self._cota(p, r.bottomLeft(), r.bottomRight(), f"espessura {e:.2f} m", 14)
        self._cota(p, r.bottomRight(), r.topRight(), f"altura {_m(h)}", 14)
        if v.get("elevacao"):
            p.drawText(QRectF(x0 - 120, base - 4, 116, 18), Qt.AlignRight, f"elevação {v['elevacao']:.2f} m")
        ref = v.get("referencia", "eixo")
        x = {"face esquerda": r.left(), "face direita": r.right()}.get(ref, r.center().x())
        p.setPen(QPen(_REF, 2, Qt.DashLine))
        p.drawLine(QPointF(x, r.top() - 8), QPointF(x, base + 6))
        p.drawText(QRectF(x - 90, r.top() - 26, 180, 16), Qt.AlignCenter,
                   "referência " + NOMES["referencia"].get(ref, ref))
        p.setPen(_TRACO)
        p.drawText(QRectF(r.left() - 74, r.center().y(), 64, 16), Qt.AlignRight, "externa")
        p.drawText(QRectF(r.right() + 22, r.top(), 70, 16), Qt.AlignLeft, "interna")

    def _laje(self, p, v):
        self._titulo(p, "Corte da laje")
        e = v.get("espessura") or 0.12
        r = QRectF(30, self.height() * 0.45, self.width() - 110, 28)
        self._caixa(p, r, "#cfd8dc")
        self._cota(p, r.topRight(), r.bottomRight(), f"espessura {e:.2f} m", 16)
        p.setPen(QPen(_REF, 2, Qt.DashLine))
        y = {"base": r.bottom(), "núcleo do topo": r.top() + 6, "núcleo da base": r.bottom() - 6}.get(v.get("plano"), r.top())
        p.drawLine(QPointF(14, y), QPointF(r.right() + 4, y))
        p.drawText(QRectF(14, y - 20, 300, 16), Qt.AlignLeft,
                   f"plano {v.get('plano', 'topo')}, nível {v.get('nivel') or 0:+.2f} m")

    def _vao(self, p, v, porta):
        self._titulo(p, ("Porta" if porta else "Janela") + " vista de frente")
        w, h, pe = v.get("largura") or 0.8, v.get("altura") or 2.1, v.get("peitoril") or 0.0
        chao, topo = self.height() - 26, 30
        escala = (chao - topo) / max(h + pe + 0.3, 2.6)
        p.setPen(QPen(_TRACO, 1))
        p.drawLine(QPointF(10, chao), QPointF(self.width() - 10, chao))
        r = QRectF(self.width() / 2 - w * escala / 2, chao - (pe + h) * escala, w * escala, h * escala)
        self._caixa(p, r, "#bbdefb" if not porta else "#d7b98e")
        self._cota(p, r.topLeft(), r.topRight(), f"largura {w:.2f} m", -14)
        self._cota(p, r.bottomRight(), r.topRight(), f"altura {h:.2f} m", 16)
        if pe:
            self._cota(p, QPointF(r.left(), chao), r.bottomLeft(), f"peitoril {pe:.2f} m", 14)

    def _porta(self, p, v):
        self._vao(p, v, True)

    def _janela(self, p, v):
        self._vao(p, v, False)

    def _pilar(self, p, v):
        self._titulo(p, f"Pilar em planta (seção {v.get('secao', 'retangular')}), altura {_m(v.get('altura'))}")
        b, d = v.get("largura") or 0.2, v.get("profundidade") or 0.3
        k = (self.height() - 70) / max(b, d, 0.1)
        r = QRectF(self.width() / 2 - b * k / 2, 40, b * k, d * k)
        self._caixa(p, r, "#cfd8dc")
        self._cota(p, r.bottomLeft(), r.bottomRight(), f"largura {b:.2f} m", 14)
        self._cota(p, r.bottomRight(), r.topRight(), f"profundidade {d:.2f} m", 14)

    def _viga(self, p, v):
        self._titulo(p, f"Seção da viga; topo {_m(v.get('topo'))}")
        b, d = v.get("largura") or 0.15, v.get("profundidade") or 0.4
        k = (self.height() - 70) / max(b, d, 0.1)
        r = QRectF(self.width() / 2 - b * k / 2, 40, b * k, d * k)
        self._caixa(p, r, "#cfd8dc")
        self._cota(p, r.bottomLeft(), r.bottomRight(), f"largura {b:.2f} m", 14)
        self._cota(p, r.bottomRight(), r.topRight(), f"profundidade {d:.2f} m", 14)


class JanelaEdicao(QDialog):
    """Flutua sobre o programa sem roubar o foco; Aplicar muda só os selecionados."""

    def __init__(self, casca):
        super().__init__(casca.janela, Qt.Tool)
        self.casca = casca
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("janela_edicao")
        self.resize(400, 640)
        self.leitores, self.iniciais, self.widgets, self.chave = {}, {}, {}, None
        self.v = QVBoxLayout(self)
        self.corpo = QWidget()
        self.v.addWidget(self.corpo)
        botoes = QDialogButtonBox()
        botoes.addButton("Aplicar", QDialogButtonBox.AcceptRole)
        botoes.addButton("Fechar", QDialogButtonBox.RejectRole)
        botoes.accepted.connect(self.aplicar)
        botoes.rejected.connect(self.hide)
        self.v.addWidget(botoes)

    def mostrar(self, grupos):
        """Monta para ``grupos`` (todos do mesmo tipo); a janela reaparece a cada nova seleção."""
        chave = tuple(sorted(E.dados(g)["id"] for g in grupos))
        d = E.dados(grupos[0])
        if chave == self.chave and self.isVisible():
            return
        self.chave, tipo = chave, d["tipo"]
        nome = E.TIPOS[tipo][0]
        self.setWindowTitle(f"Editar: {nome}" if len(grupos) == 1 else f"Editar: {len(grupos)} × {nome} (vale para todos)")
        novo = QWidget()
        lay = QVBoxLayout(novo)
        lay.setContentsMargins(0, 0, 0, 0)
        self.leitores, self.iniciais, self.widgets = {}, {}, {}
        self.desenho = Desenho(tipo, self.valores)
        lay.addWidget(self.desenho)
        aviso = QLabel("Os campos mudados ficam em amarelo até Aplicar.")
        aviso.setStyleSheet("color: #666;")
        lay.addWidget(aviso)
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        caixas = {}
        for chave_, padrao in campos_de(tipo, d).items():
            if chave_ == "fechada":
                continue
            w, ler, sinal = campo(chave_, padrao, d.get(chave_, padrao), tipo)
            grupo = grupo_de(chave_)
            if grupo not in caixas:
                caixa = QGroupBox(grupo, pagina)
                caixas[grupo] = (caixa, QFormLayout(caixa))
            caixas[grupo][1].addRow(ROTULOS.get(chave_, chave_) + ":", w)
            self.widgets[chave_] = w
            self.leitores[chave_], self.iniciais[chave_] = ler, ler()
            sinal.connect(lambda *_, k=chave_: self._mudou(k))
        for g in GRUPOS:
            if g in caixas:
                coluna.addWidget(caixas[g][0])
        coluna.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(pagina)
        lay.addWidget(rolagem, 1)
        self.v.replaceWidget(self.corpo, novo)
        self.corpo.deleteLater()
        self.corpo = novo
        if not self.isVisible():
            self.show()

    def valores(self):
        return {k: f() for k, f in self.leitores.items()}

    def _mudou(self, chave):
        self.widgets[chave].setStyleSheet(MUDADO if self.leitores[chave]() != self.iniciais[chave] else "")
        self.desenho.update()

    def mudancas(self):
        return {k: f() for k, f in self.leitores.items() if f() != self.iniciais[k] and f() is not None}

    def aplicar(self):
        mudancas = self.mudancas()
        if mudancas:
            self.chave = None                              # refaz com os valores novos
            QTimer.singleShot(0, lambda: self.casca._editar_selecionados(mudancas))
