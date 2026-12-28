# SPDX-License-Identifier: GPL-3.0-or-later
"""Ferramenta Revolver: janela própria com o perfil editável, a prévia em 3D e um desenho para cada opção."""
from __future__ import annotations

import copy
import math

from PySide6.QtCore import QLocale, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QVector3D as V
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea,
                               QSpinBox, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from core.mesh import Edge, Face
from tools.base import Tool, ToolContext

from . import acabamentos as AC
from . import elementos as E
from . import revolver as R
from .formulario import ROTULOS, campo
from .matriz import caminho_das_linhas

_FUNDO, _TRACO, _EIXO, _REALCE = QColor("#fafafa"), QColor("#37474f"), QColor("#c62828"), QColor("#1565c0")
_CORPO = QColor("#d8c7ae")
#: como o elemento nasce: chave -> (rótulo, dica)
MODOS = {"pronto": ("Um clique", "Clique onde fica o pé do eixo."),
         "raio": ("Centro e raio", "Clique o centro e depois o raio (ou digite o raio)."),
         "desenhar": ("Desenhar perfil", "Clique os pontos do perfil; Enter termina, clicar no 1º ponto fecha o contorno."),
         "linhas": ("Usar linhas", "Selecione as linhas ou a face do perfil antes; depois marque o eixo.")}
PLANOS = ("automático", "deitado (planta)", "em pé, ao longo de X", "em pé, ao longo de Y", "na face clicada")
EIXOS = ("dois cliques", "vertical (um clique)", "ao longo de X (um clique)", "ao longo de Y (um clique)",
         "pelas pontas do perfil")
#: páginas da janela: título -> parâmetros
PAGINAS = {
    "Giro": ("angulo_giro", "inicio", "sentido_giro", "subida", "escala_final"),
    "Corpo": ("corpo_rev", "espessura_casca", "lado_casca", "tampa_base", "tampa_topo", "tampa_inicio", "tampa_fim"),
    "Gomos e facetas": ("gomos", "fundo_gomo", "segmentos", "facetas_arco", "suave"),
    "Eixo e posição": ("inclinacao_eixo", "angulo", "elevacao", "x", "y"),
    "Identificação": ("nome", "classe_rev", "mat_corpo", "cor", "camada", "reforma"),
}
AJUDA = {
    "angulo_giro": "360° dá a volta inteira; com subida pode passar de uma volta",
    "inicio": "de onde o giro parte, em volta do eixo", "sentido_giro": "para que lado o perfil gira",
    "subida": "quanto o perfil sobe a cada volta: mola, rampa, parafuso",
    "escala_final": "1 mantém o raio; menor que 1 fecha em espiral, maior abre",
    "corpo_rev": "maciço, só uma parede com espessura, ou só a pele", "espessura_casca": "espessura da parede",
    "lado_casca": "para que lado do perfil a parede cresce", "tampa_base": "fecha embaixo, do perfil até o eixo",
    "tampa_topo": "fecha em cima, do perfil até o eixo", "tampa_inicio": "fecha a face onde o giro começa",
    "tampa_fim": "fecha a face onde o giro termina", "gomos": "caneluras ou gomos em volta; 0 = liso",
    "fundo_gomo": "profundidade, em fração do raio (0,10 = 10%)", "segmentos": "facetas numa volta inteira",
    "facetas_arco": "facetas em cada quarto de círculo do perfil", "suave": "esconde as arestas entre as facetas",
    "inclinacao_eixo": "0° = em pé; 90° = deitado", "angulo": "para onde o eixo tomba, e o giro do conjunto na planta",
    "elevacao": "altura do pé do eixo acima do ponto clicado", "x": "posição do pé do eixo", "y": "posição do pé do eixo",
    "classe_rev": "como sai no IFC e nas listas"}


# ---- desenho em perspectiva simples --------------------------------------------------------
def _camera(yaw, pitch):
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    return (-sy, cy, 0.0), (-sp * cy, -sp * sy, cp), (cp * cy, cp * sy, sp)     # direita, cima, para o olho


def _p(v, w):
    return v[0] * w[0] + v[1] * w[1] + v[2] * w[2]


class Vista:
    """Projeta e pinta as faces do elemento num retângulo, das mais longe para as mais perto."""

    def __init__(self, ret, faces, yaw=-0.9, pitch=0.45, extra=()):
        self.d, self.c, self.o = _camera(yaw, pitch)
        pts = [p for f in faces for p in f] + list(extra)
        us, vs = [_p(p, self.d) for p in pts], [_p(p, self.c) for p in pts]
        larg, alt = max(us) - min(us) or 1e-6, max(vs) - min(vs) or 1e-6
        self.k = min(ret.width() / larg, ret.height() / alt)
        self.u0, self.v0, self.centro = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2, ret.center()

    def ponto(self, p):
        return self.centro + QPointF((_p(p, self.d) - self.u0) * self.k, (self.v0 - _p(p, self.c)) * self.k)

    def pintar(self, q, faces, cor=_CORPO, facetado=False, fechado=False):
        """``fechado``: num corpo sem buracos as faces de costas não aparecem nunca."""
        ordem = []
        for f in faces:
            a, b, c = f[0], f[len(f) // 3 or 1], f[2 * len(f) // 3 or 2]
            n = [0.0, 0.0, 0.0]
            for (x0, y0, z0), (x1, y1, z1) in zip(f, [*f[1:], f[0]]):
                n[0] += (y0 - y1) * (z0 + z1)
                n[1] += (z0 - z1) * (x0 + x1)
                n[2] += (x0 - x1) * (y0 + y1)
            t = math.sqrt(_p(n, n)) or 1.0
            n = [i / t for i in n]
            if not fechado or _p(n, self.o) > 0:
                ordem.append((_p(a, self.o) + _p(b, self.o) + _p(c, self.o), f, n))
        ordem.sort(key=lambda x: x[0])
        for _z, f, n in ordem:
            frente = _p(n, self.o)
            luz = 0.62 + 0.38 * abs(0.35 * n[0] - 0.5 * n[1] + 0.79 * n[2]) if frente > 0 else 0.55
            tom = QColor.fromRgbF(min(cor.redF() * luz, 1), min(cor.greenF() * luz, 1), min(cor.blueF() * luz, 1))
            q.setPen(QPen(_TRACO if facetado else tom, 0.6))
            q.setBrush(tom)
            caminho = QPainterPath()
            for anel in (f, *getattr(f, "furos", ())):
                caminho.addPolygon(QPolygonF([self.ponto(p) for p in anel]))
                caminho.closeSubpath()
            q.drawPath(caminho)
        q.setBrush(Qt.NoBrush)

    def linha(self, q, pts, cor=_REALCE, larg=2.0, estilo=Qt.SolidLine, seta=False):
        q.setPen(QPen(cor, larg, estilo, Qt.RoundCap, Qt.RoundJoin))
        ps = [self.ponto(p) for p in pts]
        q.drawPolyline(QPolygonF(ps))
        if seta and len(ps) > 1:
            a, b = ps[-2], ps[-1]
            t = math.atan2(b.y() - a.y(), b.x() - a.x())
            for g in (2.6, -2.6):
                q.drawLine(b, b + QPointF(math.cos(t + g), math.sin(t + g)) * 6)


def _dados(**k):
    return {**R.TIPO[3], "ponto": [0.0, 0.0], "z": 0.0, **k}


def _tampado(d):
    return d["corpo_rev"] != "superfície" and all(d[k] for k in ("tampa_base", "tampa_topo", "tampa_inicio", "tampa_fim"))


_AMOSTRA = [[0.5, 0, 0], [0.28, 0.35, -0.2], [0.42, 0.85, 0.15], [0.3, 1.1, 0]]


def ilustrar(chave, valor=None, w=84, h=60):
    """O desenho que acompanha um parâmetro: o próprio sólido, com o parâmetro realçado em azul."""
    pm = QPixmap(w * 2, h * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(_FUNDO)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    d = _dados(perfil=_AMOSTRA, segmentos=28, facetas_arco=4)
    eixo, marcas, facetado, extra, yaw, pitch = True, [], False, [], -0.9, 0.45

    def volta(r, z, de, ate, n=24):
        return [(r * math.cos(math.radians(de + (ate - de) * i / n)), r * math.sin(math.radians(de + (ate - de) * i / n)), z)
                for i in range(n + 1)]
    if chave == "angulo_giro":
        g = max(20.0, min(abs(valor or 270.0), 360.0))
        d.update(angulo_giro=g)
        marcas = [volta(0.75, 0, 0, g)]
    elif chave == "inicio":
        d.update(angulo_giro=200.0, inicio=float(valor or 60.0))
        marcas = [volta(0.8, 0, 0, float(valor or 60.0)), [(0, 0, 0), (0.95, 0, 0)]]
    elif chave == "sentido_giro":
        d.update(angulo_giro=140.0, sentido_giro=valor or "anti-horário", inicio=-40.0)
        marcas = {"horário": [volta(0.8, 0, -40, -180)], "para os dois lados": [volta(0.8, 0, -40, 30), volta(0.8, 0, -40, -110)]}.get(
            valor, [volta(0.8, 0, -40, 100)])
    elif chave == "subida":
        d.update(perfil=R.MODELOS["mola"][0], perfil_fechado=True, angulo_giro=900.0, subida=0.4, segmentos=20)
        marcas = [[(0.8, 0, 0), (0.8, 0, 0.4)]]
    elif chave == "escala_final":
        d.update(perfil=[[0.9, 0, 0], [1.0, 0, 0], [1.0, 0.35, 0], [0.9, 0.35, 0]], perfil_fechado=True, angulo_giro=330.0,
                 escala_final=0.3 if not valor or valor <= 1 else 1.8)
        marcas = [[(0, 0, 0), (1.0, 0, 0)]]
    elif chave in ("corpo_rev", "espessura_casca", "lado_casca"):
        d.update(perfil=[[0.4, 0, 0.15], [0.55, 0.9, 0]], angulo_giro=215.0, inicio=-15.0, espessura_casca=0.12,
                 corpo_rev=(valor or "sólido") if chave == "corpo_rev" else "casca",
                 lado_casca=(valor or "para dentro") if chave == "lado_casca" else "para dentro")
        if chave != "corpo_rev":
            t = math.radians(-15)
            de, ate = {"para fora": (0.55, 0.67), "no centro": (0.49, 0.61)}.get(d["lado_casca"], (0.55, 0.43))
            marcas = [[(r * math.cos(t), r * math.sin(t), 0.9) for r in (de, ate)]]
            if chave == "lado_casca":
                marcas.append([(r * math.cos(t), r * math.sin(t), z) for r, z in R.linha(d["perfil"])])
    elif chave in ("tampa_base", "tampa_topo", "tampa_inicio", "tampa_fim"):
        d.update(perfil=[[0.5, 0, 0], [0.5, 0.8, 0]], angulo_giro=360.0 if chave in ("tampa_base", "tampa_topo") else 230.0,
                 inicio=-20.0)
        d[chave] = bool(valor) if valor is not None else True
        eixo = False
        if chave in ("tampa_base", "tampa_topo"):           # a tampa contornada, vista do lado dela
            marcas = [volta(0.5, 0.0 if chave == "tampa_base" else 0.8, 0, 360)]
            pitch = -0.45 if chave == "tampa_base" else 0.45
        else:
            t = math.radians(-20 if chave == "tampa_inicio" else 210)
            x, y = 0.5 * math.cos(t), 0.5 * math.sin(t)
            marcas = [[(0, 0, 0), (x, y, 0), (x, y, 0.8), (0, 0, 0.8), (0, 0, 0)]]
            yaw = -0.9 if chave == "tampa_inicio" else -1.9
    elif chave in ("gomos", "fundo_gomo"):
        d.update(perfil=[[0.5, 0, 0], [0.4, 1.0, 0]], gomos=max(int(valor or 10), 3) if chave == "gomos" else 8,
                 fundo_gomo=0.2 if chave == "gomos" else max(0.05, min(float(valor or 0.25), 0.9)))
    elif chave in ("segmentos", "suave"):
        n = max(3, min(int(valor or 10), 48)) if chave == "segmentos" else 14
        d.update(perfil=[[0.5, 0, 0], [0.5, 0.9, 0]], segmentos=n)
        facetado = chave == "segmentos" or valor is False
    elif chave == "facetas_arco":
        d.update(perfil=R.MODELOS["esfera"][0], facetas_arco=max(1, min(int(valor or 3), 12)), segmentos=16)
        facetado = True
    elif chave == "inclinacao_eixo":
        d.update(inclinacao_eixo=float(valor or 30.0), angulo=90.0)
        t = math.radians(d["inclinacao_eixo"])
        marcas = [[(0, 1.5 * math.sin(t * i / 12), 1.5 * math.cos(t * i / 12)) for i in range(13)]]
        extra = [(0, 0, 1.5)]
    elif chave == "angulo":
        d.update(inclinacao_eixo=60.0, angulo=float(valor or 50.0))
        marcas = [volta(1.0, 0, 0, d["angulo"]), [(0, 0, 0), (1.1, 0, 0)]]
    elif chave == "elevacao":
        d.update(elevacao=0.6)
        marcas = [[(0.6, -0.6, 0), (0.6, -0.6, 0.6)]]
        extra = volta(0.8, 0, 0, 360)
    elif chave in ("x", "y"):
        marcas = [[(-1.2, 0, 0), (0, 0, 0)] if chave == "x" else [(0, 1.2, 0), (0, 0, 0)]]
    elif chave == "raio":
        marcas = [[(0, 0, 0), (0.5, 0, 0)]]
    elif chave == "pronto":
        marcas = [[(0.5, -0.5, 0.5), (0.05, -0.05, 0.02)]]
    elif chave in ("desenhar", "linhas"):
        d.update(angulo_giro=150.0, inicio=60.0)
        marcas = [[(r * math.cos(math.radians(60)), r * math.sin(math.radians(60)), z) for r, z in R.linha(_AMOSTRA)]]
    elif chave in R.MODELOS:
        nos, fechado, proprios = R.MODELOS[chave]
        d.update(perfil=nos, perfil_fechado=fechado, **proprios)
        d["segmentos"] = 28 if not d["subida"] else 18
        if d["corpo_rev"] == "casca" and chave == "cúpula":
            d["corpo_rev"] = "sólido"
        eixo = False
    elif chave in ("cor", "mat_corpo"):
        c = QColor(valor or "")
        cor = c if c.isValid() else _CORPO
        faces = R.faces(d)
        Vista(QRectF(8, 6, w - 16, h - 12), faces).pintar(q, faces, cor)
        q.end()
        return pm
    else:
        q.setPen(_REALCE)
        f = QFont(q.font())
        f.setPointSize(8)
        q.setFont(f)
        texto = {"nome": "“Coluna 1”", "classe_rev": "IFC\n" + R.CLASSES.get(valor or "genérico", "")[3:], "camada": "≡ camada",
                 "reforma": str(valor or "reforma")}.get(chave, "")
        q.drawText(QRectF(2, 2, w - 4, h - 4), Qt.AlignCenter | Qt.TextWordWrap, texto)
        q.end()
        return pm
    faces = R.faces(d)
    o, _x, _y, z = R.matriz(d)
    topo = max(hh for _r, hh in R.secao(d)[0][0]) + (d["subida"] * d["angulo_giro"] / 360)
    pontas = [tuple(o[i] + z[i] * t for i in range(3)) for t in (-0.12 * topo, 1.25 * topo)] if eixo else []
    vista = Vista(QRectF(8, 6, w - 16, h - 12), faces, yaw, pitch, extra=[*pontas, *(p for m in marcas for p in m), *extra])
    if chave == "elevacao":
        vista.linha(q, extra, QColor("#90a4ae"), 1.0)
    vista.pintar(q, faces, facetado=facetado, fechado=_tampado(d))
    if pontas:
        vista.linha(q, pontas, _EIXO, 1.2, Qt.DashDotLine)
    for i, m in enumerate(marcas):
        vista.linha(q, m, seta=i == 0 and not chave.startswith("tampa") and chave not in ("lado_casca", "linhas", "desenhar") or chave == "sentido_giro")
    q.end()
    return pm


class Previa3D(QWidget):
    """O sólido com as medidas atuais; arrastar com o mouse gira a vista."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 150)
        self.yaw, self.pitch, self.faces, self.erro, self._pega, self.eixo = -0.9, 0.45, [], "", None, []
        self.cor = _CORPO
        self.setToolTip("Arraste para girar a prévia")

    def mostrar(self, d, erro=""):
        self.erro, self.faces, self.fechado = erro, [], _tampado(d)
        if not erro:
            leve = {**d, "ponto": [0.0, 0.0], "z": 0.0, "elevacao": 0.0, "segmentos": min(d["segmentos"], 40)}
            if len(R.passos(leve)[0]) * len(R.secao(leve)[0][0]) > 6000:       # molas compridas: prévia mais grossa
                leve.update(segmentos=min(leve["segmentos"], 14), facetas_arco=3)
            self.faces = R.faces(leve)
            _o, _x, _y, z = R.matriz(leve)
            hs = [h for _r, h in R.secao(leve)[0][0]]
            fim = leve["subida"] * abs(leve["angulo_giro"]) / 360
            a, b = min(hs) + min(fim, 0), max(hs) + max(fim, 0)
            folga = (b - a) * 0.12 + 0.02
            self.eixo = [tuple(c * t for c in z) for t in (a - folga, b + folga)]
            c = QColor(d.get("cor") or "")
            self.cor = c if c.isValid() else _CORPO
        self.update()

    def paintEvent(self, _evento):
        q = QPainter(self)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillRect(self.rect(), _FUNDO)
        if self.erro or not self.faces:
            q.setPen(_EIXO)
            q.drawText(self.rect().adjusted(16, 10, -16, -10), Qt.AlignCenter | Qt.TextWordWrap, self.erro)
        else:
            vista = Vista(QRectF(self.rect()).adjusted(18, 14, -18, -14), self.faces, self.yaw, self.pitch, self.eixo)
            vista.pintar(q, self.faces, self.cor, fechado=self.fechado)
            vista.linha(q, self.eixo, _EIXO, 1.2, Qt.DashDotLine)
        q.end()

    def mousePressEvent(self, e):
        self._pega = e.position()

    def mouseMoveEvent(self, e):
        if self._pega is not None:
            m = e.position() - self._pega
            self._pega = e.position()
            self.yaw -= m.x() * 0.01
            self.pitch = max(-1.5, min(1.5, self.pitch + m.y() * 0.01))
            self.update()


class EditorPerfil(QWidget):
    """O perfil ao lado do eixo: arrastar os nós, curvar pelo meio do trecho, dois cliques criam um nó."""

    mudou = Signal()
    escolheu = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(330, 190)
        self.setFocusPolicy(Qt.ClickFocus)
        self.nos, self.fechado, self.no = copy.deepcopy(_AMOSTRA), False, 0
        self._pega, self._quadro = None, None
        self.setToolTip("Arraste um nó (quadrado) para mudar o perfil; Shift solta do passo de 1 cm\n"
                        "Arraste o meio de um trecho (bolinha) para curvar\n"
                        "Dois cliques num trecho criam um nó; Delete apaga o nó escolhido")

    # ---- escala ------------------------------------------------------------
    def _enquadrar(self):
        try:
            pts = R.linha(self.nos, self.fechado)
        except ValueError:
            pts = [tuple(n[:2]) for n in self.nos]
        rs, hs = [p[0] for p in pts] + [0.0], [p[1] for p in pts]
        larg, alt = max(rs) - min(rs) or 0.1, max(hs) - min(hs) or 0.1
        k = min((self.width() - 110) / larg, (self.height() - 64) / alt)
        return k, 46 - min(rs) * k, self.height() - 38 + min(hs) * k

    def _tela(self, p):
        k, x, y = self._quadro or self._enquadrar()
        return QPointF(x + p[0] * k, y - p[1] * k)

    def _mundo(self, pos):
        k, x, y = self._quadro or self._enquadrar()
        return (pos.x() - x) / k, (y - pos.y()) / k

    def trechos(self):
        n = len(self.nos)
        return [(i, (i + 1) % n) for i in range(n if self.fechado else n - 1)]

    # ---- pintura -------------------------------------------------------------
    def paintEvent(self, _evento):
        q = QPainter(self)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillRect(self.rect(), _FUNDO)
        x = self._tela((0, 0)).x()
        q.setPen(QPen(_EIXO, 1.3, Qt.DashDotLine))
        q.drawLine(QPointF(x, 8), QPointF(x, self.height() - 8))
        q.drawText(QPointF(x + 4, 16), "eixo")
        pts = []
        for i, j in self.trechos():
            pts += R.arco(self.nos[i], self.nos[j], self.nos[i][2], 16)
        if not self.fechado:
            pts.append(tuple(self.nos[-1][:2]))
        poli = QPolygonF([self._tela(p) for p in pts])
        if self.fechado:
            q.setBrush(QColor(216, 199, 174, 130))
            q.setPen(QPen(_TRACO, 2))
            q.drawPolygon(poli)
        else:
            q.setBrush(QColor(216, 199, 174, 60))
            q.setPen(Qt.NoPen)
            q.drawPolygon(QPolygonF([QPointF(x, poli[0].y()), *poli, QPointF(x, poli[-1].y())]))
            q.setBrush(Qt.NoBrush)
            q.setPen(QPen(_TRACO, 2))
            q.drawPolyline(poli)
        for i, j in self.trechos():
            q.setPen(QPen(_REALCE, 1.2))
            q.setBrush(_REALCE if self.nos[i][2] else QColor("white"))
            q.drawEllipse(self._tela(R.meio_do_trecho(self.nos[i], self.nos[j])), 3.5, 3.5)
        for i, n in enumerate(self.nos):
            c = self._tela(n)
            q.setPen(QPen(_TRACO, 1.4))
            q.setBrush(QColor("#ffb300") if i == self.no else QColor("white"))
            q.drawRect(QRectF(c.x() - 4, c.y() - 4, 8, 8))
        q.setBrush(Qt.NoBrush)
        # medidas gerais e o nó escolhido
        rs, hs = [p[0] for p in pts], [p[1] for p in pts]
        q.setPen(QPen(_REALCE, 1))
        baixo, direita = self.height() - 20, self._tela((max(rs), 0)).x() + 18
        a, b = self._tela((0, 0)).x(), self._tela((max(rs), 0)).x()
        q.drawLine(QPointF(a, baixo), QPointF(b, baixo))
        q.drawText(QRectF((a + b) / 2 - 60, baixo + 1, 120, 16), Qt.AlignCenter, "raio " + _metros(max(rs)))
        c, e = self._tela((0, min(hs))).y(), self._tela((0, max(hs))).y()
        q.drawLine(QPointF(direita, c), QPointF(direita, e))
        q.drawText(QRectF(direita + 4, (c + e) / 2 - 9, 70, 18), Qt.AlignLeft | Qt.AlignVCenter, _metros(max(hs) - min(hs)))
        q.end()

    # ---- mouse e teclado -------------------------------------------------------
    def _sob(self, pos):
        """("no", i), ("meio", i) ou None."""
        for i, n in enumerate(self.nos):
            m = self._tela(n) - pos
            if max(abs(m.x()), abs(m.y())) <= 8:
                return "no", i
        for i, j in self.trechos():
            m = self._tela(R.meio_do_trecho(self.nos[i], self.nos[j])) - pos
            if math.hypot(m.x(), m.y()) <= 8:
                return "meio", i
        return None

    def mousePressEvent(self, e):
        self._pega = self._sob(e.position()) if e.button() == Qt.LeftButton else None
        if self._pega:
            self._quadro = self._enquadrar()                # a escala não muda enquanto se arrasta
            if self._pega[0] == "no":
                self.escolher(self._pega[1])

    def mouseMoveEvent(self, e):
        if not self._pega:
            self.setCursor(Qt.PointingHandCursor if self._sob(e.position()) else Qt.ArrowCursor)
            return
        r, h = self._mundo(e.position())
        qual, i = self._pega
        if qual == "no":
            if not e.modifiers() & Qt.ShiftModifier:
                r, h = round(r, 2), round(h, 2)
            if abs(r) * self._quadro[0] < 6:                # perto do eixo, encosta nele
                r = 0.0
            self.nos[i][:2] = [max(r, 0.0), h]
        else:
            self.nos[i][2] = round(R.curva_por(self.nos[i], self.nos[(i + 1) % len(self.nos)], (r, h)), 4)
        self.update()
        self.mudou.emit()

    def mouseReleaseEvent(self, _e):
        self._pega = self._quadro = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        pos = e.position()
        for i, j in self.trechos():
            pts = [self._tela(p) for p in R.arco(self.nos[i], self.nos[j], self.nos[i][2], 12)] + [self._tela(self.nos[j])]
            for a, b in zip(pts, pts[1:]):
                dx, dy = b.x() - a.x(), b.y() - a.y()
                t = max(0.0, min(1.0, ((pos.x() - a.x()) * dx + (pos.y() - a.y()) * dy) / (dx * dx + dy * dy or 1)))
                if math.hypot(a.x() + dx * t - pos.x(), a.y() + dy * t - pos.y()) < 8:
                    self.inserir(i, self._mundo(a + (b - a) * t))
                    return

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remover()
        else:
            super().keyPressEvent(e)

    def leaveEvent(self, _e):
        self.setCursor(Qt.ArrowCursor)

    # ---- operações ---------------------------------------------------------------
    def por(self, nos, fechado):
        self.nos = [[float(n[0]), float(n[1]), float(n[2]) if len(n) > 2 else 0.0] for n in nos]
        self.fechado, self.no = bool(fechado), min(self.no, len(self.nos) - 1)
        self.update()

    def escolher(self, i):
        self.no = i
        self.update()
        self.escolheu.emit()

    def inserir(self, i=None, p=None):
        """Nó novo no trecho ``i`` (o do nó escolhido, se não disser), no meio dele se não vier ``p``."""
        i = min(self.no, len(self.trechos()) - 1) if i is None else i
        r, h = p or R.meio_do_trecho(self.nos[i], self.nos[(i + 1) % len(self.nos)])
        metade = math.tan(math.atan(self.nos[i][2]) / 2)    # as duas metades do arco têm metade do ângulo
        self.nos[i][2] = metade
        self.nos.insert(i + 1, [max(round(r, 4), 0.0), round(h, 4), metade])
        self.escolher(i + 1)
        self.mudou.emit()

    def remover(self):
        if len(self.nos) > (3 if self.fechado else 2):
            self.nos.pop(self.no)
            self.escolher(max(self.no - 1, 0))
            self.mudou.emit()

    def continuar(self):
        """Mais um trecho depois do último nó, na mesma direção."""
        a, b = self.nos[-2], self.nos[-1]
        self.nos[-1][2] = 0.0
        self.nos.append([max(round(b[0] + (b[0] - a[0]) / 2, 4), 0.0), round(b[1] + (b[1] - a[1]) / 2, 4), 0.0])
        self.escolher(len(self.nos) - 1)
        self.mudou.emit()

    def virar(self):
        """De cabeça para baixo, na mesma faixa de altura."""
        hs = [n[1] for n in self.nos]
        soma = max(hs) + min(hs)
        self.nos = [[r, soma - h, -b] for r, h, b in self.nos]
        self._emitir()

    def espelhar(self):
        """Troca o lado de dentro e o de fora, sem sair da faixa de raios."""
        rs = [n[0] for n in self.nos]
        soma = max(rs) + min(rs)
        self.nos = [[soma - r, h, -b] for r, h, b in self.nos]
        self._emitir()

    def girar(self, graus=90.0):
        """Gira o perfil no próprio plano, em torno do centro dele; se passar do eixo, encosta nele."""
        rs, hs = [n[0] for n in self.nos], [n[1] for n in self.nos]
        cr, ch = (max(rs) + min(rs)) / 2, (max(hs) + min(hs)) / 2
        c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
        self.nos = [[cr + (r - cr) * c - (h - ch) * s, ch + (r - cr) * s + (h - ch) * c, b] for r, h, b in self.nos]
        falta = max(0.0, -min(n[0] for n in self.nos))
        piso = min(n[1] for n in self.nos) - min(hs)
        self.nos = [[round(r + falta, 6), round(h - piso, 6), b] for r, h, b in self.nos]
        self._emitir()

    def _emitir(self):
        self.update()
        self.escolheu.emit()
        self.mudou.emit()


def _metros(v):
    return QLocale(QLocale.Portuguese, QLocale.Brazil).toString(float(v), "f", 3).rstrip("0").rstrip(",") + " m"


def _numero(valor=0.0, minimo=-1000.0, maximo=1000.0, passo=0.05, casas=3, sufixo=" m"):
    w = QDoubleSpinBox()
    w.setLocale(QLocale(QLocale.Portuguese, QLocale.Brazil))
    w.setDecimals(casas)
    w.setRange(minimo, maximo)
    w.setSingleStep(passo)
    w.setSuffix(sufixo)
    w.setValue(valor)
    w.setKeyboardTracking(False)
    return w


#: limites e unidade dos campos numéricos
_LIMITES = {"angulo_giro": (0.1, 36000, 15, 2, " °"), "inicio": (-360, 360, 15, 2, " °"), "subida": (-100, 100, 0.05, 3, " m"),
            "escala_final": (0.01, 20, 0.1, 3, " ×"), "espessura_casca": (0.001, 100, 0.01, 3, " m"),
            "fundo_gomo": (0, 0.9, 0.02, 3, ""), "inclinacao_eixo": (0, 180, 5, 2, " °"), "angulo": (-360, 360, 5, 2, " °")}


class JanelaRevolver(QDialog):
    """Flutua sobre o programa; sem elemento escolhido prepara o próximo, com ele edita ao vivo."""

    def __init__(self, casca):
        super().__init__(casca.janela, Qt.Tool)
        self.casca = casca
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("janela_revolver")
        self.d = _dados(**{**E.COMUNS, **copy.deepcopy(casca.parametros["revolucao"])})
        self.alvos, self.mudados, self._ultimo, self._carregando, self.erro = [], set(), None, False, ""
        self.widgets, self.leitores, self.desenhos = {}, {}, {}
        self.relogio = QTimer(self)
        self.relogio.setSingleShot(True)
        self.relogio.setInterval(300)
        self.relogio.timeout.connect(self.aplicar)
        fora = QVBoxLayout(self)
        fora.addLayout(self._linha_de_modos())
        meio = QHBoxLayout()
        meio.addWidget(self._lado_do_perfil())
        direita = QVBoxLayout()
        self.previa = Previa3D()
        direita.addWidget(self.previa, 2)
        self.paginas = QTabWidget()
        for titulo, chaves in PAGINAS.items():
            self.paginas.addTab(self._pagina(chaves), titulo)
        direita.addWidget(self.paginas, 3)
        meio.addLayout(direita, 1)
        fora.addLayout(meio, 1)
        self.estado = QLabel()
        self.estado.setWordWrap(True)
        self.estado.setMinimumHeight(34)
        fora.addWidget(self.estado)
        fora.addLayout(self._linha_de_botoes())
        self.resize(940, 800)
        self.carregar(self.d)

    # ---- montagem --------------------------------------------------------------
    def _linha_de_modos(self):
        linha = QHBoxLayout()
        self.modos = QButtonGroup(self)
        for chave, (rotulo, dica) in MODOS.items():
            b = QToolButton()
            b.setText(rotulo)
            b.setToolTip(dica)
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIcon(QIcon(ilustrar(chave, w=72, h=48)))
            b.setIconSize(QSize(72, 48))
            b.setMinimumWidth(104)
            b.setProperty("modo", chave)
            self.modos.addButton(b)
            linha.addWidget(b)
            b.clicked.connect(lambda _=False, m=chave: self.casca.revolver(m))
        self.modos.buttons()[0].setChecked(True)
        grade = QGridLayout()
        self.plano, self.eixo = QComboBox(), QComboBox()
        self.plano.addItems(PLANOS)
        self.eixo.addItems(EIXOS)
        self.em_pe = QCheckBox("Levantar: pôr o eixo em pé")
        self.em_pe.setToolTip("O perfil desenhado deitado na planta gira em torno de um eixo vertical")
        grade.addWidget(QLabel("Plano do desenho:"), 0, 0)
        grade.addWidget(self.plano, 0, 1)
        grade.addWidget(QLabel("Eixo:"), 1, 0)
        grade.addWidget(self.eixo, 1, 1)
        grade.addWidget(self.em_pe, 2, 0, 1, 2)
        linha.addLayout(grade)
        linha.addStretch(1)
        for w in (self.plano, self.eixo):
            w.currentIndexChanged.connect(lambda *_: self.casca.revolver(self.modo()) if self._ferramenta() else None)
        return linha

    def _lado_do_perfil(self):
        caixa = QGroupBox("Perfil")
        caixa.setMaximumWidth(400)
        v = QVBoxLayout(caixa)
        self.galeria = QListWidget()
        self.galeria.setViewMode(QListWidget.IconMode)
        self.galeria.setIconSize(QSize(60, 46))
        self.galeria.setGridSize(QSize(88, 68))
        self.galeria.setResizeMode(QListWidget.Adjust)
        self.galeria.setMovement(QListWidget.Static)
        self.galeria.setMinimumHeight(76)                  # em tela baixa cabe uma fila
        self.galeria.setMaximumHeight(150)
        for nome in R.MODELOS:
            item = QListWidgetItem(QIcon(ilustrar(nome, w=60, h=46)), nome)
            item.setSizeHint(QSize(86, 66))
            self.galeria.addItem(item)
        self.galeria.itemClicked.connect(lambda i: self.usar_modelo(i.text()))
        v.addWidget(self.galeria)
        self.editor = EditorPerfil()
        self.editor.mudou.connect(self._perfil_mudou)
        self.editor.escolheu.connect(self._mostrar_no)
        v.addWidget(self.editor, 1)
        g = QGridLayout()
        self.raio, self.altura, self.afastado = _numero(0.5, 0.001), _numero(1.0, 0.0), _numero(0.0, 0.0)
        self.no_r, self.no_h, self.no_c = _numero(0, 0.0), _numero(), _numero(0, -270, 270, 5, 1, " °")
        self.no_c.setToolTip("Ângulo do arco até o próximo nó: 0 = reto, 90 = um quarto de círculo, 180 = meio círculo")
        for i, (rot, w) in enumerate((("Raio maior:", self.raio), ("Altura:", self.altura), ("Distância do eixo:", self.afastado))):
            g.addWidget(QLabel(rot), i, 0)
            g.addWidget(w, i, 1)
        for i, (rot, w) in enumerate((("Nó: raio", self.no_r), ("Nó: altura", self.no_h), ("Curva do trecho", self.no_c))):
            g.addWidget(QLabel(rot), i, 2)
            g.addWidget(w, i, 3)
        self.raio.valueChanged.connect(lambda x: self._medir("raio", x))
        self.altura.valueChanged.connect(lambda x: self._medir("altura", x))
        self.afastado.valueChanged.connect(lambda x: self._medir("afastado", x))
        for w in (self.no_r, self.no_h, self.no_c):
            w.valueChanged.connect(self._no_digitado)
        v.addLayout(g)
        botoes = QGridLayout()
        self.contorno = QCheckBox("Contorno fechado")
        self.contorno.setToolTip("O último nó se liga ao primeiro, e só essa região gira (anéis, muros curvos, tubos)")
        self.contorno.toggled.connect(self._fechar)
        ed = self.editor
        for i, (rot, dica, fn) in enumerate((
                ("+ Nó", "Cria um nó no meio do trecho depois do nó escolhido", lambda: ed.inserir()),
                ("− Nó", "Apaga o nó escolhido (Delete)", ed.remover),
                ("Continuar", "Mais um trecho no fim do perfil", ed.continuar),
                ("Virar", "De cabeça para baixo", ed.virar), ("Espelhar", "Troca dentro e fora", ed.espelhar),
                ("Girar 90°", "Gira o perfil no próprio plano", lambda: ed.girar(90.0)))):
            b = QPushButton(rot)
            b.setAutoDefault(False)
            b.setToolTip(dica)
            b.clicked.connect(lambda _=False, f=fn: f())
            botoes.addWidget(b, i // 3, i % 3)
        botoes.addWidget(self.contorno, 2, 0, 1, 2)
        v.addLayout(botoes)
        return caixa

    def _pagina(self, chaves):
        pagina = QWidget()
        g = QGridLayout(pagina)
        g.setColumnStretch(2, 1)
        for i, chave in enumerate(chaves):
            desenho = QLabel()
            desenho.setFixedSize(84, 60)
            desenho.setToolTip(AJUDA.get(chave, ""))
            padrao = {**E.COMUNS, **R.TIPO[3]}.get(chave, 0.0)
            if chave in _LIMITES or isinstance(padrao, float):
                a, b, passo, casas, suf = _LIMITES.get(chave, (-100000, 100000, 0.05, 3, " m"))
                w = _numero(padrao, a, b, passo, casas, suf)
                ler, sinal = w.value, w.valueChanged
            else:
                w, ler, sinal = campo(chave, padrao, padrao, "revolucao")
                if isinstance(w, QSpinBox):
                    w.setKeyboardTracking(False)
            w.setMinimumWidth(150)
            nome = {"camada": "Camada", "angulo": "Direção do eixo (ou giro na planta)"}.get(chave, ROTULOS[chave])
            rotulo = QLabel(f"<b>{nome}</b><br><span style='color:#78909c'>{AJUDA.get(chave, '')}</span>")
            rotulo.setWordWrap(True)
            g.addWidget(desenho, i, 0)
            g.addWidget(rotulo, i, 1, 1, 1)
            g.addWidget(w, i, 2)
            self.widgets[chave], self.leitores[chave], self.desenhos[chave] = w, ler, desenho
            sinal.connect(lambda *_, k=chave: self._mudou(k))
        g.setColumnStretch(1, 3)
        g.setRowStretch(len(chaves), 1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QScrollArea.NoFrame)
        rolagem.setWidget(pagina)
        return rolagem

    def _linha_de_botoes(self):
        linha = QHBoxLayout()
        self.ao_vivo = QCheckBox("Aplicar ao vivo")
        self.ao_vivo.setChecked(True)
        self.ao_vivo.setToolTip("Cada mudança vai direto para o elemento selecionado, num passo só de desfazer")
        self.botao = QPushButton("Aplicar")
        self.botao.clicked.connect(lambda _=False: self.aplicar())
        novo = QPushButton("Novo")
        novo.setToolTip("Solta o elemento selecionado e prepara outro com as mesmas medidas")
        novo.clicked.connect(lambda _=False: self.novo())
        padrao = QPushButton("Voltar ao padrão")
        padrao.clicked.connect(lambda _=False: self.voltar_ao_padrao())
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(lambda _=False: self.reject())
        for w in (self.ao_vivo, padrao):
            linha.addWidget(w)
        linha.addStretch(1)
        for w in (novo, self.botao, fechar):
            w.setAutoDefault(False)
            linha.addWidget(w)
        return linha

    # ---- valores -----------------------------------------------------------------
    def carregar(self, d):
        """Os campos recebem os dados ``d``, sem contar como mudança."""
        self._carregando = True
        self.d = {**copy.deepcopy({**E.COMUNS, **R.TIPO[3]}), **copy.deepcopy(d)}
        self.d.setdefault("ponto", [0.0, 0.0])
        self.d.setdefault("z", 0.0)
        for chave, w in self.widgets.items():
            valor = self.d["ponto"][chave == "y"] if chave in ("x", "y") else self.d[chave]
            if isinstance(w, QComboBox):
                if chave == "mat_corpo":                    # materiais criados depois que a janela abriu
                    for nome in (*AC.nomes(AC.do_projeto()), *([valor] if valor else [])):
                        if w.findData(nome) < 0:
                            w.addItem(nome, nome)
                w.setCurrentIndex(max(w.findData(valor), 0))
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(valor))
            elif isinstance(w, QLineEdit):
                w.setText(str(valor or ""))
            else:
                w.setValue(valor)
            self._ilustrar(chave)
        self.editor.por(self.d["perfil"], self.d["perfil_fechado"])
        self._carregando = False
        self._mostrar_perfil()
        self.mostrar_estado()

    def _ilustrar(self, chave):
        valor = self.leitores[chave]()
        if chave == "mat_corpo":                            # o desenho mostra a cor do material
            valor = (AC.ficha(self.casca.cena, valor) or {}).get("cor") if valor else ""
        self.desenhos[chave].setPixmap(ilustrar(chave, valor))

    def _mudou(self, chave):
        if self._carregando:
            return
        valor = self.leitores[chave]()
        if chave in ("x", "y"):
            self.d["ponto"] = [self.widgets["x"].value(), self.widgets["y"].value()]
        else:
            self.d[chave] = valor
        self.mudados.add("ponto" if chave in ("x", "y") else chave)
        self._ilustrar(chave)
        self._agendar()

    def _perfil_mudou(self):
        self.d["perfil"], self.d["perfil_fechado"] = copy.deepcopy(self.editor.nos), self.editor.fechado
        self.mudados |= {"perfil", "perfil_fechado"}
        self._mostrar_perfil()
        self._agendar()

    def _agendar(self):
        self.mostrar_estado()
        if self.alvos and self.ao_vivo.isChecked() and not self.erro:
            self.relogio.start()
        else:
            self.relogio.stop()

    def mostrar_estado(self):
        """Prévia, medidas e o que cada campo pode fazer agora."""
        d = self.d
        try:
            volume, superficie, diametro, altura = R.medidas(d)
            self.erro = ""
        except ValueError as erro:
            self.erro = str(erro)[:1].upper() + str(erro)[1:] + "."
        self.previa.mostrar(d, self.erro)
        casca, volta = d["corpo_rev"] == "casca", abs(d["angulo_giro"] - 360) < 1e-6 and not d["subida"]
        tampado = d["corpo_rev"] == "sólido" and not d["perfil_fechado"]
        for chave, serve in (("espessura_casca", casca), ("lado_casca", casca), ("tampa_base", tampado), ("tampa_topo", tampado),
                             ("tampa_inicio", d["corpo_rev"] != "superfície" and (not volta or d["escala_final"] != 1)),
                             ("tampa_fim", d["corpo_rev"] != "superfície" and (not volta or d["escala_final"] != 1)),
                             ("fundo_gomo", d["gomos"] > 0), ("x", bool(self.alvos)), ("y", bool(self.alvos))):
            self.widgets[chave].setEnabled(serve)
        if self.erro:
            texto = self.erro
        else:
            texto = (f"Diâmetro {_metros(diametro)}, altura {_metros(altura)}, superfície {_n(superficie)} m²"
                     + (f", volume {_n(volume, 4)} m³" if _tampado(d) else ""))
        dica = f"Editando {len(self.alvos)} elemento(s). " if self.alvos else ""
        f = self._ferramenta()
        if f is not None and not self.alvos:
            dica = f.dica() + " "
        self.estado.setText(dica + texto)
        self.estado.setStyleSheet("color: #c62828;" if self.erro else "")
        self.botao.setEnabled(bool(self.alvos) and not self.erro)
        self.setWindowTitle("Revolver: " + ("editar" if self.alvos else "novo elemento"))

    def _mostrar_perfil(self):
        """Raio, altura e afastamento medidos do perfil; o nó escolhido."""
        antes, self._carregando = self._carregando, True
        rs, hs = self._extremos()
        for w, x in ((self.raio, rs[1]), (self.altura, hs[1] - hs[0]), (self.afastado, rs[0])):
            w.setValue(x)
        self.contorno.setChecked(self.editor.fechado)
        self._carregando = antes
        self._mostrar_no()

    def _extremos(self):
        try:
            pts = R.linha(self.editor.nos, self.editor.fechado)
        except ValueError:
            pts = [tuple(n[:2]) for n in self.editor.nos]
        return ((min(p[0] for p in pts), max(p[0] for p in pts)), (min(p[1] for p in pts), max(p[1] for p in pts)))

    def _mostrar_no(self):
        antes, self._carregando = self._carregando, True
        r, h, b = self.editor.nos[self.editor.no]
        self.no_r.setValue(r)
        self.no_h.setValue(h)
        self.no_c.setValue(math.degrees(4 * math.atan(b)))
        self.no_c.setEnabled(self.editor.fechado or self.editor.no < len(self.editor.nos) - 1)
        self._carregando = antes

    def _no_digitado(self, *_):
        if not self._carregando:
            self.editor.nos[self.editor.no] = [self.no_r.value(), self.no_h.value(),
                                               math.tan(math.radians(self.no_c.value()) / 4)]
            self.editor.update()
            self._perfil_mudou()

    def _medir(self, qual, x):
        """Raio maior e altura esticam o perfil; a distância do eixo empurra o perfil inteiro."""
        if self._carregando:
            return
        (r0, r1), (h0, h1) = self._extremos()
        nos = self.editor.nos
        if qual == "afastado":
            nos = [[max(r + x - r0, 0.0), h, b] for r, h, b in nos]
        elif qual == "raio":
            k = x / r1
            nos = [[r * k, h, b] for r, h, b in nos]
        else:
            k = x / (h1 - h0) if h1 - h0 > 1e-6 else 1.0
            nos = [[r, h0 + (h - h0) * k, b] for r, h, b in nos]
        self.editor.nos = nos
        self.editor.update()
        self._perfil_mudou()

    def _fechar(self, sim):
        if self._carregando:
            return
        if sim and len(self.editor.nos) < 3 and not any(abs(n[2]) > 1e-6 for n in self.editor.nos):
            self.editor.inserir()
        self.editor.fechado = sim
        self.editor.update()
        self._perfil_mudou()

    def usar_modelo(self, nome):
        """Perfil pronto: o perfil e os parâmetros que o caracterizam; o resto do giro volta ao padrão."""
        nos, fechado, proprios = R.MODELOS[nome]
        novos = {**{k: R.TIPO[3][k] for k in ("angulo_giro", "subida", "escala_final", "corpo_rev", "gomos", "segmentos", "classe_rev")},
                 "perfil": nos, "perfil_fechado": fechado, **proprios}
        self.mudados |= set(novos)
        self.carregar({**self.d, **copy.deepcopy(novos)})
        self._agendar()

    def voltar_ao_padrao(self):
        novos = copy.deepcopy(R.TIPO[3])
        for k in ("inicio", "angulo", "inclinacao_eixo", "elevacao") if self.alvos else ():
            novos.pop(k)                                    # o elemento não sai do lugar
        self.mudados |= set(novos)
        self.carregar({**self.d, **novos})
        self._agendar()

    def parametros(self):
        """O que o próximo elemento recebe (sem posição)."""
        return {k: copy.deepcopy(v) for k, v in self.d.items() if k in R.TIPO[3] or k in E.COMUNS}

    # ---- elemento ------------------------------------------------------------------
    def mostrar(self, grupos):
        """Abre para editar ``grupos``; chamada a cada nova seleção."""
        ids = [E.dados(g)["id"] for g in grupos]
        if ids == self.alvos and self.isVisible():
            return
        self.relogio.stop()
        self.alvos, self.mudados, self._ultimo = ids, set(), None
        self.carregar(E.dados(grupos[0]))
        self.abrir()

    def abrir(self):
        if self.isVisible():
            return
        vp = self.casca.janela.viewport
        canto, tela = vp.mapToGlobal(vp.rect().topRight()), vp.screen().availableGeometry()
        self.resize(self.width(), min(self.height(), tela.height() - 60))
        self.move(max(canto.x() - self.width() - 20, tela.left()),
                  max(tela.top() + 30, min(canto.y() + 10, tela.bottom() - self.height() - 10)))
        self.show()

    def novo(self):
        """Solta o elemento e deixa a ferramenta pronta com as mesmas medidas."""
        self.soltar()
        self.casca.cena.selection.clear()
        self.casca.revolver(self.modo())

    def soltar(self):
        if self.relogio.isActive():
            self.relogio.stop()
            self.aplicar()
        self.alvos, self.mudados, self._ultimo = [], set(), None

    def aplicar(self):
        """Leva as mudanças aos elementos; mudanças seguidas refazem o mesmo passo do histórico."""
        self.relogio.stop()
        if self.erro or not (self.alvos and self.mudados):
            return
        cena, h = self.casca.cena, self.casca.historia
        if self._ultimo is not None and h.undo_stack and h.undo_stack[-1] is self._ultimo:
            h.undo()
        grupos = [g for g in (E.por_id(cena, i) for i in self.alvos) if g is not None]
        mudancas = {k: copy.deepcopy(self.d[k]) for k in self.mudados if k != "ponto" or len(grupos) == 1}
        novos, falha = [], ""
        antes = len(h.undo_stack)
        with E.um_passo(h):
            for g in grupos:
                try:
                    novos.append(E.editar(cena, h, g, **mudancas))
                except ValueError as erro:
                    novos.append(g)
                    falha = str(erro)
        self._ultimo = h.undo_stack[-1] if len(h.undo_stack) > antes else None
        cena.selection.clear()
        for g in novos:
            cena.selection.add(g)
        cena.version += 1
        self.casca._visto = None
        self.casca.janela.viewport.update()
        self.casca.atualizar()
        if falha:
            self.estado.setText(falha[:1].upper() + falha[1:] + ".")
            self.estado.setStyleSheet("color: #c62828;")

    # ---- ferramenta ------------------------------------------------------------------
    def marcar_modo(self, modo):
        next(b for b in self.modos.buttons() if b.property("modo") == modo).setChecked(True)

    def modo(self):
        return self.modos.checkedButton().property("modo")

    def _ferramenta(self):
        f = self.casca.janela.viewport.active_tool
        return f if isinstance(f, FerramentaRevolver) else None

    def reject(self):
        """Fechar ou Esc: sai da ferramenta; o elemento fica como está."""
        self.soltar()
        self.casca.parametros["revolucao"].update(self.parametros())
        super().reject()
        if self._ferramenta():
            self.casca.janela.viewport.set_active_tool(None)


def _n(v, casas=2):
    return QLocale(QLocale.Portuguese, QLocale.Brazil).toString(float(v), "f", casas)


class FerramentaRevolver(Tool):
    """Põe o sólido de revolução no modelo: pronto, por centro e raio, desenhado ou das linhas selecionadas."""

    name = "Revolver"
    uses_snap = True
    vcb_label = "Comprimento"
    wireframe_color = (0.08, 0.40, 0.75, 1.0)

    def __init__(self, casca, modo):
        self.casca, self.modo = casca, modo
        self.pontos, self.perfil, self.fechado, self.cursor, self.normal, self.erro = [], None, False, None, None, ""

    @property
    def janela(self):
        return self.casca.janela_revolver

    # ---- vida --------------------------------------------------------------------------
    def on_activate(self, viewport) -> None:
        self._limpar()
        if self.modo == "linhas":
            self._pegar_linhas()
        self.casca.cena.selection.clear()
        self.janela.mostrar_estado()
        viewport.flash_status("Revolver: " + self.dica(), 8000)

    def on_deactivate(self, viewport) -> None:
        self._limpar()

    def _limpar(self):
        self.pontos, self.perfil, self.fechado, self.normal, self.erro = [], None, False, None, ""

    def on_cancel(self, viewport) -> None:
        if self.pontos or self.perfil:
            self._limpar()
            self.janela.mostrar_estado()
            viewport.update()
        else:
            self.janela.reject()

    def on_back(self, viewport) -> bool:
        if self.pontos:
            self.pontos.pop()
        elif self.perfil and self.modo == "desenhar":
            self.pontos, self.perfil, self.fechado = self.perfil, None, False
        else:
            return False
        self.janela.mostrar_estado()
        return True

    def dica(self):
        if self.erro:
            return self.erro[:1].upper() + self.erro[1:] + "."
        if self.modo in ("desenhar", "linhas") and self.perfil:
            if self._eixo().startswith("dois"):
                return "Clique o começo do eixo." if not self.pontos else "Clique o fim do eixo."
            return "Clique um ponto do eixo."
        if self.modo == "raio" and self.pontos:
            return "Clique o raio, ou digite o valor."
        return MODOS[self.modo][1]

    def status_clause(self) -> str:
        return self.dica()

    # ---- plano ---------------------------------------------------------------------------
    @property
    def start_point(self):
        return self.pontos[-1] if self.pontos else None

    @start_point.setter
    def start_point(self, _valor):
        """A vista solta o começo ao trocar de contexto; aqui ele sai dos pontos clicados."""

    def _base(self):
        return (self.perfil or self.pontos or [None])[0]

    def drag_plane(self, viewport):
        base = self._base()
        if base is None or self.modo in ("pronto",):
            return None
        return base, self.normal or V(0, 0, 1)

    def _escolher_plano(self, ctx):
        """A normal do plano do desenho, no 1º clique."""
        qual, vista = self.janela.plano.currentText(), ctx.viewport._sight_line().normalized()
        if qual == PLANOS[1] or qual == PLANOS[0] and abs(vista.z()) > 0.9:
            return V(0, 0, 1)
        if qual == PLANOS[2]:
            return V(0, 1, 0)
        if qual == PLANOS[3]:
            return V(1, 0, 0)
        if qual == PLANOS[4] and ctx.screen is not None:
            face, lugar = ctx.viewport.pick_face_inference(ctx.screen.x(), ctx.screen.y())
            if face is None:
                return V(0, 0, 1)
            m = getattr(lugar, "xform", None)
            pts = [m.map(p) if m is not None else V(p) for p in face.vertices]
            n = V()
            for a, b in zip(pts, pts[1:] + pts[:1]):
                n += V.crossProduct(a, b)
            return n.normalized() if n.length() > 1e-9 else V(0, 0, 1)
        return V(1, 0, 0) if abs(vista.x()) > abs(vista.y()) else V(0, 1, 0)

    def _no_plano(self, p):
        base = self._base()
        if base is None or self.normal is None:
            return V(p)
        return p - self.normal * V.dotProduct(p - base, self.normal)

    # ---- perfil pelas linhas -----------------------------------------------------------------
    def _pegar_linhas(self):
        cena = self.casca.cena
        faces = [f for f in cena.selection if isinstance(f, Face)]
        arestas = [e for e in cena.selection if isinstance(e, Edge)]
        try:
            if len(faces) == 1:
                pts, self.fechado = [V(p) for p in faces[0].vertices], True
            elif arestas:
                pts = caminho_das_linhas(arestas)
                self.fechado = len(pts) > 3 and (pts[0] - pts[-1]).length() < 1e-3
                pts = pts[:-1] if self.fechado else pts
            else:
                raise ValueError("selecione antes as linhas ou uma face com a Seta e clique de novo em «Usar linhas»")
        except ValueError as erro:
            self.erro = str(erro)
            return
        self.perfil, self.normal = pts, self._normal_de(pts)
        if self._eixo() == EIXOS[4]:
            self._concluir(pts[0], pts[-1])

    def _normal_de(self, pts):
        n = V()
        for a, b in zip(pts, pts[1:] + pts[:1]):
            n += V.crossProduct(a - pts[0], b - pts[0])
        if n.length() > 1e-9:
            return n.normalized()
        # uma linha só: o plano em pé que passa por ela (ou o de frente para X, se ela é vertical)
        d = pts[-1] - pts[0]
        n = V.crossProduct(d, V(0, 0, 1))
        return n.normalized() if n.length() > 1e-9 else V(0, 1, 0)

    def _eixo(self):
        return self.janela.eixo.currentText()

    # ---- cliques -------------------------------------------------------------------------------
    def on_hover(self, ctx: ToolContext) -> None:
        self.cursor = self._no_plano(ctx.world)
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        self._clicar(ctx.viewport, V(ctx.world), ctx)

    def on_double_click(self, ctx: ToolContext) -> None:
        if self.modo == "desenhar" and self.perfil is None:
            self.terminar_perfil()

    def on_triple_click(self, ctx: ToolContext) -> None:
        pass

    def on_key(self, viewport, key, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.modo == "desenhar" and self.perfil is None \
                and self.pontos and not getattr(viewport, "_value_buffer", ""):
            self.terminar_perfil()
            return True
        return False

    def on_value(self, viewport, value) -> bool:
        if not self.pontos or value <= 0:
            return False
        a = self.pontos[-1]
        d = (self.cursor or a + V(1, 0, 0)) - a
        if d.length() < 1e-6:
            d = V(1, 0, 0)
        self._clicar(viewport, a + d.normalized() * value)
        return True

    def _clicar(self, viewport, p, ctx=None):
        self.erro = ""
        if self.modo == "pronto":
            self._criar({"ponto": [p.x(), p.y()], "z": p.z()})
        elif self.modo == "raio":
            if not self.pontos:
                self.pontos, self.normal = [p], V(0, 0, 1)
            else:
                self._com_raio(self._no_plano(p))
        elif self.perfil is None:
            if self.modo == "linhas":
                self._pegar_linhas()
            elif not self.pontos:
                self.normal = self._escolher_plano(ctx) if ctx is not None else V(0, 0, 1)
                self.pontos = [p]
            else:
                p = self._no_plano(p)
                if len(self.pontos) > 2 and (p - self.pontos[0]).length() < 0.02:
                    self.terminar_perfil(True)
                elif (p - self.pontos[-1]).length() > 1e-4:
                    self.pontos.append(p)
        else:
            p, eixo = self._no_plano(p), self._eixo()
            if eixo == EIXOS[0] and not self.pontos:
                self.pontos = [p]
            else:
                a = self.pontos[0] if self.pontos else p
                self._concluir(a, p if self.pontos else p + {EIXOS[1]: V(0, 0, 1), EIXOS[2]: V(1, 0, 0)}.get(eixo, V(0, 1, 0)))
        self.janela.mostrar_estado()
        viewport.update()

    def terminar_perfil(self, fechado=False):
        if len(self.pontos) < (3 if fechado else 2):
            self.erro = "o perfil precisa de pelo menos dois pontos"
        else:
            self.perfil, self.fechado, self.pontos = self.pontos, fechado, []
            if self._eixo() == EIXOS[4]:
                self._concluir(self.perfil[0], self.perfil[-1])
        self.janela.mostrar_estado()
        self.casca.janela.viewport.update()

    # ---- criação ----------------------------------------------------------------------------------
    def _com_raio(self, p):
        c = self.pontos[0]
        r = (p - c).length()
        if r < 1e-3:
            self.erro = "o raio precisa ser maior que zero"
            return
        d = self.janela.parametros()
        k = r / max(q[0] for q in R.linha(d["perfil"], d["perfil_fechado"], d["facetas_arco"]))
        # o raio clicado aumenta o perfil por igual, e o giro começa na direção do clique
        nos = [[a * k, h * k, b] for a, h, b in d["perfil"]]
        extra = {"espessura_casca": d["espessura_casca"] * k, "subida": d["subida"] * k}
        self._criar({"ponto": [c.x(), c.y()], "z": c.z(), "perfil": nos, **extra,
                     "inicio": math.degrees(math.atan2(p.y() - c.y(), p.x() - c.x()))})

    def _concluir(self, a, b):
        """O eixo está marcado: cria o elemento; o que não servir fica escrito na janela e pede outro eixo."""
        try:
            novo = R.do_desenho(self.perfil, a, b, self.fechado, self.janela.em_pe.isChecked())
        except ValueError as erro:
            self.erro, self.pontos = str(erro), []
            return
        self._criar(novo)

    def _criar(self, posicao):
        d = {**self.janela.parametros(), **posicao}
        if self.modo in ("pronto", "raio"):
            d["elevacao"] = self.janela.d["elevacao"]
        cena = self.casca.cena
        try:
            R.faces(d)
            g = E.criar(cena, self.casca.historia, "revolucao", **d)
        except ValueError as erro:
            self.erro, self.pontos = str(erro), []
            return
        self._limpar()
        self.casca.parametros["revolucao"].update(self.janela.parametros())
        self.janela.mostrar([g])
        cena.selection.clear()
        cena.selection.add(g)
        self.casca._visto = None
        self.casca.atualizar()

    # ---- prévia na vista ------------------------------------------------------------------------------
    def rubber_band_lines(self):
        if self.cursor is None:
            return []
        saida, c = [], self.cursor
        if self.modo == "desenhar" and self.perfil is None:
            pts = [*self.pontos, c]
            return list(zip(pts, pts[1:])) if self.pontos else []
        if self.perfil:
            pts = self.perfil + (self.perfil[:1] if self.fechado else [])
            saida = list(zip(pts, pts[1:]))
        d = self.janela.parametros()
        try:
            if self.modo == "pronto":
                d.update(ponto=[c.x(), c.y()], z=c.z())
            elif self.modo == "raio":
                if not self.pontos:
                    return []
                o = self.pontos[0]
                saida.append((o, c))
                k = max((c - o).length(), 1e-3) / max(q[0] for q in R.linha(d["perfil"], d["perfil_fechado"]))
                d.update(ponto=[o.x(), o.y()], z=o.z(), perfil=[[a * k, h * k, b] for a, h, b in d["perfil"]],
                         espessura_casca=d["espessura_casca"] * k, subida=d["subida"] * k,
                         inicio=math.degrees(math.atan2(c.y() - o.y(), c.x() - o.x())))
            elif self.perfil:
                a = self.pontos[0] if self.pontos else c
                b = c if self.pontos else {EIXOS[1]: c + V(0, 0, 1), EIXOS[2]: c + V(1, 0, 0), EIXOS[3]: c + V(0, 1, 0)}.get(self._eixo())
                if b is None:
                    return saida
                saida.append((a, b))
                d.update(R.do_desenho(self.perfil, a, b, self.fechado, self.janela.em_pe.isChecked()))
            else:
                return saida
            d.update(segmentos=12, facetas_arco=2, gomos=0, corpo_rev="superfície")
            for f in R.faces(d)[:1500]:                     # shortcut: prévia grossa e sem espessura; o elemento sai inteiro
                pts = [V(*p) for p in f]
                saida += list(zip(pts, pts[1:]))
        except ValueError:
            pass
        return saida
