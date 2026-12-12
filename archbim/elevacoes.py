# SPDX-License-Identifier: GPL-3.0-or-later
"""Elevações como no ArchiCAD: marcadores na planta, vistas planas, linhas de nível e pavimentos.

Direção ``f``: para onde se olha, na horizontal. Uma elevação criada pelo usuário tem a linha a→b do
marcador (esquerda → direita de quem olha); as quatro padrão olham o modelo inteiro de fora. +Y é o norte.
"""
from __future__ import annotations

import copy
import math
import uuid

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QMatrix4x4, QPen, QPolygonF, QVector3D
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from core.group import Group
from core.history import CompoundCommand, DeleteGroupCommand, InsertGroupCommand, SetPluginDataCommand
from core.layers import rename_layer
from tools.base import Tool, ToolContext

from . import cotagem
from . import elementos as E
from . import geometria as G

PADRAO = (("N", "Elevação Norte", (0.0, -1.0)), ("S", "Elevação Sul", (0.0, 1.0)),
          ("L", "Elevação Leste", (-1.0, 0.0)), ("O", "Elevação Oeste", (1.0, 0.0)))
CORTE_ELEVACAO = "Elevação ArchBIM"
COR_NIVEL, COR_MARCA = "#5b6b7c", "#c2571a"


# ---- dados ----------------------------------------------------------------
def listar(cena):
    """[{"id", "nome", "f", "a", "b"}]: as quatro padrão e as do usuário (``a`` None nas padrão)."""
    saida = [{"id": i, "nome": n, "f": f, "a": None, "b": None} for i, n, f in PADRAO]
    for e in E.projeto(cena).get("elevacoes", []):
        ux, uy, _ = G._direcao(e["a"], e["b"])
        saida.append({**e, "f": (-uy, ux)})
    return saida


def por_id(cena, ident):
    return next((e for e in listar(cena) if e["id"] == ident), None)


def _camadas_seguem(cena, velho, novo):
    """As cotas e anotações da vista continuam dela depois de renomear.

    shortcut: fora do desfazer, como todo nome de camada da base; trocar os nomes de duas vistas entre si não é seguido.
    """
    if velho != novo:
        for prefixo in cotagem.PREFIXOS_DA_VISTA:
            rename_layer(cena, prefixo + velho, prefixo + novo)


def _gravar(cena, historia, lista):
    d = E.projeto(cena)
    d["elevacoes"] = lista
    E._executar(historia, SetPluginDataCommand(E.CHAVE, d))


def criar(cena, historia, a, b, lado, nome=None):
    """Linha a-b e um ponto ``lado`` para onde se olha."""
    ux, uy, comp = G._direcao(a, b)
    if comp < 0.1:
        raise ValueError("a linha da elevação é curta demais")
    if (lado[0] - a[0]) * -uy + (lado[1] - a[1]) * ux < 0:
        a, b = b, a                                  # assim «para frente» é sempre a esquerda de a→b
    lista = E.projeto(cena).get("elevacoes", [])
    numero = 1
    while any(e["nome"] == f"Elevação E-{numero:02d}" for e in lista):
        numero += 1
    nova = {"id": uuid.uuid4().hex[:10], "nome": nome or f"Elevação E-{numero:02d}",
            "a": [float(a[0]), float(a[1])], "b": [float(b[0]), float(b[1])]}
    _gravar(cena, historia, [*lista, nova])
    return nova["id"]


def renomear(cena, historia, ident, nome):
    lista = E.projeto(cena).get("elevacoes", [])
    if not nome.strip() or not any(e["id"] == ident for e in lista):
        raise ValueError("só dá para renomear uma elevação criada por você, com um nome")
    _gravar(cena, historia, [{**e, "nome": nome.strip()} if e["id"] == ident else e for e in lista])
    _camadas_seguem(cena, next(e["nome"] for e in lista if e["id"] == ident), nome.strip())


def excluir(cena, historia, ident):
    lista = E.projeto(cena).get("elevacoes", [])
    if not any(e["id"] == ident for e in lista):
        raise ValueError("as quatro elevações padrão não podem ser excluídas")
    _gravar(cena, historia, [e for e in lista if e["id"] != ident])


def guinada(e):
    """O «yaw» da câmera que olha na direção da elevação."""
    return math.atan2(-e["f"][1], -e["f"][0])


def limites(grupo_ou_cena):
    """(x0, y0, z0, x1, y1, z1) de um elemento, ou de todos os elementos visíveis da cena."""
    if hasattr(grupo_ou_cena, "mesh") and hasattr(grupo_ou_cena, "xform"):
        grupos = [grupo_ou_cena]
    else:
        grupos = [g for g, _d in E.todos(grupo_ou_cena) if not g.hidden]
    pts = []
    for g in grupos:
        m = E._matriz(g)
        pts += [m.map(v.position) for v in g.mesh.vertices]
    if not pts:
        return None
    xs, ys, zs = [p.x() for p in pts], [p.y() for p in pts], [p.z() for p in pts]
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


def marcador(e, caixa):
    """A linha do marcador na planta; nas padrão, fora do modelo, do lado de quem olha."""
    if e["a"] is not None:
        return tuple(e["a"]), tuple(e["b"])
    x0, y0, _z0, x1, y1, _z1 = caixa or (-4.0, -4.0, 0.0, 4.0, 4.0, 0.0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    fx, fy = e["f"]
    ux, uy = fy, -fx                                   # a direita de quem olha
    fundo = abs(fx) * (x1 - x0) / 2 + abs(fy) * (y1 - y0) / 2 + 1.5
    meia = abs(ux) * (x1 - x0) / 2 + abs(uy) * (y1 - y0) / 2
    mx, my = cx - fx * fundo, cy - fy * fundo
    return (mx - ux * meia, my - uy * meia), (mx + ux * meia, my + uy * meia)


# ---- níveis ----------------------------------------------------------------
def texto_cota(z):
    if abs(z) < 0.005:
        return "±0,00"
    return f"{z:+.2f}".replace(".", ",")


def niveis(cena):
    """[(nome, cota)] de baixo para cima: os pisos dos pavimentos e o topo do mais alto."""
    pavs = sorted(E.projeto(cena)["pavimentos"], key=lambda p: p["cota"])
    saida = [(p["nome"], p["cota"]) for p in pavs]
    topo = pavs[-1]["cota"] + pavs[-1]["altura"]
    return saida + [("Topo", topo)]


# ---- configurar pavimentos ---------------------------------------------------
#: parâmetro que acompanha a altura do pavimento quando é igual a ela
_ACOMPANHA = {"parede": "altura", "pilar": "altura", "escada": "altura", "rampa": "altura", "moldura": "teto"}
_SOBE = {"telhado": "base", "viga": "topo"}


def _movido(g, dz):
    """O mesmo elemento, ``dz`` metros acima (a malha é compartilhada)."""
    novo = Group(g.mesh, name=g.name)
    novo.ext = copy.deepcopy(g.ext)
    novo.ifc = copy.deepcopy(g.ifc)
    novo.layer, novo.material, novo.hidden = g.layer, g.material, g.hidden
    m = QMatrix4x4()
    m.translate(0.0, 0.0, dz)
    novo.xform = m * E._matriz(g)
    return novo


def configurar_pavimentos(cena, historia, novos, ajustar=True):
    """``novos``: [{"nome", "cota", "altura", "origem"}], ``origem`` = índice atual ou None.

    Os elementos sobem e descem com o piso em que estão. Com ``ajustar``, o que tinha a altura do
    pavimento passa a ter a nova. Tudo num passo só de desfazer.
    """
    projeto = E.projeto(cena)
    antigos = projeto["pavimentos"]
    novos = [dict(p) for p in novos]
    if not novos:
        raise ValueError("o projeto precisa de pelo menos um pavimento")
    nomes = [p["nome"].strip() for p in novos]
    if not all(nomes) or len(set(nomes)) != len(nomes):
        raise ValueError("cada pavimento precisa de um nome diferente")
    if not all(math.isfinite(p["cota"]) and math.isfinite(p["altura"]) and p["altura"] > 0 for p in novos):
        raise ValueError("cota e altura precisam ser números, e a altura maior que zero")
    if len({round(p["cota"], 3) for p in novos}) != len(novos):
        raise ValueError("dois pavimentos não podem ter a mesma cota")
    destino = {p["origem"]: p for p in novos if p.get("origem") is not None}

    def andar(g, d):
        nivel = E._matriz(g).map(QVector3D(0, 0, 0)).z() + d.get("z", 0.0)
        return next((i for i, p in enumerate(antigos) if abs(nivel - p["cota"]) < 1e-3), None)

    elementos = E.todos(cena)
    paredes_mudadas, velhos, feitos = {}, [], []
    for g, d in elementos:
        if d["tipo"] in E.VAOS:
            continue
        i = andar(g, d)
        if i is None:                                   # fora de qualquer piso: fica onde está
            continue
        if i not in destino:
            raise ValueError(f"o pavimento «{antigos[i]['nome']}» tem elementos e não pode ser removido")
        antes, depois = antigos[i], destino[i]
        dz, dh = depois["cota"] - antes["cota"], depois["altura"] - antes["altura"]
        chave = _ACOMPANHA.get(d["tipo"])
        refazer = ajustar and abs(dh) > 1e-9 and chave and abs(d.get(chave, -1.0) - antes["altura"]) < 1e-6
        sobe = _SOBE.get(d["tipo"])
        if ajustar and sobe and abs(d.get(sobe, -1e9) - antes["altura"]) < 1e-6:
            dz += dh
        if abs(dz) < 1e-9 and not refazer:
            continue
        novo = _movido(g, dz)
        if refazer or d["tipo"] == "parede":          # a parede é refeita: os vãos recortam a malha dela
            dados = novo.ext[E.CHAVE]
            if refazer:
                dados[chave] = depois["altura"]
            novo = E._solido(dados, g.layer, novo.xform)
        velhos.append(g)
        feitos.append(novo)
        if d["tipo"] == "parede":
            paredes_mudadas[d["id"]] = novo
    for g, d in elementos:                              # portas e janelas vão com a parede
        if d["tipo"] in E.VAOS and d.get("parede") in paredes_mudadas:
            velhos.append(g)
            feitos.append(E._vao(paredes_mudadas[d["parede"]], copy.deepcopy(d)))
    ativo = antigos[min(projeto["ativo"], len(antigos) - 1)]["nome"]
    projeto["pavimentos"] = [{"nome": p["nome"].strip(), "cota": float(p["cota"]), "altura": float(p["altura"])}
                             for p in novos]
    nova_ativa = [i for i, p in enumerate(novos) if p.get("origem") is not None
                  and antigos[p["origem"]]["nome"] == ativo]
    projeto["ativo"] = nova_ativa[0] if nova_ativa else 0
    E._executar(historia, CompoundCommand([DeleteGroupCommand(g) for g in velhos]
                                          + [InsertGroupCommand(g) for g in feitos]
                                          + [SetPluginDataCommand(E.CHAVE, projeto)]))
    for i, p in destino.items():
        for vista in ("Planta · ", "Forro · "):
            _camadas_seguem(cena, vista + antigos[i]["nome"], vista + p["nome"].strip())
    return len(feitos)


class DialogoPavimentos(QDialog):
    """Nome, cota e altura de cada pavimento, como a janela de pavimentos do ArchiCAD."""

    def __init__(self, dono, cena, historia):
        super().__init__(dono)
        self.cena, self.historia = cena, historia
        self.setWindowTitle("Pavimentos")
        self.resize(520, 360)
        self._enchendo = False
        pavs = E.projeto(cena)["pavimentos"]
        self.linhas = sorted(({**p, "origem": i} for i, p in enumerate(pavs)), key=lambda p: -p["cota"])
        self.tabela = QTableWidget(0, 3)
        self.tabela.setHorizontalHeaderLabels(["Nome", "Cota do piso (m)", "Altura (m)"])
        self.tabela.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabela.cellChanged.connect(self._mudou)
        self.empurrar = QCheckBox("Pavimentos acima acompanham a mudança de altura")
        self.empurrar.setChecked(True)
        self.ajustar = QCheckBox("Paredes, pilares e escadas com a altura do pavimento acompanham")
        self.ajustar.setChecked(True)
        self.aviso = QLabel()
        self.aviso.setStyleSheet("color: #a33;")
        self.aviso.setWordWrap(True)
        botoes = QHBoxLayout()
        for rotulo, fn in (("Acrescentar acima", self.acrescentar), ("Remover", self.remover), (None, None),
                           ("Aplicar", self.aplicar), ("Cancelar", self.reject)):
            if rotulo is None:
                botoes.addStretch(1)
                continue
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            botoes.addWidget(b)
        v = QVBoxLayout(self)
        for w in (self.tabela, self.empurrar, self.ajustar, self.aviso):
            v.addWidget(w)
        v.addLayout(botoes)
        self._encher()

    def _encher(self):
        self._enchendo = True
        self.tabela.setRowCount(len(self.linhas))
        for i, p in enumerate(self.linhas):
            for j, texto in enumerate((p["nome"], f"{p['cota']:.3f}", f"{p['altura']:.3f}")):
                self.tabela.setItem(i, j, QTableWidgetItem(texto.replace(".", ",") if j else texto))
        self._enchendo = False

    def _mudou(self, linha, coluna):
        if self._enchendo:
            return
        self.aviso.setText("")
        p = self.linhas[linha]
        texto = self.tabela.item(linha, coluna).text().strip()
        if coluna == 0:
            p["nome"] = texto
            return
        try:
            valor = float(texto.replace(",", "."))
            if not math.isfinite(valor) or (coluna == 2 and valor <= 0):
                raise ValueError
        except ValueError:
            self.aviso.setText("Use um número; a altura precisa ser maior que zero.")
            self._encher()
            return
        if coluna == 1:
            p["cota"] = valor
        else:
            delta, p["altura"] = valor - p["altura"], valor
            if self.empurrar.isChecked():
                for outro in self.linhas:
                    if outro["cota"] > p["cota"] + 1e-9:
                        outro["cota"] += delta
        self._encher()

    def acrescentar(self):
        topo = max(self.linhas, key=lambda p: p["cota"])
        nomes, n = {p["nome"] for p in self.linhas}, len(self.linhas)
        while f"{n}º pavimento" in nomes:
            n += 1
        self.linhas.insert(0, {"nome": f"{n}º pavimento", "cota": topo["cota"] + topo["altura"],
                               "altura": topo["altura"], "origem": None})
        self._encher()

    def remover(self):
        i = self.tabela.currentRow()
        if 0 <= i < len(self.linhas) and len(self.linhas) > 1:
            del self.linhas[i]
            self._encher()

    def aplicar(self):
        novos = sorted(self.linhas, key=lambda p: p["cota"])
        try:
            configurar_pavimentos(self.cena, self.historia, novos, self.ajustar.isChecked())
        except ValueError as erro:
            self.aviso.setText(str(erro))
            return
        self.accept()


# ---- desenho sobre a vista -----------------------------------------------
def _olhando(camera, e):
    giro = (camera.yaw - guinada(e) + math.pi) % (2 * math.pi) - math.pi
    return not camera.perspective and abs(camera.pitch) < 0.02 and abs(giro) < 0.02


def _em_planta(camera):
    return not camera.perspective and abs(camera.pitch - math.pi / 2) < 0.02


def _rotulo(g, x, y, texto, cor, fundo=True):
    caixa = g.fontMetrics().boundingRect(texto).adjusted(-3, -1, 3, 1)
    caixa.moveTo(int(x), int(y - caixa.height()))
    if fundo:
        g.fillRect(caixa, QColor(255, 255, 255, 215))
    g.setPen(QColor(cor))
    g.drawText(caixa, Qt.AlignCenter, texto)
    return caixa


def _marca_de_nivel(g, x, y, cor):
    g.setPen(QPen(QColor(cor), 1.2))
    g.setBrush(QColor(cor))
    g.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - 5, y - 8), QPointF(x + 5, y - 8)]))


def desenhar(g, vista, cena, aberta):
    """Linhas de nível em elevações e cortes; marcadores na planta. Devolve os rótulos clicáveis."""
    camera = vista.camera
    alvos = []
    g.save()
    g.setBrush(Qt.NoBrush)
    if not camera.perspective and abs(camera.pitch) < 0.02:
        alvo = camera.target
        for nome, z in niveis(cena):
            q = vista._world_to_pixel(QVector3D(alvo.x(), alvo.y(), z))
            if q is None or not -20 < q[1] < vista.height() + 20:
                continue
            y = q[1]
            g.setPen(QPen(QColor(COR_NIVEL), 2 if abs(z) < 0.005 else 1, Qt.SolidLine if abs(z) < 0.005 else Qt.DashLine))
            m = getattr(vista, "_archbim_margem", 0)
            g.drawLine(QPointF(8 + m, y), QPointF(vista.width() - 8, y))
            _marca_de_nivel(g, 20 + m, y, COR_NIVEL)
            alto = g.fontMetrics().height() + 4
            base = y - 2 if y - alto > m else max(y, m) + alto          # sob a régua: abaixo da linha
            caixa = _rotulo(g, 30 + m, base, f"{texto_cota(z)}  {nome}", COR_NIVEL)
            alvos.append((QRectF(caixa), "nivel", None, None))
    elif _em_planta(camera):
        caixa = limites(cena)
        if caixa is not None or E.projeto(cena).get("elevacoes"):
            z = E.pavimento(cena)["cota"]
            for item in listar(cena):
                a, b = marcador(item, caixa)
                pa, pb = (vista._world_to_pixel(QVector3D(p[0], p[1], z)) for p in (a, b))
                if pa is None or pb is None:
                    continue
                fx, fy = item["f"]
                meio = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                m0 = vista._world_to_pixel(QVector3D(meio[0], meio[1], z))
                m1 = vista._world_to_pixel(QVector3D(meio[0] + fx, meio[1] + fy, z))
                comp = math.hypot(m1[0] - m0[0], m1[1] - m0[1]) or 1.0
                dx, dy = (m1[0] - m0[0]) / comp, (m1[1] - m0[1]) / comp
                g.setPen(QPen(QColor(COR_MARCA), 1.4, Qt.DashDotLine))
                g.drawLine(QPointF(*pa), QPointF(*pb))
                for q in (pa, pb):
                    g.setPen(QPen(QColor(COR_MARCA), 1.4))
                    g.setBrush(QColor(COR_MARCA))
                    g.drawPolygon(QPolygonF([QPointF(q[0] + dx * 14, q[1] + dy * 14),
                                             QPointF(q[0] - dy * 6, q[1] + dx * 6),
                                             QPointF(q[0] + dy * 6, q[1] - dx * 6)]))
                _rotulo(g, m0[0] - 40, m0[1] + 8, item["nome"], COR_MARCA)
    g.restore()
    return alvos


# ---- ferramenta: marcar uma elevação na planta --------------------------------
class MarcaElevacao(Tool):
    uses_snap = True
    magnetic_axis_deg = 5.0
    name = "Elevação"

    def __init__(self, casca) -> None:
        self.casca = casca
        self.pontos, self.cursor = [], None

    def on_activate(self, viewport) -> None:
        self.pontos, self.cursor = [], None
        viewport.flash_status("Elevação: clique as duas pontas da linha e depois o lado para onde olhar", 10000)

    def on_deactivate(self, viewport) -> None:
        self.pontos, self.cursor = [], None

    def on_cancel(self, viewport) -> None:
        self.pontos, self.cursor = [], None
        viewport.update()

    @property
    def start_point(self):
        return self.pontos[0] if len(self.pontos) == 1 else None

    def drag_plane(self, viewport):
        return QVector3D(0, 0, E.pavimento(viewport.scene)["cota"]), QVector3D(0, 0, 1)

    def on_hover(self, ctx: ToolContext) -> None:
        self.cursor = QVector3D(ctx.world)

    def on_click(self, ctx: ToolContext) -> None:
        p = QVector3D(ctx.world)
        if len(self.pontos) < 2:
            if self.pontos and (p - self.pontos[0]).length() < 0.1:
                return
            self.pontos.append(p)
            return
        a, b = self.pontos
        self.pontos, self.cursor = [], None
        try:
            ident = criar(ctx.viewport.scene, ctx.viewport.history, (a.x(), a.y()), (b.x(), b.y()), (p.x(), p.y()))
        except ValueError as erro:
            ctx.viewport.flash_status(f"Elevação: {erro}", 6000)
            return
        self.casca.elevacao_criada(ident)

    def rubber_band_lines(self):
        if not self.pontos or self.cursor is None:
            return []
        if len(self.pontos) == 1:
            return [(self.pontos[0], self.cursor)]
        a, b = self.pontos
        return [(a, b), ((a + b) / 2, self.cursor)]
