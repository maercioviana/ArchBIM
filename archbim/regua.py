# SPDX-License-Identifier: GPL-3.0-or-later
"""Réguas graduadas nas bordas e linhas guia puxadas delas, como no ArchiCAD.

A régua só faz sentido em vista paralela (planta, elevação e corte): em perspectiva não há escala.
"""
import math

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPen, QVector3D

from core.guide import Guide
from core.history import AddGuideCommand, DeleteGuidesCommand, MoveGuidesCommand
from tools.select import SelectTool

from . import elementos as E

LARGURA = 22
#: código -> (quantas unidades em um metro, rótulo)
UNIDADES = {"m": (1.0, "m"), "cm": (100.0, "cm"), "mm": (1000.0, "mm"),
            "ft": (1 / 0.3048, "pé"), "in": (1 / 0.0254, "pol")}
NOMES = {"m": "Metros", "cm": "Centímetros", "mm": "Milímetros", "ft": "Pés", "in": "Polegadas"}
COR_GUIA = "#e8830c"
#: parado este tempo sobre um ponto, desenhando, nascem guias temporárias por ele
ESPERA_MS = 600


def passo(px_por_unidade, minimo=60.0):
    """O menor passo «redondo» (1, 2 ou 5 vezes potência de 10) com pelo menos ``minimo`` pixels."""
    bruto = minimo / max(px_por_unidade, 1e-12)
    base = 10.0 ** math.floor(math.log10(bruto))
    return next(base * f for f in (1, 2, 5, 10) if base * f >= bruto - base * 1e-9)


def texto(valor, p):
    casas = max(0, -math.floor(math.log10(p) + 1e-9))
    t = f"{valor:.{casas}f}".replace(".", ",")
    return t[1:] if t.startswith("-") and not t.strip("-0,") else t


def serve(camera):
    """Paralela e de frente, de cima ou de baixo."""
    return not camera.perspective and (abs(camera.pitch) < 0.02 or abs(abs(camera.pitch) - math.pi / 2) < 0.02)


class Quadro:
    """A correspondência entre pixels e metros da vista paralela."""

    def __init__(self, vp):
        camera = vp.camera
        self.direita = camera.right_vector().normalized()
        self.cima = QVector3D.crossProduct(self.direita, camera.forward()).normalized()
        self.alvo = QVector3D(camera.target)
        a = vp._world_to_pixel(self.alvo)
        b = vp._world_to_pixel(self.alvo + self.direita)
        self.cx, self.cy = a[0], a[1]
        self.escala = math.hypot(b[0] - a[0], b[1] - a[1])                    # pixels por metro
        self.eixo_h, self.eixo_v = self._eixo(self.direita), self._eixo(self.cima)

    @staticmethod
    def _eixo(v):
        """O eixo do mundo (no sentido positivo) quando a vista está alinhada com ele."""
        for e in (QVector3D(1, 0, 0), QVector3D(0, 1, 0), QVector3D(0, 0, 1)):
            if abs(QVector3D.dotProduct(v, e)) > 0.9999:
                return e
        return v

    def mundo(self, x, y):
        return self.alvo + self.direita * ((x - self.cx) / self.escala) + self.cima * ((self.cy - y) / self.escala)

    def valor_h(self, x):
        return QVector3D.dotProduct(self.mundo(x, self.cy), self.eixo_h)

    def valor_v(self, y):
        return QVector3D.dotProduct(self.mundo(self.cx, y), self.eixo_v)

    def pixel_h(self, valor):
        sinal = QVector3D.dotProduct(self.direita, self.eixo_h)
        return self.cx + (valor - QVector3D.dotProduct(self.alvo, self.eixo_h)) * self.escala * sinal

    def pixel_v(self, valor):
        sinal = QVector3D.dotProduct(self.cima, self.eixo_v)
        return self.cy - (valor - QVector3D.dotProduct(self.alvo, self.eixo_v)) * self.escala * sinal


class Regua(QObject):
    """Desenha as réguas e cuida das guias: puxar, mover, devolver e as temporárias."""

    def __init__(self, casca):
        super().__init__(casca.janela.viewport)
        self.casca = casca
        self.vp = casca.janela.viewport
        s = QSettings()
        self.ativa = str(s.value("archbim/regua", "true")).lower() == "true"
        self.unidade = str(s.value("archbim/regua_unidade", "m"))
        if self.unidade not in UNIDADES:
            self.unidade = "m"
        self.arrasto = None          # {"orient", "guia", "inicio", "ponto", "movido"}
        self.temporarias = []
        self._ferramenta = None
        self.relogio = QTimer(self)
        self.relogio.setSingleShot(True)
        self.relogio.timeout.connect(self.criar_temporarias)
        self.vp.installEventFilter(self)

    def definir(self, ativa=None, unidade=None):
        if ativa is not None:
            self.ativa = bool(ativa)
            QSettings().setValue("archbim/regua", "true" if self.ativa else "false")
        if unidade in UNIDADES:
            self.unidade = unidade
            QSettings().setValue("archbim/regua_unidade", unidade)
        self.vp.update()

    def visivel(self):
        return self.ativa and serve(self.vp.camera)

    # ---- desenho -----------------------------------------------------------
    def margem(self):
        return LARGURA if self.visivel() else 0

    def desenhar(self, g):
        if self.vp.active_tool is not self._ferramenta:      # trocou de ferramenta: as temporárias somem
            self._ferramenta = self.vp.active_tool
            if self.temporarias:
                QTimer.singleShot(0, self.limpar_temporarias)
        g.save()
        self._temporarias_em_laranja(g)
        if serve(self.vp.camera):
            quadro = Quadro(self.vp)
            if self.arrasto and self.arrasto["movido"]:
                self._previa(g, quadro)
            if self.ativa and quadro.escala > 1e-6:
                self._reguas(g, quadro)
        g.restore()

    def _temporarias_em_laranja(self, g):
        for guia in self.temporarias:
            a = self.vp._world_to_pixel(guia.point - guia.direction * 100)
            b = self.vp._world_to_pixel(guia.point + guia.direction * 100)
            if a is not None and b is not None:
                g.setPen(QPen(QColor(COR_GUIA), 1, Qt.DashLine))
                g.drawLine(QPointF(a[0], a[1]), QPointF(b[0], b[1]))

    def _previa(self, g, quadro):
        p = self.arrasto["ponto"]
        g.setPen(QPen(QColor(COR_GUIA), 1.2, Qt.DashLine))
        fator, sufixo = UNIDADES[self.unidade]
        if self.arrasto["orient"] == "h":
            valor = QVector3D.dotProduct(p, quadro.eixo_v)
            y = quadro.pixel_v(valor)
            g.drawLine(QPointF(0, y), QPointF(self.vp.width(), y))
            onde = QPointF(LARGURA + 8, y - 5)
        else:
            valor = QVector3D.dotProduct(p, quadro.eixo_h)
            x = quadro.pixel_h(valor)
            g.drawLine(QPointF(x, 0), QPointF(x, self.vp.height()))
            onde = QPointF(x + 6, LARGURA + 16)
        g.drawText(onde, f"{texto(valor * fator, passo(quadro.escala / fator) / 100)} {sufixo}")

    def _reguas(self, g, quadro):
        w, h = self.vp.width(), self.vp.height()
        fator, sufixo = UNIDADES[self.unidade]
        px_por_unidade = quadro.escala / fator
        maior = passo(px_por_unidade)
        menor = maior / 5 if maior / 5 * px_por_unidade >= 5 else maior
        fundo, tinta = QColor(244, 244, 244, 240), QColor("#444444")
        fonte = g.font()
        fonte.setPointSizeF(7.5)
        g.setFont(fonte)
        g.fillRect(QRectF(0, 0, w, LARGURA), fundo)
        g.fillRect(QRectF(0, 0, LARGURA, h), fundo)
        g.setPen(QPen(tinta, 1))
        g.drawLine(QPointF(0, LARGURA), QPointF(w, LARGURA))
        g.drawLine(QPointF(LARGURA, 0), QPointF(LARGURA, h))
        for vertical in (False, True):
            valor_de, pixel_de = (quadro.valor_v, quadro.pixel_v) if vertical else (quadro.valor_h, quadro.pixel_h)
            limites = sorted(valor_de(v) * fator for v in (LARGURA, h if vertical else w))
            k = math.ceil(limites[0] / menor - 1e-9)
            while k * menor <= limites[1] + 1e-9:
                valor = k * menor
                k += 1
                p = pixel_de(valor / fator)
                grande = abs(valor / maior - round(valor / maior)) < 1e-6
                t = 10 if grande else 5
                if vertical:
                    g.drawLine(QPointF(LARGURA - t, p), QPointF(LARGURA, p))
                else:
                    g.drawLine(QPointF(p, LARGURA - t), QPointF(p, LARGURA))
                if not grande:
                    continue
                if vertical:
                    g.save()
                    g.translate(9, p - 2)
                    g.rotate(-90)
                    g.drawText(QPointF(0, 0), texto(valor, maior))
                    g.restore()
                else:
                    g.drawText(QPointF(p + 3, 10), texto(valor, maior))
        # onde está o cursor
        c = self.vp.mapFromGlobal(QCursor.pos())
        if self.vp.rect().contains(c):
            g.setPen(QPen(QColor(COR_GUIA), 1))
            g.drawLine(QPointF(c.x(), 0), QPointF(c.x(), LARGURA))
            g.drawLine(QPointF(0, c.y()), QPointF(LARGURA, c.y()))
        g.fillRect(QRectF(0, 0, LARGURA, LARGURA), fundo)
        g.setPen(tinta)
        g.drawText(QRectF(0, 0, LARGURA, LARGURA), Qt.AlignCenter, sufixo)

    # ---- guias ---------------------------------------------------------------
    def _ponto(self, x, y, orient):
        """Onde a guia fica: na marca menor da régua, no piso ativo (planta) ou no plano da vista."""
        quadro = Quadro(self.vp)
        fator = UNIDADES[self.unidade][0]
        menor = passo(quadro.escala / fator) / 10 / fator
        p = quadro.mundo(x, y)
        eixo = quadro.eixo_v if orient == "h" else quadro.eixo_h
        valor = QVector3D.dotProduct(p, eixo)
        p += eixo * (round(valor / menor) * menor - valor)
        if abs(self.vp.camera.pitch) > 1.0:                          # planta: no piso do pavimento
            p.setZ(E.pavimento(self.casca.cena)["cota"])
        return p

    def puxar(self, orient, ponto):
        """Guia nova: ``h`` deitada na tela, ``v`` em pé."""
        quadro = Quadro(self.vp)
        guia = Guide(ponto, quadro.direita if orient == "h" else quadro.cima)
        if not self.casca.acao_ver_guias.isChecked():
            self.casca.acao_ver_guias.setChecked(True)
        self.casca.historia.execute(AddGuideCommand(guia))
        self.vp.update()
        return guia

    def _na_regua(self, p):
        return self.visivel() and (p.x() < LARGURA or p.y() < LARGURA)

    def _guia_sob(self, p):
        if not isinstance(self.vp.active_tool, SelectTool) or not serve(self.vp.camera):
            return None
        g = self.vp.pick_guide(p.x(), p.y())
        return g if g is not None and getattr(g, "direction", None) is not None and g not in self.temporarias else None

    def _orientacao(self, guia):
        quadro = Quadro(self.vp)
        if abs(QVector3D.dotProduct(guia.direction, quadro.direita)) > 0.999:
            return "h"
        if abs(QVector3D.dotProduct(guia.direction, quadro.cima)) > 0.999:
            return "v"
        return None                                       # inclinada: fica com as ferramentas da base

    def eventFilter(self, _obj, ev):
        t = ev.type()
        if t == QEvent.MouseMove:
            if self.arrasto is not None:
                p = ev.position()
                a = self.arrasto
                if a["movido"] or (p - a["inicio"]).manhattanLength() > 4:
                    a["movido"] = True
                    a["ponto"] = self._ponto(p.x(), p.y(), a["orient"])
                    self.vp.update()
                return True
            if self.vp.active_tool is not None and not isinstance(self.vp.active_tool, SelectTool) \
                    and not ev.buttons():
                self.relogio.start(ESPERA_MS)
            if self.visivel():
                self.vp.update()
            return False
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and ev.button() == Qt.LeftButton:
            self.relogio.stop()
            p = ev.position()
            if self._na_regua(p):
                orient = "h" if p.y() < LARGURA else "v"
                if p.x() >= LARGURA or p.y() >= LARGURA:
                    self.arrasto = {"orient": orient, "guia": None, "inicio": p, "ponto": None, "movido": False}
                return True
            guia = self._guia_sob(p) if not ev.modifiers() else None
            orient = self._orientacao(guia) if guia is not None else None
            if orient:
                self.arrasto = {"orient": orient, "guia": guia, "inicio": p, "ponto": None, "movido": False}
                return True
            if self.temporarias:                           # o clique aproveita a guia e ela some
                QTimer.singleShot(0, self.limpar_temporarias)
            return False
        if t == QEvent.MouseButtonRelease and self.arrasto is not None and ev.button() == Qt.LeftButton:
            a, self.arrasto = self.arrasto, None
            self._soltar(a, ev.position())
            return True
        if t == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
            self.arrasto = None
            self.relogio.stop()
            self.limpar_temporarias()
        if t == QEvent.Leave:
            self.relogio.stop()
        return False

    def _soltar(self, a, p):
        guia = a["guia"]
        cena = self.casca.cena
        if not a["movido"]:
            if guia is not None:                           # só um clique: seleciona a guia
                cena.selection.clear()
                cena.selection.add(guia)
                cena.version += 1
        elif self._na_regua(p):                            # devolvida à régua
            if guia is not None:
                self.casca.historia.execute(DeleteGuidesCommand([guia]))
        elif guia is None:
            self.puxar(a["orient"], a["ponto"])
        else:
            quadro = Quadro(self.vp)
            eixo = quadro.cima if a["orient"] == "h" else quadro.direita
            delta = eixo * QVector3D.dotProduct(a["ponto"] - guia.point, eixo)
            self.casca.historia.execute(MoveGuidesCommand([guia], delta))
        self.vp.update()

    # ---- temporárias ------------------------------------------------------
    def criar_temporarias(self):
        """Parado sobre um ponto enquanto desenha: guias deitada e em pé por ele."""
        tool = self.vp.active_tool
        snap = self.vp.last_snap
        if tool is None or isinstance(tool, SelectTool) or snap is None \
                or snap.kind not in ("endpoint", "midpoint", "intersection", "center", "guide_point"):
            return
        p = QVector3D(snap.point)
        if any((p - g.point).length() < 1e-4 for g in self.temporarias):
            return
        camera = self.vp.camera
        if serve(camera) and abs(camera.pitch) < 0.02:
            quadro = Quadro(self.vp)
            direcoes = (quadro.direita, quadro.cima)
        else:
            direcoes = (QVector3D(1, 0, 0), QVector3D(0, 1, 0))
        self.limpar_temporarias()
        for d in direcoes:
            guia = Guide(p, d)
            self.casca.cena.guides.append(guia)           # fora do histórico: não é parte do desenho
            self.temporarias.append(guia)
        self.casca.cena.version += 1
        self.vp.update()

    def limpar_temporarias(self):
        if not self.temporarias:
            return
        cena = self.casca.cena
        for g in self.temporarias:
            if g in cena.guides:
                cena.guides.remove(g)
        self.temporarias = []
        cena.version += 1
        self.vp.update()
