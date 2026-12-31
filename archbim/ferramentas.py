# SPDX-License-Identifier: GPL-3.0-or-later
"""Ferramentas de desenho dos elementos: cliques na vista -> elementos.*"""
from __future__ import annotations

import copy
import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D

from core import axes
from core.grid import grid_of, snap_active
from core.guide import Guide
from core.history import AddGuideCommand
from core.snap import AXIS_COLORS, POINT_SNAP_KINDS, register_snap_toggle, snap_toggle_enabled
from tools.pushpull import PushPullTool
from tools.base import Tool, ToolContext

from . import elementos as E
from . import formas_parede as FP
from . import geometria as G

#: tipo -> (cliques necessários; 0 = vários, termina com Enter; instrução)
MODOS = {
    "parede": (0, "clique os cantos; Enter ou duplo clique termina; clicar no 1º ponto fecha"),
    "laje": (0, "clique o contorno; Enter, duplo clique ou o 1º ponto termina"),
    "porta": (1, "clique sobre uma parede, do lado para onde fica a face"),
    "janela": (1, "clique sobre uma parede"),
    "pilar": (1, "clique a posição"),
    "viga": (2, "clique o início e o fim"),
    "ambiente": (0, "clique dentro de um recinto fechado por paredes (ou escolha «poligonal» e clique os cantos)"),
    "trelica": (2, "clique os dois apoios da treliça"),
    "estacionamento": (2, "clique o início e o fim da fileira de vagas (o lado esquerdo recebe as vagas)"),
    "telhado": (2, "clique dois cantos opostos"),
    "escada": (2, "clique o pé da escada e a direção da subida"),
    "rampa": (2, "clique o pé da rampa e a direção da subida"),
    "luminaria": (1, "clique a posição; arandela e refletor encostam na parede mais próxima"),
    "objeto": (1, "clique a posição"),
    "moldura": (0, "clique os cantos das faces das paredes; Enter termina; clicar no 1º ponto fecha"),
    "cortina": (0, "clique os pontos da parede cortina; Enter termina; clicar no 1º ponto fecha"),
    "janela_canto": (1, "clique sobre uma parede, perto do canto onde ela encontra outra"),
    "membrana": (0, "clique o contorno; Enter, duplo clique ou o 1º ponto termina"),
    "malha": (0, "clique os pontos do terreno (a cota vem da barra, ou da altura clicada no 3D); Enter termina"),
    "morph": (0, "clique o contorno do volume; Enter, duplo clique ou o 1º ponto termina"),
    "massa": (0, "clique o contorno da massa; Enter, duplo clique ou o 1º ponto termina"),
    "subregiao": (0, "clique o contorno da subregião sobre a malha do terreno; Enter termina"),
    "divisa": (0, "clique os vértices do lote; Enter termina; clicar no 1º ponto fecha"),
    "guarda": (0, "clique os pontos do guarda-corpo; Enter termina; clicar no 1º ponto fecha"),
}
#: ferramentas em que o trecho é uma direção: valem o ímã de eixo e o modo ortogonal
DIRECIONAIS = ("parede", "laje", "viga", "escada", "rampa", "moldura", "guarda", "cortina")
#: clicados na própria parede
VAOS = (*E.VAOS, "janela_canto")
#: cada ponto pode ter a sua altura
INCLINAVEIS = ("parede", "viga", "guarda", "malha")
#: capturas sem altura própria: o ponto fica na altura do anterior
NIVELADAS = ("none", "on_face", "grid", "axis", "axis_inference", "alinhado", "paralelo")
CAPTURA_PX = 12
#: ferramentas cujos pontos ficam todos num plano horizontal: o 1º clique fixa o plano
PLANAS = ("laje", "telhado", "membrana", "morph", "massa", "subregiao", "divisa", "ambiente")
#: raio de captura do vértice, o mesmo da vista
CAPTURA_VERTICE_PX = 12.0
#: métodos de geometria da barra, o primeiro é o padrão
_LINEARES = ("poligonal", "retangular", "retangular rotacionado")
#: furo passante na laje: o contorno desenhado vaza a laje sob ele
FUROS = ("furo retangular", "furo poligonal", "furo circular")
#: corte e aterro: o contorno desenhado vira um plano no terreno sob ele
PLATOS = ("platô retangular", "platô poligonal")
#: parede curva: três cliques que definem o arco
CURVAS = ("curva: centro e raio", "curva: três pontos", "curva: tangente")
#: método geométrico das paredes, como no ArchiCAD; o traçado em cadeia continua o padrão
DAS_PAREDES = ("poligonal", "reta", "retangular", "retangular rotacionado", *CURVAS, "trapezoidal", "contorno")
METODOS = {"malha": ("por pontos", *PLATOS), "parede": DAS_PAREDES, "laje": (*_LINEARES, "por paredes", *FUROS), "viga": _LINEARES,
           "pilar": ("simples", "dois cliques", "rotacionado", *(f"alinhado: {a}" for a in E.ALINHAMENTOS)),
           "telhado": ("retangular", "retangular rotacionado", "poligonal"),
           "moldura": ("por ambiente", "encadeada", "retangular"),
           "guarda": ("encadeada", "retangular", "contorno da laje"),
           "cortina": _LINEARES, "membrana": _LINEARES, "morph": _LINEARES, "massa": _LINEARES,
           "subregiao": _LINEARES, "divisa": _LINEARES, "ambiente": ("por ambiente", "poligonal")}
_CLIQUES = {"retangular": 2, "retangular rotacionado": 3, "dois cliques": 2, "rotacionado": 2,
            "furo retangular": 2, "furo circular": 2, "platô retangular": 2, **dict.fromkeys(CURVAS, 3)}
#: lados do polígono que faz o furo circular
LADOS_DO_FURO = 32


def circulo(centro, borda, lados=LADOS_DO_FURO):
    r = math.dist(centro, borda)
    return [[centro[0] + r * math.cos(i * math.tau / lados), centro[1] + r * math.sin(i * math.tau / lados)]
            for i in range(lados)]


def retangulo(a, b, c=None):
    """Os 4 cantos, no sentido horário (a face externa da parede fica à esquerda do traçado).

    Com ``c`` o retângulo é rotacionado: ``a``-``b`` é um lado e ``c`` dá a largura.
    """
    if c is None:
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        cantos = [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
    else:
        ex, ey = b[0] - a[0], b[1] - a[1]
        comp = math.hypot(ex, ey) or 1.0
        nx, ny = -ey / comp, ex / comp
        w = (c[0] - a[0]) * nx + (c[1] - a[1]) * ny
        cantos = [tuple(a), tuple(b), (b[0] + nx * w, b[1] + ny * w), (a[0] + nx * w, a[1] + ny * w)]
    area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(cantos, cantos[1:] + cantos[:1]))
    if area > 0:
        cantos = [cantos[0]] + cantos[:0:-1]
    return [list(p) for p in cantos]
#: pontos livres do cursor, que a grade pode levar para um cruzamento
LIVRES = ("none", "on_face", "axis_inference", "grid")
#: capturas que são um ponto do modelo: valem mais que grade, esquadro e eixo
PONTOS = POINT_SNAP_KINDS | {"perpendicular_foot", "face_center"}
register_snap_toggle("perpendicular", "Perpendicular", ("perpendicular_foot",),
                     "Pé da perpendicular em arestas e linhas auxiliares, em qualquer direção.")
register_snap_toggle("eixo_parede", "Eixo de parede", (), "Captura pontas e eixos das paredes do ArchBIM.")


def ortogonal(a, p):
    """``p`` levado para a horizontal ou a vertical de ``a``, o que estiver mais perto."""
    return (p[0], a[1]) if abs(p[0] - a[0]) >= abs(p[1] - a[1]) else (a[0], p[1])


def trechos_de_eixo(cena):
    """Os trechos de eixo das paredes visíveis, em coordenadas do mundo (x, y)."""
    saida = []
    for g, d in E.todos(cena):
        if d["tipo"] != "parede" or g.hidden:
            continue
        pts = [g.xform.map(QVector3D(x, y, d["z"])) for x, y in E.eixo(d)]
        if d.get("fechada"):
            pts.append(pts[0])
        saida += [((a.x(), a.y()), (b.x(), b.y())) for a, b in zip(pts, pts[1:])]
    return saida


def capturar_eixo(trechos, p, tolerancia, de=None):
    """O ponto de eixo perto de ``p``: primeiro uma ponta; depois o próprio eixo.

    Com ``de`` (modo ortogonal) o ponto no eixo é o cruzamento com a reta
    ``de``-``p``, para não tirar o trecho do esquadro.
    """
    pontas = [q for t in trechos for q in t if math.dist(q, p) <= tolerancia
              and (de is None or min(abs(q[0] - p[0]), abs(q[1] - p[1])) < 1e-6)]
    if pontas:
        return min(pontas, key=lambda q: math.dist(q, p))
    achados = []
    for a, b in trechos:
        ex, ey = b[0] - a[0], b[1] - a[1]
        if de is None:
            k = ((p[0] - a[0]) * ex + (p[1] - a[1]) * ey) / ((ex * ex + ey * ey) or 1)
        else:
            dx, dy = p[0] - de[0], p[1] - de[1]
            det = dx * ey - dy * ex
            if abs(det) < 1e-9:
                continue
            k = (dx * (de[1] - a[1]) - dy * (de[0] - a[0])) / det
        if -1e-6 <= k <= 1 + 1e-6:
            q = (a[0] + k * ex, a[1] + k * ey)
            if math.dist(q, p) <= tolerancia:
                achados.append(q)
    return min(achados, key=lambda q: math.dist(q, p)) if achados else None


def pontos_de_elementos(cena):
    """Cantos de paredes e lajes e posições de pilares visíveis, em coordenadas do mundo."""
    saida = []
    for g, d in E.todos(cena):
        if g.hidden or d["tipo"] not in ("parede", "laje", "pilar"):
            continue
        pts = [d["ponto"]] if d["tipo"] == "pilar" else list(d["pontos"])
        if d["tipo"] == "parede":
            pts += E.eixo(d)
        saida += [g.xform.map(QVector3D(x, y, d["z"])) for x, y in pts]
    return saida


def vista_de_topo(viewport) -> bool:
    """Em planta o clique num canto pode cair no topo da parede: ali vale a cota do pavimento."""
    camera = getattr(viewport, "camera", None)
    return camera is None or abs(math.sin(camera.pitch)) > 0.999


def grade(cena, p, kind, eixo=None):
    """A grade da base só encaixa na cota zero; aqui vale em qualquer pavimento.

    Com o ímã de eixo (``kind="axis"``) só anda a coordenada ao longo do eixo.
    """
    if kind not in (*LIVRES, "axis") or not snap_active(cena):
        return p
    passo = grid_of(cena)["spacing"]
    x, y = (round(v / passo) * passo for v in p)
    if kind == "axis":
        return (x, p[1]) if eixo == "x" else (p[0], y) if eixo == "y" else p
    return (x, y)


class FerramentaBIM(Tool):
    uses_snap = True
    vcb_label = "Comprimento"
    wireframe_color = (0.05, 0.35, 0.75, 1.0)
    placed_by_drag = True                           # soltar um item da biblioteca no desenho é o 1º clique

    def __init__(self, tipo, janela, parametros: dict) -> None:
        self.tipo = tipo
        self.janela = janela
        self.parametros = parametros          # o mesmo dict que a caixa de informações edita
        self.name = E.TIPOS[tipo][0]
        self.pontos: list = []
        self.cursor = None
        self.nivel = None      # altura do 1º ponto, quando ele é um ponto do modelo fora do pavimento
        self.alturas, self.cursor_z = [], None      # altura de cada ponto; altura sob o cursor
        self._cota_mostrada = None
        self.giro = 0.0                             # quanto o cursor já girou em volta do centro do arco
        self._vigas: list = []                      # as da sequência atual: (comandos, ponto, altura, nível) do início
        self._previa = (None, [], [])               # (chave, faces, arestas) das paredes em construção

    # ---- ciclo -----------------------------------------------------------
    def on_activate(self, viewport) -> None:
        self._limpar()
        dica = MODOS["laje"][1] if self.tipo == "telhado" and self.metodo == "poligonal" else {
            "retangular": "clique dois cantos opostos", "dois cliques": "clique dois cantos da seção",
            "por ambiente": "clique dentro do ambiente", "contorno da laje": "clique sobre a laje",
                "retangular rotacionado": "clique um lado (2 pontos) e a largura",
            "rotacionado": "clique a posição e a direção",
            "por paredes": "clique as paredes do recinto (ou selecione com a Seta) e tecle Enter",
            "furo retangular": "furo: clique dois cantos opostos sobre a laje",
            "platô retangular": "platô: clique dois cantos opostos sobre o terreno",
            "platô poligonal": "platô: clique o contorno sobre o terreno; Enter ou o 1º ponto fecha",
            "furo poligonal": "furo: clique o contorno sobre a laje; Enter ou o 1º ponto fecha",
            "furo circular": "furo: clique o centro e depois a borda",
            "reta": "clique o início e o fim",
            "curva: centro e raio": "clique o centro, o início e o fim do arco (o início de novo fecha o círculo)",
            "curva: três pontos": "clique o início, um ponto da curva e o fim",
            "curva: tangente": "clique o início, a direção de saída e o fim do arco",
            "trapezoidal": "clique o início (espessura) e o fim (espessura no fim)",
            "contorno": "clique o contorno da parede em planta; Enter ou o 1º ponto fecha",
            **{f"alinhado: {a}": f"clique junto à parede ou à borda da laje ({a})" for a in E.ALINHAMENTOS}}.get(
            self.metodo, MODOS[self.tipo][1])
        if self.cliques != 1 and self.metodo != "por paredes":
            dica += "; Backspace volta um ponto"
        viewport.flash_status(f"{self.name}: {dica}", 8000)
        self._cota_mostrada = None

    @property
    def metodo(self):
        opcoes = METODOS.get(self.tipo)
        if not opcoes:
            return None
        escolhido = self.parametros.get("metodo")
        return escolhido if escolhido in opcoes else opcoes[0]

    @property
    def cliques(self):
        """Cliques que fecham o elemento; 0 = vários, até Enter."""
        if self.metodo in ("por ambiente", "contorno da laje"):
            return 1
        if self.tipo == "parede" and self.metodo in (*CURVAS, "reta", "trapezoidal"):
            return _CLIQUES.get(self.metodo, 2)
        return 0 if self.tipo == "telhado" and self.metodo == "poligonal" else MODOS[self.tipo][0]

    @property
    def diagonal_span(self):
        """No retângulo o 2º clique é o canto oposto: o traço é uma diagonal."""
        return self.metodo in ("retangular", "dois cliques", "furo retangular", "platô retangular")

    def on_deactivate(self, viewport) -> None:
        self._limpar()

    def on_cancel(self, viewport) -> None:
        self._limpar()
        viewport.update()

    def on_back(self, viewport) -> bool:
        if len(self.pontos) > 1:
            self.pontos.pop()
            self.alturas.pop()
            return True
        if not (self.pontos and self._vigas):
            return False
        comandos, ponto, altura, nivel = self._vigas.pop()
        feitos = viewport.history.undo_stack
        if len(feitos) < len(comandos) or any(a is not b for a, b in zip(feitos[-len(comandos):], comandos)):
            return False                            # algo foi feito depois da viga: ela fica
        for _c in comandos:
            viewport.history.undo()
        self.pontos, self.alturas, self.nivel = [ponto], [altura], nivel
        return True

    def _limpar(self):
        self._vigas = []
        self.giro = 0.0
        self.pontos, self.cursor, self.nivel = [], None, None
        self.alturas, self.cursor_z = [], None

    @property
    def start_point(self):
        return QVector3D(self.pontos[-1][0], self.pontos[-1][1], self._z(-1)) if self.pontos else None

    def _z(self, i):
        return self.alturas[i] if self.alturas else self._cota()

    def _altura_sob(self, ctx):
        """Altura do ponto sob o cursor: a do ponto capturado (vista 3D) ou a do ponto anterior."""
        kind = ctx.snap.kind if ctx.snap is not None else "none"
        if self.tipo in INCLINAVEIS and kind not in NIVELADAS and not vista_de_topo(ctx.viewport):
            return ctx.world.z()
        return self._z(-1)

    def _cota(self):
        if self.nivel is not None:
            return self.nivel
        piso = E.pavimento(self.janela.viewport.scene)
        if self.tipo == "telhado":      # o plano do telhado é o topo da parede, não o chão
            return piso["cota"] + (self.parametros.get("base") or piso["altura"])
        return piso["cota"]

    def _nivel_sob(self, ctx):
        """A cota que o 1º clique daria ao plano de trabalho (vista 3D), ou None (vale o pavimento)."""
        if self.pontos or self.tipo == "moldura" or vista_de_topo(ctx.viewport):
            return None                 # rodapé segue o piso; em planta vale a cota do pavimento
        kind = ctx.snap.kind if ctx.snap is not None else "none"
        z = ctx.world.z()
        if kind not in PONTOS:
            # sem captura de ponto (capturas desligadas, ou o rótulo era alinhamento/face): vale o modelo
            # sob o cursor, lido pelo raio, e não o ponto que a base pôs no plano de trabalho do chão
            z = self._z_do_modelo(ctx)
            if z is None:
                if kind != "on_face" or self.tipo == "telhado":
                    return None
                z = ctx.world.z()
        if self.tipo == "telhado":      # um canto no piso ou na laje não é o apoio do telhado
            piso = E.pavimento(self.janela.viewport.scene)["cota"] if self.janela.viewport is not None else 0.0
            return z if z > piso + 1.0 else None
        return z if kind in PONTOS or self.tipo in PLANAS else None

    @staticmethod
    def _z_do_modelo(ctx):
        """Cota do modelo sob o cursor (vista 3D): o raio acha a face da frente; numa face em pé, a aresta
        dela a poucos pixels do cursor (o topo da parede) manda. None se o raio não acha face."""
        vp = ctx.viewport
        if not hasattr(vp, "pick_face_inference") or ctx.screen is None:
            return None
        x, y = ctx.screen.x(), ctx.screen.y()
        face = lugar = None
        # num canto o cursor pode estar logo fora da silhueta: procura a face a poucos pixels
        for dx, dy in ((0, 0), (4, 4), (-4, 4), (4, -4), (-4, -4), (0, 6), (6, 0), (0, -6), (-6, 0)):
            face, lugar = vp.pick_face_inference(x + dx, y + dy)
            if face is not None:
                break
        origem, direcao = vp._pixel_to_ray(x, y)
        if face is None or origem is None or direcao is None:
            return None
        m = getattr(lugar, "xform", None)
        pts = [m.map(v) if m is not None else QVector3D(v) for v in face.vertices]
        n = QVector3D(0.0, 0.0, 0.0)
        for a, b in zip(pts, pts[1:] + pts[:1]):
            n += QVector3D.crossProduct(a, b)
        if n.length() < 1e-9 or abs(QVector3D.dotProduct(n, direcao)) < 1e-12:
            return None
        acerto = origem + direcao * (QVector3D.dotProduct(n, pts[0] - origem) / QVector3D.dotProduct(n, direcao))
        if abs(n.normalized().z()) > 0.9:
            return acerto.z()
        melhor = None
        for a, b in zip(pts, pts[1:] + pts[:1]):
            pa, pb = vp._world_to_pixel(a), vp._world_to_pixel(b)
            if pa is None or pb is None:
                continue
            (ax, ay), (bx, by) = pa[:2], pb[:2]
            dx, dy = bx - ax, by - ay
            t = min(max(((x - ax) * dx + (y - ay) * dy) / ((dx * dx + dy * dy) or 1.0), 0.0), 1.0)
            dist = math.hypot(ax + dx * t - x, ay + dy * t - y)
            if min(t, 1 - t) * math.hypot(dx, dy) <= CAPTURA_VERTICE_PX:
                t = round(t)            # perto da ponta vale o canto: a aresta em pé daria uns mm abaixo do topo
            if dist <= CAPTURA_VERTICE_PX and (melhor is None or dist < melhor[0]):
                melhor = (dist, a.z() + (b.z() - a.z()) * t)
        return melhor[1] if melhor else acerto.z()

    def _nivelar(self, ctx):
        """No 1º clique, o plano de trabalho acompanha o ponto do modelo clicado (vista 3D)."""
        if self.pontos or self.tipo == "moldura":
            return
        self.nivel = self._nivel_sob(ctx)
        if self.tipo in PLANAS and hasattr(ctx.viewport, "flash_status"):
            ctx.viewport.flash_status(f"{self.name}: plano na cota {self._cota():+.2f} m"
                                      + ("" if self.nivel is not None else " (pavimento)"), 6000)

    def magnet_off_plane(self):
        """Só parede e viga, em 3D, podem subir ou descer (ímã de Z e ângulos verticais)."""
        return self.tipo in INCLINAVEIS and not vista_de_topo(self.janela.viewport)

    def drag_plane(self, viewport):
        if self.tipo in VAOS:               # porta e janela se clicam na própria parede
            return None
        return QVector3D(0, 0, self._z(-1)), QVector3D(0, 0, 1)

    @property
    def magnetic_axis_deg(self):
        """Ímã dos eixos X/Y da base (o mesmo da ferramenta Linha, um pouco mais largo)."""
        return 5.0 if self.tipo in DIRECIONAIS and not self.diagonal_span and self.metodo not in CURVAS else None

    @property
    def ortho(self):
        casca = getattr(self.janela, "_casca", None)
        return bool(self.tipo in DIRECIONAIS and not self.diagonal_span and getattr(casca, "orto", False))

    @property
    def alignment_points(self):
        """Para a base mostrar o alinhamento: os pontos já clicados e os dos elementos do modelo."""
        if self.tipo in VAOS or self.tipo in ("objeto", "luminaria"):
            return None
        return lambda cena: ([QVector3D(x, y, z) for (x, y), z in zip(self.pontos, self.alturas)]
                             + pontos_de_elementos(cena))

    @property
    def parallel_segments(self):
        """Trechos que servem de referência de paralelismo: eixos das paredes e o traçado atual."""
        poligono = self.tipo == "telhado" and self.metodo == "poligonal"
        if not (poligono or self.tipo in DIRECIONAIS and not self.diagonal_span):
            return None

        def trechos(cena, z):
            meus = list(zip(self.pontos, self.pontos[1:]))
            return [(QVector3D(a[0], a[1], z), QVector3D(b[0], b[1], z)) for a, b in trechos_de_eixo(cena) + meus]
        return trechos

    # ---- entrada ---------------------------------------------------------
    def _tolerancia(self, viewport, ponto) -> float:
        """CAPTURA_PX em metros, na altura do ponto."""
        projetar = getattr(viewport, "_world_to_pixel", None)
        if projetar is not None:
            a, b = projetar(ponto), projetar(ponto + QVector3D(0.25, 0.25, 0))
            if a is not None and b is not None and math.dist(a[:2], b[:2]) > 1e-6:
                return CAPTURA_PX * 0.3536 / math.dist(a[:2], b[:2])
        return 0.15

    def _ajustar(self, ctx):
        """Ponto do cursor com o modo ortogonal e a captura de eixos de parede."""
        p = (ctx.world.x(), ctx.world.y())
        if self.tipo in VAOS or self.tipo in ("objeto", "luminaria"):
            return p
        casca = getattr(self.janela, "_casca", None)
        de = (self.pontos[-1] if self.pontos and self.tipo in DIRECIONAIS and not self.diagonal_span
              and getattr(casca, "orto", False) else None)
        kind = ctx.snap.kind if ctx.snap is not None else "none"
        if self.tipo in PLANAS and kind in ("on_face", "none") and not vista_de_topo(ctx.viewport):
            # plano travado: uma face de outro nível sob o cursor não puxa o ponto; vale o raio no plano.
            # No 1º clique o plano é o do modelo sob o cursor (o topo da parede), não o chão.
            z = self._z(-1) if self.pontos or self.tipo == "telhado" else self._nivel_sob(ctx)
            acerto = None if z is None else ctx.viewport._ray_hit_plane(
                (ctx.screen.x(), ctx.screen.y()), (QVector3D(0, 0, z), QVector3D(0, 0, 1)))
            if acerto is not None:
                p = (acerto.x(), acerto.y())
        # um canto ou meio de aresta já capturado pela base vale mais que o esquadro
        if kind in PONTOS or kind in ("alinhado", "paralelo"):
            return p
        if kind == "polar" and self.pontos and abs(ctx.world.z() - self._z(-1)) > 1e-6:
            return p                      # ângulo vertical: nada pode tirar o ponto da linha
        p = grade(ctx.viewport.scene, p, kind, getattr(ctx.snap, "axis", None))
        if de is not None:
            p = ortogonal(de, p)
        elif kind == "polar":
            de = self.pontos[-1]          # a captura não pode tirar o trecho do ângulo
        if not snap_toggle_enabled("eixo_parede") or self.tipo == "moldura":    # vai na face, não no eixo
            return p
        q = capturar_eixo(trechos_de_eixo(ctx.viewport.scene), p, self._tolerancia(ctx.viewport, ctx.world), de)
        return q or p

    def on_hover(self, ctx: ToolContext) -> None:
        self.cursor = self._ajustar(ctx)
        self.cursor_z = self._altura_sob(ctx) if self.pontos else None
        self._girar(self.cursor)
        if self.tipo in PLANAS and not self.pontos and self.tipo != "telhado":
            z = self._nivel_sob(ctx)            # a cota que o clique vai capturar, no rótulo da barra de status
            if z is not None and hasattr(ctx.viewport, "flash_status") \
                    and (self._cota_mostrada is None or abs(z - self._cota_mostrada) > 1e-4):
                ctx.viewport.flash_status(f"{self.name}: o clique fixa o plano na cota {z:+.2f} m", 4000)
            self._cota_mostrada = z

    def on_click(self, ctx: ToolContext) -> None:
        if self.metodo == "por paredes":
            self._marcar_parede(ctx.viewport, ctx.world)
        elif self.tipo in VAOS:
            self._vao(ctx.viewport, ctx.world)
        elif self.metodo == "por ambiente":
            self._ambiente(ctx.viewport, ctx.world)
        elif self.metodo == "contorno da laje":
            self._na_laje(ctx.viewport, ctx.world)
        else:
            self.cursor = self._ajustar(ctx)
            self._nivelar(ctx)
            self._ponto(ctx.viewport, self.cursor, self._altura_sob(ctx) if self.pontos else None)

    def on_double_click(self, ctx: ToolContext) -> None:
        if self.cliques == 0:
            self.terminar(ctx.viewport)
        else:
            self.on_click(ctx)

    def on_key(self, viewport, key, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.metodo == "por paredes":
            casca = getattr(self.janela, "_casca", None)
            if casca is not None:
                casca.laje_por_paredes()
            return True
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.pontos and self.cliques == 0 \
                and not getattr(viewport, "_value_buffer", ""):
            self.terminar(viewport)
            return True
        return False

    def on_value(self, viewport, value: float) -> bool:
        if not (self.pontos and self.cursor and value > 0) or self.metodo not in (None, "poligonal", "encadeada", "furo poligonal", "por pontos", "platô poligonal",
                                                                                      "reta", "trapezoidal", "contorno") \
                and not (self.metodo in CURVAS and len(self.pontos) == 1):
            return False
        a, za = self.pontos[-1], self._z(-1)
        dx, dy = self.cursor[0] - a[0], self.cursor[1] - a[1]
        dz = (self.cursor_z if self.cursor_z is not None else za) - za
        d = math.sqrt(dx * dx + dy * dy + dz * dz)      # o valor digitado é o comprimento real
        if math.hypot(dx, dy) < 1e-9:
            return False
        self._ponto(viewport, (a[0] + dx / d * value, a[1] + dy / d * value), za + dz / d * value)
        return True

    def _ponto(self, viewport, p, z=None):
        n = self.cliques
        if self.metodo in _CLIQUES:
            return self._ponto_de_forma(viewport, p)
        if n == 0 and len(self.pontos) >= 3 and math.dist(p, self.pontos[0]) < 0.05:
            self.terminar(viewport, fechar=True)
            return
        if self.pontos and math.dist(p, self.pontos[-1]) < 1e-3:
            return
        z = float(self._cota() if z is None else z)
        if self.tipo == "malha" and vista_de_topo(viewport):        # na planta a cota vem da barra
            z = self._cota() + float(self.parametros.get("cota_ponto") or 0.0)
        self.pontos.append([float(p[0]), float(p[1])])
        self.alturas.append(z)
        if n and len(self.pontos) == n:
            onde = {"ponto": self.pontos[0]} if self.tipo in ("pilar", "objeto", "luminaria") else {"pontos": list(self.pontos)}
            if self.tipo == "luminaria" and E.N.LU.MODELOS[self.parametros["modelo_luminaria"]][0] == "parede":
                achada = E.luminaria_na_parede(viewport.scene, self.pontos[0], self._cota())
                if achada is None:
                    viewport.flash_status("Luminária de parede: clique perto de uma parede", 5000)
                    self._limpar()
                    return
                onde = {"ponto": achada[0], "angulo": achada[1]}
            if self.tipo == "pilar" and (self.metodo or "").startswith("alinhado: "):
                try:
                    onde = self._pilar_alinhado()
                except ValueError as erro:
                    viewport.flash_status(f"{self.name}: {erro}", 6000)
                    self._limpar()
                    return
            if self.tipo == "viga":             # poligonal: a próxima viga começa onde esta acabou
                fim, altura, nivel = self.pontos[-1], self.alturas[-1], self.nivel
                vigas, antes = self._vigas, len(viewport.history.undo_stack)
                inicio = self.pontos[0], self.alturas[0], nivel
                self._criar(viewport, onde)
                comandos = viewport.history.undo_stack[antes:]
                self._vigas = [*vigas, (comandos, *inicio)] if comandos else vigas
                self.pontos, self.alturas = [fim], [altura]
                self.nivel = None if nivel is None else altura
            else:
                self._criar(viewport, onde)
        viewport.update()

    def _girar(self, p):
        """Acompanha o cursor em volta do centro, para o arco poder passar de meia volta."""
        if self.metodo != "curva: centro e raio" or len(self.pontos) != 2 or p is None:
            self.giro = 0.0
            return
        c, a = self.pontos
        agora = math.atan2(p[1] - c[1], p[0] - c[0]) - math.atan2(a[1] - c[1], a[0] - c[0])
        giro = self.giro + (agora - self.giro + math.pi) % (2 * math.pi) - math.pi
        self.giro = giro if abs(giro) <= 2 * math.pi else math.copysign(2 * math.pi, giro)

    def _arco(self, p):
        """O traçado da parede curva até ``p``; ValueError enquanto os cliques não formam um arco."""
        a, b = self.pontos[:2]
        if self.metodo == "curva: centro e raio":
            if math.dist(p, b) < 0.05:                      # de volta ao início: círculo inteiro
                giro = math.copysign(2 * math.pi, self.giro or 1.0)
            else:
                self._girar(p)
                giro = self.giro
            return FP.tracado(FP.por_centro(a, b, giro))
        return FP.tracado((FP.por_tres_pontos if self.metodo == "curva: três pontos" else FP.por_tangente)(a, b, p))

    def _ponto_de_forma(self, viewport, p):
        """Retângulos, arcos e os métodos de pilar: junta os cliques e cria de uma vez."""
        if self.metodo in CURVAS and len(self.pontos) == 2:
            try:
                onde = self._arco(p)
            except ValueError as erro:                      # os dois primeiros cliques continuam valendo
                viewport.flash_status(f"{self.name}: {erro}", 5000)
                return
            self._criar(viewport, onde)
            viewport.update()
            return
        if self.pontos and math.dist(p, self.pontos[-1]) < 1e-3:
            return
        self.pontos.append([float(p[0]), float(p[1])])
        self.alturas.append(float(self._cota()))
        if len(self.pontos) < _CLIQUES[self.metodo]:
            viewport.update()
            return
        a, b = self.pontos[0], self.pontos[1]
        if self.metodo in (*FUROS, *PLATOS):
            self._furar(viewport, circulo(a, b) if self.metodo == "furo circular" else retangulo(a, b))
        elif self.metodo == "dois cliques":
            self._criar(viewport, self._pelo_centro({"ponto": [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2],
                                                     "largura": abs(b[0] - a[0]), "profundidade": abs(b[1] - a[1]), "angulo": 0.0}))
        elif self.metodo == "rotacionado":
            self._criar(viewport, {"ponto": a, "angulo": math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))})
        elif self.tipo == "telhado":
            self._telhado_retangular(viewport)
        elif self.tipo == "guarda":
            self._criar(viewport, {"pontos": retangulo(*self.pontos), "fechada": True})
        elif self.tipo == "moldura":                    # no sentido anti-horário: o perfil fica por dentro
            cantos = retangulo(*self.pontos)
            self._criar(viewport, {"pontos": cantos[:1] + cantos[:0:-1], "fechada": True, "face": "esquerda"})
        else:
            cantos = retangulo(*self.pontos)
            if min(math.dist(u, v) for u, v in zip(cantos, cantos[1:])) < 1e-3:
                viewport.flash_status(f"{self.name}: o retângulo precisa de largura e comprimento", 5000)
                self._limpar()
            elif self.tipo == "viga":
                self._criar(viewport, [{"pontos": [u, v]} for u, v in zip(cantos, cantos[1:] + cantos[:1])])
            else:
                self._criar(viewport, {"pontos": cantos, **({"fechada": True} if self.tipo in ("parede", "cortina") else {})})
        viewport.update()

    def _telhado_retangular(self, viewport):
        """Dois cantos opostos, ou um lado e a largura: o telhado guarda o retângulo e o ângulo."""
        a, b = self.pontos[0], self.pontos[1]
        angulo = 0.0
        if self.metodo == "retangular rotacionado":
            comp = math.dist(a, b)
            ux, uy = (b[0] - a[0]) / comp, (b[1] - a[1]) / comp
            c = self.pontos[2]
            largura = (c[0] - a[0]) * -uy + (c[1] - a[1]) * ux
            angulo = math.degrees(math.atan2(uy, ux))
            b = [a[0] + comp, a[1] + largura]
        self._criar(viewport, {"pontos": [list(a), list(b)], "angulo": angulo})

    def terminar(self, viewport, fechar=False):
        minimo = 3 if self.tipo in ("laje", "telhado", "membrana", "malha", "morph", "massa", "subregiao", "ambiente") or fechar or self.metodo == "contorno" else 2
        if self.metodo in ("furo poligonal", "platô poligonal") and len(self.pontos) >= 3:
            self._furar(viewport, list(self.pontos))
        elif len(self.pontos) >= minimo:
            onde = {"pontos": list(self.pontos)}
            if self.tipo in ("parede", "moldura", "guarda", "cortina", "divisa"):
                onde["fechada"] = fechar
            if self.metodo == "contorno":
                onde.update(fechada=True, forma_planta=FP.POLIGONAL)
            self._criar(viewport, onde)
        else:
            self._limpar()
        viewport.update()

    def _prontos(self, cena, onde, alturas):
        """(parâmetros, traçado) como o elemento os recebe, na criação e na prévia."""
        extra = {k: v for k, v in self.parametros.items() if v is not None and k not in ("fechada", "metodo", "shaft")}
        if self.tipo == "parede":
            if self.metodo != "trapezoidal":
                extra.pop("espessura_fim", None)
            elif not extra.get("espessura_fim"):
                raise ValueError("escolha a «Espessura no fim» na barra")
            if self.metodo in ("trapezoidal", "contorno"):      # só existem com estrutura básica e topo reto
                extra.update(estrutura="básica", forma_topo="reto" if self.metodo == "contorno"
                             else extra.get("forma_topo", "reto"), saliencias=[])
        poligonal = self.metodo in (None, "poligonal", "encadeada", "por pontos", "reta", "trapezoidal")
        sobe = [z - alturas[0] for z in alturas] if poligonal else []
        if self.tipo in INCLINAVEIS and any(abs(v) > 1e-6 for v in sobe):
            extra["cotas"] = sobe
        if self.nivel is not None:
            piso = E.pavimento(cena)
            # viga se mede pelo topo e telhado pela base: o ponto clicado é essa altura
            chave = {"viga": "topo", "telhado": "base"}.get(self.tipo)
            desloca = 0.0 if chave is None else extra.get(chave, piso["altura"])
            extra["z"] = self.nivel - desloca
        if self.tipo in ("parede", "viga") and isinstance(onde, dict) and G.desenhado_ao_contrario(onde["pontos"]):
            onde = {**onde, "pontos": onde["pontos"][::-1]}
            if extra.get("espessura_fim"):
                extra["espessura"], extra["espessura_fim"] = extra["espessura_fim"], extra["espessura"]
            if "cotas" in extra:                    # relativas ao 1º ponto, que agora é o último clique
                extra["cotas"] = [v - sobe[-1] for v in sobe[::-1]]
                extra["z"] = extra.get("z", E.pavimento(cena)["cota"]) + sobe[-1]
        if self.tipo == "malha":              # as cotas são relativas ao 1º ponto, que é a cota de «z»
            extra["z"] = alturas[0]
        return extra, onde

    def _criar(self, viewport, onde):
        try:
            extra, onde = self._prontos(viewport.scene, onde, self.alturas)
            if self.tipo == "parede" and isinstance(onde, dict):     # cada trecho é uma parede; os encontros se unem
                base = {"z": E.pavimento(viewport.scene)["cota"], **extra, **onde}
                extra.pop("cotas", None)
                onde = [{k: v for k, v in t.items() if k in ("pontos", "fechada", "z", "cotas", "forma_planta")} for t in E.trechos(base)]
            if isinstance(onde, list):
                E.criar_varios(viewport.scene, viewport.history, self.tipo, [{**extra, **o} for o in onde])
            else:
                novo = E.criar(viewport.scene, viewport.history, self.tipo, **{**extra, **onde})
                if self.tipo == "rampa":
                    d = E.dados(novo)
                    viewport.flash_status("Rampa: " + "; ".join([E.N.RP.resumo(d), *E.N.RP.avisos(d)]), 9000)
        except ValueError as erro:
            viewport.flash_status(f"{self.name}: {erro}", 6000)
        self._limpar()

    def _pilar_alinhado(self):
        """O clique só escolhe a parede (ou a borda da laje) e o ponto ao longo dela."""
        padrao = E.TIPOS["pilar"][3]
        p = {**padrao, **{k: v for k, v in self.parametros.items() if v is not None}}
        prof = p["largura"] if p["secao"] in G.REDONDAS else p["profundidade"]
        ponto, angulo = E.pilar_alinhado(self.janela.viewport.scene, self.pontos[0], self.metodo.split(": ", 1)[1],
                                         prof, self.alturas[0])
        return self._pelo_centro({"ponto": ponto, "angulo": angulo})

    def _com_padroes(self, **extra):
        return {**E.TIPOS[self.tipo][3], **{k: v for k, v in self.parametros.items() if v is not None}, **extra}

    def _pelo_centro(self, onde):
        """Estes métodos dizem onde fica o centro do pilar: o ponto de inserção sai do encaixe escolhido."""
        dx, dy = G.do_encaixe_ao_centro(self._com_padroes(**onde))
        return {**onde, "ponto": [onde["ponto"][0] - dx, onde["ponto"][1] - dy]}

    def _contorno_do_pilar(self):
        """O pilar no cursor antes do clique, com um x no ponto de encaixe."""
        ponto, p = self.cursor, self._com_padroes()
        if self.pontos:                                     # rotacionado: o segundo clique dá o ângulo
            ponto = self.pontos[0]
            p["angulo"] = math.degrees(math.atan2(self.cursor[1] - ponto[1], self.cursor[0] - ponto[0]))
        try:
            contorno, _furo = G._secao(p)
        except ValueError:
            return []
        dx, dy = G.do_encaixe_ao_centro(p)
        c, s, z = math.cos(math.radians(p["angulo"])), math.sin(math.radians(p["angulo"])), self._cota()
        pts = [QVector3D(ponto[0] + dx + u * c - v * s, ponto[1] + dy + u * s + v * c, z) for u, v in contorno]
        x = 0.25 * min(p["largura"], p["profundidade"])
        return [*zip(pts, pts[1:] + pts[:1]),
                *((QVector3D(ponto[0] - x, ponto[1] - k * x, z), QVector3D(ponto[0] + x, ponto[1] + k * x, z)) for k in (1, -1))]

    def _furar(self, viewport, contorno):
        try:
            if self.tipo == "malha":
                from . import aba_massa
                aba_massa.plato_desenhado(viewport, contorno)
            else:
                if self.parametros.get("shaft"):
                    n = len(E.furar_lajes(viewport.scene, viewport.history, contorno))
                    viewport.flash_status(f"Shaft: {n} laje(s) vazada(s)", 6000)
                else:
                    E.furar_laje(viewport.scene, viewport.history, contorno)
        except ValueError as erro:
            viewport.flash_status(f"{'Platô' if self.tipo == 'malha' else 'Furo na laje'}: {erro}", 6000)
        self._limpar()

    def _ambiente(self, viewport, ponto):
        extra = {k: v for k, v in self.parametros.items() if v is not None and k not in ("fechada", "metodo", "face")}
        if self.tipo == "ambiente":
            try:
                E.criar_ambiente_em(viewport.scene, viewport.history, (ponto.x(), ponto.y()), **extra)
            except ValueError as erro:
                viewport.flash_status(f"{self.name}: {erro}", 6000)
            viewport.update()
            return
        try:
            if not E.molduras_nos_ambientes(viewport.scene, viewport.history, (ponto.x(), ponto.y()), **extra):
                viewport.flash_status(f"{self.name}: este ambiente já tem um igual", 5000)
        except ValueError as erro:
            viewport.flash_status(f"{self.name}: {erro}", 6000)
        viewport.update()

    def _marcar_parede(self, viewport, ponto):
        """Laje por paredes: o clique põe ou tira a parede da seleção."""
        parede = E.parede_em(viewport.scene, ponto)
        if parede is None:
            viewport.flash_status(f"{self.name}: clique sobre uma parede do ArchBIM; Enter cria a laje", 5000)
            return
        selecao = viewport.scene.selection
        if parede in selecao:
            selecao.discard(parede)
        else:
            selecao.add(parede)
        n = sum(1 for g in selecao if (E.dados(g) or {}).get("tipo") == "parede")
        viewport.flash_status(f"{self.name}: {n} parede(s) selecionada(s); Enter cria a laje", 6000)
        viewport.update()

    def _na_laje(self, viewport, ponto):
        extra = {k: v for k, v in self.parametros.items() if v is not None and k not in ("fechada", "metodo")}
        try:
            E.guarda_na_laje(viewport.scene, viewport.history, (ponto.x(), ponto.y()), **extra)
        except ValueError as erro:
            viewport.flash_status(f"{self.name}: {erro}", 6000)
        viewport.update()

    def _vao(self, viewport, ponto):
        parede = E.parede_em(viewport.scene, ponto)
        if parede is None:
            viewport.flash_status(f"{self.name}: clique sobre uma parede do ArchBIM", 5000)
            return
        try:
            if self.tipo == "janela_canto":
                E.inserir_janela_de_canto(viewport.scene, viewport.history, parede, ponto, **self.parametros)
            else:
                E.inserir_vao(viewport.scene, viewport.history, self.tipo, parede, ponto, **self.parametros)
        except ValueError as erro:
            viewport.flash_status(f"{self.name}: {erro}", 6000)
        viewport.update()

    # ---- prévia ----------------------------------------------------------
    @property
    def preview_xray(self):
        return self.tipo == "parede"

    def _tracado_da_previa(self):
        """(traçado, alturas) das paredes já clicadas mais a que segue o cursor; None se ainda não há parede."""
        pontos, alturas = [list(p) for p in self.pontos], list(self.alturas)
        cursor = [float(v) for v in self.cursor[:2]]
        if self.metodo in CURVAS:
            return (self._arco(cursor), alturas) if len(pontos) == 2 else None
        if self.metodo == "retangular" or self.metodo == "retangular rotacionado" and len(pontos) == 2:
            return {"pontos": retangulo(*pontos, cursor), "fechada": True}, alturas
        fechada = self.cliques == 0 and len(pontos) >= 3 and math.dist(cursor, pontos[0]) < 0.05
        if not fechada and math.dist(cursor, pontos[-1]) > 1e-3:
            pontos.append(cursor)
            alturas.append(self.cursor_z if self.cursor_z is not None else self._z(-1))
        if self.metodo == "contorno":
            return ({"pontos": pontos, "fechada": True, "forma_planta": FP.POLIGONAL}, alturas) if len(pontos) > 2 else None
        return ({"pontos": pontos, "fechada": fechada}, alturas) if len(pontos) > 1 else None

    def _paredes_em_construcao(self):
        """(faces, arestas) das paredes do comando em andamento, que a vista mostra em raio X até ele terminar."""
        if self.tipo != "parede" or not self.pontos or self.cursor is None:
            return [], []
        cena = self.janela.viewport.scene
        chave = repr((self.metodo, self.pontos, self.alturas, tuple(self.cursor), self.cursor_z, self.nivel, self.giro,
                      self.parametros, E.pavimento(cena)))
        if chave != self._previa[0]:                        # a vista pergunta várias vezes por quadro
            self._previa = (chave, *self._montar_previa(cena))
        return self._previa[1:]

    def _montar_previa(self, cena):
        cena = copy.copy(cena)
        cena.materials = dict(cena.materials)               # a prévia não registra material no projeto
        try:
            tracado = self._tracado_da_previa()
            if tracado is None:
                return [], []
            extra, onde = self._prontos(cena, *tracado)
            d = E._novo_dado(cena, "parede", {**extra, **onde})
            try:
                grupos = [E._solido(d, "")]                 # uma parede só: os cantos já saem em meia-esquadria
            except ValueError:                              # oitão e topo inclinado só existem trecho a trecho
                grupos = [E._solido(t, "") for t in E.trechos(d)]
        except ValueError:                                  # ainda não forma uma parede: fica só o traço
            return [], []
        return ([f for g in grupos for f in g.mesh.faces],
                [(a.v0.position, a.v1.position) for g in grupos for a in g.mesh.edges if not (a.soft or a.hidden)])

    def preview_faces(self):
        return self._paredes_em_construcao()[0]

    def value_label(self):
        """Junto do cursor: antes do 1º clique, a cota que ele vai fixar; depois, o comprimento do trecho."""
        if self.tipo in PLANAS and not self.pontos and self.cursor is not None and self._cota_mostrada is not None:
            z = self._cota_mostrada
            return f"cota {z:+.2f} m".replace(".", ","), QVector3D(self.cursor[0], self.cursor[1], z)
        if self.diagonal_span or self.metodo in _CLIQUES or self.metodo == "furo circular":
            trechos = self._traco()          # retângulo e raio: só enquanto é um traço
            if len(trechos) != 1:
                return None
            a, b = trechos[0]
        elif not self.pontos or self.cursor is None:
            return None
        else:                                           # o trecho que segue o cursor, em todos os trechos
            fim = self.cursor_z if self.cursor_z is not None else self._z(-1)
            a = QVector3D(self.pontos[-1][0], self.pontos[-1][1], self._z(-1))
            b = QVector3D(self.cursor[0], self.cursor[1], fim)
        from core.units import fmt_len
        return fmt_len((b - a).length()), (a + b) * 0.5

    def rubber_band_lines(self):
        return [*self._traco(), *self._paredes_em_construcao()[1]]

    def _traco(self):
        if self.tipo == "pilar" and self.cursor is not None and self.metodo in (None, "simples", "rotacionado"):
            return self._contorno_do_pilar()
        if not self.pontos or self.cursor is None:
            return []
        z = self._cota()
        fim = self.cursor_z if self.cursor_z is not None else self._z(-1)
        pts = [QVector3D(x, y, h) for (x, y), h in zip([*self.pontos, self.cursor], [*self.alturas, fim])]
        if self.metodo in ("retangular", "furo retangular", "platô retangular") or self.metodo == "retangular rotacionado" and len(self.pontos) == 2:
            cantos = retangulo(*self.pontos, self.cursor)
            pts = [QVector3D(x, y, z) for x, y in cantos + cantos[:1]]
        elif self.metodo == "furo circular":
            cantos = circulo(self.pontos[0], self.cursor)
            pts = [QVector3D(x, y, z) for x, y in cantos + cantos[:1]]
        elif self.metodo in CURVAS and len(self.pontos) == 2:
            try:
                arco = self._arco(self.cursor)
                pts = [QVector3D(x, y, z) for x, y in arco["pontos"] + (arco["pontos"][:1] if arco["fechada"] else [])]
            except ValueError:
                pass                                        # ainda em linha reta: mostra os cliques
        elif self.metodo == "contorno" and len(pts) > 2:
            pts.append(pts[0])
        linhas = list(zip(pts, pts[1:]))
        if self.tipo == "moldura" and self.metodo == "encadeada":       # mostra para que lado o perfil sai
            lado = -1 if self.parametros.get("face") == "direita" else 1
            folga = lado * max(self.parametros.get("saliencia") or 0.0, 0.08)
            for a, b in zip(pts, pts[1:]):
                dx, dy = b.x() - a.x(), b.y() - a.y()
                comp = math.hypot(dx, dy)
                if comp > 1e-3:
                    n = QVector3D(-dy / comp * folga, dx / comp * folga, 0)
                    linhas.append((a + n, b + n))
        return linhas


def cor_do_eixo(direcao):
    """Cor do eixo X, Y ou Z paralelo a ``direcao``; None quando é inclinada."""
    if direcao.length() < 1e-9:
        return None
    u = direcao.normalized()
    for nome in ("x", "y", "z"):
        if abs(QVector3D.dotProduct(u, axes.axis(nome))) > 0.99999:
            return AXIS_COLORS[nome]
    return None


class LinhaAuxiliar(Tool):
    """Linha de construção infinita em qualquer direção: por dois pontos, ou X/Y/Z com um clique."""
    uses_snap = True
    magnetic_axis_deg = 5.0
    NOMES = {"livre": "Linha auxiliar", "h": "Auxiliar horizontal", "v": "Auxiliar vertical", "z": "Auxiliar de prumo (Z)"}

    def __init__(self, janela, modo="livre") -> None:
        self.janela, self.modo = janela, modo
        self.name = self.NOMES[modo]
        self.inicio = self.cursor = None

    def on_activate(self, viewport) -> None:
        self.inicio = self.cursor = None
        viewport.flash_status(
            f"{self.name}: " + ("clique dois pontos da linha" if self.modo == "livre" else "clique por onde passa"), 8000)

    def on_deactivate(self, viewport) -> None:
        self.inicio = self.cursor = None

    def on_cancel(self, viewport) -> None:
        self.inicio = self.cursor = None
        viewport.update()

    @property
    def start_point(self):
        return self.inicio

    def drag_plane(self, viewport):
        z = self.inicio.z() if self.inicio is not None else E.pavimento(viewport.scene)["cota"]
        return QVector3D(0, 0, z), QVector3D(0, 0, 1)

    def _ponto(self, ctx):
        kind = ctx.snap.kind if ctx.snap is not None else "none"
        eixo = getattr(ctx.snap, "axis", None)
        w = ctx.world
        if kind in PONTOS or kind == "polar" or eixo == "z":
            return QVector3D(w)                      # o ponto fica onde está, em x, y e z
        p = grade(ctx.viewport.scene, (w.x(), w.y()), kind, eixo)
        casca = getattr(self.janela, "_casca", None)
        if self.inicio is not None and getattr(casca, "orto", False):
            p = ortogonal((self.inicio.x(), self.inicio.y()), p)
        return QVector3D(p[0], p[1], w.z())

    def on_hover(self, ctx: ToolContext) -> None:
        self.cursor = self._ponto(ctx)

    def on_click(self, ctx: ToolContext) -> None:
        p = self._ponto(ctx)
        if self.modo != "livre":
            guia = Guide(p, QVector3D(*{"h": (1, 0, 0), "v": (0, 1, 0), "z": (0, 0, 1)}[self.modo]))
        elif self.inicio is None:
            self.inicio = p
            return
        elif (p - self.inicio).length() < 1e-3:
            return
        else:
            guia = Guide(self.inicio, p - self.inicio)
        ctx.viewport.history.execute(AddGuideCommand(guia))
        self.inicio = self.cursor = None
        ctx.viewport.update()

    @property
    def wireframe_color(self):
        cor = None
        if self.inicio is not None and self.cursor is not None:
            cor = cor_do_eixo(self.cursor - self.inicio)
        return (*(cor or (0.27, 0.35, 0.47)), 1.0)

    def rubber_band_lines(self):
        if self.inicio is None or self.cursor is None:
            return []
        return [(self.inicio, self.cursor)]


class PuxarArchBIM(PushPullTool):
    """Empurrar/Puxar que, sobre uma parede do ArchBIM (sem entrar no grupo), muda a altura dela.

    Com várias paredes selecionadas, todas sobem juntas. O telhado por cima recorta o que passar dele.
    """

    def __init__(self, casca) -> None:
        super().__init__()
        self.casca, self.paredes = casca, []
        self._base_z, self._dz, self._ancora = 0.0, 0.0, None

    def on_click(self, ctx: ToolContext) -> None:
        if self.paredes:
            return self._levantar(ctx.viewport, self._altura_do_cursor(ctx))
        grupo = None if self.dragging else self._hover_group
        if grupo is None or (E.dados(grupo) or {}).get("tipo") != "parede":
            return super().on_click(ctx)
        cena = ctx.viewport.scene
        escolhidas = [g for g in cena.selection if (E.dados(g) or {}).get("tipo") == "parede"]
        self.paredes = escolhidas if grupo in escolhidas else [grupo]
        self._ancora, self._dz = QVector3D(ctx.world), 0.0
        ctx.viewport.set_hover(None)
        ctx.viewport.flash_status("Altura da parede: mova e clique, ou digite quanto sobe (negativo desce)", 8000)

    def _altura_do_cursor(self, ctx):
        """Quanto a reta vertical pela âncora subiu até o ponto mais perto do raio do cursor."""
        origem, d = ctx.viewport._pixel_to_ray(ctx.screen.x(), ctx.screen.y())
        if origem is None or d is None:
            return self._dz
        d = d.normalized()
        w = self._ancora - origem
        b, dw = d.z(), QVector3D.dotProduct(d, w)
        den = 1.0 - b * b
        return self._dz if den < 1e-6 else (b * dw - w.z()) / den

    def on_hover(self, ctx: ToolContext) -> None:
        if not self.paredes:
            return super().on_hover(ctx)
        self._dz = self._altura_do_cursor(ctx)
        h = E.dados(self.paredes[0])["altura"] + self._dz
        ctx.viewport.flash_status(f"Altura: {h:.2f} m ({self._dz:+.2f})", 4000)
        ctx.viewport.update()

    def on_double_click(self, ctx: ToolContext) -> None:
        if not self.paredes:
            super().on_double_click(ctx)

    def on_release(self, viewport) -> None:
        if not self.paredes:
            super().on_release(viewport)

    def on_value(self, viewport, value) -> bool:
        if not self.paredes:
            return super().on_value(viewport, value)
        self._levantar(viewport, float(value))
        return True

    def on_cancel(self, viewport) -> None:
        self.paredes = []
        super().on_cancel(viewport)

    def on_deactivate(self, viewport) -> None:
        self.paredes = []
        super().on_deactivate(viewport)

    def rubber_band_lines(self):
        if not self.paredes:
            return super().rubber_band_lines()
        linhas = []
        for g in self.paredes:
            d = E.dados(g)
            z = d["z"] + d.get("elevacao", 0.0) + d["altura"] + self._dz
            m = g.xform
            pts = [m.map(QVector3D(x, y, z)) for x, y in E.eixo(d)]
            if d.get("fechada"):
                pts.append(pts[0])
            linhas += list(zip(pts, pts[1:]))
        return linhas

    def _levantar(self, viewport, dz):
        paredes, self.paredes = self.paredes, []
        if abs(dz) < 0.005:
            return
        erros = self.casca.levantar_paredes(paredes, dz)
        viewport.flash_status("\n".join(erros) if erros else f"{len(paredes)} parede(s): altura {dz:+.2f} m", 6000)
        viewport.update()


class EscolherElemento(Tool):
    """Um clique aponta o elemento que serve de limite, de apoio…; Esc desiste."""

    uses_snap = False

    def __init__(self, titulo, ao_clicar) -> None:
        self.name, self.ao_clicar = titulo, ao_clicar

    def on_activate(self, viewport) -> None:
        viewport.setCursor(Qt.PointingHandCursor)
        viewport.flash_status(f"{self.name} (Esc sai)", 15000)

    def on_deactivate(self, viewport) -> None:
        viewport.unsetCursor()

    def on_click(self, ctx: ToolContext) -> None:
        grupo = ctx.viewport.pick_group(ctx.screen.x(), ctx.screen.y())
        if grupo is None or not E.dados(grupo):
            ctx.viewport.flash_status(f"{self.name}: clique num elemento do ArchBIM", 5000)
            return
        ctx.viewport.set_active_tool(None)
        self.ao_clicar(grupo)


class CentroDaMatriz(Tool):
    """Um clique escolhe o centro da matriz polar ou radial."""

    def __init__(self, ao_clicar) -> None:
        self.ao_clicar = ao_clicar

    def on_activate(self, viewport) -> None:
        pass

    def on_deactivate(self, viewport) -> None:
        pass

    def on_hover(self, ctx: ToolContext) -> None:
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        centro = QVector3D(ctx.world)
        ctx.viewport.set_active_tool(None)
        self.ao_clicar(centro)
