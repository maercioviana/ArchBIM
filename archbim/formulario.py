# SPDX-License-Identifier: GPL-3.0-or-later
"""Campos dos parâmetros: usados na caixa do topo e na janela «Todos os parâmetros»."""
from __future__ import annotations

import math
import unicodedata

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QLineEdit, QScrollArea, QSpinBox, QStyle, QVBoxLayout, QWidget)

from . import acabamentos as AC
from . import elementos as E
from . import formas_parede as FP

ROTULOS = {
    "material": "Material", "degraus_leque": "Degraus no leque (0 = automático)",
    "tipo_escada": "Tipo", "modelo_guarda": "Modelo do guarda-corpo", "numero_degraus": "Nº de degraus (0 = automático)",
    "patamar_apos": "Degraus antes do patamar (0 = metade)", "patamar": "Comprimento do patamar (0 = largura)",
    "lado_curva": "Vira para a", "vao_central": "Vão central (escada em U)", "raio_interno": "Raio do pilar central",
    "angulo_total": "Giro total ° (caracol)", "bocel": "Bocel (avanço do piso)", "espessura_laje": "Espessura da laje",
    "apoio": "Apoio (degraus vazados)", "longarina_largura": "Longarina: largura", "longarina_altura": "Longarina: altura",
    "uso": "Uso", "fechamento": "Fechamento", "acabamento": "Acabamento",
    "espacamento_montantes": "Montantes a cada (máx.)", "montante": "Montante: lado", "balaustre": "Balaústre: lado",
    "vao_balaustre": "Vão entre balaústres (máx.)", "barras": "Nº de barras", "barra": "Barra: lado",
    "folga_base": "Folga da base", "vidro_espessura": "Vidro: espessura", "afastamento": "Corrimão: afastamento da parede",
    "modelo": "Modelo", "altura_perfil": "Altura do perfil", "saliencia": "Saliência", "face": "Lado",
    "teto": "Altura do teto", "interromper": "Interromper nos vãos",
    "espessura": "Espessura", "altura": "Altura", "fechada": "Fechada", "largura": "Largura", "peitoril": "Peitoril",
    "folhas": "Folhas", "secao": "Seção", "profundidade": "Profundidade", "alma": "Alma / parede do tubo",
    "mesa": "Mesa do perfil", "angulo": "Ângulo °", "topo": "Topo", "nivel": "Nível", "forma": "Forma",
    "inclinacao": "Inclinação °", "beiral": "Beiral", "base": "Base", "piso": "Piso do degrau",
    "referencia": "Linha de referência", "elevacao": "Elevação da base", "abertura": "Abertura",
    "sentido": "Dobradiça", "graus": "Aberta (graus)", "batente": "Batente", "espessura_folha": "Espessura da folha",
    "guarnicao": "Guarnição", "bandeira": "Bandeira (altura)", "visor": "Visor de vidro", "puxador": "Puxador",
    "esquadria": "Esquadria", "travessas": "Travessas", "pingadeira": "Pingadeira (avanço)", "guarnicao_lado": "Guarnição em",
    "recuo_folha": "Recuo da folha (da face)", "soleira": "Soleira (avanço)", "chapa": "Chapa de base",
    "cumeeira": "Cumeeira", "espelho_max": "Espelho máximo", "degraus": "Degraus",
    "espessura_degrau": "Espessura do degrau", "guarda_corpo": "Guarda-corpo", "altura_guarda": "Altura do guarda-corpo",
    "peca": "Peça", "nome": "Nome", "cor": "Cor", "comprimento": "Comprimento", "desnivel": "Desnível (fim − início)", "x": "Posição X", "y": "Posição Y",
    "posicao": "Centro a partir do início", "inverter_face": "Inverter a face", "camada": "Camada",
    "reforma": "Reforma", "estrutura": "Estrutura", "composicao": "Composição", "perfil": "Perfil",
    "forma_topo": "Topo", "altura_pico": "Altura do pico", "plano": "Plano de referência",
    "espessura_fim": "Espessura no fim (trapezoidal; 0 = igual)", "raio_arco": "Raio da curva", "arco_graus": "Ângulo do arco °",
    "unir": "Unir com os vizinhos", "inclinacoes": "Inclinação por lado (ex.: 1=30; 3=45)", "empenas": "Lados em empena (planta irregular, ex.: 2,4)", "montagem": "Montagem", "telha": "Telha", "tesoura": "Tesoura", "telhas": "Telhas: desenho",
    "telha_espessura": "Telha: espessura (0 = da telha)", "telha_largura": "Telha: largura útil (0 = da telha)",
    "galga": "Galga / espaç. das ripas (0 = da telha)", "ripas": "Ripas", "ripa_largura": "Ripa: largura",
    "ripa_altura": "Ripa: espessura", "caibros": "Caibros", "caibro_largura": "Caibro: largura",
    "caibro_altura": "Caibro: altura", "caibro_espacamento": "Caibro: espaçamento máximo", "tercas": "Terças e cumeeira",
    "terca_largura": "Terça: largura", "terca_altura": "Terça: altura", "terca_espacamento": "Terça: espaçamento máximo",
    "cumeeira_largura": "Cumeeira: largura", "cumeeira_altura": "Cumeeira: altura",
    "tesoura_largura": "Tesoura: largura da peça", "tesoura_altura": "Tesoura: altura da peça",
    "tesoura_espacamento": "Tesoura: espaçamento máximo",
    "painel_largura": "Painel: largura máxima", "travessa_espacamento": "Travessas a cada (0 = sem)",
    "montante_largura": "Montante: largura", "montante_profundidade": "Montante: profundidade",
    "travessa_altura": "Travessa: altura", "largura_b": "Largura na outra parede", "curvatura": "Curvatura",
    "flecha": "Flecha (altura do arco)", "direcao": "Direção °", "modo": "Modo", "fundo": "Fundo abaixo do ponto mais baixo",
    "camadas": "Camadas (ex.: solo 0.3; aterro 1.2; rocha)", "cota_ponto": "Cota dos próximos pontos (planta)",
    "cotas_texto": "Cota de cada ponto (separadas por ;)", "escala_topo": "Escala do topo (0 = pirâmide)",
    "giro_topo": "Giro do topo °", "andares": "Andares da massa", "camada": "Material (grama, areia, brita, asfalto...)",
    "passo": "Detalhe máximo da malha", "curvas": "Curvas de nível a cada (m; 0 = sem)", "corte_m3": "Corte (m³, calculado)",
    "aterro_m3": "Aterro (m³, calculado)", "recuo": "Recuo (afastamento da divisa)", "area_m2": "Área (calculada)",
    "perimetro_m": "Perímetro (calculado)", "largura_vaga": "Largura da vaga", "comprimento_vaga": "Comprimento da vaga",
    "angulo_vaga": "Ângulo da vaga ° (0 = paralela)", "pcd": "Vagas PCD (no início)", "largura_pcd": "Largura da vaga PCD",
    "numero": "Número", "piso": "Acabamento do piso", "acab_parede": "Acabamento das paredes", "forro": "Forro",
    "largura_linha": "Largura da linha", "sistema": "Sistema da treliça", "silhueta": "Silhueta da treliça",
    "altura_apoio": "Altura nos apoios", "paineis": "Painéis", "banzo_largura": "Banzo: largura (fora do plano)",
    "banzo_altura": "Banzo: altura (no plano)", "montante_largura": "Montante: largura", "montante_altura": "Montante: altura",
    "diagonal_largura": "Diagonal: largura", "diagonal_altura": "Diagonal: altura",
    "removidos_texto": "Barras removidas (números; ver Editar treliça)", "nos_texto": "Nós deslocados (nó: ds, dz; ...)",
 "texto": "Texto ( | quebra a linha; vazio = automático)", "altura_texto": "Altura do texto (mm na prancha)",
    "moldura_texto": "Moldura do texto", "ponta": "Ponta da chamada", "espessura_linha": "Espessura da linha (mm)",
    "tipo_linha": "Tipo de linha", "hachura": "Hachura", "medida": "Espessura da manta",
 "modelo_luminaria": "Modelo da luminária", "haste": "Comprimento do fio ou haste", "no_forro": "Fixar no forro",
    "potencia": "Potência (W)", "fluxo": "Fluxo luminoso (lm)", "temperatura_cor": "Temperatura de cor (K)",
    "facho": "Abertura do facho °", "ligada": "Ligada", "circuito": "Circuito",
 "tipo_rampa": "Forma", "inclinacao_pct": "Inclinação %", "desnivel_lance": "Desnível de cada lance (0 = NBR 9050)",
    "patamar_rampa": "Comprimento do patamar", "corpo_rampa": "Corpo",
 "quantidade": "Quantidade de vagas (0 = as que cabem)",
 "acabamento_piso": "Acabamento do piso: espessura (0 = sem)", "mostrar_escada": "Mostrar",
    "angulo_giro": "Ângulo do giro", "inicio": "Início do giro", "sentido_giro": "Sentido do giro", "subida": "Subida por volta",
    "escala_final": "Raio no fim do giro", "corpo_rev": "Corpo", "espessura_casca": "Espessura da casca",
    "lado_casca": "A casca cresce", "tampa_base": "Tampa da base", "tampa_topo": "Tampa do topo",
    "tampa_inicio": "Tampa no início do giro", "tampa_fim": "Tampa no fim do giro", "gomos": "Gomos (0 = liso)",
    "fundo_gomo": "Fundo dos gomos", "segmentos": "Facetas por volta", "facetas_arco": "Facetas das curvas do perfil",
    "perfil_fechado": "Contorno do perfil fechado", "suave": "Superfície lisa", "inclinacao_eixo": "Inclinação do eixo", "classe_rev": "Classificação",
}
ROTULOS.update({"mat_" + p: "Material" if p == "corpo" else f"Material: {n}" for p, n in AC.NOMES_PARTE.items()})
ROTULOS.update(cota_base="Base em relação ao nível 0", cota_topo="Topo em relação ao nível 0",
               cota_zero="Base em relação ao nível 0")
ROTULOS["encaixe"] = "Encaixe (ponto de inserção)"
INTEIROS = {"folhas": (1, 8), "travessas": (0, 8), "numero_degraus": (0, 200), "patamar_apos": (0, 200), "degraus_leque": (0, 20),
            "barras": (1, 20), "andares": (1, 200), "quantidade": (0, 500), "pcd": (0, 500), "paineis": (2, 40),
            "gomos": (0, 200), "segmentos": (3, 360), "facetas_arco": (1, 48)}
#: nome mostrado, quando é diferente do valor gravado
NOMES = {"referencia": {"eixo": "centralizada", "face esquerda": "externa", "face direita": "interna"},
         "reforma": {"existente": "existente", "demolir": "a demolir", "novo": "novo"}}


def opcoes(chave, tipo=None):
    """Os valores possíveis; composição e estrutura dependem do tipo."""
    if chave == "composicao":
        return (*E.G.COMPOSICOES.get(tipo, E.G.COMPOSICOES["parede"]), *E.MO.nomes(tipo or "parede", "composta"))
    if chave == "perfil":
        return (*E.G.PERFIS_PAREDE, *E.MO.nomes("parede", "perfil complexo"))
    if chave == "estrutura" and tipo == "laje":
        return E.G.ESTRUTURAS_LAJE
    return E.ESCOLHAS.get(chave)


def campo(chave, padrao, valor, tipo=None):
    """(widget, ler, sinal) para um parâmetro."""
    if chave.startswith("mat_"):
        c = QComboBox()
        c.addItem("(de fábrica)", "")
        for nome in AC.nomes(AC.do_projeto()):
            c.addItem(nome, nome)
        if valor and c.findData(valor) < 0:
            c.addItem(valor, valor)
        c.setCurrentIndex(max(c.findData(valor), 0))
        return c, c.currentData, c.currentIndexChanged
    if chave == "encaixe":
        c = Encaixe(valor)
        return c, c.value, c.mudou
    escolhas = opcoes(chave, tipo)
    if escolhas:
        c = QComboBox()
        for item in escolhas:
            c.addItem(NOMES.get(chave, {}).get(item, item), item)
        if chave in ("composicao", "perfil") and valor and valor not in escolhas:       # montagem própria do elemento
            c.addItem(valor, valor)
        c.setCurrentIndex(max(c.findData(valor), 0))
        return c, c.currentData, c.currentIndexChanged
    if isinstance(padrao, bool):
        c = QCheckBox()
        c.setChecked(bool(valor))
        return c, c.isChecked, c.toggled
    if chave in INTEIROS:
        c = QSpinBox()
        c.setRange(*INTEIROS[chave])
        c.setValue(int(valor))
        return c, c.value, c.valueChanged
    if isinstance(padrao, str):
        c = QLineEdit(valor or "")
        c.setMinimumWidth(110)
        if chave == "cor":
            c.setPlaceholderText("padrão (#rrggbb)")
            c.setMaxLength(7)
            acao = c.addAction(c.style().standardIcon(QStyle.SP_DialogOpenButton), QLineEdit.TrailingPosition)
            acao.setToolTip("Escolher a cor")
            acao.triggered.connect(lambda: _escolher_cor(c))
        return c, lambda: c.text().strip(), c.textChanged
    c = QDoubleSpinBox()
    c.setDecimals(4 if chave in ("alma", "mesa") else 3)
    c.setRange(-1000, 1000)
    c.setSingleStep(5 if chave in ("angulo", "graus", "inclinacao") else 0.05)
    if valor is None:                       # segue o pavimento
        c.setSpecialValueText("no meio" if chave == "recuo_folha" else "do pavimento")
        c.setValue(c.minimum())
    else:
        c.setValue(valor)

    def ler():
        return None if c.specialValueText() and c.value() == c.minimum() else c.value()

    return c, ler, c.valueChanged


class Encaixe(QWidget):
    """A seção com os 9 pontos: o clique (ou as setas do teclado) escolhe por onde o pilar se encaixa."""

    mudou = Signal(str)

    def __init__(self, valor=None):
        super().__init__(objectName="encaixe")
        self._valor = valor if valor in E.G.ENCAIXES else "centro"
        self.setFixedSize(27, 27)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self._descrever()

    def _descrever(self):
        self.setToolTip(f"Encaixe: {self._valor}. Clique num dos 9 pontos ou use as setas")
        self.setAccessibleName(f"Encaixe do pilar: {self._valor}")

    def value(self):
        return self._valor

    def setValue(self, valor):
        if valor in E.G.ENCAIXES and valor != self._valor:
            self._valor = valor
            self._descrever()
            self.update()
            self.mudou.emit(valor)

    def _ponto(self, lado):
        passo = (self.width() - 10) / 2
        return QPointF(5 + (lado[0] + 1) * passo, 5 + (1 - lado[1]) * passo)

    def mousePressEvent(self, ev):
        self.setValue(min(E.G.ENCAIXES, key=lambda n: (self._ponto(E.G.ENCAIXES[n]) - ev.position()).manhattanLength()))

    def keyPressEvent(self, ev):
        passo = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, 1), Qt.Key_Down: (0, -1)}.get(ev.key())
        if passo is None:
            super().keyPressEvent(ev)
            return
        novo = tuple(max(-1, min(1, a + b)) for a, b in zip(E.G.ENCAIXES[self._valor], passo))
        self.setValue(next(n for n, lado in E.G.ENCAIXES.items() if lado == novo))

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#1565c0" if self.hasFocus() else "#78909c"), 1.2))
        p.setBrush(QColor("#eceff1"))
        p.drawRect(QRectF(self._ponto((-1, 1)), self._ponto((1, -1))))
        for nome, lado in E.G.ENCAIXES.items():
            aceso = nome == self._valor
            p.setPen(Qt.NoPen if aceso else QPen(QColor("#546e7a"), 1))
            p.setBrush(QColor("#c62828" if aceso else "#ffffff"))
            r = (4.5 if aceso else 2.5) * (1 if self.width() > 40 else 0.75)
            p.drawEllipse(self._ponto(lado), r, r)


class _Cota(QDoubleSpinBox):
    def stepBy(self, n):                        # a seta parte do nível 0, e não do fim da escala
        self.setValue(0.0) if self.specialValueText() and self.value() == self.minimum() else super().stepBy(n)


def campo_cota(valor, vazio=False):
    """(widget, ler, sinal) de uma cota ao nível 0; ``vazio``: sem número vale a altura do pavimento."""
    c = _Cota(objectName="cota_zero" if vazio else "cota")
    c.setDecimals(3)
    c.setRange(-1000, 1000)
    c.setSingleStep(0.05)
    if vazio:
        c.setSpecialValueText("do pavimento")
    c.setValue(c.minimum() if valor is None else valor)
    return c, lambda: None if vazio and c.value() == c.minimum() else c.value(), c.valueChanged


def _escolher_cor(linha):
    cor = QColorDialog.getColor(QColor(linha.text() or "#c8c8c8"), linha, "Cor do elemento")
    if cor.isValid():
        linha.setText(cor.name())


def parametros_de(tipo):
    """Todos os parâmetros editáveis do tipo, com os padrões."""
    return {**E.COMUNS, **E.TIPOS[tipo][3]}


def campos_de(tipo, valores=None):
    """Os parâmetros que cabem num campo; listas e dicionários (barras da treliça) têm editor próprio."""
    usa = E.N.AD.campos(valores["especie"]) if tipo == "anotacao" and valores and "especie" in valores else None
    return {k: v for k, v in parametros_de(tipo).items() if not isinstance(v, (list, dict))
            and (usa is None or k in usa or k in E.COMUNS)}


def extras_de(d):
    """Medidas do próprio elemento, além dos parâmetros do tipo: {chave: valor atual}."""
    saida = {}
    if d["tipo"] == "viga" or d["tipo"] == "parede" and len(d["pontos"]) == 2:
        a, b = d["pontos"]
        saida["comprimento"] = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        z0, z1 = E.G.cotas(d)
        saida["desnivel"] = z1 - z0
    if d["tipo"] == "parede" and FP.forma(d) == FP.CURVA:
        _cx, _cy, saida["raio_arco"], _a, giro = FP.do_tracado(d["pontos"], d.get("fechada"))
        saida["arco_graus"] = abs(math.degrees(giro))
    if d["tipo"] in ("pilar", "objeto", "luminaria", "revolucao"):
        saida["x"], saida["y"] = d["ponto"]
    if d["tipo"] in E.VAOS:
        saida["posicao"], saida["inverter_face"] = d["posicao"], False
    return saida


def campo_de_busca(ao_mudar):
    w = QLineEdit()
    w.setPlaceholderText("Procurar parâmetro…")
    w.setClearButtonEnabled(True)
    w.textChanged.connect(ao_mudar)
    return w


def _simples(texto):
    """Sem acento e em minúsculas, para «area» achar «Área»."""
    return "".join(c for c in unicodedata.normalize("NFD", texto.casefold()) if not unicodedata.combining(c))


def filtrar(form, texto):
    """Mostra só as linhas do formulário cujo rótulo tem todas as palavras; devolve quantas ficaram."""
    palavras, n = _simples(texto).split(), 0
    for i in range(form.rowCount()):
        item = form.itemAt(i, QFormLayout.LabelRole)
        if item is None or item.widget() is None:
            continue
        rotulo = _simples(item.widget().text())
        serve = all(p in rotulo for p in palavras)
        form.setRowVisible(i, serve)
        n += serve
    return n


class DialogoParametros(QDialog):
    """Todos os parâmetros num formulário; ``mudancas()`` devolve só o que foi alterado."""

    def __init__(self, dono, tipo, valores, titulo, extras=None):
        super().__init__(dono)
        self.setWindowTitle(titulo)
        self.resize(430, 620)
        self.leitores, self.iniciais, self.widgets = {}, {}, {}
        pagina = QWidget()
        form = QFormLayout(pagina)
        lista = [(k, v, valores.get(k, v)) for k, v in campos_de(tipo, valores).items()]
        lista += [(k, False if isinstance(v, bool) else 0.0, v) for k, v in (extras or {}).items()]
        for chave, padrao, valor in lista:
            if chave == "fechada" and extras is None:
                continue
            w, ler, _ = campo(chave, padrao, valor, tipo)
            form.addRow(ROTULOS[chave] + ":", w)
            self.widgets[chave] = w
            self.leitores[chave], self.iniciais[chave] = ler, ler()
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(pagina)
        self.busca = campo_de_busca(lambda t: filtrar(form, t))
        botoes = QDialogButtonBox()
        botoes.addButton("Aplicar", QDialogButtonBox.AcceptRole)
        botoes.addButton("Cancelar", QDialogButtonBox.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        v = QVBoxLayout(self)
        v.addWidget(self.busca)
        v.addWidget(rolagem)
        v.addWidget(botoes)

    def mudancas(self):
        return {k: f() for k, f in self.leitores.items() if f() != self.iniciais[k] and f() is not None}
