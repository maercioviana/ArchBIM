# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas de base e topo dos elementos: mostrar, digitar e arrastar em qualquer vista."""
import math

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QMatrix4x4, QColor, QPen, QVector3D
from PySide6.QtWidgets import QInputDialog

from tools.select import SelectTool

from . import cortes as CT
from . import cotas_mover
from . import elementos as E
from . import elevacoes as EL

#: o parâmetro que sobe e desce o elemento (os demais usam "elevacao"; porta e janela, o peitoril)
_MOVE = {"viga": "topo", "laje": "nivel", "telhado": "base"}
#: nestes, mudar o topo muda a altura; nos outros move o elemento inteiro
_COM_ALTURA = ("parede", "pilar", "escada", "rampa", "objeto", "porta", "janela")


def cotas(g):
    """(base, topo) em relação ao zero do projeto."""
    c = EL.limites(g)
    return c[2], c[5]


def piso(cena, g):
    """A cota do pavimento do elemento; porta e janela seguem a parede."""
    d = E.dados(g)
    if d["tipo"] in E.VAOS:
        g = E.por_id(cena, d["parede"]) or g
        d = E.dados(g)
    return E._matriz(g).map(QVector3D(0, 0, 0)).z() + d.get("z", 0.0)


def parametro(tipo):
    """O parâmetro que sobe e desce o elemento."""
    return "peitoril" if tipo in E.VAOS else _MOVE.get(tipo, "elevacao")


def passos(mudou):
    """As mudanças de um formulário em passos de edição: os parâmetros e depois as cotas ao nível 0."""
    mudou = dict(mudou)
    pedidos = [(q, mudou.pop(k)) for q, k in (("base", "cota_base"), ("topo", "cota_topo")) if k in mudou]
    # porta e janela usam o «lado»; as cotas vêm depois, sobre o elemento já mudado
    return ([mudou] if mudou else []) + [lambda g, q=q, v=v: mudanca(g, q, v) for q, v in pedidos]


def mudanca(g, qual, valor):
    """Os parâmetros que levam a ``qual`` ("base" ou "topo") do elemento à cota ``valor``."""
    d = E.dados(g)
    tipo = d["tipo"]
    base, topo = cotas(g)
    delta = valor - (base if qual == "base" else topo)
    if abs(delta) < 5e-4:
        return {}
    if qual == "topo" and tipo in _COM_ALTURA:
        if d["altura"] + delta <= 0.01:
            raise ValueError("o topo precisa ficar acima da base")
        saida = {"altura": round(d["altura"] + delta, 4)}
        if tipo == "parede" and d.get("forma_topo", "reto") != "reto":     # oitão e inclinado
            saida["altura_pico"] = round(d["altura_pico"] + delta, 4)
        return saida
    chave = parametro(tipo)
    return {chave: round(d.get(chave, 0.0) + delta, 4)}


def texto(cena, g, z):
    """A cota ao zero do projeto e, fora do térreo, também a do pavimento."""
    from . import ambiente as AM
    prefs = AM.ler(cena)
    if prefs["unidades"] == AM.PADRAO["unidades"] and not prefs["referencia"]["cota_zero"]:
        absoluta, relativa = EL.texto_cota, EL.texto_cota          # o padrão do programa
    else:
        absoluta = lambda v: AM.cota_do_projeto(prefs, v)          # noqa: E731  (descontando o zero do projeto)
        relativa = lambda v: AM.comprimento(prefs, v)              # noqa: E731
    chao = piso(cena, g)
    if abs(chao) < 0.005:
        return absoluta(z)
    return f"{absoluta(z)} (pav. {relativa(z - chao)})"


def _selecionados(cena):
    return [g for g in list(cena.selection) if hasattr(g, "ext") and (E.dados(g) or {}).get("tipo", "anotacao") != "anotacao"][:12]


def acima_do_corte(grupo, z_corte):
    """[(a, b)] no mundo: a parte das arestas do elemento que fica acima do corte da planta."""
    m = grupo.xform if grupo.xform is not None else QMatrix4x4()
    trechos = []
    for aresta in grupo.mesh.edges:
        if aresta.soft:
            continue
        a, b = m.map(aresta.v0.position), m.map(aresta.v1.position)
        if max(a.z(), b.z()) <= z_corte + 1e-4:
            continue
        if min(a.z(), b.z()) < z_corte:                 # só o pedaço de cima
            baixo, alto = (a, b) if a.z() < b.z() else (b, a)
            baixo += (alto - baixo) * ((z_corte - baixo.z()) / (alto.z() - baixo.z()))
            a, b = baixo, alto
        if math.hypot(b.x() - a.x(), b.y() - a.y()) > 1e-3:        # aprumada vira um ponto na planta
            trechos.append((a, b))
    return trechos


def tracejar_escadas(painter, vp, cena):
    """Na planta, o que a escada ou a rampa tem acima do plano de corte aparece em linha tracejada."""
    corte = cena.active_section()
    if corte is None or abs(corte.normal.z()) < 0.99:
        return
    painter.save()
    painter.setPen(QPen(QColor(40, 40, 40), 1, Qt.DashLine))
    for g, d in E.todos(cena):
        if d["tipo"] not in ("escada", "rampa") or g.hidden:
            continue
        for a, b in acima_do_corte(g, corte.point.z()):
            p, q = vp._world_to_pixel(a), vp._world_to_pixel(b)
            if p is not None and q is not None:
                painter.drawLine(QPointF(p[0], p[1]), QPointF(q[0], q[1]))
    painter.restore()


def _camada_visivel(cena, nome):
    return next((c.visible for c in cena.layers if c.name == nome), True)


def simbolos_das_luminarias(painter, vp, cena):
    """Na planta e na planta de forro, o símbolo das luminárias do pavimento ativo (a maioria fica acima do corte)."""
    pav = E.pavimento(cena)
    painter.save()
    painter.setPen(QPen(QColor(176, 92, 0), 1.4))
    for g, d in E.todos(cena):
        if d["tipo"] != "luminaria" or g.hidden or not _camada_visivel(cena, g.layer):
            continue
        if not pav["cota"] - 0.5 < d["z"] < pav["cota"] + pav["altura"] - 0.01:
            continue
        for linha in E.N.LU.simbolo_no_mundo(g, d):
            pontos = [vp._world_to_pixel(p) for p in linha]
            if all(p is not None for p in pontos):
                painter.drawPolyline([QPointF(p[0], p[1]) for p in pontos])
    painter.restore()


def desenhar(painter, casca):
    """Níveis, marcadores e as cotas do que está selecionado; guarda onde se pode clicar."""
    vp, cena = casca.janela.viewport, casca.cena
    alvos = EL.desenhar(painter, vp, cena, casca.elevacao_aberta)
    CT.desenhar(painter, vp, cena)
    em_planta = EL._em_planta(vp.camera)
    if em_planta:
        tracejar_escadas(painter, vp, cena)
    if em_planta or (not vp.camera.perspective and abs(vp.camera.pitch + math.pi / 2) < 0.02):
        simbolos_das_luminarias(painter, vp, cena)
    if cotas_mover.desenhar(painter, vp):       # em movimento, a base e o topo ficariam no lugar antigo
        vp._archbim_alvos = alvos
        return
    painter.save()
    for g in _selecionados(cena):
        x0, y0, z0, x1, y1, z1 = EL.limites(g)
        meio = (z0 + z1) / 2
        quinas = [(x, y, vp._world_to_pixel(QVector3D(x, y, meio))) for x in (x0, x1) for y in (y0, y1)]
        quinas = [q for q in quinas if q[2] is not None]
        if not quinas:
            continue
        x, y, _ = max(quinas, key=lambda q: (q[2][0], -q[2][1]))
        if em_planta:                           # no meio do lado direito, longe das bordas da vista
            x, y = x1, (y0 + y1) / 2
        for qual, z in (("base", z0), ("topo", z1)):
            q = vp._world_to_pixel(QVector3D(x, y, z))
            if q is None:
                continue
            px, py = q[0], q[1]
            rotulo = texto(cena, g, z)
            if em_planta:                       # base e topo caem no mesmo ponto: um sobre o outro
                py -= 20 if qual == "topo" else 0
                rotulo = f"{qual} {rotulo}"
            # o rótulo não sai da vista, mesmo com o elemento na borda
            px = min(px, vp.width() - painter.fontMetrics().horizontalAdvance(rotulo) - 34)
            py = min(max(py, 22 + getattr(vp, "_archbim_margem", 0)), vp.height() - 4)
            painter.setPen(QPen(QColor(EL.COR_MARCA), 1))
            painter.drawLine(QPointF(px, py), QPointF(px + 46, py))
            EL._marca_de_nivel(painter, px + 18, py, EL.COR_MARCA)
            caixa = EL._rotulo(painter, px + 26, py - 2, rotulo, EL.COR_MARCA)
            alvos.append((QRectF(caixa).adjusted(-16, -3, 3, 5), qual, g, (x, y, z)))
    arraste = getattr(vp, "_archbim_arraste", None)
    if arraste is not None:
        (x, y), z = arraste
        q = vp._world_to_pixel(QVector3D(x, y, z))
        if q is not None:
            painter.setPen(QPen(QColor(EL.COR_MARCA), 1, Qt.DashLine))
            painter.drawLine(QPointF(8, q[1]), QPointF(vp.width() - 8, q[1]))
            EL._rotulo(painter, q[0] + 26, q[1] - 2, EL.texto_cota(z), EL.COR_MARCA)
    painter.restore()
    vp._archbim_alvos = alvos


class CliqueNasCotas(QObject):
    """Clique numa cota digita o valor; arrastar sobe ou desce. Clique num nível abre os pavimentos."""

    def __init__(self, casca):
        super().__init__(casca.janela.viewport)
        self.casca = casca
        self.vp = casca.janela.viewport
        self.preso = None                       # [alvo, y do clique, cota nova ou None]
        self.vp.installEventFilter(self)

    def _alvo(self, p):
        if not (self.vp.active_tool is None or isinstance(self.vp.active_tool, SelectTool)):
            return None                         # desenhando, o clique é da ferramenta
        return next((a for a in reversed(getattr(self.vp, "_archbim_alvos", [])) if a[0].contains(p)), None)

    def eventFilter(self, _obj, ev):
        t = ev.type()
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and ev.button() == Qt.LeftButton:
            alvo = self._alvo(ev.position())
            if alvo is None:
                return False
            if t == QEvent.MouseButtonPress:
                self.preso = [alvo, ev.position().y(), None]
            return True
        if self.preso is None:
            return False
        if t == QEvent.MouseMove:
            self._arrastar(ev.position().y())
            return True
        if t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
            (_caixa, qual, grupo, ponto), _y, nova = self.preso
            self.preso = self.vp._archbim_arraste = None
            self.vp.update()
            QTimer.singleShot(0, lambda: self._soltar(qual, grupo, ponto, nova))
            return True
        return False

    def _arrastar(self, y):
        (_caixa, qual, grupo, ponto), y0, nova = self.preso
        if qual == "nivel" or (nova is None and abs(y - y0) < 5):
            return
        x, yy, z = ponto
        a = self.vp._world_to_pixel(QVector3D(x, yy, z))
        b = self.vp._world_to_pixel(QVector3D(x, yy, z + 1.0))
        if a is None or b is None or abs(a[1] - b[1]) < 8:      # vista de cima: só digitando
            return
        por_metro = a[1] - b[1]
        alvo = round(z + (y0 - y) / por_metro, 2)
        perto = min((nz for _n, nz in EL.niveis(self.casca.cena)), key=lambda nz: abs(nz - alvo))
        if abs(perto - alvo) * abs(por_metro) < 8:              # gruda no nível
            alvo = perto
        self.preso[2] = alvo
        self.vp._archbim_arraste = ((x, yy), alvo)
        self.vp.update()

    def _soltar(self, qual, grupo, ponto, nova):
        if qual == "nivel":
            self.casca.pavimentos()
            return
        if nova is None:
            chao = piso(self.casca.cena, grupo)
            nova, ok = QInputDialog.getDouble(
                self.casca.janela, "ArchBIM",
                f"Cota {'da base' if qual == 'base' else 'do topo'} em relação ao zero do projeto (m)\n"
                f"Piso do pavimento: {EL.texto_cota(chao)}", ponto[2], -1000.0, 1000.0, 3)
            if not ok:
                return
        self.casca.mudar_cota(grupo, qual, nova)
