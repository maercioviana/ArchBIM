# SPDX-License-Identifier: GPL-3.0-or-later
"""Cortes verticais: o plano sempre contém o eixo Z e gira em torno dele.

O ângulo é o da linha de corte na planta: 0° ao longo de X, 90° ao longo de Y.
O lado da normal do plano é o escondido (o de quem olha).
"""
import math

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPen, QVector3D
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout

from core.history import (CompoundCommand, MoveSectionPlanesCommand, PlaceSectionPlaneCommand,
                          ReverseSectionPlaneCommand, RotateSectionPlanesCommand, SetActiveSectionCommand)
from core.section import SectionPlane, next_symbol
from tools.base import Tool, ToolContext
from tools.select import SelectTool

from . import elementos as E
from . import elevacoes as EL

COR = "#1f5f99"
_INTERNOS = ("Planta ArchBIM", "Forro ArchBIM", EL.CORTE_ELEVACAO)
Z = QVector3D(0, 0, 1)


def vertical(plano):
    return abs(plano.normal.z()) < 1e-3


def cortes(cena):
    """Os cortes verticais do projeto (os planos internos da planta e das elevações ficam de fora)."""
    return [s for s in cena.section_planes if vertical(s) and not any(
        s.name == b or s.name.startswith(b + " · ") for b in _INTERNOS)]


def angulo(plano):
    """Ângulo da linha de corte na planta, de 0 a 180 graus."""
    a = math.degrees(math.atan2(plano.normal.x(), -plano.normal.y())) % 180.0
    return 0.0 if a > 179.9995 else a


def guinada(plano):
    """Câmera do lado escondido, olhando de frente para o corte."""
    return math.atan2(plano.normal.y(), plano.normal.x())


def direcao(graus):
    r = math.radians(graus)
    return math.cos(r), math.sin(r)


def criar(cena, historia, a, d, lado, ativar=True):
    """Corte pela linha que passa em ``a`` com direção ``d``, olhando para o lado de ``lado`` (tudo em XY).

    Com ``ativar`` falso, a vista continua com o corte que já estava (planta e elevações).
    """
    comp = math.hypot(*d)
    if comp < 1e-9:
        raise ValueError("a linha de corte precisa de uma direção")
    nx, ny = -d[1] / comp, d[0] / comp
    afastado = (lado[0] - a[0]) * nx + (lado[1] - a[1]) * ny
    if abs(afastado) < 0.01:
        raise ValueError("clique de um dos lados da linha, para onde o corte deve olhar")
    s = 1.0 if afastado > 0 else -1.0
    letra = next_symbol(cena.section_planes)
    plano = SectionPlane(QVector3D(a[0], a[1], 0), QVector3D(-nx * s, -ny * s, 0),
                         name=f"Corte {letra}-{letra}", symbol=letra, hidden=True)
    anterior = cena.active_section()
    comandos = [PlaceSectionPlaneCommand(plano)]
    if not ativar:
        comandos.append(SetActiveSectionCommand(anterior))
    E._executar(historia, CompoundCommand(comandos))
    cena.selection.clear()
    return plano


def ajustar(cena, historia, plano, graus, deslocar=0.0, inverter=False):
    """Gira em torno de Z (pelo ponto do corte), desloca para onde ele olha e/ou inverte o lado."""
    comandos = []
    giro = graus - angulo(plano)
    if abs(giro) > 1e-6:
        comandos.append(RotateSectionPlanesCommand([plano], QVector3D(plano.point), Z, giro))
    if abs(deslocar) > 1e-6:
        r = math.radians(giro)
        n = plano.normal
        olha = QVector3D(-(n.x() * math.cos(r) - n.y() * math.sin(r)), -(n.x() * math.sin(r) + n.y() * math.cos(r)), 0)
        comandos.append(MoveSectionPlanesCommand([plano], olha * deslocar))
    if inverter:
        comandos.append(ReverseSectionPlaneCommand(plano))
    if comandos:
        E._executar(historia, CompoundCommand(comandos))


class DialogoCorte(QDialog):
    def __init__(self, dono, plano):
        super().__init__(dono)
        self.setWindowTitle(plano.name or "Corte")
        f = QFormLayout(self)
        self.graus = QDoubleSpinBox()
        self.graus.setRange(0.0, 180.0)
        self.graus.setDecimals(2)
        self.graus.setSuffix(" °")
        self.graus.setValue(angulo(plano))
        self.deslocar = QDoubleSpinBox()
        self.deslocar.setRange(-1000.0, 1000.0)
        self.deslocar.setDecimals(3)
        self.deslocar.setSingleStep(0.1)
        self.deslocar.setSuffix(" m")
        self.inverter = QCheckBox("olhar para o outro lado")
        f.addRow("Ângulo em Z (0 = eixo X, 90 = eixo Y):", self.graus)
        f.addRow("Deslocar (+ para onde olha):", self.deslocar)
        f.addRow(self.inverter)
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.button(QDialogButtonBox.Cancel).setText("Cancelar")
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        f.addRow(botoes)


# ---- ferramenta ---------------------------------------------------------------
def _de_frente(camera):
    """Vista paralela e na horizontal (elevação ou corte)."""
    return not camera.perspective and abs(camera.pitch) < 0.02


class Corte(Tool):
    """Substitui o Plano de Seção da base: 1º ponto, direção (clique, ângulo digitado ou setas) e lado."""

    name = "Section Plane"                  # o nome da ação do menu e do atalho
    uses_snap = True
    vcb_label = "Ângulo"
    icon = "section"

    def __init__(self, casca) -> None:
        self.casca = casca
        self.travado = None                  # direção escolhida pelas setas ou digitada
        self._zerar()

    def _zerar(self):
        self.a = self.d = self.cursor = None

    def on_activate(self, viewport) -> None:
        self._zerar()
        self.travado, self.viewport = None, viewport
        viewport.flash_status("Corte: clique um ponto da linha, depois a direção (ou digite o ângulo; "
                              "→ eixo X, ← eixo Y) e o lado para onde olhar", 12000)

    def on_deactivate(self, viewport) -> None:
        self._zerar()

    def on_cancel(self, viewport) -> None:
        self._zerar()
        self.travado = None
        viewport.update()

    @property
    def start_point(self):
        return self.a if self.d is None else None

    def on_back(self, viewport) -> bool:
        if self.a is None:
            return False
        if self.d is None or self.travado is not None or _de_frente(viewport.camera):
            self.a = None                    # a direção não veio de um clique
        self.d = None
        return True

    def drag_plane(self, viewport):
        camera = viewport.camera
        if _de_frente(camera):
            return QVector3D(camera.target), QVector3D(math.cos(camera.yaw), math.sin(camera.yaw), 0)
        return QVector3D(0, 0, E.pavimento(viewport.scene)["cota"]), Z

    def on_key(self, viewport, key, modifiers) -> bool:
        eixos = {Qt.Key_Right: (1.0, 0.0), Qt.Key_Left: (0.0, 1.0), Qt.Key_Down: None}
        if key not in eixos:
            return False
        self.travado = eixos[key]
        if self.a is not None:
            self.d = self.travado
        viewport.update()
        return True

    def on_value(self, viewport, value: float) -> bool:
        self.travado = direcao(value)
        if self.a is not None:
            self.d = self.travado
        viewport.update()
        return True

    def _livre(self, p):
        """Direção do 1º ponto até ``p``, grudando em X e Y a menos de 3 graus."""
        dx, dy = p.x() - self.a.x(), p.y() - self.a.y()
        if math.hypot(dx, dy) < 0.05:
            return None
        if abs(dy) < abs(dx) * 0.0524:
            return 1.0, 0.0
        if abs(dx) < abs(dy) * 0.0524:
            return 0.0, 1.0
        return dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)

    def on_hover(self, ctx: ToolContext) -> None:
        self.cursor = QVector3D(ctx.world)
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        p, vp = QVector3D(ctx.world), ctx.viewport
        if self.a is None:
            self.a = p
            if self.travado is not None:
                self.d = self.travado
            elif _de_frente(vp.camera):          # de frente, o corte entra perpendicular à tela
                self.d = math.cos(vp.camera.yaw), math.sin(vp.camera.yaw)
        elif self.d is None:
            self.d = self._livre(p)
        else:
            camera = vp.camera
            documento = _de_frente(camera) or EL._em_planta(camera)
            try:
                plano = criar(vp.scene, vp.history, (self.a.x(), self.a.y()), self.d, (p.x(), p.y()),
                              ativar=not documento)
            except ValueError as erro:
                vp.flash_status(f"Corte: {erro}", 6000)
                return
            self._zerar()
            self.casca.corte_criado(plano)
        vp.update()

    def rubber_band_lines(self):
        if self.cursor is None:
            return []
        a = self.a if self.a is not None else self.cursor
        d = self.d or (self._livre(self.cursor) if self.a is not None else self.travado)
        if d is None:
            return []
        caixa = EL.limites(self.viewport.scene)
        z0 = E.pavimento(self.viewport.scene)["cota"]
        z1 = max(caixa[5], z0 + 3.0) if caixa else z0 + 3.0
        meio = QVector3D(a.x(), a.y(), z0)
        u = QVector3D(d[0], d[1], 0).normalized()
        p, q = meio - u * 5, meio + u * 5
        alto = Z * (z1 - z0)
        linhas = [(p, q), (q, q + alto), (q + alto, p + alto), (p + alto, p)]
        if self.d is not None:                   # seta para o lado escolhido
            n = QVector3D(-u.y(), u.x(), 0)
            if QVector3D.dotProduct(self.cursor - meio, n) < 0:
                n = -n
            linhas += [(meio, meio + n), (meio + n, meio + n * 0.7 + u * 0.2), (meio + n, meio + n * 0.7 - u * 0.2)]
        return linhas


# ---- marcas sobre a vista -------------------------------------------------
def _linha(plano, caixa):
    """As duas pontas da linha de corte, um pouco além do modelo."""
    nx, ny = plano.normal.x(), plano.normal.y()
    ux, uy = -ny, nx
    x0, y0, x1, y1 = (caixa[0], caixa[1], caixa[3], caixa[4]) if caixa else (-4.0, -4.0, 4.0, 4.0)
    px, py = plano.point.x(), plano.point.y()
    ts = [(x - px) * ux + (y - py) * uy for x in (x0, x1) for y in (y0, y1)]
    return [(px + ux * t, py + uy * t) for t in (min(ts) - 0.8, max(ts) + 0.8)]


def _na_tela(vista, cena, plano):
    """As duas pontas da linha de corte em pixels da planta, ou None."""
    z = E.pavimento(cena)["cota"]
    tela = [vista._world_to_pixel(QVector3D(x, y, z)) for x, y in _linha(plano, EL.limites(cena))]
    return None if None in tela else tela


def linha_sob(vista, cena, x, y, folga=6.0):
    """O corte cuja linha (ou seta) passa sob o pixel, só na planta."""
    if not EL._em_planta(vista.camera):
        return None
    for plano in reversed(cortes(cena)):
        tela = _na_tela(vista, cena, plano)
        if tela is None:
            continue
        (ax, ay), (bx, by) = tela[0][:2], tela[1][:2]
        comp = math.hypot(bx - ax, by - ay) or 1.0
        ux, uy = (bx - ax) / comp, (by - ay) / comp
        t = (x - ax) * ux + (y - ay) * uy
        d = abs((x - ax) * uy - (y - ay) * ux)
        if -14 <= t <= comp + 14 and d <= (20.0 if t <= 10 or t >= comp - 10 else folga):     # nas pontas, a seta
            return plano
    return None


class ArrastarCorte(QObject):
    """Na planta, com a seta de seleção: pegar a linha de corte e arrastar desloca o corte, sem girar.

    Clique sem arrastar segue para o programa: a parede sob a linha continua selecionável.
    """

    def __init__(self, casca):
        super().__init__(casca.janela.viewport)
        self.casca, self.vp = casca, casca.janela.viewport
        self.preso = None                   # (plano, pixel do clique, ponto do clique no piso)
        self.repassando = False
        self.vp._archbim_corte = None       # (plano sob o cursor, deslocamento em metros)
        self.vp.installEventFilter(self)

    def _piso(self, p):
        z = E.pavimento(self.casca.cena)["cota"]
        return self.vp._ray_hit_plane((p.x(), p.y()), (QVector3D(0, 0, z), Z))

    def _sob(self, p):
        if not (self.vp.active_tool is None or isinstance(self.vp.active_tool, SelectTool)):
            return None
        return linha_sob(self.vp, self.casca.cena, p.x(), p.y())

    def _marcar(self, plano, desloca=0.0):
        novo = None if plano is None else (plano, desloca)
        if novo == self.vp._archbim_corte:
            return
        if plano is None:
            self.vp.unsetCursor()
        self.vp._archbim_corte = novo
        self.vp.update()

    def _repassar(self, p):
        self.repassando = True
        try:
            for tipo, botoes in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
                QApplication.sendEvent(self.vp, QMouseEvent(tipo, p, self.vp.mapToGlobal(p), Qt.LeftButton, botoes,
                                                            Qt.NoModifier))
        finally:
            self.repassando = False

    def eventFilter(self, _obj, ev):
        t = ev.type()
        if self.repassando:
            return False
        if self.preso is None:
            if t == QEvent.MouseMove and not ev.buttons():
                plano = self._sob(ev.position())
                self._marcar(plano)
                if plano is not None:
                    self.vp.setCursor(Qt.SizeAllCursor)
                    return True
            elif t == QEvent.Leave:
                self._marcar(None)
            elif t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton and not ev.modifiers():
                plano, ponto = self._sob(ev.position()), self._piso(ev.position())
                if plano is not None and ponto is not None:
                    self.preso = plano, QPointF(ev.position()), ponto
                    return True
            return False
        plano, inicio, ponto = self.preso
        if t == QEvent.MouseMove:
            p = ev.position()
            if not ev.buttons() & Qt.LeftButton:             # a soltura se perdeu fora da janela
                self.preso = None
                self._marcar(None)
                return False
            agora = self._piso(p)
            if agora is not None and math.hypot(p.x() - inicio.x(), p.y() - inicio.y()) >= 4:
                self._marcar(plano, round(QVector3D.dotProduct(agora - ponto, plano.normal), 2))
            return True
        if t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
            moveu = math.hypot(ev.position().x() - inicio.x(), ev.position().y() - inicio.y()) >= 4
            agora = self._piso(ev.position())
            desloca = round(QVector3D.dotProduct(agora - ponto, plano.normal), 2) if moveu and agora is not None else 0.0
            self.preso = None
            self._marcar(None)
            if desloca:
                self.casca.mover_corte(plano, desloca)
            elif not moveu:
                self._repassar(inicio)
            return True
        if t in (QEvent.KeyPress, QEvent.ShortcutOverride) and ev.key() == Qt.Key_Escape:
            ev.accept()
            self.preso = None
            self._marcar(None)
            return True
        return False


def desenhar(g, vista, cena):
    """Na planta, a linha com setas e letra; de frente, a linha vertical dos cortes perpendiculares."""
    camera = vista.camera
    planta, frente = EL._em_planta(camera), _de_frente(camera)
    if not (planta or frente):
        return
    g.save()
    g.setBrush(Qt.NoBrush)
    caixa = EL.limites(cena)
    z = E.pavimento(cena)["cota"]
    sob, desloca = getattr(vista, "_archbim_corte", None) or (None, 0.0)
    for plano in cortes(cena):
        letra = plano.symbol or "?"
        if planta:
            n = plano.normal * (desloca if plano is sob else 0.0)
            pontas = [(x + n.x(), y + n.y()) for x, y in _linha(plano, caixa)]
            tela = [vista._world_to_pixel(QVector3D(x, y, z)) for x, y in pontas]
            if None in tela:
                continue
            g.setPen(QPen(QColor(COR), 3.0 if plano is sob else 1.4, Qt.DashDotLine))
            g.drawLine(QPointF(tela[0][0], tela[0][1]), QPointF(tela[1][0], tela[1][1]))
            if plano is sob and desloca:
                EL._rotulo(g, (tela[0][0] + tela[1][0]) / 2 + 8, (tela[0][1] + tela[1][1]) / 2 - 8,
                           f"{abs(desloca):.2f} m".replace(".", ","), COR)
            for (x, y), q in zip(pontas, tela):
                r = vista._world_to_pixel(QVector3D(x - plano.normal.x(), y - plano.normal.y(), z))
                if r is None:
                    continue
                comp = math.hypot(r[0] - q[0], r[1] - q[1]) or 1.0
                fx, fy = (r[0] - q[0]) / comp, (r[1] - q[1]) / comp        # para onde olha
                g.setPen(QPen(QColor(COR), 2))
                ponta = QPointF(q[0] + fx * 18, q[1] + fy * 18)
                g.drawLine(QPointF(q[0], q[1]), ponta)
                for s in (1, -1):
                    g.drawLine(ponta, QPointF(ponta.x() - fx * 7 - fy * 5 * s, ponta.y() - fy * 7 + fx * 5 * s))
                EL._rotulo(g, q[0] - fx * 14 - 5, q[1] - fy * 14 + 8, letra, COR)
        else:
            olho = math.cos(camera.yaw), math.sin(camera.yaw)
            if abs(plano.normal.x() * olho[0] + plano.normal.y() * olho[1]) > 0.02:
                continue                                             # só os perpendiculares à tela
            q = vista._world_to_pixel(QVector3D(plano.point.x(), plano.point.y(), camera.target.z()))
            if q is None:
                continue
            g.setPen(QPen(QColor(COR), 1.4, Qt.DashDotLine))
            g.drawLine(QPointF(q[0], 30), QPointF(q[0], vista.height() - 8))
            EL._rotulo(g, q[0] - 5, 28, letra, COR)
    g.restore()
