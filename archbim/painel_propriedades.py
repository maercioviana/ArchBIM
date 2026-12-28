# SPDX-License-Identifier: GPL-3.0-or-later
"""Painel «Propriedades» (à direita): tipo, parâmetros por assunto e dados do elemento selecionado.

Com seleção, edita os elementos (Aplicar ou Enter); com uma ferramenta ativa, os parâmetros dela, na
hora; sem nada, as propriedades da vista aberta.
"""
import json

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import cotas
from . import documentacao as DOC
from . import elementos as E
from . import vista as VT
from .formulario import ROTULOS, Encaixe, campo, campo_cota, campo_de_busca, campos_de, extras_de, filtrar, parametros_de

PERSONALIZADO = "(personalizado)"
GRUPOS = ("Restrições", "Dimensões", "Construção", "Materiais e acabamentos", "Identidade", "Dados calculados")
_RESTRICOES = {"altura", "topo", "base", "teto", "nivel", "elevacao", "peitoril", "referencia", "plano", "lado", "face",
               "posicao", "inverter_face", "x", "y", "desnivel", "angulo", "direcao", "cota_base", "cota_topo", "cota_zero",
               "recuo", "encaixe", "folga_base", "fixacao"}
_MATERIAIS = {"material", "acabamento", "telha", "telhas", "composicao", "piso", "acab_parede", "forro", "cor", "camadas"}
_IDENTIDADE = {"nome", "camada", "reforma", "numero"}
_DIMENSOES = ("largura", "espessura", "profundidade", "comprimento", "altura", "raio", "vao", "flecha", "inclinacao",
              "saliencia", "beiral", "alma", "mesa", "barra", "montante", "balaustre", "secao", "diametro", "patamar",
              "espacamento", "bocel", "escala", "giro")


def grupo_de(chave):
    """Em que assunto o parâmetro aparece."""
    if chave in _IDENTIDADE:
        return "Identidade"
    if chave in _RESTRICOES:
        return "Restrições"
    if chave in _MATERIAIS or chave.startswith("mat_"):
        return "Materiais e acabamentos"
    return "Dimensões" if any(p in chave for p in _DIMENSOES) else "Construção"


def itens_do_tipo(tipo):
    """{nome: parâmetros} da biblioteca do programa e da do usuário."""
    from .casca import minha_biblioteca
    saida = {}
    for nome, t, params in [*(i[1:] for i in E.BIBLIOTECA), *minha_biblioteca()]:
        if t == tipo:
            saida.setdefault(nome, params)
    return saida


def item_igual(tipo, valores, itens, preferido=None):
    """O item da biblioteca que descreve os valores; com vários iguais, o que foi escolhido ou o mais específico."""
    padrao = parametros_de(tipo)
    iguais = [(len(p), n) for n, p in itens.items()
              if p and all(valores.get(k, padrao.get(k)) == v for k, v in p.items())]
    if any(n == preferido for _t, n in iguais):
        return preferido
    return max(iguais)[1] if iguais else PERSONALIZADO


class Painel(QWidget):
    #: assuntos recolhidos, lembrados durante a sessão
    recolhidos = set()

    def __init__(self, casca):
        super().__init__(objectName="info")
        self.casca, self.filtro, self._visto = casca, None, None
        self.leitores, self.iniciais, self.widgets = {}, {}, {}
        self.escolhido = {}                        # último item da biblioteca escolhido para cada tipo
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(3)
        self.combo_filtro = QComboBox()            # o que está sendo editado; escolhe o tipo em seleção mista
        self.combo_filtro.activated.connect(self._filtrar)
        self.combo_tipo = QComboBox()
        self.combo_tipo.setToolTip("Tipo: os itens da biblioteca para este elemento")
        self.combo_tipo.activated.connect(self._trocar_tipo)
        for c in (self.combo_filtro, self.combo_tipo):
            c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            v.addWidget(c)
        self.busca = campo_de_busca(lambda _t: self._procurar())
        v.addWidget(self.busca)
        self.rolagem = QScrollArea()
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        v.addWidget(self.rolagem, 1)
        h = QHBoxLayout()
        self.botao_aplicar = QPushButton("Aplicar")
        self.botao_aplicar.clicked.connect(lambda _=False: QTimer.singleShot(0, self.aplicar))
        self.botao_guardar = QPushButton("Guardar como tipo…")
        self.botao_guardar.clicked.connect(lambda _=False: QTimer.singleShot(0, self._guardar))
        h.addWidget(self.botao_aplicar)
        h.addWidget(self.botao_guardar)
        v.addLayout(h)

    # ---- o que mostrar -------------------------------------------------------
    def _alvos(self):
        """{tipo: [grupos]} da seleção do ArchBIM."""
        saida = {}
        for g in self.casca.cena.selection:
            d = E.dados(g)
            if d:
                saida.setdefault(d["tipo"], []).append(g)
        return saida

    def atualizar(self):
        """Chamado pela casca a cada batida do relógio; só remonta quando algo mudou."""
        if not self.isVisible():
            return
        c = self.casca
        ativa = getattr(c.janela.viewport.active_tool, "tipo", None)
        alvos = {} if ativa in E.TIPOS else self._alvos()
        if ativa in E.TIPOS:
            estado = ("ferramenta", ativa, json.dumps(c.parametros[ativa], default=str, sort_keys=True))
        elif alvos:
            estado = ("selecao", tuple(sorted(id(g) for gs in alvos.values() for g in gs)), c.cena.version, self.filtro)
        else:
            estado = ("vista", c.vista_aberta(), c.escala_da_vista(), len(c.cena.selection),
                      E.corte_da_planta(c.cena), c.acao_linhas_finas.isChecked())
        if estado == self._visto:
            return
        if estado[0] == "ferramenta" and self._visto and self._visto[:2] == estado[:2] and self._digitando():
            return                              # a mudança saiu daqui: não tira o foco de quem digita
        self._visto = estado
        self.leitores, self.iniciais, self.widgets = {}, {}, {}
        if estado[0] == "ferramenta":
            self._mostrar_ferramenta(ativa)
        elif alvos:
            self._mostrar_selecao(alvos)
        else:
            self._mostrar_vista()

    def _digitando(self):
        foco = QApplication.focusWidget()
        return foco is not None and self.rolagem.isAncestorOf(foco)

    def _cabecalho(self, textos, atual=0, tipo=None, valores=None, editar=False):
        self.combo_filtro.clear()
        for texto, dado in textos:
            self.combo_filtro.addItem(texto, dado)
        self.combo_filtro.setCurrentIndex(atual)
        self.combo_filtro.setEnabled(len(textos) > 1)
        self.combo_tipo.clear()
        self.combo_tipo.setVisible(tipo is not None)
        self.botao_aplicar.setVisible(editar)
        self.botao_guardar.setVisible(tipo is not None)
        self.tipo = tipo
        if tipo is not None:
            itens = itens_do_tipo(tipo)
            self.combo_tipo.addItems([PERSONALIZADO, *itens])
            self.combo_tipo.setCurrentText(item_igual(tipo, valores, itens, self.escolhido.get(tipo)))

    def _mostrar_ferramenta(self, tipo):
        valores = self.casca.parametros[tipo]
        self._cabecalho([(f"Ferramenta: {E.TIPOS[tipo][0]}", tipo)], tipo=tipo, valores=valores)
        linhas = {}
        for chave, padrao in campos_de(tipo).items():
            if chave == "fechada":
                continue
            w, ler, sinal = campo(chave, padrao, valores.get(chave, padrao), tipo)
            sinal.connect(lambda _=None, k=chave, f=ler, t=tipo: self._mudou_na_ferramenta(t, k, f()))
            self._linha(linhas, chave, w, ler)
        if cotas.parametro(tipo) in valores:
            w, ler, sinal = campo_cota(valores.get("cota_zero"), True)
            sinal.connect(lambda _=None, f=ler, t=tipo: self._mudou_na_ferramenta(t, "cota_zero", f()))
            self._linha(linhas, "cota_zero", w, ler)
        self._montar(linhas)

    def _mudou_na_ferramenta(self, tipo, chave, valor):
        c = self.casca
        c.parametros[tipo][chave] = valor
        if chave in ("composicao", "perfil") and tipo in ("parede", "laje"):
            c.esquecer_montagem(tipo)
        if chave == "modelo":
            c._medidas_do_modelo(valor)
        elif chave == "material" and tipo == "escada":
            c._material_da_escada(valor)
        elif chave == "modelo_luminaria":
            c._modelo_da_luminaria(valor)
        elif chave == "modelo_guarda":
            c._medidas_da_guarda(tipo, valor)
        c._visto = None                         # a barra do topo acompanha

    def _mostrar_selecao(self, alvos):
        if self.filtro not in alvos:
            self.filtro = max(alvos, key=lambda t: len(alvos[t]))
        tipos = list(alvos)
        self.grupos = alvos[self.filtro]
        todos = [E.dados(g) for g in self.grupos]
        d = todos[0]
        self._cabecalho([(f"{E.TIPOS[t][0]} ({len(alvos[t])})", t) for t in tipos], tipos.index(self.filtro),
                        self.filtro, d, True)
        linhas = {}
        for chave, padrao in campos_de(self.filtro, d).items():
            w, ler, _s = campo(chave, padrao, d.get(chave, padrao), self.filtro)
            self._linha(linhas, chave, w, ler, any(x.get(chave, padrao) != d.get(chave, padrao) for x in todos[1:]))
        if len(todos) == 1:
            for chave, valor in extras_de(d).items():
                w, ler, _s = campo(chave, False if isinstance(valor, bool) else 0.0, valor, self.filtro)
                self._linha(linhas, chave, w, ler)
        base, topo = cotas.cotas(self.grupos[0])
        for chave, valor in (("cota_base", base), ("cota_topo", topo)) if self.filtro != "anotacao" else ():
            w, ler, _s = campo_cota(valor)
            self._linha(linhas, chave, w, ler, len(todos) > 1)
        self._montar(linhas, self._calculados(todos))

    def _calculados(self, todos):
        c = self.casca
        info = [("Classe IFC", self.grupos[0].ifc.get("class", "") if isinstance(self.grupos[0].ifc, dict) else ""),
                ("Pavimento", DOC._pavimento_de(c.cena, todos[0].get("z", 0.0))),
                ("Volume (m³)", f"{sum(DOC.volume_do_grupo(g) for g in self.grupos):.3f}".replace(".", ","))]
        if all(len(d.get("pontos") or ()) > 1 for d in todos):
            info.append(("Comprimento (m)", f"{sum(DOC._comprimento(d) for d in todos):.2f}".replace(".", ",")))
        if len(todos) == 1:
            info.append(("Identificador", todos[0]["id"]))
        return info

    def _mostrar_vista(self):
        c = self.casca
        que, _qual = c.vista_aberta()
        i = c.barra_vistas.currentIndex()
        titulo = c.barra_vistas.tabText(i) if i >= 0 else "Vista"
        self._cabecalho([(f"Vista: {titulo}", None)])
        linhas = {}
        escala = QComboBox()
        escala.setEditable(True)
        escala.addItems([VT.texto(n) for n in VT.ESCALAS])
        escala.setCurrentText(VT.texto(c.escala_da_vista()))
        escala.textActivated.connect(c.definir_escala)
        escala.lineEdit().editingFinished.connect(lambda: c.definir_escala(escala.currentText()))
        fina = QCheckBox()
        fina.setChecked(c.acao_linhas_finas.isChecked())
        fina.toggled.connect(c.acao_linhas_finas.setChecked)
        linhas["Gráficos"] = [("Escala", escala), ("Linhas finas", fina)]
        if que == "pavimento":
            corte = QDoubleSpinBox()
            corte.setRange(0.1, 20.0)
            corte.setSingleStep(0.1)
            corte.setValue(E.corte_da_planta(c.cena))
            corte.setKeyboardTracking(False)
            corte.valueChanged.connect(self._mudar_corte)
            linhas["Extensão"] = [("Altura do corte (m)", corte)]
        self.widgets = {"escala": escala, "linhas_finas": fina,
                        **({"corte_planta": corte} if que == "pavimento" else {})}
        soltos = len(c.cena.selection)
        self._montar(linhas, [("Seleção", "nada selecionado" if not soltos else
                               f"{soltos} objeto(s) sem dados BIM: veja o painel Geometria")])

    def _mudar_corte(self, altura):
        c = self.casca
        E.definir_corte_da_planta(c.cena, c.historia, altura)
        QTimer.singleShot(0, c.planta)

    # ---- montagem ------------------------------------------------------------
    def _linha(self, linhas, chave, w, ler, varios=False):
        rotulo = ROTULOS[chave]
        linhas.setdefault(grupo_de(chave), []).append((rotulo + (" (vários)" if varios else ""), w))
        self.leitores[chave], self.iniciais[chave], self.widgets[chave] = ler, ler(), w

    def _montar(self, linhas, calculados=()):
        pagina = QWidget(objectName="info")
        v = QVBoxLayout(pagina)
        v.setContentsMargins(0, 0, 4, 0)
        v.setSpacing(2)
        self.formas = []
        if calculados:
            linhas = {**linhas, "Dados calculados": [(r, QLabel(str(t))) for r, t in calculados]}
        for assunto in sorted(linhas, key=lambda a: GRUPOS.index(a) if a in GRUPOS else -1):
            corpo = QWidget(objectName="info")
            f = QFormLayout(corpo)
            f.setContentsMargins(6, 2, 2, 4)
            f.setVerticalSpacing(3)
            f.setRowWrapPolicy(QFormLayout.WrapLongRows)
            f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            for rotulo, w in linhas[assunto]:
                nome = QLabel(rotulo)
                nome.setWordWrap(True)
                nome.setBuddy(w)
                if isinstance(w, QLabel):
                    w.setTextInteractionFlags(Qt.TextSelectableByMouse)
                else:
                    if isinstance(w, Encaixe):
                        w.setFixedSize(66, 66)
                    w.setMinimumWidth(66)
                    w.installEventFilter(self)
                    if isinstance(w, QComboBox):
                        w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                f.addRow(nome, w)
            b = QToolButton(text=assunto, checkable=True, objectName="assunto")
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.toggled.connect(lambda aberto, a=assunto, x=corpo, botao=b: self._recolher(a, x, botao, aberto))
            b.setChecked(assunto not in self.recolhidos)
            self._recolher(assunto, corpo, b, b.isChecked())
            v.addWidget(b)
            v.addWidget(corpo)
            self.formas.append((b, corpo, f))
        v.addStretch(1)
        self.rolagem.setWidget(pagina)
        self._procurar()

    def _procurar(self):
        """Com texto, só os parâmetros achados, mesmo nos assuntos recolhidos."""
        texto = self.busca.text().strip()
        for botao, corpo, forma in self.formas:
            n = filtrar(forma, texto)
            botao.setVisible(bool(n))
            corpo.setVisible(bool(n) and (bool(texto) or botao.isChecked()))

    def _recolher(self, assunto, corpo, botao, aberto):
        (self.recolhidos.discard if aberto else self.recolhidos.add)(assunto)
        botao.setArrowType(Qt.DownArrow if aberto else Qt.RightArrow)
        corpo.setVisible(aberto)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Wheel and not obj.hasFocus():
            ev.ignore()                         # rolar o painel não muda os valores por acidente
            return True
        if ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.botao_aplicar.isVisible():
            if isinstance(obj, QLineEdit | QDoubleSpinBox):
                if isinstance(obj, QDoubleSpinBox):
                    obj.interpretText()
                QTimer.singleShot(0, self.aplicar)
                return True
        return super().eventFilter(obj, ev)

    # ---- ações ---------------------------------------------------------------
    def _filtrar(self, i):
        self.filtro = self.combo_filtro.itemData(i)
        self._visto = None
        self.atualizar()

    def _editar(self, *passos):
        """Cada passo é um dicionário ou uma função (grupo → dicionário); o resto da seleção continua selecionado."""
        c = self.casca
        outros = [E.dados(g)["id"] for g in c.cena.selection if E.dados(g) and g not in self.grupos]
        soltos = [g for g in c.cena.selection if not E.dados(g)]
        c.selecionados = list(self.grupos)
        with E.um_passo(c.historia):
            for p in passos:
                c._editar_selecionados(p)
        for g in [*(E.por_id(c.cena, i) for i in outros), *soltos]:
            if g is not None:
                c.cena.selection.add(g)
        c._visto = self._visto = None
        c.atualizar()

    def aplicar(self):
        mudou = {k: f() for k, f in self.leitores.items() if f() != self.iniciais[k] and f() is not None}
        passos = cotas.passos(mudou)
        if passos:
            self._editar(*passos)

    def _trocar_tipo(self, _i):
        from .casca import mudancas_do_item
        nome = self.combo_tipo.currentText()
        params = itens_do_tipo(self.tipo).get(nome)
        if params is None:
            return
        self.escolhido[self.tipo] = nome
        c = self.casca
        if self._visto[0] == "selecao":
            self._editar(mudancas_do_item(self.tipo, params))
            return
        c.parametros[self.tipo].clear()
        c.parametros[self.tipo].update({**parametros_de(self.tipo), **params})
        c._visto = self._visto = None
        c.ferramenta(self.tipo)

    def _guardar(self):
        c = self.casca
        if self._visto and self._visto[0] == "selecao":
            c.selecionado = self.grupos[0]
            c.guardar(self.tipo, True)
        else:
            c.guardar(self.tipo, False)
        self._visto = None
