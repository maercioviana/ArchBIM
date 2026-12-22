# SPDX-License-Identifier: GPL-3.0-or-later
"""Comando Chanfrar / Bolear: clicar nas arestas ou segmentos, com a caixa de diálogo das medidas aberta ao lado."""
import math

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QMatrix4x4, QPainter, QPen, QPolygonF, QVector3D as V
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QLabel, QPushButton, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from core.geometry import Face as FacePrevia
from core.mesh import Edge, Face
from tools.base import Tool, ToolContext

from . import chanfro as C
from . import elementos as E
from .janela_edicao import _COTA, _TRACO, Desenho


class DesenhoChanfro(QWidget):
    """O canto visto de frente, com o corte e as medidas."""

    def __init__(self, ler):
        super().__init__()
        self.ler = ler
        self.setMinimumSize(300, 190)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#fafafa"))
        m = self.ler()
        try:
            a, b = C.recuos(m, math.pi / 2)               # em cima (lado 1) e na lateral (lado 2)
        except ValueError as erro:
            p.setPen(QColor("#c62828"))
            p.drawText(self.rect().adjusted(10, 10, -10, -10), Qt.AlignCenter | Qt.TextWordWrap, str(erro))
            p.end()
            return
        k = 75 / max(a, b, 1e-6)
        canto = QPointF(self.width() - 95, 38)
        esq, baixo = canto - QPointF(a * k, 0), canto + QPointF(0, b * k)
        if m["forma"] == C.CURVO:
            n = m["segmentos"]
            centro = QPointF(esq.x(), baixo.y())
            corte = [centro + QPointF(math.sin(t), -math.cos(t)) * (a * k)
                     for t in (math.pi / 2 * i / n for i in range(n + 1))]
        else:
            corte = [esq, baixo]
        fundo = self.height() - 14
        p.setPen(QPen(_TRACO, 1.5))
        p.setBrush(QColor("#d7ccc8"))
        p.drawPolygon(QPolygonF([QPointF(24, 38), *corte, QPointF(canto.x(), fundo), QPointF(24, fundo)]))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#90a4ae"), 1, Qt.DashLine))
        p.drawPolyline(QPolygonF([esq, canto, baixo]))

        def mm(x):
            return QLocale(QLocale.Portuguese, QLocale.Brazil).toString(x * 1000, "f", 1) + " mm"
        if m["forma"] == C.CURVO:
            p.setPen(QPen(_COTA, 1))
            meio = corte[len(corte) // 2]
            p.drawLine(centro, meio)
            p.drawText(QRectF(centro.x() - 130, centro.y() - 2, 126, 18), Qt.AlignRight, "raio " + mm(m["raio"]))
        else:
            Desenho._cota(p, canto, esq, mm(a), 12)
            Desenho._cota(p, baixo, canto, mm(b), 12)
            if m["medida"] == "reta":
                p.setPen(QPen(_COTA, 2))
                p.drawLine(esq, baixo)
                p.drawText(QRectF(esq.x() - 60, baixo.y() - 8, 110, 18), Qt.AlignCenter, "reta " + mm(m["valor"]))
            elif m["medida"] == "angulo":
                p.setPen(QPen(_COTA, 1))
                p.drawText(QRectF(esq.x() - 60, esq.y() + 4, 56, 18), Qt.AlignRight, f"{m['graus']:g}°".replace(".", ","))
        p.end()


def _milimetros(valor):
    w = QDoubleSpinBox()
    w.setLocale(QLocale(QLocale.Portuguese, QLocale.Brazil))
    w.setDecimals(1)
    w.setRange(C.MINIMO * 1000, 100000.0)
    w.setSingleStep(1.0)
    w.setSuffix(" mm")
    w.setValue(valor * 1000)
    return w


class JanelaChanfro(QDialog):
    """As medidas do corte; fica aberta enquanto se escolhem as arestas."""

    def __init__(self, ferramenta):
        super().__init__(ferramenta.casca.janela, Qt.Tool)
        self.ferramenta = ferramenta
        self.setWindowTitle("Chanfrar / Bolear")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        m = {**C.PADRAO, **FerramentaChanfro.medidas}
        v = QVBoxLayout(self)
        dica = QLabel("Clique nas arestas ou nos segmentos, um por um. Clicar de novo tira da escolha; "
                      "dois cliques escolhem a sequência inteira.")
        dica.setWordWrap(True)
        v.addWidget(dica)
        self.sequencia = QCheckBox("Cada clique escolhe a sequência inteira (contorno)")
        v.addWidget(self.sequencia)
        tipos = QHBoxLayout()
        self.reto, self.curvo = QRadioButton("Reto (chanfro)"), QRadioButton("Curvo (boleado)")
        (self.curvo if m["forma"] == C.CURVO else self.reto).setChecked(True)
        tipos.addWidget(self.reto)
        tipos.addWidget(self.curvo)
        v.addLayout(tipos)
        self.forma = QFormLayout()
        self.medida = QComboBox()
        for chave, rotulo in C.RETOS.items():
            self.medida.addItem(rotulo, chave)
        self.medida.setCurrentIndex(self.medida.findData(m["medida"]))
        self.valor, self.valor2, self.raio = (_milimetros(m[k]) for k in ("valor", "valor2", "raio"))
        self.graus = QDoubleSpinBox()
        self.graus.setLocale(self.valor.locale())
        self.graus.setDecimals(1)
        self.graus.setRange(1.0, 179.0)
        self.graus.setSuffix(" °")
        self.graus.setValue(m["graus"])
        self.inverter = QCheckBox("Trocar os lados")
        self.inverter.setChecked(m["inverter"])
        self.segmentos = QSpinBox()
        self.segmentos.setRange(2, 64)
        self.segmentos.setValue(m["segmentos"])
        self.segmentos.setToolTip("Quantas facetas formam a curva: mais facetas, curva mais lisa")
        for rotulo, w in (("Medir por:", self.medida), ("Tamanho:", self.valor), ("Distância 2:", self.valor2),
                          ("Ângulo:", self.graus), ("", self.inverter), ("Raio (mínimo 0,5 mm):", self.raio),
                          ("Facetas da curva:", self.segmentos)):
            self.forma.addRow(rotulo, w)
        v.addLayout(self.forma)
        self.desenho = DesenhoChanfro(self.medidas)
        v.addWidget(self.desenho, 1)
        self.estado = QLabel()
        self.estado.setWordWrap(True)
        self.estado.setMinimumHeight(34)
        v.addWidget(self.estado)
        linha = QHBoxLayout()
        limpar, tirar = QPushButton("Limpar escolha"), QPushButton("Remover chanfros do elemento")
        tirar.setToolTip("Tira todos os chanfros do elemento do ArchBIM escolhido ou recém-cortado")
        limpar.clicked.connect(lambda _=False: ferramenta.limpar())
        tirar.clicked.connect(lambda _=False: ferramenta.remover())
        linha.addWidget(limpar)
        linha.addWidget(tirar)
        v.addLayout(linha)
        botoes = QDialogButtonBox()
        self.botao = botoes.addButton("Aplicar", QDialogButtonBox.AcceptRole)
        botoes.addButton("Fechar", QDialogButtonBox.RejectRole)
        botoes.accepted.connect(ferramenta.aplicar)
        botoes.rejected.connect(self.reject)
        v.addWidget(botoes)
        for sinal in (self.reto.toggled, self.medida.currentIndexChanged, self.valor.valueChanged, self.valor2.valueChanged,
                      self.raio.valueChanged, self.graus.valueChanged, self.inverter.toggled, self.segmentos.valueChanged):
            sinal.connect(self._mudou)
        self._mudou()

    def medidas(self):
        return {"forma": C.CURVO if self.curvo.isChecked() else C.RETO, "medida": self.medida.currentData(),
                "valor": self.valor.value() / 1000, "valor2": self.valor2.value() / 1000, "graus": self.graus.value(),
                "raio": self.raio.value() / 1000, "segmentos": self.segmentos.value(), "inverter": self.inverter.isChecked()}

    def _mudou(self, *_):
        m = FerramentaChanfro.medidas = self.medidas()
        reto, medida = m["forma"] == C.RETO, m["medida"]
        for w, sim in ((self.medida, reto), (self.valor, reto), (self.valor2, reto and medida == "duas"),
                       (self.graus, reto and medida == "angulo"), (self.inverter, reto and medida in ("duas", "angulo")),
                       (self.raio, not reto), (self.segmentos, not reto)):
            self.forma.setRowVisible(w, sim)
        self.forma.labelForField(self.valor).setText(
            {"reta": "Tamanho da reta:", "distancia": "Distância:"}.get(medida, "Distância 1:"))
        self.desenho.update()
        self.adjustSize()
        self.ferramenta.recalcular()

    def mostrar_estado(self, n, erro):
        texto = "Nenhuma aresta escolhida." if not n else f"{n} aresta(s) ou segmento(s) escolhidos."
        self.estado.setText(texto + (f" {erro[0].upper()}{erro[1:]}." if n and erro else ""))
        self.estado.setStyleSheet("color: #c62828;" if n and erro else "")
        self.botao.setEnabled(bool(n) and not erro)

    def reject(self):
        """Fechar ou Esc: sai do comando."""
        vp = self.ferramenta.casca.janela.viewport
        super().reject()
        if vp.active_tool is self.ferramenta:
            vp.set_active_tool(None)


class FerramentaChanfro(Tool):
    """Escolhe arestas (de sólidos, de elementos do ArchBIM e de grupos) e segmentos desenhados."""

    name = "Chanfrar / Bolear"
    uses_snap = False
    wireframe_color = (0.90, 0.35, 0.05, 1.0)
    #: as últimas medidas usadas valem para a próxima vez
    medidas = dict(C.PADRAO)

    def __init__(self, casca):
        self.casca = casca
        self.escolhidas = []                               # [(grupo ou None, malha, aresta)]
        self.sob = None                                    # a mesma trinca, sob o cursor
        self.ultimos = []                                  # ids dos elementos do último corte
        self.erro, self._faces, self._linhas, self.dialogo = "", [], [], None

    # ---- vida -------------------------------------------------------------
    def on_activate(self, viewport) -> None:
        cena, malha = viewport.scene, viewport.scene.mesh
        self.escolhidas = [(None, malha, e) for e in cena.selection
                           if isinstance(e, Edge) and e in e.v0.edges and e in malha.edges]
        for f in [f for f in cena.selection if isinstance(f, Face) and f in malha.faces]:
            for a, b in zip(f.loop, [*f.loop[1:], f.loop[0]]):
                self._por(None, malha, [malha.find_edge(a, b)])
        cena.selection.clear()
        self.dialogo = JanelaChanfro(self)
        self.recalcular()
        canto = viewport.mapToGlobal(viewport.rect().topRight())
        self.dialogo.adjustSize()
        self.dialogo.move(canto.x() - self.dialogo.width() - 20, canto.y() + 20)
        self.dialogo.show()
        viewport.flash_status("Chanfrar / Bolear: clique nas arestas; Enter aplica, Esc limpa a escolha", 8000)

    def on_deactivate(self, viewport) -> None:
        self.escolhidas, self.sob = [], None
        if self.dialogo is not None:
            self.dialogo.hide()
            self.dialogo.deleteLater()
            self.dialogo = None

    def drag_plane(self, viewport):
        """Só o pixel interessa: um plano de frente para a câmera, para o clique chegar também contra o céu."""
        origem, d = viewport._pixel_to_ray(viewport.width() / 2, viewport.height() / 2)
        return None if origem is None or d is None else (origem + d.normalized() * 10.0, d.normalized())

    # ---- escolha ----------------------------------------------------------
    def _achar(self, vp, x, y):
        """(grupo, malha, aresta) sob o cursor: a do grupo ou a solta, a que estiver mais perto."""
        cena, limite = vp.scene, vp.pick_threshold_px
        melhor, dist = None, limite
        solta = vp.pick_visible_edge(x, y)
        if isinstance(solta, Edge) and solta in solta.v0.edges:
            q = vp._world_to_pixel(vp.edge_point_under_cursor(solta, x, y))
            melhor, dist = (None, cena.mesh, solta), math.hypot(q[0] - x, q[1] - y)
        grupos = []
        for dx, dy in ((0, 0), (limite - 1, 0), (1 - limite, 0), (0, limite - 1), (0, 1 - limite)):
            g = vp.pick_group(x + dx, y + dy)
            if g is not None and not any(g is o for o in grupos):
                grupos.append(g)
        candidatas = []
        for g in grupos:                                   # shortcut: só a malha do próprio grupo; peça de dentro, entrando nele
            m = E._matriz(g)
            for e in g.mesh.edges:
                if e.soft and e.curve is None or e.hidden:
                    continue
                a, b = (vp._world_to_pixel(m.map(p)) for p in (e.a, e.b))
                if a is None or b is None:
                    continue
                dx, dy = b[0] - a[0], b[1] - a[1]
                t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
                d = math.hypot(a[0] + t * dx - x, a[1] + t * dy - y)
                if d < dist:
                    candidatas.append((d, t, g, e, m))
        for _d, t, g, e, m in sorted(candidatas, key=lambda c: c[0])[:8]:
            if not vp._is_occluded(m.map(e.a + (e.b - e.a) * t)):
                return g, g.mesh, e
        return melhor

    def _tem(self, e):
        return any(x is e for _g, _m, x in self.escolhidas)

    def _por(self, g, malha, arestas):
        self.escolhidas += [(g, malha, e) for e in arestas if e is not None and not self._tem(e)]

    def _conjunto(self, g, malha, e, seguir):
        """[(grupo, malha, aresta)] que um clique em ``e`` escolhe."""
        lista = C.sequencia(malha, e) if seguir and e.curve is None else [e]
        inteiras = [x for y in lista for x in C.aresta_inteira(malha, y)]
        saida = [(g, malha, x) for x in dict.fromkeys(inteiras)]
        if g is not None and E.dados(g):                   # o canto de duas paredes unidas é das duas
            for _g, _m, x in list(saida):
                if C.na_junta(x):
                    saida += [(o, o.mesh, y) for o, delas in C.par_da_junta(self.casca.cena, g, x) for y in delas]
        return saida

    def on_click(self, ctx: ToolContext) -> None:
        self.on_hover(ctx)
        if self.sob is None:
            return
        conjunto = self._conjunto(*self.sob, self.dialogo is not None and self.dialogo.sequencia.isChecked())
        if self._tem(self.sob[2]):
            fora = {id(e) for _g, _m, e in conjunto}
            self.escolhidas = [c for c in self.escolhidas if id(c[2]) not in fora]
        else:
            for g, malha, e in conjunto:
                self._por(g, malha, [e])
        self.recalcular()

    def on_double_click(self, ctx: ToolContext) -> None:
        """O segundo clique estende à sequência inteira (o primeiro já pôs ou tirou a aresta)."""
        self.on_hover(ctx)
        if self.sob is None:
            return
        for g, malha, e in self._conjunto(*self.sob, True):
            self._por(g, malha, [e])
        self.recalcular()

    def on_triple_click(self, ctx: ToolContext) -> None:
        pass

    def on_hover(self, ctx: ToolContext) -> None:
        self.sob = self._achar(ctx.viewport, ctx.screen.x(), ctx.screen.y())
        ctx.viewport.update()

    def limpar(self):
        self.escolhidas = []
        self.recalcular()

    def on_cancel(self, viewport) -> None:
        if self.escolhidas:
            self.limpar()
        elif self.dialogo is not None:
            self.dialogo.reject()

    def on_back(self, viewport) -> bool:
        if self.escolhidas:
            self.escolhidas.pop()
            self.recalcular()
        return True

    def on_key(self, viewport, key, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self.aplicar()
            return True
        return False

    # ---- corte ------------------------------------------------------------
    def _vivas(self):
        """As escolhas que ainda existem (um desfazer ou uma edição pode ter trocado a malha), por grupo."""
        cena = self.casca.cena
        self.escolhidas = [(g, m, e) for g, m, e in self.escolhidas if e in e.v0.edges and m.registers(e.v0)
                           and (m is cena.mesh if g is None else g.mesh is m and any(g is x for x in cena.groups))]
        por = {}
        for g, m, e in self.escolhidas:
            por.setdefault(id(m), (g, m, []))[2].append(e)
        return list(por.values())

    def recalcular(self):
        self.erro, self._faces, self._linhas = "", [], []
        for g, malha, arestas in self._vivas():
            x = E._matriz(g) if g is not None else QMatrix4x4()
            try:
                faces, linhas = C.previa(self.casca.cena, g, malha, arestas, self.medidas)
            except ValueError as erro:
                self.erro = str(erro).rstrip(".")
                continue
            self._faces += [FacePrevia([x.map(p) for p in f]) for f in faces]
            self._linhas += [(x.map(a), x.map(b)) for a, b in linhas]
        if self.dialogo is not None:
            self.dialogo.mostrar_estado(len(self.escolhidas), self.erro)
        self.casca.janela.viewport.update()

    def aplicar(self):
        vp, escolhas = self.casca.janela.viewport, self._vivas()
        try:
            C.aplicar(self.casca.cena, self.casca.historia, escolhas, self.medidas)
        except ValueError as erro:
            self.recalcular()
            vp.flash_status(f"Chanfrar / Bolear: {erro}", 6000)
            return
        n = len(self.escolhidas)
        self.ultimos = [E.dados(g)["id"] for g, _m, _a in escolhas if g is not None and E.dados(g)]
        self.limpar()
        vp.flash_status(f"{n} aresta(s) ou segmento(s) {'boleados' if self.medidas['forma'] == C.CURVO else 'chanfrados'}", 5000)
        vp.setFocus()

    def remover(self):
        cena, vp = self.casca.cena, self.casca.janela.viewport
        grupos = [g for g, _m, _a in self._vivas() if g is not None] or \
            [g for g in (E.por_id(cena, i) for i in self.ultimos) if g is not None]
        try:
            C.remover(cena, self.casca.historia, grupos)
            vp.flash_status("Chanfros removidos do elemento", 4000)
        except ValueError as erro:
            vp.flash_status(str(erro), 6000)
        self.limpar()

    # ---- na vista ---------------------------------------------------------
    def preview_faces(self):
        return self._faces

    def rubber_band_lines(self):
        saida = list(self._linhas)
        for g, _m, e in [*self.escolhidas, *([self.sob] if self.sob else [])]:
            if g is None:
                saida.append((V(e.a), V(e.b)))
            else:
                x = E._matriz(g)
                saida.append((x.map(e.a), x.map(e.b)))
        return saida

    def value_label(self):
        return None

    def status_clause(self) -> str:
        return f"{len(self.escolhidas)} escolhida(s); dois cliques = sequência; Enter aplica"
