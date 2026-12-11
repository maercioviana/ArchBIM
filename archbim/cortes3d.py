# SPDX-License-Identifier: GPL-3.0-or-later
"""Corte 3D: vários planos cortando ao mesmo tempo, em qualquer direção (o corte 3D do ArchiCAD).

Cada plano é {"n", "ponto", "az", "inc", "ligado"}. A normal (``az`` em torno de Z, ``inc`` em
relação à horizontal) aponta para o lado que some. O corte é só de exibição.
"""
import math

from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import (QCheckBox, QDialog, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout)

from core import section
from core.history import SetPluginDataCommand
from core.snap import face_plane_world
from tools.base import Tool, ToolContext

from . import elementos as E

#: os programas de vídeo aceitam 7 planos; um fica para o corte vertical aberto
MAXIMO = 6


def listar(cena):
    return [dict(c) for c in (cena.plugin_data.get(E.CHAVE) or {}).get("cortes3d", [])]


def ligado(cena):
    return bool((cena.plugin_data.get(E.CHAVE) or {}).get("cortes3d_modo"))


def normal(c):
    az, inc = math.radians(c["az"]), math.radians(c["inc"])
    return QVector3D(math.cos(inc) * math.cos(az), math.cos(inc) * math.sin(az), math.sin(inc))


def angulos(n):
    n = QVector3D(n).normalized()
    inc = math.degrees(math.asin(max(-1.0, min(1.0, n.z()))))
    az = math.degrees(math.atan2(n.y(), n.x())) % 360.0 if abs(inc) < 89.999 else 0.0
    return round(az, 4) % 360.0, round(inc, 4)


def posicao(c):
    """Distância do plano à origem, medida na direção da normal."""
    return QVector3D.dotProduct(normal(c), QVector3D(*c["ponto"]))


def _gravar(cena, historia, lista=None, modo=None):
    d = E.projeto(cena)
    d["cortes3d"] = listar(cena) if lista is None else lista
    d["cortes3d_modo"] = ligado(cena) if modo is None else bool(modo)
    E._executar(historia, SetPluginDataCommand(E.CHAVE, d))
    cena.bump_sections()


def definir_modo(cena, historia, ligar):
    _gravar(cena, historia, modo=ligar)


def adicionar(cena, historia, ponto, direcao):
    """Novo plano por ``ponto``; ``direcao`` aponta para o lado que some. Liga o modo."""
    lista = listar(cena)
    if len(lista) >= MAXIMO:
        raise ValueError(f"são no máximo {MAXIMO} cortes 3D; apague um")
    if QVector3D(direcao).length() < 1e-9:
        raise ValueError("o plano precisa de uma direção")
    n = max((c["n"] for c in lista), default=0) + 1
    az, inc = angulos(direcao)
    p = QVector3D(ponto)
    lista.append({"n": n, "ponto": [p.x(), p.y(), p.z()], "az": az, "inc": inc, "ligado": True})
    _gravar(cena, historia, lista, True)
    return n


def alterar(cena, historia, n, **muda):
    """``az``, ``inc``, ``ligado``, ``posicao`` ou ``inverter``. Girar gira em torno do ponto marcado."""
    lista = listar(cena)
    c = next(x for x in lista if x["n"] == n)
    if muda.pop("inverter", False):
        c["az"], c["inc"] = (c["az"] + 180.0) % 360.0, -c["inc"]
    destino = muda.pop("posicao", None)
    c.update(muda)
    if destino is not None:
        p = QVector3D(*c["ponto"]) + normal(c) * (destino - posicao(c))
        c["ponto"] = [p.x(), p.y(), p.z()]
    _gravar(cena, historia, lista)


def excluir(cena, historia, n=None):
    """Sem ``n``, apaga todos."""
    _gravar(cena, historia, [] if n is None else [c for c in listar(cena) if c["n"] != n])


def por_tres_pontos(a, b, c):
    n = QVector3D.crossProduct(b - a, c - a)
    if n.length() < 1e-6:
        raise ValueError("os três pontos estão em linha")
    return n.normalized()


def plano_do_corte(camera, pontos, clique):
    """(normal, lado do clique) do plano marcado: pelos 3 pontos, ou pela linha de 2 riscada na tela.

    Com 2 pontos o plano passa também pelo olho (ou segue a direção do olhar, em paralela): é exatamente a
    linha que se vê, qualquer que seja a profundidade de cada ponto.
    """
    a, b = pontos[0], pontos[1]
    origem = a
    if len(pontos) == 3:
        n = por_tres_pontos(a, b, pontos[2])
    elif camera.perspective:
        origem = camera.eye()
        n = por_tres_pontos(origem, a, b)
    else:
        n = por_tres_pontos(a, b, a + camera.forward())
    lado = QVector3D.dotProduct(n, clique - origem)
    if abs(lado) < 0.01:
        raise ValueError("clique de um dos lados do corte")
    return n, lado


_cache = {}


def planos(cena):
    """Os planos que cortam agora, no formato que o desenho da base entende."""
    if getattr(cena, "archbim_cortes_suspensos", False) or not ligado(cena):
        return []
    chave = tuple((c["n"], tuple(c["ponto"]), c["az"], c["inc"]) for c in listar(cena) if c["ligado"])
    if chave not in _cache:
        if len(_cache) > 64:
            _cache.clear()
        # uid negativo: não colide com os planos da base
        _cache[chave] = [section.SectionPlane(QVector3D(*p), normal({"az": az, "inc": inc}), uid=-1000 - n, hidden=True)
                         for n, p, az, inc in chave]
    return _cache[chave]


if planos not in section.EXTRA_CUTS:
    section.EXTRA_CUTS.append(planos)


class Marcar(Tool):
    """2 pontos: a linha riscada na tela vira o plano. 3 pontos: o plano passa por eles.

    O último clique diz o lado que some.
    """

    name = "Corte 3D"
    uses_snap = True

    def __init__(self, casca, pontos=2) -> None:
        self.casca, self.quantos = casca, pontos
        self.pontos, self.cursor = [], None

    def on_activate(self, viewport) -> None:
        self.pontos, self.cursor = [], None
        viewport.flash_status(
            "Corte 3D: risque a linha do corte com 2 cliques e depois clique no lado que deve sumir"
            if self.quantos == 2 else "Corte 3D: clique 3 pontos do plano e depois o lado que deve sumir", 12000)

    def on_deactivate(self, viewport) -> None:
        self.pontos, self.cursor = [], None

    def on_cancel(self, viewport) -> None:
        self.pontos, self.cursor = [], None
        viewport.update()

    def drag_plane(self, viewport):
        return QVector3D(viewport.camera.target), viewport.camera.forward()

    def on_hover(self, ctx: ToolContext) -> None:
        self.cursor = QVector3D(ctx.world)
        ctx.viewport.update()

    @staticmethod
    def _no_modelo(ctx):
        """O ponto do modelo sob o cursor: o capturado ou, sem captura, onde o raio bate numa face."""
        if ctx.snap is not None and ctx.snap.kind != "none":
            return QVector3D(ctx.world)
        vp = ctx.viewport
        face, lugar = vp.pick_face_placement(ctx.screen.x(), ctx.screen.y())
        if face is None:
            return None
        plano = face_plane_world(face, getattr(lugar, "xform", None))
        return vp._ray_hit_plane((ctx.screen.x(), ctx.screen.y()), plano)

    def on_click(self, ctx: ToolContext) -> None:
        p, vp = QVector3D(ctx.world), ctx.viewport
        if len(self.pontos) < self.quantos:
            if self.quantos == 3:           # um ponto no ar cairia no plano da tela e entortaria o corte
                p = self._no_modelo(ctx)
                if p is None:
                    vp.flash_status("Corte 3D: clique sobre o modelo (um canto, uma aresta ou uma face)", 5000)
                    return
            if not self.pontos or (p - self.pontos[-1]).length() > 0.01:
                self.pontos.append(p)
            return
        try:
            n, lado = plano_do_corte(vp.camera, self.pontos, p)
            adicionar(vp.scene, vp.history, (self.pontos[0] + self.pontos[1]) / 2, n if lado > 0 else -n)
        except ValueError as erro:
            vp.flash_status(f"Corte 3D: {erro}", 6000)
            return
        self.pontos, self.cursor = [], None
        self.casca.corte3d_mudou()

    def rubber_band_lines(self):
        pts = list(self.pontos) + ([self.cursor] if self.cursor is not None else [])
        linhas = list(zip(pts, pts[1:]))
        if self.quantos == 3 and len(pts) >= 3:
            linhas.append((pts[2], pts[0]))
        return linhas


class Painel(QDialog):
    """A lista dos cortes 3D, com giro, inclinação e posição de cada um. Fica aberta ao lado."""

    def __init__(self, casca):
        super().__init__(casca.janela)
        self.casca = casca
        self.setWindowTitle("Cortes 3D")
        self.resize(560, 260)
        v = QVBoxLayout(self)
        self.modo = QCheckBox("Modo de corte 3D ligado")
        self.modo.toggled.connect(lambda b: self._fazer(definir_modo, bool(b)))
        v.addWidget(self.modo)
        self.grade = QGridLayout()
        v.addLayout(self.grade)
        v.addStretch(1)
        h = QHBoxLayout()
        for rotulo, fn in (("Marcar (2 pontos)", lambda: casca.marcar_corte3d(2)),
                           ("Marcar (3 pontos)", lambda: casca.marcar_corte3d(3)),
                           ("+ X", lambda: self.eixo(0)), ("+ Y", lambda: self.eixo(1)), ("+ Z", lambda: self.eixo(2)),
                           ("Apagar todos", lambda: self._fazer(excluir))):
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            h.addWidget(b)
        v.addLayout(h)
        self.encher()

    @property
    def cena(self):
        return self.casca.cena

    def _fazer(self, fn, *args, **kw):
        try:
            fn(self.cena, self.casca.historia, *args, **kw)
        except ValueError as erro:
            self.casca._avisar(str(erro))
        self.casca.corte3d_mudou()

    def eixo(self, i):
        """Plano pelo meio do modelo, de frente para o eixo escolhido."""
        from . import elevacoes
        c = elevacoes.limites(self.cena) or (-1, -1, -1, 1, 1, 1)
        meio = QVector3D((c[0] + c[3]) / 2, (c[1] + c[4]) / 2, (c[2] + c[5]) / 2)
        self._fazer(adicionar, meio, QVector3D(*[1.0 if k == i else 0.0 for k in range(3)]))

    def encher(self):
        self.modo.blockSignals(True)
        self.modo.setChecked(ligado(self.cena))
        self.modo.blockSignals(False)
        while self.grade.count():
            w = self.grade.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        lista = listar(self.cena)
        titulos = ("Corte", "Giro em Z (°)", "Inclinação (°)", "Posição (m)", "", "") if lista \
            else ("Nenhum corte 3D. Use um dos botões abaixo.",)
        for j, t in enumerate(titulos):
            self.grade.addWidget(QLabel(t), 0, j)
        for i, c in enumerate(lista, 1):
            n = c["n"]
            liga = QCheckBox(f"{n}")
            liga.setChecked(c["ligado"])
            liga.toggled.connect(lambda b, n=n: self._fazer(alterar, n, ligado=bool(b)))
            self.grade.addWidget(liga, i, 0)
            for j, (chave, valor, minimo, maximo, passo) in enumerate((
                    ("az", c["az"], -360.0, 360.0, 5.0), ("inc", c["inc"], -90.0, 90.0, 5.0),
                    ("posicao", posicao(c), -10000.0, 10000.0, 0.1)), 1):
                s = QDoubleSpinBox(objectName=f"{chave}_{n}")
                s.setRange(minimo, maximo)
                s.setDecimals(3 if chave == "posicao" else 2)
                s.setSingleStep(passo)
                s.setKeyboardTracking(False)
                s.setValue(valor)
                s.valueChanged.connect(lambda x, n=n, k=chave: self._fazer(alterar, n, **{k: float(x)}))
                self.grade.addWidget(s, i, j)
            for j, (rotulo, fn) in enumerate((("Inverter", lambda n=n: self._fazer(alterar, n, inverter=True)),
                                              ("Excluir", lambda n=n: self._fazer(excluir, n))), 4):
                b = QPushButton(rotulo)
                b.setAutoDefault(False)
                b.clicked.connect(lambda _=False, f=fn: f())
                self.grade.addWidget(b, i, j)
