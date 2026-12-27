# SPDX-License-Identifier: GPL-3.0-or-later
"""Segurar o clique numa linha: a caixa com as opções de edição, como no ArchiCAD, e a ferramenta que as executa."""
import math

from PySide6.QtCore import QEvent, QLocale, QObject, QSize, Qt, QTimer
from PySide6.QtGui import QVector3D as V
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFrame,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QRadioButton, QSpinBox, QToolButton, QVBoxLayout)

from core.history import rotation_matrix
from core.mesh import Edge, Face
from core.units import fmt_angle_deg, fmt_len
from tools.base import Tool, ToolContext

from . import chanfro
from . import linha as L
from .icones import icone
from .matriz import caminho_das_linhas

#: quanto tempo segurar o botão até a caixa abrir (ms), e quanto o mouse pode tremer (px)
ESPERA, TREMOR = 400, 4.0

#: opção: (rótulo, ícone, [(subcomando, rótulo, ícone)])
OPCOES = {
    "no": ("Inserir novo nó", "linha_no", []),
    "curva": ("Curvar aresta", "linha_curva", []),
    "tangente": ("Editar segmento usando tangente", "linha_tangente", []),
    "arrastar": ("Arrastar", "linha_arrastar", [
        ("arrastar", "Arrastar", "linha_arrastar"), ("arrastar_copia", "Arrastar uma cópia", "linha_arrastar_copia"),
        ("arrastar_copias", "Arrastar várias cópias", "linha_arrastar_copias"), ("elevar", "Elevar…", "linha_elevar")]),
    "girar": ("Girar", "linha_girar", [
        ("girar", "Girar", "linha_girar"), ("girar_copia", "Girar uma cópia", "linha_girar_copia"),
        ("girar_copias", "Girar várias cópias", "linha_girar_copias")]),
    "espelhar": ("Espelhar", "linha_espelhar", [
        ("espelhar", "Espelhar", "linha_espelhar"), ("espelhar_copia", "Espelhar uma cópia", "linha_espelhar_copia")]),
    "multiplicar": ("Multiplicar…", "linha_multiplicar", []),
}
_OPCAO_DE = {sub: op for op, (_r, _i, subs) in OPCOES.items() for sub, *_ in subs or [(op,)]}
#: os que mudam a forma da linha: só valem para a linha clicada
FORMA = ("no", "curva", "tangente")
_PASSOS = {
    "no": ["Clique na posição do novo nó."],
    "curva": ["Clique num ponto do arco, ou digite o raio."],
    "tangente": ["Clique na direção da tangente, ou digite o ângulo com a linha."],
    "arrastar": ["Clique no ponto de destino, ou digite a distância."],
    "arrastar_copia": ["Clique no destino da cópia, ou digite a distância."],
    "arrastar_copias": ["Clique no destino de cada cópia. Enter ou dois cliques terminam."],
    "girar": ["Clique no centro da rotação.", "Clique na direção inicial.", "Clique na direção final, ou digite o ângulo."],
    "espelhar": ["Clique no primeiro ponto do eixo do espelho.", "Clique no segundo ponto do eixo do espelho."],
}
_PASSOS["girar_copia"] = _PASSOS["girar"]
_PASSOS["girar_copias"] = [*_PASSOS["girar"][:2], "Clique na direção de cada cópia. Enter ou dois cliques terminam."]
_PASSOS["espelhar_copia"] = _PASSOS["espelhar"]


class JanelaLinha(QDialog):
    """As opções em ícone e texto; fica aberta durante a operação, e dá para trocar de opção no meio."""

    def __init__(self, ferramenta):
        super().__init__(ferramenta.casca.janela, Qt.Tool)
        self.ferramenta = ferramenta
        self.setWindowTitle("Editar linha")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        v = QVBoxLayout(self)
        v.setSpacing(2)
        v.setContentsMargins(8, 8, 8, 8)
        self.botoes, self.sub_botoes, self.quadros = {}, {}, {}
        for op, (rotulo, desenho, subs) in OPCOES.items():
            b = self.botoes[op] = self._botao(rotulo, desenho, op)
            v.addWidget(b)
            if subs:
                quadro = self.quadros[op] = QFrame()
                dentro = QVBoxLayout(quadro)
                dentro.setContentsMargins(26, 0, 0, 4)
                dentro.setSpacing(1)
                for sub, texto, figura in subs:
                    s = self.sub_botoes[sub] = self._botao(texto, figura, sub)
                    dentro.addWidget(s)
                v.addWidget(quadro)
            if op == "tangente":
                risco = QFrame()
                risco.setFrameShape(QFrame.HLine)
                risco.setFrameShadow(QFrame.Sunken)
                v.addWidget(risco)
            if op in FORMA and ferramenta.impedido:
                b.setEnabled(False)
                b.setToolTip(ferramenta.impedido[0].upper() + ferramenta.impedido[1:] + ".")
        self.dica = QLabel()
        self.dica.setWordWrap(True)
        self.dica.setMinimumHeight(48)
        self.dica.setAlignment(Qt.AlignTop)
        v.addWidget(self.dica)
        self.setFixedWidth(290)

    def _botao(self, rotulo, desenho, modo):
        b = QToolButton()
        b.setText(rotulo)
        b.setIcon(icone(desenho))
        b.setIconSize(QSize(22, 22))
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.setCheckable(True)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.setMinimumWidth(240)
        b.clicked.connect(lambda _=False: self.ferramenta.escolher(modo))
        return b

    def mostrar(self, modo, dica, erro=""):
        opcao = _OPCAO_DE[modo]
        for op, b in self.botoes.items():
            b.setChecked(op == opcao)
        for sub, b in self.sub_botoes.items():
            b.setChecked(sub == modo)
        for op, quadro in self.quadros.items():
            quadro.setVisible(op == opcao)
        self.dica.setText(f"{erro[0].upper()}{erro[1:]}." if erro else dica)
        self.dica.setStyleSheet("color: #c62828;" if erro else "")
        self.adjustSize()

    def reject(self):
        """Fechar ou Esc: larga a operação."""
        super().reject()
        self.ferramenta.sair()


def _numero(valor, sufixo=" m", minimo=-10000.0):
    w = QDoubleSpinBox()
    w.setLocale(QLocale(QLocale.Portuguese, QLocale.Brazil))
    w.setDecimals(3 if sufixo == " m" else 2)
    w.setRange(minimo, 10000.0)
    w.setSuffix(sufixo)
    w.setValue(valor)
    return w


def _inteiro(valor):
    w = QSpinBox()
    w.setRange(1, L.MAXIMO)
    w.setValue(valor)
    return w


class JanelaMultiplicar(QDialog):
    """Tipo, método, quantidades e rotação das cópias, na ordem da caixa Multiply do ArchiCAD."""

    EXPLICA = {"inc_ext": "Espaçamento e número de cópias são definidos no desenho.",
               "inc": "O espaçamento é definido no desenho, com número fixo de cópias.",
               "ext": "O número de cópias é definido no desenho, com espaçamento fixo.",
               "dist": "As cópias são distribuídas entre dois pontos do desenho."}

    def __init__(self, pai, p):
        super().__init__(pai)
        self.setWindowTitle("Multiplicar")
        v = QVBoxLayout(self)
        self.tipo, linha = self._grupo(L.TIPOS, p["tipo"], "multi_")
        v.addLayout(linha)
        caixa = QGroupBox("Método de entrada gráfica")
        dentro = QVBoxLayout(caixa)
        self.metodo, linha = self._grupo(L.METODOS, p["metodo"], "multi_")
        dentro.addLayout(linha)
        self.explica = QLabel()
        dentro.addWidget(self.explica)
        v.addWidget(caixa)
        g = self.grade = QGridLayout()
        self.titulos = QLabel("Primeira direção"), QLabel("Segunda direção")
        g.addWidget(self.titulos[0], 0, 1)
        g.addWidget(self.titulos[1], 0, 2)
        self.copias, self.copias2 = _inteiro(p["copias"]), _inteiro(p["copias2"])
        self.espaco, self.espaco2 = _numero(p["espaco"], minimo=0.001), _numero(p["espaco2"], minimo=0.001)
        self.graus = _numero(p["graus"], " °", 0.01)
        self.dz, self.dz2 = _numero(p["dz"]), _numero(p["dz2"])
        self.linhas = {}
        for i, (chave, rotulo, a, b) in enumerate((
                ("copias", "Cópias:", self.copias, self.copias2), ("espaco", "Espaçamento:", self.espaco, self.espaco2),
                ("graus", "Ângulo entre cópias:", self.graus, None), ("dz", "Deslocamento vertical:", self.dz, self.dz2)), 1):
            r = QLabel(rotulo)
            g.addWidget(r, i, 0)
            g.addWidget(a, i, 1)
            if b is not None:
                g.addWidget(b, i, 2)
            self.linhas[chave] = (r, a, b)
        v.addLayout(g)
        self.menos1 = QCheckBox("−1 (sem cópia no ponto final)")
        self.menos1.setChecked(p["menos1"])
        self.caminho = QCheckBox()
        self.caminho.setChecked(p["caminho"])
        v.addWidget(self.menos1)
        v.addWidget(self.caminho)
        self.caixa_giro = QGroupBox("Rotação das cópias")
        self.giros = {}
        linha = QHBoxLayout(self.caixa_giro)
        for chave, rotulo in L.GIROS.items():
            b = self.giros[chave] = QRadioButton(rotulo)
            b.setChecked(chave == p["giro"])
            linha.addWidget(b)
        v.addWidget(self.caixa_giro)
        botoes = QDialogButtonBox()
        botoes.addButton("Cancelar", QDialogButtonBox.RejectRole)
        self.ok = botoes.addButton("OK", QDialogButtonBox.AcceptRole)
        self.ok.setDefault(True)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        v.addWidget(botoes)
        self.tipo.buttonClicked.connect(self._mudou)
        self.metodo.buttonClicked.connect(self._mudou)
        self.caminho.toggled.connect(self._mudou)
        self.dz.valueChanged.connect(self._mudou)
        self._mudou()

    def _grupo(self, opcoes, atual, prefixo):
        grupo, linha = QButtonGroup(self), QHBoxLayout()
        for chave, rotulo in opcoes.items():
            b = QToolButton()
            b.setText(rotulo)
            b.setIcon(icone(prefixo + chave))
            b.setIconSize(QSize(34, 34))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setMinimumSize(96, 74)
            b.setProperty("chave", chave)
            b.setChecked(chave == atual)
            grupo.addButton(b)
            linha.addWidget(b)
        return grupo, linha

    @staticmethod
    def marcar(grupo, chave):
        next(b for b in grupo.buttons() if b.property("chave") == chave).setChecked(True)

    def _mudou(self, *_):
        tipo = self.tipo.checkedButton().property("chave")
        for b in self.metodo.buttons():
            b.setEnabled(tipo != "elevar" or b.property("chave") != "inc_ext")
        if not self.metodo.checkedButton().isEnabled():
            self.marcar(self.metodo, "inc")
        metodo = self.metodo.checkedButton().property("chave")
        self.explica.setText({"inc": "Deslocamento vertical = distância entre uma cópia e a seguinte.",
                              "ext": "Deslocamento vertical = altura total, com espaçamento fixo.",
                              "dist": "Deslocamento vertical = altura total, dividida pelas cópias."}[metodo]
                             if tipo == "elevar" else self.EXPLICA[metodo])
        mostrar = {"copias": metodo in ("inc", "dist"), "espaco": metodo == "ext" and tipo != "girar",
                   "graus": metodo == "ext" and tipo == "girar", "dz": True}
        for chave, (rotulo, a, b) in self.linhas.items():
            rotulo.setVisible(mostrar[chave])
            a.setVisible(mostrar[chave])
            if b is not None:
                b.setVisible(mostrar[chave] and tipo == "matriz")
        for t in self.titulos:
            t.setVisible(tipo == "matriz")
        self.menos1.setVisible(metodo == "dist")
        self.caminho.setVisible(tipo in ("arrastar", "girar"))
        self.caminho.setText("Escolher o arco antes da entrada" if tipo == "girar" else "Escolher o caminho antes da entrada")
        self.caixa_giro.setEnabled(tipo in ("arrastar", "girar"))
        seguir = tipo == "girar" or tipo == "arrastar" and self.caminho.isChecked()
        self.giros["caminho"].setEnabled(seguir)
        if self.giros["caminho"].isChecked() and not seguir:
            self.giros["nenhum"].setChecked(True)
        self.ok.setEnabled(tipo != "elevar" or abs(self.dz.value()) > 1e-6)
        self.adjustSize()

    def medidas(self):
        tipo = self.tipo.checkedButton().property("chave")
        return {"tipo": tipo, "metodo": self.metodo.checkedButton().property("chave"),
                "copias": self.copias.value(), "copias2": self.copias2.value(), "espaco": self.espaco.value(),
                "espaco2": self.espaco2.value(), "graus": self.graus.value(), "dz": self.dz.value(), "dz2": self.dz2.value(),
                "menos1": self.menos1.isChecked(), "caminho": self.caminho.isChecked() and tipo in ("arrastar", "girar"),
                "giro": next(k for k, b in self.giros.items() if b.isChecked()) if self.caixa_giro.isEnabled() else "nenhum"}


class FerramentaLinha(Tool):
    """Executa a opção escolhida na caixa: prévia, cliques e medidas digitadas."""

    name = "Editar linha"
    wireframe_color = (0.90, 0.35, 0.05, 1.0)
    magnetic_axis_deg = 3.0
    screen_axis_px = 9.0
    cancel_before_constraints = True                       # Esc fecha a caixa de uma vez
    chain_first_point = None
    #: as últimas medidas da multiplicação valem para a próxima
    multi = dict(L.MULTIPLICAR)

    def __init__(self, casca, aresta, pega, anterior=None, onde=None):
        self.casca, self.anterior, self.onde = casca, anterior, onde
        vp, malha = casca.janela.viewport, casca.cena.mesh
        selecao = casca.cena.selection
        self.aresta, self.pega = aresta, V(pega)
        self.cadeia = L.cadeia(malha, aresta)
        try:
            if self.cadeia is None:
                raise ValueError("esta curva é fechada: não há pontas para mudar a forma")
            L.conferir_faces(malha, self.cadeia)
            self.impedido = ""
        except ValueError as erro:
            self.impedido = str(erro)
        if aresta not in selecao:
            casca.cena.select(malha.curve_edges(aresta) if aresta.curve is not None else [aresta])
        self.faces = [f for f in selecao if isinstance(f, Face)]
        das_faces = {malha.find_edge(a, b) for f in self.faces for anel in (f.loop, *f.hole_loops)
                     for a, b in zip(anel, [*anel[1:], anel[0]])}
        self.arestas = [e for e in {*(x for x in selecao if isinstance(x, Edge)), *das_faces} if e is not None]
        self.fora = len([x for x in selecao if not isinstance(x, (Edge, Face))])
        self.retrato = L.retrato(self.arestas, self.faces)
        self.normal = L.normal_do_plano(malha, aresta, vp._sight_line())
        self.modo, self.pontos, self.cursor, self.dialogo, self.caminho = "", [], V(pega), None, None
        self.erro, self.copiou = "", 0
        self.digitados = {}                                # ângulos digitados: 360 e 0 dão o mesmo ponto, e não a mesma conta

    # ---- vida -------------------------------------------------------------
    def on_activate(self, viewport) -> None:
        self.dialogo = JanelaLinha(self)
        self.escolher("arrastar" if self.impedido else "no")
        canto = viewport.mapToGlobal(self.onde if self.onde is not None else viewport.rect().center())
        tela = viewport.screen().availableGeometry()
        d = self.dialogo
        x = canto.x() + 40
        if x + d.width() > tela.right():
            x = canto.x() - d.width() - 40
        y = min(max(canto.y() - d.height() // 2, tela.top() + 30), tela.bottom() - d.height() - 110)
        d.move(max(x, tela.left()), y)
        d.show()
        if self.fora:
            viewport.flash_status(f"{self.fora} objeto(s) da seleção não são linhas nem faces soltas e ficam no lugar", 8000)

    def on_deactivate(self, viewport) -> None:
        if self.dialogo is not None:
            self.dialogo.hide()
            self.dialogo.deleteLater()
            self.dialogo = None

    def sair(self):
        vp = self.casca.janela.viewport
        if vp.active_tool is self:
            vp.set_active_tool(self.anterior)
            vp.update()

    def on_cancel(self, viewport) -> None:
        self.sair()

    def on_back(self, viewport) -> bool:
        if self.pontos:
            self.pontos.pop()
            self.digitados = {}
        elif self.caminho is not None:
            self.caminho = None
        self._atualizar()
        return True

    def on_key(self, viewport, key, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and not viewport._value_buffer and self.modo.endswith("copias"):
            self.sair()
            return True
        return False

    def escolher(self, modo):
        """Um botão da caixa: opção (abre no primeiro subcomando) ou subcomando."""
        vp = self.casca.janela.viewport
        if modo == "elevar":
            return self._elevar()
        if modo == "multiplicar":
            d = JanelaMultiplicar(self.casca.janela, self.multi)
            if not d.exec():
                self._atualizar()
                return None
            FerramentaLinha.multi = d.medidas()
        self.modo, self.pontos, self.caminho, self.digitados = modo, [], None, {}
        self._atualizar()
        if vp.active_tool is self:                         # a caixa roubou o teclado com o clique
            vp.activateWindow()
            vp.setFocus()
        if modo == "multiplicar" and self.multi["tipo"] == "elevar":
            self._concluir()
        return None

    def _elevar(self):
        self._atualizar()
        r = self.casca._perguntar("Elevar", [("dz", "Elevar por (m):", 0.0)])
        if r and abs(r["dz"]) > 1e-6:
            self.modo = "arrastar"
            self._fazer(lambda c, h: L.arrastar(c, h, self.arestas, self.faces, V(0, 0, r["dz"])))

    # ---- o que falta clicar -----------------------------------------------
    @property
    def start_point(self):
        if self._pede_linha():
            return None
        if self.pontos and not (self.modo == "multiplicar" and self.multi["tipo"] in ("arrastar", "matriz")):
            return self.pontos[0]
        return None if self.modo.startswith(("girar", "espelhar")) or self._multi("girar") else self.pega

    @start_point.setter
    def start_point(self, _valor):
        """A vista solta o começo do traçado ao trocar de contexto; aqui ele sai dos pontos clicados."""

    @property
    def work_plane(self):
        return (self.pontos[0] if self.pontos and self.modo.startswith("girar") else self.pega), self.normal

    @work_plane.setter
    def work_plane(self, _valor):
        """O plano é o da linha."""

    def _multi(self, *tipos):
        return self.modo == "multiplicar" and self.multi["tipo"] in tipos

    def _pede_linha(self):
        return self._multi("arrastar", "girar") and self.multi["caminho"] and self.caminho is None

    @property
    def uses_snap(self):
        return not self._pede_linha()

    def _passos(self):
        """O texto de cada clique que a operação pede."""
        if self.modo != "multiplicar":
            return _PASSOS[self.modo]
        p, tipo = self.multi, self.multi["tipo"]
        if tipo == "elevar":
            return []
        angulo = tipo == "girar"
        medida = {"inc_ext": ["Clique no ângulo entre as cópias." if angulo else "Clique na posição da primeira cópia.",
                              "Clique até onde vão as cópias."],
                  "inc": ["Clique no ângulo entre as cópias." if angulo else "Clique na posição da primeira cópia."],
                  "ext": ["Clique até onde vão as cópias."], "dist": ["Clique no ponto final da distribuição."]}[p["metodo"]]
        if tipo == "matriz":
            return [f"{n} direção: {t[0].lower()}{t[1:]}" for n in ("Primeira", "Segunda") for t in medida]
        if not angulo:
            return medida
        return [*([] if self.caminho else ["Clique no centro da rotação."]), "Clique na direção inicial.", *medida]

    def _atualizar(self, erro=""):
        self.erro = erro
        if self.dialogo is None:
            return
        if self._pede_linha():
            dica = "Clique no arco ou no círculo que dá o centro." if self._multi("girar") else "Clique na linha do caminho."
        else:
            passos = self._passos()
            dica = passos[min(len(self.pontos), len(passos) - 1)] if passos else ""
        if self.modo:
            self.dialogo.mostrar(self.modo, dica, erro)
        self.casca.janela.viewport.update()

    def status_clause(self) -> str:
        return self.dialogo.dica.text() if self.dialogo is not None else ""

    # ---- contas -----------------------------------------------------------
    def _no_plano(self, d):
        return d - self.normal * V.dotProduct(d, self.normal)

    def _angulos(self, centro, pontos):
        """Os ângulos a partir da direção inicial; os seguintes continuam no sentido do primeiro."""
        u, saida = self._no_plano(pontos[0] - centro), []
        if u.length() < 1e-6:
            raise ValueError("a direção inicial está em cima do centro")
        for i, p in enumerate(pontos[1:]):
            if i in self.digitados:
                saida.append(self.digitados[i])
                continue
            g = L.angulo(u, self._no_plano(p - centro), self.normal)
            if saida and g * saida[0] < 0:
                g += math.copysign(360, saida[0])
            saida.append(g)
        return saida

    def _medidas(self, pontos):
        """(direção, distâncias) de ``pontos`` a partir da pega; a direção é a do primeiro."""
        d = pontos[0] - self.pega
        if d.length() < 1e-6:
            raise ValueError("afaste o cursor do ponto de partida")
        d.normalize()
        return d, [V.dotProduct(p - self.pega, d) for p in pontos]

    def _matrizes(self, pontos):
        """Onde ficam as cópias da multiplicação com os ``pontos`` marcados até agora."""
        p, tipo = self.multi, self.multi["tipo"]
        if tipo == "elevar":
            return L.elevacoes(p)
        if tipo == "arrastar":
            if self.caminho:
                return L.no_caminho(p, self.pega, self.normal, self.caminho, [L.ao_longo(self.caminho, q) for q in pontos])
            return L.em_linha(p, self.pega, self.normal, *self._medidas(pontos))
        if tipo == "matriz":
            n = L.cliques(p)
            return L.em_grade(p, *self._medidas(pontos[:n]), *(self._medidas(pontos[n:]) if len(pontos) > n else (None, None)))
        centro, resto = (self.caminho, pontos) if self.caminho else (pontos[0], pontos[1:])
        return L.em_volta(p, self.pega, self.normal, centro, self._angulos(centro, resto)) if len(resto) > 1 else []

    def _arco(self, p, medida=None):
        """(pontos, raio ou ângulo) do arco de curvar ou da tangente, na ordem da cadeia."""
        a, b = self.cadeia[0].position, self.cadeia[-1].position
        if self.modo == "curva":
            return L.curvar(a, b, p, medida)
        if (self.pega - b).length() < (self.pega - a).length():       # a tangente sai da ponta mais perto do clique
            pts, graus = L.tangente(b, a, p, medida)
            return pts[::-1], graus
        return L.tangente(a, b, p, medida)

    def _forma_nova(self, p):
        """[(pontos, é curva)] do trecho para o cursor em ``p``."""
        if self.modo == "no":
            return L.inserir_no([v.position for v in self.cadeia], self.pega, p)
        return [(self._arco(p)[0], True)]

    def _transformacoes(self, pontos):
        """As matrizes de arrastar, girar, espelhar e multiplicar com os pontos dados ([] se ainda falta algum)."""
        if self.modo == "multiplicar":
            return self._matrizes(pontos)
        if self.modo.startswith("arrastar"):
            return [L.translacao(pontos[-1] - self.pega)]
        if self.modo.startswith("girar"):
            if len(pontos) < 3:
                return []
            return [rotation_matrix(pontos[0], self.normal, self._angulos(pontos[0], pontos[1:])[-1])]
        return [L.espelhamento(pontos[0], pontos[1], self.normal)[0]] if len(pontos) > 1 else []

    # ---- cliques ----------------------------------------------------------
    def on_hover(self, ctx: ToolContext) -> None:
        self.cursor = V(ctx.world)
        if self.erro:
            self._atualizar()
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        if self._pede_linha():
            self._pegar_caminho(ctx)
        else:
            self._ponto(V(ctx.world))

    def on_double_click(self, ctx: ToolContext) -> None:
        if self.modo.endswith("copias") and self.copiou:
            self.sair()
        else:
            self.on_click(ctx)

    def on_triple_click(self, ctx: ToolContext) -> None:
        pass

    def _pegar_caminho(self, ctx):
        vp, malha = ctx.viewport, self.casca.cena.mesh
        e = vp.pick_visible_edge(ctx.screen.x(), ctx.screen.y())
        try:
            if not isinstance(e, Edge) or e not in malha.edges:
                raise ValueError("clique em cima de uma linha")
            if self._multi("girar"):
                if e.curve is None:
                    raise ValueError("clique num arco ou num círculo")
                self.caminho = L.centro_do_arco(caminho_das_linhas(malha.curve_edges(e)))
            else:
                # a própria linha pode estar encostada no caminho, sem fazer parte dele
                pts = caminho_das_linhas([x for x in chanfro.sequencia(malha, e) if e in self.arestas or x not in self.arestas])
                if (pts[-1] - self.pega).length() < (pts[0] - self.pega).length():
                    pts = pts[::-1]
                self.caminho = pts
        except ValueError as erro:
            return self._atualizar(str(erro))
        return self._atualizar()

    def _ponto(self, p):
        self.cursor = p
        if len(self.pontos) + 1 < len(self._passos()):
            try:                                           # um ponto em cima do outro não serve de direção
                if len(self.pontos) or self.modo == "multiplicar" and not self._multi("girar"):
                    self._transformacoes([*self.pontos, p])
            except ValueError as erro:
                return self._atualizar(str(erro))
            self.pontos.append(p)
            return self._atualizar()
        return self._concluir(p)

    def _concluir(self, p=None):
        pontos = [*self.pontos, p] if p is not None else self.pontos
        modo = self.modo
        copia = modo == "multiplicar" or "copia" in modo
        if modo in FORMA:
            return self._fazer(lambda c, h: L.trocar(c, h, self.cadeia, self._forma_nova(p)))
        if copia:
            varias = modo.endswith("copias")
            return self._fazer(lambda c, h: L.copiar(c, h, self.retrato, self._transformacoes(pontos)), ficar=varias)
        if modo == "arrastar":
            return self._fazer(lambda c, h: L.arrastar(c, h, self.arestas, self.faces, p - self.pega))
        if modo == "girar":
            return self._fazer(lambda c, h: L.girar(c, h, self.arestas, self.faces, pontos[0], self.normal,
                                                    self._angulos(pontos[0], pontos[1:])[-1]))
        return self._fazer(lambda c, h: L.espelhar(c, h, self.arestas, self.faces, pontos[0], pontos[1], self.normal))

    def _fazer(self, acao, ficar=False):
        cena, vp = self.casca.cena, self.casca.janela.viewport
        try:
            if any(e not in e.v0.edges or not cena.mesh.registers(e.v0) for e in self.arestas) and not self.copiou:
                raise ValueError("a linha mudou (um desfazer, talvez): segure o clique nela de novo")
            acao(cena, self.casca.historia)
        except ValueError as erro:
            return self._atualizar(str(erro).rstrip("."))
        self.copiou += 1
        self.casca.atualizar()
        vp.flash_status(f"{OPCOES[_OPCAO_DE[self.modo]][0].rstrip('…')}: feito", 4000)
        return self._atualizar() if ficar else self.sair()

    # ---- medidas digitadas ------------------------------------------------
    def _em_angulo(self):
        return self.modo == "tangente" or self.modo.startswith("girar") or self._multi("girar")

    def value_is_unitless(self) -> bool:
        return self._em_angulo()

    def vcb_caption(self) -> str:
        return "Ângulo" if self._em_angulo() else "Raio" if self.modo == "curva" else "Distância"

    def on_value(self, viewport, value) -> None:
        try:
            self._valor(value)
        except ValueError as erro:
            self._atualizar(str(erro))

    def _valor(self, value):
        if self._pede_linha():
            return None
        if isinstance(value, tuple):
            if len(value) == 3 and all(isinstance(x, (int, float)) for x in value) and not self._em_angulo():
                return self._ponto((self.pontos[-1] if self.modo.startswith("espelhar") and self.pontos else self.pega) + V(*value))
            raise ValueError("digite um número só")
        if self.modo in ("curva", "tangente"):
            novos = self._arco(self.cursor, value)[0]
            return self._fazer(lambda c, h: L.trocar(c, h, self.cadeia, [(novos, True)]))
        if self._em_angulo():
            antes = 0 if self._multi("girar") and self.caminho else 1
            centro = self.caminho if not antes else self.pontos[0] if self.pontos else None
            if centro is None or len(self.pontos) <= antes:
                raise ValueError("marque primeiro o centro e a direção inicial")
            if abs(value) > 360:
                raise ValueError("o ângulo vai até 360 graus")
            quantos = len(self.pontos)
            self.digitados[quantos - antes - 1] = float(value)
            self._ponto(rotation_matrix(centro, self.normal, value).map(self.pontos[antes]))
            if len(self.pontos) == quantos:                # terminou ou deu erro: o próximo ângulo volta a ser o do cursor
                self.digitados.pop(quantos - antes - 1, None)
            return None
        if self._multi("arrastar") and self.caminho:
            return self._ponto(L._lugar(self.caminho, max(0.0, min(value, L.comprimento(self.caminho))))[0])
        n = L.cliques(self.multi) if self._multi("matriz") else 99
        base = self.start_point if self.start_point is not None else self.pega
        rumo = (self.pontos[n * (len(self.pontos) // n)] if self.modo == "multiplicar" and len(self.pontos) % n else self.cursor)
        d = rumo - base
        if d.length() < 1e-6:
            raise ValueError("aponte a direção com o cursor antes de digitar a distância")
        return self._ponto(base + d.normalized() * value)

    def value_label(self):
        try:
            if self._pede_linha():
                return None
            if self.modo in ("curva", "tangente"):
                medida = self._arco(self.cursor)[1]
                return "raio " + fmt_len(medida) if self.modo == "curva" else fmt_angle_deg(medida), self.cursor
            if self.modo == "multiplicar":
                n = len(self._transformacoes([*self.pontos, self.cursor]))
                return (f"{n} cópia" + ("s" if n != 1 else ""), self.cursor) if n else None
            if self.modo.startswith("girar"):
                if len(self.pontos) < 2:
                    return None
                return fmt_angle_deg(self._angulos(self.pontos[0], [self.pontos[1], self.cursor])[0], signed=True), self.cursor
            base = self.start_point
            if base is None:
                return None
            d = self.cursor - base
            u = self.aresta.b - self.aresta.a
            texto = fmt_len(d.length())
            if d.length() > 1e-6 and not self.modo.startswith("espelhar"):
                texto += "  " + fmt_angle_deg(abs(L.angulo(u, d, self.normal)))
            return texto, self.cursor
        except ValueError:
            return None

    # ---- na vista ---------------------------------------------------------
    def rubber_band_lines(self):
        saida = []
        if self._pede_linha() or self.dialogo is None:
            return saida
        pontos = [*self.pontos, self.cursor]
        try:
            if self.modo in FORMA:
                for pts, _c in self._forma_nova(self.cursor):
                    saida += list(zip(pts, pts[1:]))
                if self.modo == "tangente":
                    pontas = saida[0][0], saida[-1][1]
                    saida.append((min(pontas, key=lambda q: (q - self.pega).length()), self.cursor))
                return saida
            arestas = self.retrato[0]
            for m in self._transformacoes(pontos)[:max(1, 4000 // max(1, len(arestas)))]:   # shortcut: prévia até 4000 traços
                saida += [(m.map(a), m.map(b)) for a, b, _k in arestas]
        except ValueError:
            pass
        if self.modo.startswith("girar") or self._multi("girar"):
            centro = self.caminho or (self.pontos[0] if self.pontos else None)
            if centro is not None:
                saida += [(centro, p) for p in (pontos if self.caminho else pontos[1:])]
        elif self.modo.startswith("espelhar"):
            saida += [(self.pontos[0], self.cursor)] if self.pontos else []
        elif self.modo.startswith("arrastar") or self.modo == "multiplicar" and not self.caminho:
            saida.append((self.pega, self.cursor))
        return saida


class SegurarClique(QObject):
    """Botão esquerdo parado em cima de uma linha, com a Seta: abre a caixa. Um clique ou um arrasto seguem como sempre."""

    def __init__(self, casca):
        super().__init__(casca.janela.viewport)
        self.casca, self.vp, self.inicio = casca, casca.janela.viewport, None
        self.relogio = QTimer(self)
        self.relogio.setSingleShot(True)
        self.relogio.setInterval(ESPERA)
        self.relogio.timeout.connect(self.abrir)
        self.vp.installEventFilter(self)

    def eventFilter(self, _obj, ev):
        t = ev.type()
        if t == QEvent.MouseButtonPress:
            self.relogio.stop()
            if ev.button() == Qt.LeftButton and ev.buttons() == Qt.LeftButton and not ev.modifiers() \
                    and self.vp.nav_mode is None and getattr(self.vp.active_tool, "box_select", False):
                self.inicio = ev.position()
                self.relogio.start()
        elif t == QEvent.MouseMove and self.relogio.isActive():
            d = ev.position() - self.inicio
            if math.hypot(d.x(), d.y()) >= TREMOR:
                self.relogio.stop()
        elif t in (QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick, QEvent.FocusOut, QEvent.Wheel):
            self.relogio.stop()
        return False

    def abrir(self):
        vp, seta = self.vp, self.vp.active_tool
        if not vp._box_active or not getattr(seta, "box_select", False):
            return                                         # a Seta pegou o clique para outra coisa (uma alça)
        x, y = self.inicio.x(), self.inicio.y()
        e = seta._pick(vp, x, y)
        if not isinstance(e, Edge) or e not in vp.scene.mesh.edges:
            return
        origem, d = vp._pixel_to_ray(x, y)
        if origem is None:
            return
        pega = L.no_raio(e.a, e.b, origem, d)
        vp._box_active, vp._box_start, vp._box_cur = False, None, None
        vp.set_active_tool(FerramentaLinha(self.casca, e, pega, seta, self.inicio.toPoint()))
        vp.setFocus()
