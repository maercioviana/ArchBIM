# SPDX-License-Identifier: GPL-3.0-or-later
"""Tutorial passo a passo de cada comando: o convite ao usar o comando e a janela flutuante que acompanha o uso.

A janela só observa (cliques na vista, histórico, seleção, janelas do comando); nunca consome um evento. O texto e os
desenhos estão em ``tutoriais``; os comandos da base sem texto próprio saem da dica e das fases do rodapé dela.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget)
from shiboken6 import isValid

from core.i18n import tr
from views.status_hints import HINTS

from . import elementos as E
from . import tutoriais as T
from .ferramentas import FUROS, METODOS, MODOS, FerramentaBIM
from .icones import REALCE, TINTA, icone

# chave nova: o «0» da 0.45.0 vinha do «Não oferecer mais» do convite, que valia para todos os comandos
OFERECER, POSICAO = "archbim/tutorial_ao_clicar", "archbim/tutorial_posicao"
#: quanto o convite fica na tela; e o intervalo em que dois disparos são o mesmo clique (o botão da casca aciona o da base)
ESPERA_CONVITE, MESMO_CLIQUE = 8000, 0.6
CLARO, APAGADO, PAPEL = QColor("#dbe8f6"), QColor("#8d949b"), QColor("#ffffff")
#: simples demais para um aviso a cada uso; continuam na lista e no botão direito
MENUS_CALADOS = ("câmera", "janela", "ajuda")
CALADOS = {"seta", "selecionar", "seleção com laço", "desfazer", "refazer", "repetir último comando", "cortar", "copiar", "colar",
           "colar no mesmo lugar", "selecionar tudo", "inverter seleção", "selecionar nenhum", "novo", "nova janela", "abrir",
           "salvar", "salvar como", "fechar projeto", "próximo projeto", "projeto anterior", "sair", "sair do passeio", "planta do pavimento", "vista 3d",
           "enquadrar tudo", "cancelar ferramenta atual", "vista anterior", "próxima vista", "tutoriais dos comandos",
           "oferecer tutorial ao clicar", "sobre o archbim", "abrir todas as peças", "fechar todas as peças"}
#: comandos da base que agem sobre a seleção
COM_SELECAO = ("cortar", "copiar", "criar grupo", "criar componente", "explodir grupo", "dividir em peças", "simplificar malha",
               "converter caminho em geometria", "ocultar", "suavizar arestas", "unir segmentos", "inverter faces", "orientar faces",
               "reparar faces sobrepostas", "reconstruir faces (plano)", "com o modelo", "com a seleção", "com o contexto",
               "zoom seleção", "criar faces", "criar faces e extrudar", "perfil do terreno da seleção", "ingetrazo (.igz), só a seleção")

FOLHA = """
QFrame#tutorial { background: #f7f8f9; border: 1px solid #2f6fb3; border-radius: 4px; }
QWidget { color: #1f2327; }
QLabel#nome { font-weight: 600; font-size: 14px; }
QLabel#resumo, QLabel#conta { color: #4d545b; }
QLabel#passo { font-size: 14px; }
QPushButton, QToolButton { background: #ffffff; border: 1px solid #a9aeb4; border-radius: 3px; padding: 5px 10px; }
QPushButton:hover, QToolButton:hover { background: #dbe8f6; border-color: #2f6fb3; }
QPushButton:disabled { color: #8d949b; background: #eceef0; }
QPushButton#principal { background: #2f6fb3; border-color: #2f6fb3; color: #ffffff; }
QPushButton#principal:hover { background: #255a92; }
QPushButton#principal:disabled { background: #b9c6d3; border-color: #b9c6d3; }
QToolButton#fechar { border: 0; background: transparent; padding: 2px 6px; font-size: 15px; }
"""


# ---- desenhos ---------------------------------------------------------------------------------------
def _fonte(p, px, forte=False):
    f = QFont("Segoe UI")
    f.setPixelSize(px)
    f.setBold(forte)
    p.setFont(f)


def _seta(p, a, b):
    p.drawLine(a, b)
    rumo = math.atan2(b.y() - a.y(), b.x() - a.x())
    for lado in (2.6, -2.6):
        p.drawLine(b, b + QPointF(9 * math.cos(rumo + lado), 9 * math.sin(rumo + lado)))


def _cursor(p, ponta):
    p.save()
    p.translate(ponta)
    p.setPen(QPen(PAPEL, 1.2))
    p.setBrush(TINTA)
    p.drawPolygon(QPolygonF([QPointF(*q) for q in ((0, 0), (0, 17), (4, 13), (7, 19), (10, 18), (7, 12), (12, 12))]))
    p.restore()


def _cena(p, area, nome, ate):
    """As formas do fundo ao passo ``ate``: as anteriores em cinza, as do passo em destaque."""
    k = min(area.width() / 100, area.height() / 60)
    dx, dy = area.x() + (area.width() - 100 * k) / 2, area.y() + (area.height() - 60 * k) / 2
    cliques, cursor = 0, None
    for i, passo in enumerate(T.CENAS[nome].split(";")[:ate + 1]):
        agora = i == ate
        cor = REALCE if agora else TINTA if i == 0 else APAGADO
        for forma in filter(None, (f.strip() for f in passo.split(","))):
            tipo, *resto = forma.split()
            if tipo == "T":
                p.setPen(cor)
                _fonte(p, 13, agora)
                p.drawText(QPointF(dx + float(resto[0]) * k, dy + float(resto[1]) * k), " ".join(resto[2:]).replace("_", " ").replace("~", ","))
                continue
            n = [float(v) for v in resto]
            pts = [QPointF(dx + n[j] * k, dy + n[j + 1] * k) for j in range(0, len(n) - 1, 2)]
            p.setBrush(Qt.NoBrush)
            if tipo == "W":
                p.setPen(QPen(cor, 9, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
                p.drawPolyline(pts)
            elif tipo == "V":
                p.setPen(QPen(PAPEL, 11, Qt.SolidLine, Qt.FlatCap))
                p.drawPolyline(pts)
            elif tipo in "LD":
                p.setPen(QPen(cor, 2, Qt.DashLine if tipo == "D" else Qt.SolidLine))
                p.drawPolyline(pts)
            elif tipo in "FX":
                p.setPen(QPen(cor, 2))
                p.setBrush(PAPEL if tipo == "X" else CLARO if agora else QColor("#e6e8ea"))
                p.drawPolygon(QPolygonF(pts))
            elif tipo == "Q":
                p.setPen(QPen(REALCE, 1.5, Qt.DashLine))
                p.drawRect(QRectF(pts[0], pts[1]))
            elif tipo == "E":
                p.setPen(QPen(cor, 2))
                p.drawEllipse(pts[0], n[2] * k, n[2] * k)
            elif tipo == "A":
                p.setPen(QPen(cor, 2))
                p.drawArc(QRectF(pts[0].x() - n[2] * k, pts[0].y() - n[2] * k, 2 * n[2] * k, 2 * n[2] * k),
                          int(n[3] * 16), int((n[4] - n[3]) * 16))
            elif tipo == "S":
                p.setPen(QPen(cor, 2.5))
                _seta(p, pts[0], pts[1])
            elif tipo == "M":
                cursor = pts[0] if agora else None
            elif tipo == "C":
                cliques += 1
                p.setPen(QPen(PAPEL, 1.5))
                p.setBrush(cor)
                p.drawEllipse(pts[0], 9, 9)
                p.setPen(PAPEL)
                _fonte(p, 12, True)
                p.drawText(QRectF(pts[0].x() - 9, pts[0].y() - 9, 18, 18), Qt.AlignCenter, str(cliques))
                cursor = pts[0] + QPointF(5, 6) if agora else None
    if cursor is not None:
        _cursor(p, cursor)


def _quadro(p, r, texto, destaque, alinhar=Qt.AlignCenter, recuo=6):
    p.setPen(QPen(REALCE if destaque else QColor("#a9aeb4"), 2 if destaque else 1))
    p.setBrush(CLARO if destaque else PAPEL)
    p.drawRoundedRect(r, 3, 3)
    p.setPen(TINTA)
    dentro = r.adjusted(recuo, 0, -recuo, 0)
    p.drawText(dentro, alinhar | Qt.AlignVCenter, p.fontMetrics().elidedText(texto, Qt.ElideRight, int(dentro.width())))


def _itens(texto):
    return [(i.rstrip("*"), i.endswith("*")) for i in texto.split("|")]


def _janela(p, area, texto):
    (titulo, _d), *resto = _itens(texto)
    campos, botoes = [i for i in resto if i[0][:1] != "["][:4], [i for i in resto if i[0][:1] == "["][:3]
    alto = 24 + 27 * len(campos) + (36 if botoes else 8) + 6
    r = QRectF(area.center().x() - 130, area.center().y() - alto / 2, 260, alto)
    p.setPen(QPen(QColor("#8d949b"), 1))
    p.setBrush(QColor("#eef0f2"))
    p.drawRect(r)
    _fonte(p, 12, True)
    p.fillRect(QRectF(r.x() + 1, r.y() + 1, r.width() - 1, 22), QColor("#c7c9cd"))
    p.setPen(TINTA)
    p.drawText(QRectF(r.x() + 8, r.y(), r.width() - 16, 24), Qt.AlignVCenter, p.fontMetrics().elidedText(titulo, Qt.ElideRight, 244))
    _fonte(p, 12)
    alvo = None
    for i, (nome, destaque) in enumerate(campos):
        caixa = QRectF(r.x() + 10, r.y() + 30 + 27 * i, r.width() - 20, 22)
        _quadro(p, caixa, nome, destaque, Qt.AlignLeft)
        alvo = caixa if destaque and alvo is None else alvo
    x = r.right() - 10
    for nome, destaque in reversed(botoes):
        nome = nome[1:-1]
        largo = min(p.fontMetrics().horizontalAdvance(nome) + 20, (r.width() - 20) / len(botoes) - 4)
        caixa = QRectF(x - largo, r.bottom() - 32, largo, 24)
        _quadro(p, caixa, nome, destaque)
        x -= largo + 6
        alvo = caixa if destaque else alvo
    if alvo is not None:
        _cursor(p, QPointF(alvo.right() - 14, alvo.center().y()))


def _barra(p, area, texto):
    """A barra do alto em duas linhas, com os campos que interessam."""
    (titulo, _d), *campos = _itens(texto)
    faixa = QRectF(area.x() + 6, area.center().y() - 44, area.width() - 12, 88)
    p.setPen(QPen(QColor("#a9aeb4"), 1))
    p.setBrush(QColor("#d9dadc"))
    p.drawRect(faixa)
    _fonte(p, 12, True)
    p.setPen(TINTA)
    p.drawText(QPointF(faixa.x() + 8, faixa.y() + 17), titulo)
    _fonte(p, 12)
    x, y, alvo = faixa.x() + 8, faixa.y() + 25, None
    for nome, destaque in campos:
        nome = nome.strip("[]")
        largo = p.fontMetrics().horizontalAdvance(nome) + 18
        if x + largo > faixa.right() - 6:
            x, y = faixa.x() + 8, y + 29
        caixa = QRectF(x, y, largo, 24)
        _quadro(p, caixa, nome, destaque)
        alvo = caixa if destaque and alvo is None else alvo
        x += largo + 6
    if alvo is not None:
        _cursor(p, QPointF(alvo.right() - 10, alvo.center().y()))


def _teclas(p, area, texto):
    soltas = all(len(t) == 1 for t in texto.split())
    teclas = texto.split() if soltas else [t.strip() for t in texto.split("+")]
    _fonte(p, 20, True)
    larguras = [max(46, p.fontMetrics().horizontalAdvance(t) + 28) for t in teclas]
    vao = 8 if soltas else 26
    x = area.center().x() - (sum(larguras) + vao * (len(teclas) - 1)) / 2
    for i, (t, largo) in enumerate(zip(teclas, larguras)):
        r = QRectF(x, area.center().y() - 24, largo, 46)
        p.setPen(QPen(QColor("#8d949b"), 1.5))
        p.setBrush(QColor("#c7c9cd"))
        p.drawRoundedRect(r.translated(0, 4), 6, 6)
        p.setBrush(PAPEL)
        p.drawRoundedRect(r, 6, 6)
        p.setPen(TINTA)
        p.drawText(r, Qt.AlignCenter, t)
        if not soltas and i < len(teclas) - 1:
            p.drawText(QRectF(r.right(), r.y(), vao, 46), Qt.AlignCenter, "+")
        x += largo + vao


def _menu(p, area, texto):
    (titulo, _d), *itens = _itens(texto)
    _fonte(p, 12, True)
    alto = 32 + 28 * len(itens)
    r = QRectF(area.center().x() - 120, area.center().y() - alto / 2, 240, 26)
    _quadro(p, r, titulo + "  ▾", False)
    _fonte(p, 12)
    for i, (nome, _destaque) in enumerate(itens):
        r = QRectF(r.x(), r.bottom() + (3 if i == 0 else 0), 240, 28)
        _quadro(p, r, nome, True, Qt.AlignLeft, 10)
    if itens:
        _cursor(p, QPointF(r.right() - 40, r.center().y()))


def _arquivo(p, area, ext):
    c = area.center()
    x, y = c.x() - 42, c.y() - 56
    folha = QPainterPath(QPointF(x, y))
    for q in ((60, 0), (84, 24), (84, 112), (0, 112)):
        folha.lineTo(x + q[0], y + q[1])
    folha.closeSubpath()
    p.setPen(QPen(TINTA, 2))
    p.setBrush(PAPEL)
    p.drawPath(folha)
    p.drawPolyline([QPointF(x + 60, y), QPointF(x + 60, y + 24), QPointF(x + 84, y + 24)])
    p.fillRect(QRectF(x - 10, y + 52, 104, 32), REALCE)
    p.setPen(PAPEL)
    _fonte(p, 18, True)
    p.drawText(QRectF(x - 10, y + 52, 104, 32), Qt.AlignCenter, ext)


def _botao(p, area, nome, desenho):
    r = QRectF(area.center().x() - 85, area.center().y() - 52, 170, 104)
    _quadro(p, r, "", True)
    desenho.paint(p, int(r.center().x() - 24), int(r.y() + 12), 48, 48)
    _fonte(p, 12)
    p.setPen(TINTA)
    p.drawText(r.adjusted(8, 62, -8, -4), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, nome)
    _cursor(p, r.center() + QPointF(24, 8))


def pintar(p, area, desenho, nome, figura):
    """Desenha um passo em ``area``; a linguagem está no alto de ``tutoriais``."""
    tipo, _, resto = desenho.partition(" ")
    if tipo == "cena":
        cena, n = resto.split()
        return _cena(p, area, cena, int(n))
    if tipo == "comando":
        return _botao(p, area, nome, figura)
    return {"janela": _janela, "barra": _barra, "teclas": _teclas, "menu": _menu, "arquivo": _arquivo}[tipo](p, area, resto)


class Ilustracao(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(360, 206)
        self.passo = None

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#c7c9cd"), 1))
        p.setBrush(PAPEL)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        if self.passo:
            pintar(p, QRectF(self.rect()).adjusted(8, 8, -8, -8), *self.passo)
        p.end()


# ---- o que cada comando ensina ------------------------------------------------------------------------
class Comando:
    """Um comando da tela: o nome, onde está no menu e a ação; ``base`` é a ação da base que ele dispara."""

    def __init__(self, acao, caminho, base, ferramentas):
        self.acao, self.caminho, self.base = acao, caminho, base
        self.nome = caminho[-1]
        self.tipo = next((t for t in MODOS if T.normalizar(E.TIPOS[t][0]) == T.normalizar(self.nome)), None)
        self.ferramenta = self.tipo is not None or (base or acao) in ferramentas        # as outras marcáveis só ligam e desligam algo
        self.furo = {"furo na laje": "furo retangular", "shaft: o mesmo furo em todas as lajes": "furo retangular"}.get(T.normalizar(self.nome))

    @property
    def calado(self):
        nome = T.normalizar(self.nome)
        return nome in CALADOS and not (nome == "cortar" and self.ferramenta) or T.normalizar(self.caminho[0]) in MENUS_CALADOS or \
            self.acao.isCheckable() and not self.ferramenta


def _da_base(nome, caminho, dica, chave, marcavel):
    """Passos tirados do que a base já diz: as fases do rodapé, se for ferramenta; senão, menu, janela e resultado."""
    resumo = dica if dica and T.normalizar(dica) != T.normalizar(nome) else f"Comando «{nome.rstrip('…')}»."
    fases = HINTS.get(chave or "")
    if fases is not None:
        fases = [fases] if isinstance(fases, str) else list(fases.values()) if isinstance(fases, dict) else list(fases)
        cena = T.CENA_DA_BASE.get(chave)
        ultimo = len(T.CENAS[cena].split(";")) - 1 if cena else 0
        passos = [(tr(f), f"cena {cena} {ultimo if i == len(fases) - 1 else min(i + 1, ultimo)}" if cena else "comando",
                   "feito" if i == len(fases) - 1 else "clique") for i, f in enumerate(fases)]
        return resumo, [*passos, T.DESFAZ]
    limpo, baixo = nome.rstrip("…"), T.normalizar(nome)
    onde = " ▸ ".join(caminho[:-1])
    passos = [T._sel("Selecione o que o comando vai usar.")] if baixo in COM_SELECAO else []
    passos.append((f"Abra {onde} e clique em «{limpo}»." if onde else f"Clique em «{limpo}».",
                   f"menu {caminho[-2]}|{limpo}*" if onde else "comando", "comando"))
    pais = {T.normalizar(c) for c in caminho[:-1]}
    if "importar" in pais:
        passos += [T._arq("Escolha o arquivo e confirme as opções, se aparecerem.", "3D"),
                   ("Se a peça vier presa ao cursor, clique o lugar dela no desenho.", "cena um_ponto 1", "feito")]
    elif "exportar" in pais:
        passos.append(("Escolha a pasta e o nome e clique em Salvar.", "janela Exportar|Nome do arquivo*|[Salvar]*", ""))
    elif nome.endswith("…"):
        passos += [T._ok("Preencha a janela que se abre e confirme.", limpo, "Opções*")]
    elif marcavel:
        passos.append(("Clique de novo para voltar ao que era.", "comando", ""))
    elif T.normalizar(caminho[0]) in ("editar", "ferramentas", "desenhar"):
        passos.append(T.DESFAZ)
    return resumo, passos


# ---- telas ------------------------------------------------------------------------------------------
SEM_FOCO = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus


class _Flutuante(QFrame):
    """Sem foco: as teclas continuam indo para o desenho enquanto a janela está aberta."""

    def __init__(self, janela):
        super().__init__(janela, SEM_FOCO)
        self.setObjectName("tutorial")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(FOLHA)

    def _botao(self, texto, fazer, nome=""):
        b = QPushButton(texto, objectName=nome)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(lambda _=False: fazer())
        return b

    def _fechar(self, fazer):
        b = QToolButton(objectName="fechar", text="×", toolTip="Fechar", accessibleName="Fechar")
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(lambda _=False: fazer())
        return b


class Convite(_Flutuante):
    def __init__(self, tutoriais):
        super().__init__(tutoriais.janela)
        self.tutoriais, self.comando, self.selecao = tutoriais, None, False
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 4, 6)
        self.ver = self._botao("", self._ver, "principal")
        h.addWidget(self.ver)
        h.addWidget(self._fechar(self.hide))
        self.relogio = QTimer(self, singleShot=True, interval=ESPERA_CONVITE)
        self.relogio.timeout.connect(self.hide)

    def oferecer(self, comando, selecao):
        self.comando, self.selecao = comando, selecao
        nome = comando.nome.rstrip("…")
        self.ver.setText("Ver tutorial: " + (nome if len(nome) <= 38 else nome[:37].rstrip() + "…"))
        self.adjustSize()
        vista = self.tutoriais.vista
        self.move(vista.mapToGlobal(QPoint(max(0, (vista.width() - self.width()) // 2), 12)))
        self.show()
        self.raise_()
        self.relogio.start()

    def _ver(self):
        self.hide()
        self.tutoriais.abrir(self.comando, usado=True, selecao=self.selecao)

    def enterEvent(self, ev):
        self.relogio.stop()
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self.relogio.start()
        super().leaveEvent(ev)


class JanelaTutorial(_Flutuante):
    def __init__(self, tutoriais):
        super().__init__(tutoriais.janela)
        self.tutoriais, self.comando, self.passos, self.i, self._pega = tutoriais, None, [], 0, None
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 8, 12, 12)
        v.setSpacing(8)
        alto = QHBoxLayout()
        self.figura, self.nome = QLabel(), QLabel(objectName="nome", wordWrap=True)
        alto.addWidget(self.figura)
        alto.addWidget(self.nome, 1)
        alto.addWidget(self._fechar(self.close), 0, Qt.AlignTop)
        v.addLayout(alto)
        self.resumo = QLabel(objectName="resumo", wordWrap=True)
        self.ilustracao = Ilustracao()
        self.conta = QLabel(objectName="conta")
        self.texto = QLabel(objectName="passo", wordWrap=True, alignment=Qt.AlignTop | Qt.AlignLeft)
        for w in (self.resumo, self.ilustracao, self.conta, self.texto):
            if isinstance(w, QLabel):
                w.setFixedWidth(360)
                w.setTextFormat(Qt.PlainText)
            v.addWidget(w)
        baixo = QHBoxLayout()
        self.iniciar = self._botao("Usar o comando", self._iniciar)
        self.voltar = self._botao("Voltar", lambda: self.ir(self.i - 1))
        self.proximo = self._botao("Próximo", self._proximo, "principal")
        baixo.addWidget(self.iniciar)
        baixo.addStretch(1)
        baixo.addWidget(self.voltar)
        baixo.addWidget(self.proximo)
        v.addLayout(baixo)

    def mostrar(self, comando, resumo, passos, i=0):
        self.comando, self.passos = comando, passos
        self.nome.setText(comando.nome.rstrip("…"))
        self.desenho = comando.acao.icon()
        if self.desenho.isNull():
            self.desenho = icone(comando.tipo or "tutorial")
        self.figura.setPixmap(self.desenho.pixmap(QSize(24, 24)))
        self.resumo.setText(resumo)
        self.ir(i)

    def ir(self, i):
        self.i = max(0, min(i, len(self.passos) - 1))
        texto, desenho, _espera = self.passos[self.i]
        self.conta.setText(f"Passo {self.i + 1} de {len(self.passos)}")
        self.texto.setText(texto)
        self.ilustracao.passo = (desenho, self.nome.text(), self.desenho)
        self.ilustracao.setAccessibleName(texto)
        self.ilustracao.update()
        self.voltar.setEnabled(self.i > 0)
        self.proximo.setText("Recomeçar" if self.i == len(self.passos) - 1 else "Próximo")
        for w in (self.nome, self.resumo, self.texto):         # o texto com quebra de linha só sabe a altura depois da largura
            w.setMinimumHeight(w.heightForWidth(360 if w is not self.nome else 290))
        self.adjustSize()

    def _proximo(self):
        self.ir(0 if self.i == len(self.passos) - 1 else self.i + 1)

    def _iniciar(self):
        acao = self.comando.acao
        if acao.menu() is not None:
            acao.menu().popup(self.iniciar.mapToGlobal(QPoint(0, self.iniciar.height())))
        elif acao.isEnabled():
            QTimer.singleShot(0, acao.trigger)

    def avisar(self, evento):
        """Passa do passo que esperava ``evento``, pulando os que são só de ler."""
        for j in range(self.i, len(self.passos)):
            espera = self.passos[j][2]
            if espera == evento:
                return self.ir(j + 1) if j + 1 < len(self.passos) else None
            if espera and evento != "feito":
                return None
        return None

    # a janela não recebe foco, e no Windows a barra de título de uma janela assim não acompanha o arrasto
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._pega = ev.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, ev):
        if self._pega is not None:
            self.move(ev.globalPosition().toPoint() - self._pega)

    def mouseReleaseEvent(self, _ev):
        if self._pega is not None:
            self._pega, self.tutoriais._antes = None, None
            QSettings().setValue(POSICAO, self.pos())

    def closeEvent(self, ev):
        self.tutoriais.parar()
        super().closeEvent(ev)


class ListaDeTutoriais(QDialog):
    def __init__(self, tutoriais):
        super().__init__(tutoriais.janela)
        self.setWindowTitle("Tutoriais dos comandos")
        self.resize(460, 520)
        v = QVBoxLayout(self)
        self.busca = QLineEdit(placeholderText="Procurar comando…", clearButtonEnabled=True)
        self.lista = QListWidget()
        vistos = set()
        for c in tutoriais.comandos:
            texto = c.nome.rstrip("…") + "   (" + " ▸ ".join(c.caminho[:-1]) + ")"
            if texto not in vistos:
                vistos.add(texto)
                item = QListWidgetItem(c.acao.icon() if not c.acao.icon().isNull() else QIcon(), texto, self.lista)
                item.setData(Qt.UserRole, c)
        self.vazio = QLabel("Nenhum comando com esse nome.")
        self.vazio.hide()
        abrir = QPushButton("Abrir tutorial", default=True)
        for w in (self.busca, self.lista, self.vazio, abrir):
            v.addWidget(w)
        self.busca.textChanged.connect(self.filtrar)
        self.lista.itemActivated.connect(lambda _i: self._abrir(tutoriais))
        abrir.clicked.connect(lambda _=False: self._abrir(tutoriais))

    def filtrar(self, texto):
        palavras, primeiro = texto.casefold().split(), None
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            item.setHidden(not all(x in item.text().casefold() for x in palavras))
            primeiro = item if primeiro is None and not item.isHidden() else primeiro
        self.vazio.setVisible(primeiro is None)
        self.lista.setCurrentItem(primeiro)

    def _abrir(self, tutoriais):
        item = self.lista.currentItem()
        if item is not None and not item.isHidden():
            self.hide()
            tutoriais.abrir(item.data(Qt.UserRole))


# ---- ligação com a tela -------------------------------------------------------------------------------
class Tutoriais(QObject):
    def __init__(self, casca):
        super().__init__(casca.janela)
        self.casca, self.janela = casca, casca.janela
        self.comandos, self.convite, self.tela, self.lista = [], None, None, None
        self._antes = None                              # onde o tutorial estava antes de ir para o lado de um diálogo
        self.dialogo, self._metodo, self._pilha, self._tinha = None, None, [], False
        self._pendente, self._ultimo, self._clicado = None, 0.0, ()
        a = self.acao_oferecer = QAction(icone("tutorial_oferecer"), "Oferecer tutorial ao clicar", self.janela, checkable=True)
        a.setChecked(str(QSettings().value(OFERECER, "1")) == "1")
        a.setToolTip("Mostra «Ver tutorial» por alguns segundos quando você usa um comando")
        a.toggled.connect(self._oferecer_mudou)
        self.relogio = QTimer(self, interval=250)
        self.relogio.timeout.connect(self._olhar)

    @property
    def vista(self):
        return self.janela.viewport

    def _oferecer_mudou(self, sim):
        QSettings().setValue(OFERECER, "1" if sim else "0")
        if not sim:
            if self.convite is not None:
                self.convite.hide()
            self.vista.flash_status("Para ver um tutorial: botão direito no comando, ou Projeto ▸ Tutoriais", 7000)

    def ligar(self):
        """Lê os comandos dos menus, da faixa, da caixa e da barra padrão, e passa a acompanhar o uso deles."""
        casca, vistos = self.casca, {}
        ferramentas = set(self.janela._tool_actions.values())
        proprios = {casca.menu_archbim, *casca.menus_proprios.values()}

        def registrar(acao, caminho, base=None):
            if acao in vistos or acao.isSeparator() or not acao.text():
                return
            origem = casca.menus.get(acao.property("origem") or "")
            c = vistos[acao] = Comando(acao, [x.replace("&", "") for x in caminho], base or origem, ferramentas)
            self.comandos.append(c)
            if acao.menu() is None:
                acao.triggered.connect(lambda _=False, c=c: self._usado(c))

        def descer(menu, caminho, da_base):
            if da_base:
                menu.installEventFilter(self)
            for a in menu.actions():
                if a.isVisible():
                    registrar(a, [*caminho, a.text()])
                    if a.menu() is not None:
                        descer(a.menu(), [*caminho, a.text()], da_base)

        for a in casca.barra_padrao.actions():
            registrar(a, ["Barra padrão", a.text()])
        for chave, a in casca.botoes.items():
            registrar(a, ["Ferramentas", a.text()], self.janela._tool_actions.get(chave))
        for menu in sorted((a.menu() for a in self.janela.menuBar().actions() if a.menu() and a.isVisible()),
                           key=lambda m: m not in proprios):               # os da casca primeiro: o nome deles é o que vale
            descer(menu, [menu.title()], menu not in proprios)
        self.por_acao = vistos
        for onde in (casca.faixa, casca.dock_ferramentas, casca.barra_padrao):
            for b in onde.findChildren(QToolButton):
                if b.defaultAction() is self.acao_oferecer:
                    b.setStyleSheet("QToolButton:checked { background: #b9d3ee; border-color: #2f6fb3; }")
                if b.defaultAction() in vistos:
                    b.setContextMenuPolicy(Qt.CustomContextMenu)
                    b.customContextMenuRequested.connect(lambda _p, b=b: self._botao_direito(b))

    def _botao_direito(self, botao):
        menu = QMenu(botao)
        c = self.por_acao[botao.defaultAction()]
        menu.addAction(icone("tutorial"), "Tutorial passo a passo", lambda: self.abrir(c))
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.popup(botao.mapToGlobal(QPoint(0, botao.height())))

    def conteudo(self, comando):
        """(resumo, passos) do comando, com o método que está na barra."""
        metodo = self._metodo_de(comando)
        if comando.tipo:
            if metodo and metodo.startswith("platô"):
                return T.escrito({"platô retangular": "Platô retangular", "platô poligonal": "Platô com contorno livre"}[metodo])
            return T.do_elemento(comando.tipo, metodo)
        if comando.furo:
            return T.do_elemento("laje", metodo)
        caminho = comando.caminho
        for nome in ("/".join((caminho[0], caminho[-1])), "/".join(caminho[-2:]), caminho[-1]):
            if T.escrito(nome):
                return T.escrito(nome)
        do_menu = T.escrito(caminho[-2]) if len(caminho) > 2 else None        # «Telha ▸ Concreto» usa o texto de «Telha»
        if do_menu:
            return do_menu[0], [(x, f"menu {caminho[-2]}|{comando.nome}" if d.startswith("menu ") else d, e) for x, d, e in do_menu[1]]
        if comando.acao.menu() is not None:
            nomes = [a.text().rstrip("…") for a in comando.acao.menu().actions() if a.text()]
            return (f"Reúne: {', '.join(nomes)}." if nomes else f"Comando «{comando.nome}»."), [
                ("Abra o botão e escolha o comando.", f"menu {comando.nome}|" + "|".join(nomes[:4] or ["Opção"]), ""),
                ("Ao escolher, o tutorial daquele comando é oferecido.", "comando", "")]
        base = comando.base or comando.acao
        chave = next((k for k, a in self.janela._tool_actions.items() if a is base), None)
        return _da_base(comando.nome, caminho, base.statusTip(), chave, base.isCheckable())

    def _metodo_de(self, comando):
        tipo = "laje" if comando.furo else comando.tipo
        if tipo not in METODOS:
            return None
        metodo = self.casca.parametros[tipo].get("metodo") or METODOS[tipo][0]
        return comando.furo if comando.furo and metodo not in FUROS else metodo

    # ---- uso ------------------------------------------------------------------
    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.vista:
            if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton and self.vista.nav_mode is None:
                QTimer.singleShot(0, lambda: self._evento("clique"))
        elif isinstance(obj, QMenu) and (t == QEvent.MouseButtonRelease or
                                         t == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter)):
            # os comandos da base abrem a janela deles dentro do próprio clique: o convite tem de vir antes
            a = obj.activeAction()
            c = self.por_acao.get(a) if a is not None and a.isEnabled() and a.menu() is None else None
            if c is not None:
                self._usado(c)
                self._pendente = a
        return False

    def _usado(self, c):
        if c.acao is self._pendente:                # já oferecido antes de o comando abrir a janela dele
            self._pendente = None
            return
        agora = time.monotonic()
        if agora - self._ultimo < MESMO_CLIQUE and (c.acao in self._clicado or c.base in self._clicado):
            return
        self._ultimo, self._clicado = agora, [a for a in (c.acao, c.base) if a is not None]
        self._pendente = c.base if c.base is not None and c.base.isEnabled() else None     # desligado, ele não chega a disparar
        aberta = self.tela is not None and self.tela.isVisible()
        if aberta and self.tela.comando.acao is c.acao or aberta and c.base is not None and self.tela.comando.base is c.base:
            self._evento("comando")
        elif c.calado:
            return
        elif aberta:
            self.abrir(c, usado=True, selecao=bool(self.casca.cena.selection))
        elif self.acao_oferecer.isChecked():
            if self.convite is None:
                self.convite = Convite(self)
            self.convite.oferecer(c, bool(self.casca.cena.selection))

    def abrir(self, comando, usado=False, selecao=None):
        if self.tela is None:
            self.tela = JanelaTutorial(self)
        if self.convite is not None:
            self.convite.hide()
        tela = self.tela
        self._metodo = self._metodo_de(comando)
        self._pilha = list(self.casca.historia.undo_stack)
        self._tinha = bool(self.casca.cena.selection)
        tela.mostrar(comando, *self.conteudo(comando))
        if selecao or selecao is None and self._tinha:
            tela.avisar("selecao")
        if usado:
            tela.avisar("comando")
        if not tela.isVisible():
            lugar = QSettings().value(POSICAO)
            if not isinstance(lugar, QPoint) or QGuiApplication.screenAt(lugar + QPoint(40, 20)) is None:
                lugar = self.janela.mapToGlobal(QPoint(self.janela.width() - tela.width() - 8, self.janela.height() - tela.height() - 48))   # sobre os painéis, longe do desenho
            tela.move(lugar)
            self.vista.installEventFilter(self)
            self.relogio.start()
        tela.show()
        tela.raise_()
        self._olhar()

    def abrir_lista(self):
        if self.lista is None:
            self.lista = ListaDeTutoriais(self)
        self.lista.show()
        self.lista.raise_()
        self.lista.activateWindow()
        self.lista.busca.setFocus()
        self.lista.busca.selectAll()

    def parar(self):
        self.relogio.stop()
        self.vista.removeEventFilter(self)

    def _evento(self, nome):
        if self.tela is not None and self.tela.isVisible():
            self.tela.avisar(nome)

    def _olhar(self):
        """shortcut: consulta a cada 250 ms, só com o tutorial aberto; trocar se a base ganhar sinais de histórico e seleção."""
        tela = self.tela
        if tela is None or not tela.isVisible():
            return
        self._sobre_o_dialogo(QApplication.activeModalWidget())
        pilha = self.casca.historia.undo_stack
        if len(pilha) != len(self._pilha) or pilha and pilha[-1] is not self._pilha[-1]:
            cresceu = bool(pilha) and not any(x is pilha[-1] for x in self._pilha)       # desfazer não conta como feito
            self._pilha = list(pilha)
            if cresceu:
                self._evento("feito")
        tem = bool(self.casca.cena.selection)
        if tem and not self._tinha:
            self._evento("selecao")
        self._tinha = tem
        metodo = self._metodo_de(tela.comando)
        if metodo != self._metodo:
            self._metodo = metodo
            tela.mostrar(tela.comando, *self.conteudo(tela.comando))

    def _sobre_o_dialogo(self, dialogo):
        """Uma janela modal trava as outras, menos as que pertencem a ela: o tutorial passa a ser dela enquanto durar."""
        if dialogo is self.dialogo or dialogo is not None and (isinstance(dialogo, QFileDialog) or dialogo.windowHandle() is None):
            return
        anterior, self.dialogo = self.dialogo, dialogo
        if isinstance(dialogo, QDialog):
            dialogo.finished.connect(self._dialogo_acabou)
        if anterior is not None and isValid(anterior) and isinstance(anterior, QDialog):
            try:
                anterior.finished.disconnect(self._dialogo_acabou)
            except (RuntimeError, TypeError):
                pass
        self._dona(dialogo if dialogo is not None else self.janela)

    def _dona(self, dona):
        janela = self.tela.windowHandle()
        if janela is None:
            return
        lugar = self.tela.pos() if dona is not self.janela or self._antes is None else self._antes
        self._antes = lugar if dona is not self.janela else None
        aberta = self.tela.isVisible()                  # fechado durante o diálogo, continua fechado
        self.tela.hide()
        janela.setTransientParent(dona.windowHandle())
        if aberta:
            self.tela.show()
        self.tela.move(lugar)
        if dona is not self.janela and dona.frameGeometry().intersects(self.tela.frameGeometry()):
            self.tela.move(self._ao_lado(dona.frameGeometry()))
        self.tela.raise_()

    def _ao_lado(self, r):
        tela, area = self.tela, (QGuiApplication.screenAt(r.center()) or QGuiApplication.primaryScreen()).availableGeometry()
        x = r.right() + 8 if r.right() + 8 + tela.width() <= area.right() else max(area.left(), r.left() - tela.width() - 8)
        return QPoint(x, max(area.top(), min(r.top(), area.bottom() - tela.height())))

    def _dialogo_acabou(self, resultado):
        self.dialogo = None
        self._dona(self.janela)
        if resultado == QDialog.Accepted:
            self._evento("ok")
