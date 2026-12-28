# SPDX-License-Identifier: GPL-3.0-or-later
"""Localizar e selecionar: elementos do projeto por tipo e por critérios, com os parâmetros e as medidas calculadas."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolButton, QVBoxLayout,
                               QWidget)

from . import documentacao as DOC
from . import elementos as E
from .formulario import NOMES, ROTULOS, campos_de

TODOS = "Todos os elementos"
NUMERICAS = ("=", "≠", ">", "≥", "<", "≤")
TEXTUAIS = ("é", "não é", "contém", "não contém")


def _dentro(p, contorno):
    x, y, sim = p[0], p[1], False
    for (x0, y0), (x1, y1) in zip(contorno, contorno[1:] + contorno[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            sim = not sim
    return sim


def _da_parede(cena, g, d):
    pts = d["pontos"]
    a, b = pts[0], pts[1]
    vaos = [E.dados(v) for v in E.vaos_de(cena, g)]
    portas = [v for v in vaos if v["tipo"] == "porta"]
    janelas = [v for v in vaos if v["tipo"] != "porta"]
    m = E._matriz(g)
    faixa = []                                              # um retângulo por trecho, para contar os pilares dentro dela
    for p, q in zip(pts, pts[1:] + (pts[:1] if d.get("fechada") else [])):
        c = math.dist(p[:2], q[:2])
        if c < 1e-9:
            continue
        nx, ny = -(q[1] - p[1]) / c * d["espessura"], (q[0] - p[0]) / c * d["espessura"]
        faixa.append([(p[0] - nx, p[1] - ny), (q[0] - nx, q[1] - ny), (q[0] + nx, q[1] + ny), (p[0] + nx, p[1] + ny)])
    inv, _ok = m.inverted()
    pilares = 0
    for gp, dp in E.todos(cena):
        if dp["tipo"] == "pilar":
            c = inv.map(E._matriz(gp).map(E.QVector3D(*(a + b for a, b in zip(dp["ponto"], E.G.do_encaixe_ao_centro(dp))), dp.get("z", 0.0))))
            pilares += abs(c.z() - d["z"]) < d["altura"] and any(_dentro((c.x(), c.y()), f) for f in faixa)
    return {"Rotação da parede (°)": math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180.0,
            "Comprimento no eixo (m)": DOC._comprimento(d),
            "Número de portas": len(portas), "Área das portas (m²)": sum(v["largura"] * v["altura"] for v in portas),
            "Número de janelas": len(janelas), "Área das janelas (m²)": sum(v["largura"] * v["altura"] for v in janelas),
            "Número de pilares": pilares}


def _texto(chave, v):
    if isinstance(v, bool):
        return "sim" if v else "não"
    return NOMES.get(chave, {}).get(v, v)


def propriedades(cena, g, d):
    """{rótulo: valor} do elemento: as medidas calculadas e todos os parâmetros."""
    saida = {"Pavimento": DOC._pavimento_de(cena, d.get("z", 0.0)), "Volume (m³)": DOC.volume_do_grupo(g),
             "Oculto": "sim" if g.hidden else "não"}
    if d["tipo"] == "parede":
        saida |= _da_parede(cena, g, d)
    if d["tipo"] in ("laje", "massa", "membrana") and len(d.get("pontos") or []) > 2:
        saida["Área medida (m²)"] = DOC._area_poligono(d)
    if d["tipo"] == "ambiente":
        saida["Área calculada (m²)"] = d["area_m2"]
    for chave, padrao in campos_de(d["tipo"], d).items():
        valor = d.get(chave, padrao)
        if valor is not None:
            saida[ROTULOS.get(chave, chave)] = _texto(chave, valor)
    return saida


def _passa(valor, operador, alvo):
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        try:
            x = float(str(alvo).replace(",", "."))
        except ValueError:
            raise ValueError(f"«{alvo}» não é um número") from None
        igual = abs(valor - x) < 5e-4                       # meio milímetro: o que se lê igual é igual
        return {"=": igual, "≠": not igual, ">": valor > x and not igual, "≥": valor > x or igual,
                "<": valor < x and not igual, "≤": valor < x or igual}[operador]
    v, x = str(valor).casefold(), str(alvo).strip().casefold()
    return {"é": v == x, "não é": v != x, "contém": x in v, "não contém": x not in v}[operador]


def achar(cena, tipo=None, criterios=(), ocultos=False):
    """Os grupos do ``tipo`` (None = todos) que passam em todos os ``criterios`` (rótulo, operador, valor)."""
    saida = []
    for g, d in E.todos(cena):
        if tipo and d["tipo"] != tipo or g.hidden and not ocultos:
            continue
        props = propriedades(cena, g, d) if criterios else {}
        if all(r in props and _passa(props[r], op, x) for r, op, x in criterios):
            saida.append(g)
    return saida


class JanelaLocalizar(QDialog):
    """Fica aberta enquanto se trabalha; a contagem acompanha os critérios."""

    #: a última busca volta quando a janela reabre
    ultima = (None, [])

    def __init__(self, casca):
        super().__init__(casca.janela, Qt.Tool)
        self.casca, self.linhas = casca, []
        self.setWindowTitle("Localizar e selecionar")
        self.resize(520, 260)
        v = QVBoxLayout(self)
        topo = QHBoxLayout()
        self.tipo = QComboBox()
        self.tipo.addItem(TODOS, None)
        for t in sorted({d["tipo"] for _g, d in E.todos(casca.cena)}, key=lambda t: E.TIPOS[t][0]):
            self.tipo.addItem(E.TIPOS[t][0], t)
        topo.addWidget(QLabel("Tipo de elemento:"))
        topo.addWidget(self.tipo, 1)
        v.addLayout(topo)
        self.corpo = QVBoxLayout()
        v.addLayout(self.corpo)
        mais = QPushButton("+ Critério")
        mais.clicked.connect(lambda _=False: self.criterio())
        self.ocultos = QComboBox()
        self.ocultos.addItems(("Só os visíveis", "Também os ocultos"))
        meio = QHBoxLayout()
        meio.addWidget(mais)
        meio.addStretch(1)
        meio.addWidget(self.ocultos)
        v.addLayout(meio)
        v.addStretch(1)
        self.contagem = QLabel()
        v.addWidget(self.contagem)
        botoes = QHBoxLayout()
        for rotulo, modo in (("Selecionar", "trocar"), ("Somar à seleção", "somar"), ("Tirar da seleção", "tirar")):
            b = QPushButton(rotulo)
            b.clicked.connect(lambda _=False, m=modo: self.selecionar(m))
            botoes.addWidget(b)
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.close)
        botoes.addWidget(fechar)
        v.addLayout(botoes)
        tipo, criterios = JanelaLocalizar.ultima
        self.tipo.setCurrentIndex(max(self.tipo.findData(tipo), 0))
        self._rotulos()
        for c in criterios:
            self.criterio(*c)
        self.tipo.currentIndexChanged.connect(self._trocar_tipo)
        self.ocultos.currentIndexChanged.connect(self.contar)
        self.contar()

    def _rotulos(self):
        """As propriedades dos elementos deste tipo e um valor de exemplo de cada uma."""
        self.exemplos = {}
        tipo = self.tipo.currentData()
        for g, d in E.todos(self.casca.cena):
            if tipo in (None, d["tipo"]):
                for r, x in propriedades(self.casca.cena, g, d).items():
                    self.exemplos.setdefault(r, []).append(x)

    def _trocar_tipo(self):
        for linha in list(self.linhas):
            self._tirar(linha)
        self._rotulos()
        self.contar()

    def criterio(self, rotulo=None, operador=None, valor=""):
        caixa = QWidget()
        h = QHBoxLayout(caixa)
        h.setContentsMargins(0, 0, 0, 0)
        qual, op, alvo, menos = QComboBox(), QComboBox(), QComboBox(), QToolButton(text="−")
        qual.addItems(list(self.exemplos))
        qual.setEditable(True)                              # escrever parte do nome acha a propriedade
        qual.setInsertPolicy(QComboBox.NoInsert)
        qual.completer().setFilterMode(Qt.MatchContains)
        qual.completer().setCompletionMode(qual.completer().CompletionMode.PopupCompletion)
        alvo.setEditable(True)
        linha = (caixa, qual, op, alvo)

        def trocar():
            exemplos = self.exemplos.get(qual.currentText())
            if exemplos is None:
                return
            numero = isinstance(exemplos[0], (int, float))
            op.clear()
            op.addItems(NUMERICAS if numero else TEXTUAIS)
            alvo.clear()
            alvo.addItems([str(round(x, 3)).replace(".", ",") if numero else str(x) for x in sorted(set(exemplos))[:40]])
            self.contar()
        if rotulo in self.exemplos:
            qual.setCurrentText(rotulo)
        trocar()
        if operador:
            op.setCurrentText(operador)
            alvo.setCurrentText(valor)
        qual.currentTextChanged.connect(trocar)
        op.currentTextChanged.connect(self.contar)
        alvo.currentTextChanged.connect(self.contar)
        menos.setToolTip("Tirar este critério")
        menos.clicked.connect(lambda _=False: (self._tirar(linha), self.contar()))
        for w, peso in ((qual, 3), (op, 1), (alvo, 2), (menos, 0)):
            h.addWidget(w, peso)
        self.corpo.addWidget(caixa)
        self.linhas.append(linha)
        self.contar()

    def _tirar(self, linha):
        self.linhas.remove(linha)
        linha[0].hide()
        linha[0].deleteLater()

    def criterios(self):
        return [(q.currentText(), o.currentText(), a.currentText()) for _c, q, o, a in self.linhas]

    def achados(self):
        return achar(self.casca.cena, self.tipo.currentData(), self.criterios(), self.ocultos.currentIndex() == 1)

    def contar(self, *_):
        JanelaLocalizar.ultima = (self.tipo.currentData(), self.criterios())
        try:
            n = len(self.achados())
            self.contagem.setText(f"{n} elemento" + ("s encontrados" if n != 1 else " encontrado"))
            self.contagem.setStyleSheet("")
        except (ValueError, KeyError) as erro:              # KeyError: o operador ainda é o do critério anterior
            self.contagem.setText(str(erro) if isinstance(erro, ValueError) else "")
            self.contagem.setStyleSheet("color: #c62828;")

    def selecionar(self, modo="trocar"):
        try:
            achados = self.achados()
        except (ValueError, KeyError):
            return self.contar()
        c = self.casca
        if c.janela.viewport.active_tool is not None and hasattr(c.janela.viewport.active_tool, "tipo"):
            c.janela.viewport.set_active_tool(None)         # desenhando, a seleção não aparece
        if modo == "trocar":
            c.cena.selection.clear()
        for g in achados:
            (c.cena.selection.discard if modo == "tirar" else c.cena.selection.add)(g)
        c._visto = None
        c.atualizar()
        c.janela.viewport.update()
        return achados
