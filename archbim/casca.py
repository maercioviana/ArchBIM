# SPDX-License-Identifier: GPL-3.0-or-later
"""A tela do ArchBIM sobre a janela do IngeTrazo, na disposição do ArchiCAD:
caixa de ferramentas à esquerda, caixa de informações no topo, navegador à
direita e opções rápidas embaixo."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QVector3D
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox, QDockWidget, QFileDialog, QHBoxLayout, QDialog, QTabBar,
                               QMainWindow,
                               QDialogButtonBox, QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox,
                               QFormLayout, QListWidget, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QCheckBox, QTableWidget, QTableWidgetItem, QToolBar, QToolButton,
                               QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from core.dimension import Dimension
from core.history import AddDimensionCommand, CompoundCommand, DeleteDimensionsCommand, DeleteSectionPlanesCommand, MoveSectionPlanesCommand, PlaceSectionPlaneCommand, SetActiveSectionCommand
from core.paths import user_log_dir
from core.section import SectionPlane
from core.snap import SNAP_TOGGLES, disabled_snap_toggles, set_disabled_snap_toggles

from . import __version__
from .aguas import DialogoAguas
from .janela_guarda import DialogoGuardas
from . import montagem as MO
from .janela_molduras import DialogoMolduras
from .janela_montagem import JanelaMontagem
from . import cortes
from . import cortes3d
from . import cotagem
from . import matriz as MZ
from . import chanfro, juntas
from . import orcamento_ui
from . import cotas
from . import parametros
from . import regua
from . import elevacoes
from . import escadas
from . import guarda
from . import molduras as M
from . import bibliotecas
from . import ambiente as AM
from . import converter
from . import integracao as IT
from . import documentacao as DOC
import math
from . import hospedagem as HO
from . import modificar as MD
from . import elementos as E
from . import telhado as TH
from . import ifc_importar
from . import laje_paredes as LP
from . import navegador_pranchas as NP
from . import aba_integracao
from . import aba_massa
from . import aba_anotar
from . import aba_telhados
from . import aba_modelagem, aba_passeio
from . import acabamentos as AC
from . import anotacao as AN
from . import reforma, soltar, tutorial
from . import vista as VT
from .ferramentas import FUROS, METODOS, MODOS, EscolherElemento, FerramentaBIM, LinhaAuxiliar, PuxarArchBIM, CentroDaMatriz
from .faixa import Faixa
from .formulario import ROTULOS, DialogoParametros, campo as novo_campo, campo_cota, campos_de, extras_de, opcoes as novas_opcoes, parametros_de
from .icones import icone, imagem_programa
from .janela_chanfro import FerramentaChanfro
from .janela_info import InfoDoProjeto
from .janela_linha import SegurarClique
from .janela_revolver import FerramentaRevolver, JanelaRevolver
from .janela_edicao import JanelaEdicao
from .localizar import JanelaLocalizar
from .mapas import Mapas
from .painel_propriedades import Painel as PainelPropriedades
from .materiais import DialogoMateriais
from .painel_materiais import PainelMateriais
from .tempo import JanelaTempo

CORTE_PLANTA = "Planta ArchBIM"
CORTE_FORRO = "Forro ArchBIM"
#: quantos parâmetros cabem na caixa do topo; o resto fica em «Todos os parâmetros»
NA_CAIXA = 4
NA_CAIXA_DE = {"telhado": 7, "moldura": 5, "escada": 10, "guarda": 5, "cortina": 5, "janela_canto": 6,
               "rampa": 8, "luminaria": 5, "membrana": 5, "malha": 4, "morph": 4, "massa": 3, "subregiao": 3, "divisa": 3, "estacionamento": 4, "trelica": 5, "ambiente": 3}
#: barra das ferramentas estruturais, depois de Definição padrão, Camada e Método
BARRA = {"parede": ("referencia", "estrutura", "composicao", "perfil", "espessura", "espessura_fim", "altura",
                    "forma_topo",
                    "altura_pico", "elevacao"),
         "laje": ("plano", "estrutura", "composicao", "espessura", "nivel"),
         "viga": ("referencia", "estrutura", "composicao", "secao", "largura", "profundidade", "topo"),
         "pilar": ("encaixe", "secao", "largura", "profundidade", "altura", "angulo")}
#: método geométrico da parede -> ícone
ICONES_METODO = {"poligonal": "metodo_poligonal", "reta": "metodo_reta", "retangular": "metodo_retangular",
                 "retangular rotacionado": "metodo_retangular_rotacionado", "curva: centro e raio": "metodo_centro",
                 "curva: três pontos": "metodo_tres", "curva: tangente": "metodo_tangente",
                 "trapezoidal": "metodo_trapezoidal", "contorno": "metodo_contorno"}
SECOES_BASICAS = ("retangular", "circular")
SEM_CAMADA = "(do pavimento)"
ANGULOS_POLARES = (90, 45, 30, 22.5, 15, 5)

#: Formatos fechados: nenhum leitor livre; a saída é exportar no programa de origem.
FECHADOS = {
    **dict.fromkeys((".rvt", ".rte", ".rft"), ("Autodesk Revit", "IFC (ou DWG)")),
    **dict.fromkeys((".pln", ".pla", ".tpl", ".mod", ".bpn"), ("Graphisoft ArchiCAD", "IFC (ou DWG)")),
    **dict.fromkeys((".nwd", ".nwf", ".nwc"), ("Autodesk Navisworks", "IFC")),
    **dict.fromkeys((".fcstd",), ("FreeCAD", "IFC, DXF ou OBJ")),
    **dict.fromkeys((".blend",), ("Blender", "IFC, glTF ou OBJ")),
    **dict.fromkeys((".3ds", ".max", ".fbx"), ("3ds Max / FBX", "glTF, OBJ ou COLLADA")),
}
ABRIVEIS = (".igz", ".ifc", ".skp", ".dwg", ".dxf", ".dae", ".obj", ".stl", ".glb", ".gsm", ".rfa", ".lcf", ".libpack", ".3dm",
            ".kmz")

FOLHA = """
QMainWindow, QToolBar, QDockWidget, QStatusBar { background: #d9dadc; color: #1f2327; }
QMenuBar { background: #e9eaec; color: #1f2327; }
QToolBar { border: 0; border-bottom: 1px solid #b4b6ba; spacing: 3px; padding: 2px; }
QDockWidget::title { background: #c7c9cd; padding: 4px 8px; }
QTreeWidget { background: #f4f5f6; color: #1f2327; border: 1px solid #b4b6ba; }
QTreeWidget::item:selected { background: #2f6fb3; color: white; }
QWidget#caixa, QWidget#info { background: #d9dadc; }
QWidget#caixa QToolButton { text-align: left; border: 1px solid transparent; border-radius: 3px; padding: 3px; }
QWidget#caixa QToolButton { padding: 1px 3px; }
QWidget#caixa QToolButton:hover { background: #eef0f2; border-color: #9fa3a8; }
QWidget#caixa QToolButton:checked { background: #b9d3ee; border-color: #2f6fb3; }
QToolButton#assunto { background: #c7c9cd; border: 0; font-weight: 600; padding: 3px 4px; text-align: left; }
QToolButton#assunto:hover { background: #b9d3ee; }
QLabel#secao { background: #c7c9cd; font-weight: 600; padding: 3px 6px; }
QLabel#titulo_info { font-weight: 600; padding: 0 10px; }
QWidget#faixa_pagina { background: #f1f2f4; }
QWidget#faixa_pagina QToolButton { color: #1f2327; border: 1px solid transparent; border-radius: 3px; padding: 2px 4px; }
QWidget#faixa_pagina QToolButton:hover { background: #dbe8f6; border-color: #2f6fb3; }
QWidget#faixa_pagina QToolButton:pressed { background: #b9d3ee; }
QLabel#faixa_grupo { color: #5a6066; font-size: 11px; }
QFrame#faixa_risco { color: #c7c9cd; }
"""


def _menus(janela) -> dict:
    """{«Menu/Submenu/Ação» sem reticências: QAction}."""
    achados = {}

    def descer(menu, prefixo):
        for a in menu.actions():
            nome = prefixo + a.text().replace("&", "").rstrip("….")
            achados.setdefault(nome, a)
            if a.menu():
                descer(a.menu(), nome + "/")

    for a in janela.menuBar().actions():
        if a.menu():
            descer(a.menu(), a.text().replace("&", "") + "/")
    return achados


def _arquivo_biblioteca() -> Path:
    return user_log_dir() / "biblioteca.json"


def minha_biblioteca() -> list:
    try:
        dados = json.loads(_arquivo_biblioteca().read_text(encoding="utf-8"))
        return [(n, t, p) for n, t, p in dados if t in E.TIPOS and isinstance(p, dict)]
    except (OSError, ValueError, TypeError):
        return []


def mudancas_do_item(tipo, params):
    """O que trocar num elemento já criado por um item da biblioteca.

    As chaves que algum item do mesmo tipo define voltam ao padrão antes: sem isso a tesoura ou a telha
    do item anterior ficaria no elemento.
    """
    chaves = {k for _c, _n, t, p in E.BIBLIOTECA if t == tipo for k in p}
    padrao = parametros_de(tipo)
    if padrao.get("estrutura"):                       # a composta manda na espessura: o tipo simples a desfaz
        chaves.add("estrutura")
    novo = {**{k: padrao[k] for k in chaves if padrao.get(k) is not None}, **params}
    return {k: v for k, v in novo.items() if k not in ("metodo", "fechada")}


def guardar_na_biblioteca(nome, tipo, parametros):
    itens = [i for i in minha_biblioteca() if i[0] != nome] + [(nome, tipo, parametros)]
    destino = _arquivo_biblioteca()
    novo = destino.with_suffix(".tmp")
    novo.write_text(json.dumps(itens, ensure_ascii=False, indent=1), encoding="utf-8")
    novo.replace(destino)


def ingetrazo_exe():
    for base in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA", "") + r"\Programs"):
        p = Path(base or "") / "IngeTrazo" / "ingetrazo.exe"
        if p.is_file():
            return p
    return None


class Conferencia(QDialog):
    """A lista do que foi reconhecido, para conferir antes de converter."""

    def __init__(self, dono, itens):
        super().__init__(dono)
        self.setWindowTitle("Converter em BIM")
        self.resize(860, 480)
        self.itens = itens
        self.tabela = t = QTableWidget(len(itens), 4)
        t.setHorizontalHeaderLabels(["Objeto", "Tipo", "O que vai acontecer", "Reconhecido por"])
        t.verticalHeader().hide()
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tipos = []
        for i, item in enumerate(itens):
            nome = QTableWidgetItem(item.nome)
            nome.setCheckState(Qt.Checked if item.marcado else Qt.Unchecked)
            t.setItem(i, 0, nome)
            combo = QComboBox()
            combo.addItem("(deixar como está)", None)
            for chave, valor in E.TIPOS.items():
                if chave not in ("objeto", "moldura", "guarda", *E.N.TIPOS):    # o conversor não adivinha essas peças
                    combo.addItem(valor[0], chave)
            combo.setCurrentIndex(combo.findData(item.tipo))
            combo.currentIndexChanged.connect(lambda _, n=i: self._mudar(n))
            t.setCellWidget(i, 1, combo)
            self.tipos.append(combo)
            t.setItem(i, 2, QTableWidgetItem(item.resumo))
            t.setItem(i, 3, QTableWidgetItem(item.por))
        t.resizeColumnsToContents()
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        botoes = QDialogButtonBox()
        botoes.addButton("Converter", QDialogButtonBox.AcceptRole)
        botoes.addButton("Cancelar", QDialogButtonBox.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Desmarque o que não quiser mudar. Os convertidos trocam o objeto original "
                           "(cor e textura passam a ser as do ArchBIM); Ctrl+Z desfaz."))
        v.addWidget(t)
        v.addWidget(botoes)

    def _mudar(self, n):
        converter.definir_tipo(self.itens[n], self.tipos[n].currentData())
        self.tabela.item(n, 2).setText(self.itens[n].resumo)

    def accept(self):
        for i, item in enumerate(self.itens):
            item.marcado = self.tabela.item(i, 0).checkState() == Qt.Checked
        super().accept()


class Casca:
    fechados = FECHADOS

    def __init__(self, janela):
        self.janela = janela
        self.menus = _menus(janela)
        self.faltando = []
        #: parâmetros de cada ferramenta, lembrados durante a sessão
        self.parametros = {t: parametros_de(t) for t in E.TIPOS}
        self.orto = False
        self.selecionados = []
        self.botoes = {}
        self._visto = None
        self.selecionado = None
        self.ultimo_tipo = None          # a barra de criação continua mostrando a última ferramenta
        self.filtro_reforma = reforma.FILTROS[0]
        janela.setWindowIcon(QIcon(imagem_programa()))
        janela.setStyleSheet(FOLHA)
        for barra in janela.findChildren(QToolBar):
            barra.hide()
        janela.viewport.setMinimumSize(320, 260)
        self.barra_faixa = self._barra("Faixa ArchBIM", "ab_faixa")      # o conteúdo vem em _menu_archbim
        janela.addToolBarBreak(Qt.TopToolBarArea)
        self._barra_padrao()
        self._caixa_informacoes()
        self._caixa_ferramentas()
        self._paineis()
        self._opcoes_rapidas()
        self._barra_das_abas()
        self._auxilios()
        self.tutoriais = tutorial.Tutoriais(self)
        self._menu_archbim()
        self._abridores()
        juntas.AO_ENCOSTAR = self._paredes_encostaram
        chanfro.AO_PERDER = lambda texto: self.janela.viewport.flash_status(texto, 8000)
        janela._archbim_menu = self.menu_do_botao_direito
        self._projeto_aberto = None
        self.elevacao_aberta = None
        self.ref_cota, self.campos_cota = "zero", {}
        self.arrastar_corte = cortes.ArrastarCorte(self)     # o primeiro: cotas e régua têm a preferência
        self.clique_nas_cotas = cotas.CliqueNasCotas(self)
        self.regua = regua.Regua(self)                     # instalados depois: recebem o clique antes
        self.alt_clique = parametros.AltClique(self)
        self.segurar_clique = SegurarClique(self)
        self.soltar = soltar.Soltar(self, (*ABRIVEIS, *FECHADOS))
        self.capturado, self.painel3d = None, None
        janela.viewport._archbim_overlay = self._sobre_a_vista
        self.corte_aberto = None                         # uid do último corte aberto ou criado
        janela._tools["section"] = cortes.Corte(self)      # no lugar do Plano de Seção da base
        janela._tools["pushpull"] = PuxarArchBIM(self)       # puxar o topo de uma parede muda a altura dela
        self.tutoriais.ligar()
        self._acoplaveis()
        self._layout_padrao = janela.saveState()           # o de fábrica, antes do que o usuário guardou
        self.restaurar_layout()
        salvar_da_base = janela._save_window_settings

        def salvar_ao_fechar():
            salvar_da_base()
            self.salvar_layout()
        janela._save_window_settings = salvar_ao_fechar
        criar_compositor = janela._ensure_composer

        def compositor_com_navegador():            # o compositor nasce sob demanda: a aba entra quando ele nasce
            compositor = criar_compositor()
            NP.instalar(self, compositor)
            return compositor
        janela._ensure_composer = compositor_com_navegador
        # shortcut: consulta periódica em vez de sinais; trocar se a base ganhar um sinal de seleção.
        self.relogio = QTimer(janela)
        self.relogio.timeout.connect(self.atualizar)
        self.relogio.start(250)
        self.atualizar()

    @property
    def cena(self):
        return self.janela.viewport.scene

    @property
    def historia(self):
        return self.janela.viewport.history

    # ---- montagem --------------------------------------------------------
    def _acao(self, rotulo, nome_icone, origem, atalho=None):
        """QAction da casca: ``origem`` é um caminho de menu da base ou uma função."""
        if callable(origem):
            executar = origem
        else:
            original = self.menus.get(origem)
            if original is None:
                self.faltando.append(origem)
                return None
            executar = original.trigger
        a = QAction(icone(nome_icone), rotulo, self.janela)
        if isinstance(origem, str):
            a.setProperty("origem", origem)
        if atalho:
            a.setShortcut(QKeySequence(atalho))
            self.janela.addAction(a)
        a.triggered.connect(lambda _=False: QTimer.singleShot(0, executar))
        return a

    def _barra(self, titulo, nome, area=Qt.TopToolBarArea):
        b = QToolBar(titulo, self.janela)
        b.setObjectName(nome)
        b.setMovable(False)
        b.setIconSize(QSize(20, 20))
        self.janela.addToolBar(area, b)
        b.show()
        return b

    def _barra_padrao(self):
        b = self.barra_padrao = self._barra("Padrão", "ab_padrao")
        for item in (("Novo", "novo", "Arquivo/Novo"), ("Abrir (qualquer formato)", "abrir", self.abrir),
                     ("Salvar", "salvar", "Arquivo/Salvar"), None, ("Desfazer", "desfazer", "Editar/Desfazer"),
                     ("Refazer", "refazer", "Editar/Refazer"), None, ("Planta do pavimento", "planta", self.planta),
                     ("Vista 3D", "tres_d", self.tres_d), ("Enquadrar tudo", "enquadrar", "Câmera/Zoom Extensões"),
                     None, ("Pranchas", "pranchas", "Arquivo/Compositor de folhas")):
            if item is None:
                b.addSeparator()
                continue
            a = self._acao(*item)
            if a is not None:
                b.addAction(a)
        self.janela.addToolBarBreak(Qt.TopToolBarArea)

    def _caixa_informacoes(self):
        """Duas linhas: a de criação, sempre visível, e a de edição logo abaixo, só com seleção."""
        def linha(titulo, nome):
            b = self._barra(titulo, nome)
            b.setFixedHeight(44)
            rolagem = QScrollArea()
            rolagem.setWidgetResizable(True)
            rolagem.setFrameShape(QScrollArea.NoFrame)
            rolagem.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            rolagem.setMinimumWidth(200)
            b.addWidget(rolagem)
            return b, rolagem

        self.barra_criacao, self.criacao_rolagem = linha("Barra de criação", "ab_info")
        self.janela.addToolBarBreak(Qt.TopToolBarArea)
        self.barra_edicao, self.edicao_rolagem = linha("Barra de edição", "ab_edicao")
        self.barra_edicao.hide()
        self.campos = {}

    def _caixa_ferramentas(self):
        pagina = QWidget(objectName="caixa")
        v = QVBoxLayout(pagina)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(1)

        def secao(titulo):
            v.addWidget(QLabel(titulo, objectName="secao"))

        def botao(chave, rotulo, nome_icone, executar, atalho=None, marcavel=False):
            a = self._acao(rotulo, nome_icone, executar, atalho)
            if a is None:
                return
            b = QToolButton()
            b.setDefaultAction(a)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setIconSize(QSize(16, 16))
            b.setMinimumWidth(130)
            a.setCheckable(marcavel)
            self.botoes[chave] = a
            v.addWidget(b)

        secao("Seleção")
        botao("selecionar", "Seta", "selecionar", "Ferramentas/Selecionar")
        botao("capturar", "Capturar parâmetros", "medir", self.conta_gotas)      # Alt+clique
        botao("injetar", "Aplicar parâmetros", "puxar", self.seringa)           # Ctrl+Alt+clique
        secao("Modelagem 3D")
        for chave, rotulo, ic, origem in (
                ("linha", "Linha", "linha", "Desenhar/Linha"),
                ("retangulo", "Retângulo", "retangulo", "Desenhar/Formas/Retângulo"),
                ("circulo", "Círculo", "circulo", "Desenhar/Formas/Círculo"),
                ("puxar", "Empurrar/Puxar", "puxar", "Ferramentas/Empurrar / Puxar"),
                ("mover", "Mover", "mover", "Ferramentas/Mover"),
                ("girar", "Rotacionar", "girar", "Ferramentas/Rotacionar"),
                ("chanfrar", "Chanfrar / Bolear", "chanfrar", self.chanfrar),
                ("revolver", "Revolver", "revolver", self.revolver)):
            botao(chave, rotulo, ic, origem)
        secao("Projeto")
        for tipo in MODOS:
            botao(tipo, E.TIPOS[tipo][0], tipo, lambda t=tipo: self.ferramenta(t), marcavel=True)
        botao("furo", "Furo na laje", "casca", self.furo_na_laje)
        botao("converter", "Converter em BIM", "tres_d", self.converter_em_bim)
        secao("Modificar")
        for chave, rotulo, ic in (("matriz", "Matriz", "matriz"), ("espelhar", "Espelhar por eixo", "espelhar"),
                                  ("alinhar", "Alinhar", "alinhar"), ("aparar", "Aparar para o canto", "aparar"),
                                  ("dividir", "Dividir elemento", "dividir"), ("deslocar", "Deslocar (paralela)", "deslocar"),
                                  ("estender", "Estender até…", "estender"), ("anexar_topo", "Anexar o topo a…", "anexar_topo"),
                                  ("anexar_base", "Anexar a base a…", "anexar_base"),
                                  ("pavimentos", "Copiar para pavimentos", "copiar_pavimentos"),
                                  ("hospedar", "Hospedar parede em outra", "hospedar"),
                                  ("soltar", "Soltar parede hospedada", "dividir")):
            botao("mod_" + chave, rotulo, ic, lambda q=chave: self.modificar(q))
        botao("mod_unir", "Unir paredes", "juncoes", self.unir_paredes)
        botao("mod_separar", "Separar paredes", "dividir", lambda: self.unir_paredes(False))
        botao("mod_agrupar", "Agrupar", "juncoes", self.agrupar)
        botao("mod_desagrupar", "Desagrupar", "dividir", lambda: self.agrupar(False))
        botao("mod_grupo", "Selecionar o grupo", "selecionar", self.selecionar_grupo)
        botao("mod_trechos", "Parede em trechos", "dividir", self.parede_em_trechos)
        botao("mod_trelica", "Editar treliça", "trelica", self.editar_trelica)
        secao("Operações com sólidos")
        for chave, rotulo, ic in (("solid_union", "União", "uniao"), ("solid_subtract", "Subtração", "subtracao"),
                                  ("solid_intersect", "Interseção", "intersecao"), ("solid_trim", "Recorte", "recorte"),
                                  ("solid_split", "Divisão", "divisao"), ("outer_shell", "Casca externa", "casca")):
            botao(chave, rotulo, ic, lambda k=chave: self.janela._tool_actions[k].trigger())
        secao("Documentação")
        botao("cota", "Cota", "cota", "Ferramentas/Dimensão")
        botao("texto", "Texto", "texto", "Ferramentas/Texto")
        botao("corte", "Corte", "corte", "Ferramentas/Seções/Plano de Seção")
        botao("medir", "Medir", "medir", "Ferramentas/Fita Métrica")
        botao("corte3d", "Corte 3D", "corte", self.cortes_3d)
        v.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidget(pagina)
        rolagem.setWidgetResizable(True)
        rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        rolagem.setMinimumWidth(90)
        self.dock_ferramentas = self._dock("Ferramentas", "ab_ferramentas", rolagem, Qt.LeftDockWidgetArea)

    # ---- layout dos painéis ----------------------------------------------
    def _acoplaveis(self):
        """Todo painel da janela arrasta, flutua, fecha e acopla em qualquer borda (ou em abas)."""
        w = self.janela
        w.setDockNestingEnabled(True)
        w.setDockOptions(QMainWindow.AllowNestedDocks | QMainWindow.AllowTabbedDocks | QMainWindow.AnimatedDocks)
        self._acoplaveis_de_novo()
        menu = next((a.menu() for a in w.menuBar().actions()
                     if a.menu() and a.text().replace("&", "") == "Janela"), None)
        if menu is not None:
            a = QAction("Restaurar layout padrão dos painéis", w)
            a.triggered.connect(lambda _=False: QTimer.singleShot(0, self.layout_padrao))
            menu.addSeparator()
            menu.addAction(a)
            self.acao_layout_padrao = a

    @staticmethod
    def _chave_layout(ambiente=None):
        """Cada ambiente de trabalho lembra a sua arrumação de painéis."""
        return "archbim/layout/" + (ambiente or str(QSettings().value("archbim/ambiente", "Padrão")))

    def salvar_layout(self, ambiente=None):
        QSettings().setValue(self._chave_layout(ambiente), self.janela.saveState())

    def restaurar_layout(self, ambiente=None) -> bool:
        """Depois de montados os painéis ab_*: o restoreState da base veio antes deles e não os achava."""
        estado = QSettings().value(self._chave_layout(ambiente))
        if not estado or not self.janela.restoreState(estado):
            return False
        # arrumação guardada antes da 0.29 não conhece a faixa e a jogava no meio das outras barras
        self.janela.insertToolBar(self.barra_padrao, self.barra_faixa)
        self.janela.insertToolBarBreak(self.barra_padrao)
        # a arrumação guardada antes da 0.43 não conhece Materiais, nem a de antes da 0.30, Propriedades
        for nome, novo in (("ab_materiais", self.dock_materiais), ("ab_propriedades", self.docks["prop"])):
            if nome.encode("utf-16-be") in bytes(estado):
                continue
            bib = self.docks["bib"]
            novo.setFloating(False)
            self.janela.addDockWidget(self.janela.dockWidgetArea(bib) or Qt.RightDockWidgetArea, novo)
            self.janela.tabifyDockWidget(bib, novo)
            novo.show()
            self.docks["prop"].raise_()
        self._acoplaveis_de_novo()
        return True

    def _acoplaveis_de_novo(self):
        """A base tira o «flutuar» dos seus painéis (_keep_docked); no ArchBIM todos flutuam."""
        for d in self.janela.findChildren(QDockWidget):
            if d.parent() is self.janela:
                d.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable
                              | QDockWidget.DockWidgetClosable)
                d.setAllowedAreas(Qt.AllDockWidgetAreas)

    def layout_padrao(self):
        """Janela > Restaurar layout padrão dos painéis: a arrumação de fábrica e esquece a guardada."""
        QSettings().remove(self._chave_layout())
        self.janela.restoreState(self._layout_padrao)
        self._acoplaveis_de_novo()
        self.janela.viewport.update()

    def _dock(self, titulo, nome, widget, area):
        d = QDockWidget(titulo, self.janela)
        d.setObjectName(nome)
        d.setWidget(widget)
        self.janela.addDockWidget(area, d)
        d.show()
        return d

    def _paineis(self):
        w = self.janela
        existentes = {x.objectName(): x for x in w.findChildren(QDockWidget) if not x.objectName().startswith("ab_")}
        for d in existentes.values():
            d.hide()
        self.navegador = QTreeWidget()
        self.navegador.setHeaderHidden(True)
        self.navegador.itemClicked.connect(self._navegar)
        self.biblioteca = soltar.Biblioteca(self)
        self.biblioteca.itemClicked.connect(self._usar_item)
        painel = QWidget(objectName="info")
        v = QVBoxLayout(painel)
        v.setContentsMargins(2, 2, 2, 2)
        v.setSpacing(2)
        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Procurar na biblioteca…")
        self.busca.setClearButtonEnabled(True)
        self.busca.textChanged.connect(self.filtrar_biblioteca)
        adicionar = QPushButton("Adicionar pasta…")
        adicionar.clicked.connect(lambda _=False: QTimer.singleShot(0, self.adicionar_pasta))
        for x in (self.busca, self.biblioteca, adicionar):
            v.addWidget(x)
        self.mapas = Mapas(self)
        self.abas_navegador = QTabWidget()
        self.abas_navegador.setDocumentMode(True)
        for widget, rotulo, dica in ((self.navegador, "Projeto", "Mapa de projeto"),
                                     (self.mapas.painel_vistas, "Vistas", "Mapa de vistas"),
                                     (self.mapas.painel_livro, "Layouts", "Livro de layouts")):
            self.abas_navegador.setTabToolTip(self.abas_navegador.addTab(widget, rotulo), dica)
        nav = self._dock("Navegador", "ab_navegador", self.abas_navegador, Qt.RightDockWidgetArea)
        bib = self._dock("Biblioteca", "ab_biblioteca", painel, Qt.RightDockWidgetArea)
        w.splitDockWidget(nav, bib, Qt.Vertical)
        AC.do_projeto = lambda: self.cena.materials
        self.materiais = PainelMateriais(self)
        self.dock_materiais = self._dock("Materiais", "ab_materiais", self.materiais, Qt.RightDockWidgetArea)
        w.tabifyDockWidget(bib, self.dock_materiais)
        ref = self._dock("Reforma", "ab_reforma", self._paleta_reforma(), Qt.RightDockWidgetArea)
        w.tabifyDockWidget(bib, ref)
        self.propriedades = PainelPropriedades(self)
        self.janela_edicao = JanelaEdicao(self)
        self.janela_revolver = None                         # montada no primeiro uso
        self.janela_montagem = None
        prop = self._dock("Propriedades", "ab_propriedades", self.propriedades, Qt.RightDockWidgetArea)
        w.tabifyDockWidget(bib, prop)
        prop.raise_()                              # embaixo do navegador, os dois à vista
        acao = prop.toggleViewAction()
        acao.setShortcut(QKeySequence("Ctrl+Alt+P"))
        w.addAction(acao)
        anterior = nav
        for nome in ("tray_properties", "tray_layers", "tray_bim"):
            if nome in existentes:
                w.addDockWidget(Qt.RightDockWidgetArea, existentes[nome])
                w.tabifyDockWidget(anterior, existentes[nome])
                existentes[nome].show()
        if "tray_properties" in existentes:        # o painel da base fala de malha, não de BIM
            existentes["tray_properties"].setWindowTitle("Geometria")
        nav.raise_()
        self.docks = {"nav": nav, "bib": bib, "prop": prop, **existentes}
        w.resizeDocks([nav, bib], [270, 270], Qt.Horizontal)
        self._encher_biblioteca()

    # ---- reforma ----------------------------------------------------------
    def _paleta_reforma(self):
        painel = QWidget(objectName="info")
        v = QVBoxLayout(painel)
        v.setContentsMargins(4, 4, 4, 4)
        v.addWidget(QLabel("Filtro de exibição:"))
        self.combo_filtro = QComboBox()
        self.combo_filtro.addItems(reforma.FILTROS)
        self.combo_filtro.currentTextChanged.connect(self.filtrar_reforma)
        v.addWidget(self.combo_filtro)
        v.addWidget(QLabel("Marcar a seleção como:"))
        for rotulo, situacao in (("Existente", "existente"), ("A demolir", "demolir"), ("Novo", "novo")):
            b = QPushButton(rotulo)
            cor = "#%02x%02x%02x" % tuple(round(c * 255) for c in reforma.CORES[situacao][:3])
            b.setStyleSheet(f"border-left: 10px solid {cor}; padding: 4px;")
            b.clicked.connect(lambda _=False, s=situacao: QTimer.singleShot(0, lambda: self.marcar_reforma(s)))
            v.addWidget(b)
        v.addWidget(QLabel("Elementos novos nascem como:"))
        self.combo_nascem = QComboBox()
        for situacao, rotulo in (("existente", "existente"), ("demolir", "a demolir"), ("novo", "novo")):
            self.combo_nascem.addItem(rotulo, situacao)
        self.combo_nascem.currentIndexChanged.connect(self.nascer_como)
        v.addWidget(self.combo_nascem)
        v.addStretch(1)
        return painel

    def filtrar_reforma(self, filtro):
        self.filtro_reforma = filtro
        if self.combo_filtro.currentText() != filtro:
            self.combo_filtro.setCurrentText(filtro)
        reforma.aplicar(self.cena, filtro)
        self.janela.viewport.update()

    def marcar_reforma(self, situacao):
        escolhidos = [g for g in self.cena.selection if E.dados(g)]
        if not escolhidos:
            self.janela.viewport.flash_status("Selecione elementos do ArchBIM", 4000)
            return
        for g in escolhidos:
            if g in self.cena.groups:          # editar a parede já refaz os vãos dela
                E.editar(self.cena, self.historia, g, reforma=situacao)
        self.cena.selection.clear()
        self._visto = None
        self.atualizar()
        self.janela.viewport.update()

    def nascer_como(self, _indice=0):
        for parametros in self.parametros.values():
            parametros["reforma"] = self.combo_nascem.currentData()

    def _opcoes_rapidas(self):
        b = self.barra_rapidas = self._barra("Opções rápidas", "ab_rapidas", Qt.BottomToolBarArea)
        b.addWidget(QLabel(" Pavimento: "))
        self.combo_pavimento = QComboBox()
        self.combo_pavimento.activated.connect(self._ativar)
        b.addWidget(self.combo_pavimento)
        for item in (("Novo pavimento", "novo", self.novo_pavimento), ("Planta", "planta", self.planta),
                     ("3D", "tres_d", self.tres_d), ("Enquadrar", "enquadrar", "Câmera/Zoom Extensões"),
                     ("Perspectiva/Paralela", "retangulo", "Câmera/Alternar Perspectiva / Paralela")):
            a = self._acao(*item)
            if a is not None:
                botao = QToolButton()
                botao.setDefaultAction(a)
                botao.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
                b.addWidget(botao)
        b.addSeparator()
        self.acao_orto = a = QAction("Ortogonal (F8)", self.janela)
        a.setCheckable(True)
        a.setShortcut(QKeySequence("F8"))
        a.setToolTip("Parede, laje, viga e escada só na horizontal ou na vertical da planta")
        a.toggled.connect(self.definir_orto)
        self.janela.addAction(a)
        botao = QToolButton()
        botao.setDefaultAction(a)
        b.addWidget(botao)
        b.addSeparator()
        b.addWidget(QLabel(" Escala: "))
        self.combo_escala = QComboBox(objectName="ab_escala")
        self.combo_escala.setEditable(True)
        self.combo_escala.setInsertPolicy(QComboBox.NoInsert)
        self.combo_escala.setMinimumWidth(78)
        self.combo_escala.addItems([VT.texto(n) for n in VT.ESCALAS])
        self.combo_escala.setToolTip("Escala da vista aberta: tamanho das anotações, cotas automáticas e prancha")
        self.combo_escala.textActivated.connect(self.definir_escala)
        self.combo_escala.lineEdit().editingFinished.connect(
            lambda: self.definir_escala(self.combo_escala.currentText()))
        b.addWidget(self.combo_escala)
        self.acao_escala_real = QAction("Ver na escala", self.janela)
        self.acao_escala_real.setToolTip("Aproxima a vista até ela ficar no monitor do tamanho que terá impressa")
        self.acao_escala_real.triggered.connect(lambda _=False: self.ver_na_escala())
        self.acao_linhas_finas = QAction(icone("linhas_finas"), "Linhas finas", self.janela)
        self.acao_linhas_finas.setCheckable(True)
        self.acao_linhas_finas.setToolTip("Mostra todas as linhas com 1 pixel, sem mudar a impressão")
        self.acao_linhas_finas.setChecked(VT.linhas_finas())
        self.acao_linhas_finas.toggled.connect(self.definir_linhas_finas)
        for a in (self.acao_escala_real, self.acao_linhas_finas):
            botao = QToolButton()
            botao.setDefaultAction(a)
            if a is self.acao_linhas_finas:
                botao.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.addWidget(botao)

    def definir_linhas_finas(self, ligado):
        VT.definir_linhas_finas(self.janela.viewport, ligado)
        self.janela.viewport.flash_status("Linhas finas ligadas" if ligado else "Linhas finas desligadas", 3000)

    # ---- escala da vista ---------------------------------------------------
    def vista_aberta(self):
        """(que, qual) da aba aberta; sem aba, (None, None)."""
        i = self.barra_vistas.currentIndex()
        return tuple(self.barra_vistas.tabData(i)) if i >= 0 else (None, None)

    def escala_da_vista(self):
        return VT.escala(self.cena, *self.vista_aberta())

    def definir_escala(self, texto):
        """Grava a escala da vista aberta e refaz nela o que depende da escala."""
        que, qual = self.vista_aberta()
        try:
            n = VT.numero(texto)
        except ValueError as erro:
            self.janela.viewport.flash_status(str(erro), 5000)
            self._mostrar_escala()
            return
        if abs(n - VT.escala(self.cena, que, qual)) > 1e-9:
            try:                                     # as anotações da vista mudam de tamanho no mesmo passo
                i = self.barra_vistas.currentIndex()
                notas = AN.comandos_de_atualizar(self.cena, AN.PREFIXO + self.barra_vistas.tabText(i), n) if i >= 0 else []
                E._executar(self.historia, CompoundCommand([VT.comando_escala(self.cena, que, qual, n), *notas]))
            except ValueError as erro:
                self._avisar(f"A escala não mudou: {erro}.")
                self._mostrar_escala()
                return
            self.janela.viewport.flash_status(f"Escala da vista: {VT.texto(n)}", 4000)
            self._visto = None
            self.janela.viewport.update()
        self._mostrar_escala()

    def _mostrar_escala(self):
        if not self.combo_escala.lineEdit().hasFocus():
            self.combo_escala.setCurrentText(VT.texto(self.escala_da_vista()))
        else:
            self.combo_escala.lineEdit().setText(VT.texto(self.escala_da_vista()))

    def ver_na_escala(self):
        vp = self.janela.viewport
        if vp.camera.perspective:
            vp.flash_status("Abra uma planta, uma elevação ou um corte: em perspectiva não há escala", 5000)
            return
        VT.em_verdadeira_grandeza(vp, self.escala_da_vista())

    def definir_orto(self, ligado):
        self.orto = bool(ligado)
        if ligado:
            self.acao_polar.setChecked(False)      # como no AutoCAD: um ou outro
        self.janela.viewport.flash_status("Ortogonal ligado" if ligado else "Ortogonal desligado", 3000)

    # ---- auxílios de desenho: snaps, polar, grade e linhas auxiliares ----
    def _auxilios(self):
        w = self.janela
        b = self._barra("Auxílios de desenho", "ab_auxilios", Qt.BottomToolBarArea)
        self.barra_auxilios = b

        def botao(acao, menu=None):
            t = QToolButton()
            t.setDefaultAction(acao)
            t.setToolButtonStyle(Qt.ToolButtonTextOnly)
            if menu is not None:
                t.setMenu(menu)
                t.setPopupMode(QToolButton.MenuButtonPopup)
            b.addWidget(t)
            return t

        def acao(rotulo, dica, fn, marcavel=False, atalho=None):
            a = QAction(rotulo, w)
            a.setToolTip(dica)
            a.setCheckable(marcavel)
            if atalho:
                a.setShortcut(QKeySequence(atalho))
                w.addAction(a)
            (a.toggled if marcavel else a.triggered).connect(fn)
            return a

        # snaps: o botão liga e desliga todos; a seta escolhe um a um (menu da base)
        self._snaps_antes = ()
        self.acao_snaps = acao("Snaps", "Liga/desliga a captura de pontos; a seta escolhe quais",
                               self.definir_snaps, True)
        if len(disabled_snap_toggles()) >= len(SNAP_TOGGLES):
            # «tudo desligado» vale só até fechar: gravado, parecia defeito na captura da próxima vez
            set_disabled_snap_toggles(())
            w._inferences_changed()
        botao(self.acao_snaps, w._inference_menu)
        w._inference_menu.triggered.connect(lambda _a: self._mostrar_snaps())
        self._mostrar_snaps()

        angulos = QMenu(w)
        self.acao_polar = acao("Polar (F10)", "Rastreamento polar: o traço gruda em múltiplos do ângulo",
                               self.definir_polar, True, "F10")
        self.passo_polar = 45
        self.acoes_angulo = {}
        for g in ANGULOS_POLARES:
            a = angulos.addAction(f"{g:g}°")
            a.setCheckable(True)
            a.setChecked(g == self.passo_polar)
            a.triggered.connect(lambda _=False, g=g: self.angulo_polar(g))
            self.acoes_angulo[g] = a
        botao(self.acao_polar, angulos)
        b.addSeparator()

        # grade: as ações são as da base (F7 mostrar, F9 encaixar), por documento
        for a, rotulo in ((w._act_grid_show, "Grade (F7)"), (w._act_grid_snap, "Encaixar na grade (F9)")):
            a.setIconText(rotulo)
            botao(a)
        a = w._act_grid_settings
        a.setIconText("Espaçamento…")
        botao(a)
        b.addSeparator()

        b.addWidget(QLabel(" Auxiliares: "))
        for rotulo, dica, modo in (("Linha", "Linha auxiliar por dois pontos", "livre"),
                                   ("Horizontal", "Linha auxiliar horizontal por um ponto", "h"),
                                   ("Vertical", "Linha auxiliar vertical por um ponto", "v"),
                                   ("Prumo Z", "Linha auxiliar na direção Z (altura) por um ponto", "z")):
            botao(acao(rotulo, dica, lambda _=False, m=modo: self.linha_auxiliar(m)))
        for rotulo, dica, chave in (("Paralela", "Clique numa aresta ou auxiliar, afaste e digite a distância", "tape"),
                                    ("Angular", "Linha auxiliar em um ângulo (transferidor)", "protractor"),
                                    ("Ponto", "Ponto auxiliar", "guide_point")):
            botao(acao(rotulo, dica, lambda _=False, c=chave: w._tool_actions[c].trigger()))
        unidades = QMenu(w)
        self.acao_regua = acao("Régua", "Réguas nas bordas, nas vistas paralelas; arraste delas para criar guias",
                               self.definir_regua, True)
        self.acoes_unidade = {}
        for codigo, nome in regua.NOMES.items():
            a = unidades.addAction(nome)
            a.setCheckable(True)
            a.triggered.connect(lambda _=False, c=codigo: self.unidade_da_regua(c))
            self.acoes_unidade[codigo] = a
        botao(self.acao_regua, unidades)
        self.acao_ver_guias = acao("Mostrar", "Mostra ou oculta as linhas e pontos auxiliares", self.ver_guias, True)
        self.acao_ver_guias.setChecked(True)
        botao(self.acao_ver_guias)
        botao(acao("Apagar todas", "Apaga todas as auxiliares (Ctrl+Z desfaz)",
                   lambda _=False: w._on_delete_guides()))

    # ---- régua ---------------------------------------------------------------
    def _sobre_a_vista(self, g):
        vp = self.janela.viewport
        vp._archbim_margem = self.regua.margem()
        cotas.desenhar(g, self)
        self.regua.desenhar(g)
        for codigo, a in self.acoes_unidade.items():
            a.setChecked(codigo == self.regua.unidade)
        if self.acao_regua.isChecked() != self.regua.ativa:
            self.acao_regua.setChecked(self.regua.ativa)

    def definir_regua(self, ligada):
        if ligada == self.regua.ativa:
            return
        self.regua.definir(ativa=ligada)
        if ligada and not regua.serve(self.janela.viewport.camera):
            self.janela.viewport.flash_status("A régua aparece na planta, nas elevações e nos cortes", 6000)

    def unidade_da_regua(self, codigo):
        self.regua.definir(ativa=True, unidade=codigo)

    def _mostrar_snaps(self):
        """O botão diz quando a captura está toda desligada, também pelo menu."""
        ligado = len(disabled_snap_toggles()) < len(SNAP_TOGGLES)
        self.acao_snaps.blockSignals(True)
        self.acao_snaps.setChecked(ligado)
        self.acao_snaps.blockSignals(False)
        self.acao_snaps.setText("Snaps" if ligado else "Snaps DESLIGADOS")

    def definir_snaps(self, ligado):
        """Desligar e religar devolve a escolha que estava marcada no menu."""
        if ligado == (len(disabled_snap_toggles()) < len(SNAP_TOGGLES)):
            return
        if ligado:
            set_disabled_snap_toggles(self._snaps_antes)
        else:
            self._snaps_antes = disabled_snap_toggles()
            set_disabled_snap_toggles([t.key for t in SNAP_TOGGLES])
        self.janela._inferences_changed()
        self._mostrar_snaps()
        if not ligado:
            self.janela.viewport.flash_status("Captura de pontos e arestas desligada. Clique em Snaps para religar", 6000)

    def definir_polar(self, ligado):
        vp = self.janela.viewport
        vp.polar_deg = self.passo_polar if ligado else None
        if ligado:
            self.acao_orto.setChecked(False)
        vp.flash_status(f"Rastreamento polar {self.passo_polar:g}°" if ligado else "Polar desligado", 3000)

    def angulo_polar(self, graus):
        self.passo_polar = graus
        for g, a in self.acoes_angulo.items():
            a.setChecked(g == graus)
        if self.acao_polar.isChecked():
            self.definir_polar(True)
        else:
            self.acao_polar.setChecked(True)

    def linha_auxiliar(self, modo="livre"):
        if not self.acao_ver_guias.isChecked():
            self.acao_ver_guias.setChecked(True)
        vp = self.janela.viewport
        vp.set_active_tool(LinhaAuxiliar(self.janela, modo))
        vp.setFocus()
        self.atualizar()

    def ver_guias(self, ligado):
        cena = self.cena
        if cena.display_style.show_guides == ligado:
            return
        cena.display_style.show_guides = ligado
        if not ligado:
            for g in cena.guides:
                cena.selection.discard(g)
        cena.version += 1
        self.janela.viewport.update()

    def _menu_archbim(self):
        """O menu e a faixa saem da mesma lista: [(aba, [(grupo, [(rótulo, texto do botão, ícone, função)])])]."""
        abas = [
            ("Projeto", [
                ("Arquivo", [("Abrir qualquer formato…", "Abrir", "abrir", self.abrir),
                             ("Exportar IFC (BIM)…", "Exportar\nIFC", "exportar", "Arquivo/Exportar/IFC (BIM)"),
                             ("Abrir este projeto no IngeTrazo", "Abrir no\nIngeTrazo", "ingetrazo", self.abrir_no_ingetrazo)]),
                ("Pavimentos", [("Novo pavimento…", "Novo\npavimento", "novo_pavimento", self.novo_pavimento),
                                ("Pavimentos e níveis…", "Pavimentos\ne níveis", "pavimentos", self.pavimentos)]),
                ("Configuração", [("Preferências do projeto…", "Preferências", "preferencias", self.preferencias_do_projeto),
                                  ("Ambiente de trabalho…", "Ambiente de\ntrabalho", "ambiente_trabalho",
                                   self.ambiente_de_trabalho),
                                  ("Adicionar pasta de biblioteca…", "Pasta de\nbiblioteca", "pasta", self.adicionar_pasta),
                                  ("Controle de tempo…", "Controle\nde tempo", "tempo", self.controle_de_tempo),
                                  ("Sobre o ArchBIM", "Sobre", "sobre", self.sobre)]),
                ("Ajuda", [("Tutoriais dos comandos…", "Tutoriais", "tutorial", self.tutoriais.abrir_lista),
                           ("Oferecer tutorial ao clicar", "Oferecer\ntutorial", "tutorial_oferecer",
                            self.tutoriais.acao_oferecer)])]),
            ("Elementos", [
                ("Parâmetros", [("Todos os parâmetros…", "Todos os\nparâmetros", "parametros", self.todos_parametros),
                                ("Capturar parâmetros (Alt+clique)", "Capturar", "capturar", self.conta_gotas),
                                ("Aplicar parâmetros (Ctrl+Alt+clique)", "Aplicar", "aplicar", self.seringa)]),
                ("Modificar", [("Matriz (copiar em série)…", "Matriz", "matriz", self.abrir_matriz),
                               ("Chanfrar ou bolear arestas e segmentos…", "Chanfrar\nBolear", "chanfrar", self.chanfrar),
                               ("Revolver um perfil em torno de um eixo…", "Revolver", "revolver", self.revolver),
                               ("Localizar e selecionar por critérios…", "Localizar e\nselecionar", "localizar", self.localizar),
                               ("Converter em BIM…", "Converter\nem BIM", "converter", self.converter_em_bim),
                               ("Apagar elemento selecionado", "Apagar", "apagar", self.apagar)]),
                ("Editar em conjunto", [
                    ("Deslocar: paralela a uma distância…", "Deslocar", "deslocar", lambda: self.modificar("deslocar")),
                    ("Estender ou aparar até outra parede ou viga…", "Estender\naté", "estender", lambda: self.modificar("estender")),
                    ("Anexar o topo a uma laje, viga ou telhado…", "Anexar\no topo", "anexar_topo",
                     lambda: self.modificar("anexar_topo")),
                    ("Anexar a base a uma laje ou outro elemento…", "Anexar\na base", "anexar_base",
                     lambda: self.modificar("anexar_base")),
                    ("Copiar para outros pavimentos…", "Copiar p/\npavimentos", "copiar_pavimentos",
                     lambda: self.modificar("pavimentos"))]),
                ("Paredes", [("Hospedar uma parede nova nas selecionadas…", "Hospedar\nem outra", "hospedar",
                              lambda: self.modificar("hospedar")),
                             ("Soltar a parede hospedada", "Soltar\nhospedada", "dividir", lambda: self.modificar("soltar")),
                             ("Editar montagem: camadas, contorno, saliências e frisos…", "Editar\nmontagem", "montagem",
                              self.editar_montagem),
                             ("Unir paredes (seleção)", "Unir\nparedes", "juncoes", self.unir_paredes),
                             ("Separar paredes (seleção)", "Separar\nparedes", "dividir",
                              lambda: self.unir_paredes(False)),
                             ("Agrupar os selecionados", "Agrupar", "juncoes", self.agrupar),
                             ("Tirar os selecionados do grupo", "Desagrupar", "dividir", lambda: self.agrupar(False)),
                             ("Selecionar o grupo do elemento", "Selecionar\no grupo", "selecionar", self.selecionar_grupo),
                             ("Partir a parede antiga em um elemento por trecho", "Parede em\ntrechos", "dividir",
                              self.parede_em_trechos)]),
                ("Portas e janelas", [("Espelhar porta ou janela no eixo X", "Espelhar\nem X", "espelhar_x",
                                       lambda: self.espelhar_vaos("x")),
                                      ("Espelhar porta ou janela no eixo Y", "Espelhar\nem Y", "espelhar",
                                       lambda: self.espelhar_vaos("y"))]),
                ("Lajes", [("Laje por paredes (seleção)…", "Laje por\nparedes", "laje_paredes", self.laje_por_paredes),
                           ("Furo na laje", "Furo", "furo", self.furo_na_laje),
                           ("Shaft: o mesmo furo em todas as lajes", "Shaft", "shaft", lambda: self.furo_na_laje(True)),
                           ("Furos da laje selecionada…", "Editar\nfuros", "furos", self.furos_da_laje),
                           ("Ajustar perímetro da laje…", "Ajustar\nperímetro", "perimetro", self.ajustar_perimetro)]),
                ("Iluminação", [("Luminária", "Luminária", "luminaria", lambda: self.ferramenta("luminaria")),
                                ("Usar as luminárias como luzes na renderização", "Acender no\nrender", "sol",
                                 self.acender_luminarias)]),
                ("Modelos", [("Rodapés e rodatetos (modelos)…", "Rodapés e\nrodatetos", "moldura",
                              lambda: self.modelos_de_moldura()),
                             ("Guarda-corpos e corrimãos (modelos)…", "Guarda-corpos", "guarda",
                              lambda: self.modelos_de_guarda())])]),
            ("Vistas", [
                ("Elevações", [("Nova elevação (marcar na planta)", "Nova\nelevação", "elevacao", self.nova_elevacao),
                               ("Renomear a elevação aberta…", "Renomear", "renomear", self.renomear_elevacao),
                               ("Excluir a elevação aberta", "Excluir", "excluir_elevacao", self.excluir_elevacao)]),
                ("Cortes", [("Ajustar o corte (ângulo e posição)…", "Ajustar\ncorte", "ajustar_corte", self.ajustar_corte),
                            ("Excluir o corte", "Excluir\ncorte", "excluir_corte", self.excluir_corte),
                            ("Cortes 3D (vários planos)…", "Cortes 3D", "corte3d", self.cortes_3d)]),
                ("Gráficos", [("Linhas finas", "Linhas\nfinas", "linhas_finas", self.acao_linhas_finas),
                              ("Ver na escala da vista", "Ver na\nescala", "medir", self.ver_na_escala)]),
                ("Pranchas", [("Compositor de pranchas", "Compositor", "pranchas", "Arquivo/Compositor de folhas"),
                              ("Carimbo da prancha (ABNT)…", "Carimbo", "carimbo", self.editor_de_carimbo),
                              ("Lista de materiais…", "Lista de\nmateriais", "lista", self.lista_de_materiais)])])]
        self.menu_archbim = QMenu("ArchBIM", self.janela)
        montadas = [(aba, self._montar_aba(self.menu_archbim, grupos)) for aba, grupos in abas]
        # cada assunto com menu próprio aparece também na faixa, com os mesmos comandos
        self.menus_proprios = {}
        for aba, grupos in (("Telhados", aba_telhados.grupos(self)),
                            ("Massa e terreno", aba_massa.grupos(self)),
                            ("Materiais", self._aba_materiais()),
                            ("Documentação", aba_anotar.grupos(self)),
                            ("Integração", aba_integracao.grupos(self)),
                            ("Modelagem 3D", aba_modelagem.grupos(self)),
                            ("Passeio", aba_passeio.grupos(self))):
            menu = self.menus_proprios[aba] = QMenu(aba, self.janela)
            montadas.append((aba, self._montar_aba(menu, grupos)))
        self.menu_documentacao = self.menus_proprios["Documentação"]
        self.menu_integracao = self.menus_proprios["Integração"]
        self.faixa = Faixa(montadas)
        self.barra_faixa.addWidget(self.faixa)
        barra = self.janela.menuBar()
        antes = barra.actions()[1]
        for menu in (self.menu_archbim, *self.menus_proprios.values()):
            barra.insertMenu(antes, menu)
        for caminho in ("Ajuda/Procurar atualizações", "Ajuda/Novidades", "Janela/Idioma",
                        "Arquivo/Nova Janela"):
            if caminho in self.menus:
                self.menus[caminho].setVisible(False)

    def _aba_materiais(self):
        def no_painel(fn):
            return lambda: (self.painel_de_materiais(), self.materiais._tentar(fn))
        m = self.materiais
        return [("Biblioteca", [("Painel de materiais", "Materiais", "materiais", self.painel_de_materiais),
                                ("Novo material", "Novo\nmaterial", "material_novo", no_painel(m.novo)),
                                ("Guardar o material na sua biblioteca", "Guardar na\nbiblioteca", "pasta",
                                 no_painel(m.na_biblioteca))]),
                ("Aplicar", [("Aplicar o material à seleção", "Aplicar à\nseleção", "aplicar", no_painel(m.aplicar)),
                             ("Retirar o material da seleção", "Retirar", "apagar",
                              no_painel(lambda: m.aplicar(retirar=True)))])]

    def painel_de_materiais(self):
        self.dock_materiais.show()
        self.dock_materiais.raise_()
        self.materiais.atualizar()

    def _montar_aba(self, menu, grupos):
        """Põe os comandos no menu e devolve [(grupo, [QAction])] para a faixa.

        A ação de cada item é uma função, um caminho de menu da base, uma QAction pronta ou uma lista
        [(rótulo, função)], que vira submenu.
        """
        prontos = []
        for grupo, itens in grupos:
            acoes = []
            for rotulo, curto, desenho, fn in itens:
                if isinstance(fn, QAction):
                    a = fn
                elif isinstance(fn, (list, tuple)):
                    a = QAction(icone(desenho), rotulo, self.janela)
                    sub = QMenu(rotulo, self.janela)
                    for nome, executar in fn:
                        item = executar if isinstance(executar, QAction) else self._acao(nome, "", executar)
                        if item is not None:
                            item.setIcon(QIcon())
                            sub.addAction(item)
                    a.setMenu(sub)
                else:
                    a = self._acao(rotulo, desenho, fn, "Ctrl+Shift+T" if fn == self.todos_parametros else None)
                if a is not None:
                    a.setIconText(curto)
                    if not isinstance(fn, QAction):
                        a.setToolTip(rotulo)
                    acoes.append(a)
            menu.addSection(grupo)
            menu.addActions(acoes)
            prontos.append((grupo, acoes))
        return prontos

    # ---- documentação (listas, cotas automáticas, modelos de vista, revisões, publicação) ----------
    def lista(self, nome):
        """Mostra a lista numa tabela, com «Exportar CSV…»."""
        cab, linhas = DOC.listar(self.cena, nome)
        d = QDialog(self.janela)
        d.setWindowTitle(f"Lista — {nome}")
        d.resize(820, 420)
        caixa = QVBoxLayout(d)
        tabela = QTableWidget(len(linhas), len(cab))
        tabela.setHorizontalHeaderLabels(cab)
        for i, linha in enumerate(linhas):
            for j, v in enumerate(linha):
                tabela.setItem(i, j, QTableWidgetItem(str(v)))
        tabela.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tabela.setEditTriggers(QTableWidget.NoEditTriggers)
        caixa.addWidget(tabela)
        caixa.addWidget(QLabel(f"{len(linhas)} linhas" if linhas else "Nenhum elemento deste tipo no projeto."))
        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        csv_ = botoes.addButton("Exportar CSV…", QDialogButtonBox.ActionRole)
        botoes.rejected.connect(d.reject)
        d.tabela = tabela

        def exportar():
            caminho, _ = QFileDialog.getSaveFileName(d, "Exportar lista", f"{nome}.csv", "CSV (*.csv)")
            if caminho:
                DOC.para_csv(cab, linhas, caminho)
                self.janela.viewport.flash_status(f"Lista gravada em {caminho}", 6000)
        csv_.clicked.connect(exportar)
        caixa.addWidget(botoes)
        d.exec()

    def cotar_paredes(self):
        grupos = [g for g in self.cena.selection if (E.dados(g) or {}).get("tipo") in ("parede", "cortina")] or None
        try:
            n = DOC.cotar_paredes(self.cena, self.historia, grupos)
        except ValueError as erro:
            self._avisar(str(erro))
            return
        self.janela.viewport.flash_status(f"{n} cotas criadas (camada Cotas)", 6000)
        self.janela.viewport.update()

    def cotas_automaticas(self):
        resposta = self._perguntar("Cotas automáticas", [
            ("modo", "Cotas", list(cotagem.MODOS[::-1])),
            ("afastamento", "Afastamento das cotas externas (m)",
             f"{self.escala_da_vista() * cotagem.AFASTAMENTO_MM / 1000:g}".replace(".", ","))])
        if resposta is None:
            return
        try:
            self.criar_cotas(resposta["modo"], float(str(resposta["afastamento"]).replace(",", ".")))
        except ValueError as erro:
            self._avisar(str(erro))

    def criar_cotas(self, modo, afastamento=None):
        """Cota a vista aberta; as cotas automáticas anteriores dessa vista são refeitas."""
        if afastamento is None:
            afastamento = self.escala_da_vista() * cotagem.AFASTAMENTO_MM / 1000
        vp = self.janela.viewport
        camera = vp.camera
        plano = self.cena.active_section()
        if camera.perspective or self.barra_vistas.currentIndex() < 0:
            raise ValueError("abra uma planta, uma elevação ou um corte (pelo navegador) antes de cotar")
        if camera.pitch > 1.5:
            if plano is None or abs(plano.normal.z()) < 0.99:
                raise ValueError("abra a planta de um pavimento antes de cotar")
            cotas = cotagem.planta(self.cena, plano.point.z() - 0.02, modo, afastamento)
        else:
            corte = self.barra_vistas.tabData(self.barra_vistas.currentIndex())[0] == "corte"
            frente = camera.forward()
            direita = QVector3D.crossProduct(frente, QVector3D(0, 0, 1))
            cotas = cotagem.vertical(self.cena, direita, frente, modo, afastamento,
                                     plano.point if corte and plano is not None else None)
        nome = cotagem.PREFIXO + self.barra_vistas.tabText(self.barra_vistas.currentIndex())
        camada = E._camada(self.cena, nome)
        velhas = [DeleteDimensionsCommand([c for c in self.cena.dimensions if c.layer == nome])]
        novas = [AddDimensionCommand(Dimension(a, b, desvio, layer=camada, axis=eixo))
                 for a, b, desvio, eixo in cotas]
        E._executar(self.historia, CompoundCommand(velhas + novas))
        self._mostrar_cotas_da_aba()
        self._enquadrar()
        vp.flash_status(f"{len(novas)} cotas criadas (camada «{nome}»); duplo clique no valor edita o texto", 7000)
        vp.update()
        return len(novas)

    def _enquadrar(self):
        """Enquadrar tudo, incluindo as linhas das cotas automáticas da aba aberta."""
        self.janela._on_zoom_extents()
        i = self.barra_vistas.currentIndex()
        cotas_da_aba = [c for c in self.cena.dimensions
                        if i >= 0 and c.layer == cotagem.PREFIXO + self.barra_vistas.tabText(i)]
        limites = self.janela._extents_bounds()
        if not cotas_da_aba or limites is None:
            return
        pts = [p for c in cotas_da_aba for p in (c.a + c.offset, c.b + c.offset)] + list(limites)
        folga = QVector3D(0.4, 0.4, 0.4)                          # o texto passa da linha
        self.janela.viewport.camera.fit_box(
            QVector3D(*(min(p.toTuple()[k] for p in pts) for k in range(3))) - folga,
            QVector3D(*(max(p.toTuple()[k] for p in pts) for k in range(3))) + folga)
        self.janela.viewport.update()

    def _mostrar_cotas_da_aba(self):
        """Cada vista mostra só as cotas automáticas e as anotações dela."""
        i = self.barra_vistas.currentIndex()
        titulo = self.barra_vistas.tabText(i) if i >= 0 else None
        for camada in self.cena.layers:
            if camada.name.startswith(cotagem.PREFIXOS_DA_VISTA):
                camada.visible = camada.name.split(" · ", 1)[1] == titulo
        self.cena.version += 1

    def cronograma(self):
        return self.orcamento(aba=1)

    def orcamento(self, aba=0):
        dialogo = orcamento_ui.DialogoOrcamento(self.janela, self.cena, self.historia, aba)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def modelos_de_vista(self):
        modelos = DOC.modelos_de_vista(self.cena)
        acao = self._perguntar("Modelos de vista", [
            ("acao", "O que fazer", ["aplicar", "salvar o atual como…", "excluir"]),
            ("modelo", "Modelo (existente, para aplicar/excluir; novo nome, para salvar)", next(iter(modelos), "")),
            ("ocultos", "Tipos ocultos (separados por vírgula), ao salvar", "")])
        if acao is None:
            return
        try:
            if acao["acao"] == "aplicar":
                DOC.aplicar_modelo(self.cena, self.historia, acao["modelo"])
            elif acao["acao"] == "excluir":
                DOC.excluir_modelo(self.cena, self.historia, acao["modelo"])
            else:
                DOC.salvar_modelo(self.cena, self.historia, acao["modelo"],
                                  [t.strip() for t in acao["ocultos"].split(",") if t.strip()])
        except ValueError as erro:
            self._avisar(str(erro))
        self.janela.viewport.update()

    def revisoes(self):
        lista = DOC.revisoes(self.cena)
        resumo = "\n".join(f"{r['rev']}  {r['data']}  {r['descricao']} ({r['autor']})" for r in lista) or "Nenhuma revisão ainda."
        r = self._perguntar("Revisões — " + resumo.replace("\n", " | ")[:120],
                            [("descricao", "Descrição da nova revisão", ""), ("autor", "Autor (vazio = o do projeto)", "")])
        if r is None or not r["descricao"].strip():
            return
        try:
            rev = DOC.nova_revisao(self.cena, self.historia, r["descricao"], r["autor"])
        except ValueError as erro:
            self._avisar(str(erro))
            return
        self.janela.viewport.flash_status(f"Revisão {rev['rev']} registrada", 6000)

    def publicar(self):
        pasta = QFileDialog.getExistingDirectory(self.janela, "Publicar em…", str(IT.pasta_de_troca().parent / "Publicado"))
        if not pasta:
            return

        def pdf(destino):
            if not self.cena.compositions:
                return []
            self.janela._ensure_composer().export_all_pdf(str(destino), list(self.cena.compositions))
            return [destino] if Path(destino).is_file() else []
        try:
            arquivos = DOC.publicar(self.cena, pasta, pdf)
        except (ValueError, OSError) as erro:
            self._avisar(str(erro))
            return
        self.janela.viewport.flash_status(f"{len(arquivos)} arquivos publicados em {pasta}", 8000)
        return arquivos

    # ---- integração com os outros programas -------------------------------------------------
    def _nome_do_projeto(self):
        nome = AM.ler(self.cena)["info"]["nome"]
        atual = getattr(self.janela, "_current_path", None)
        return nome or (Path(atual).stem if atual else "projeto")

    def abrir_parceiro(self, nome):
        try:
            IT.abrir(nome)
        except (ValueError, OSError) as erro:
            self._avisar(str(erro))

    def enviar_para(self, nome, com_outros=False):
        try:
            arquivo = IT.exportar(self.cena, nome, self._nome_do_projeto())
            arquivos = [arquivo] + (IT.outros_modelos(arquivo.parent, arquivo) if com_outros else [])
            IT.abrir(nome, arquivos)
        except (ValueError, OSError) as erro:
            self._avisar(str(erro))
            return None
        if not IT.PROGRAMAS[nome]["linha_de_comando"]:
            QApplication.clipboard().setText(str(arquivo))
            QMessageBox.information(
                self.janela, "Integração",
                f"O {nome} foi aberto. Ele importa a base pela própria tela:\n\n"
                f"1. use «Importar base DWG/DXF»;\n2. escolha {arquivo.name}.\n\n"
                f"O caminho do arquivo foi copiado: {arquivo}")
        self.janela.viewport.flash_status(f"Enviado ao {nome}: {arquivo.name}", 6000)
        return arquivo

    def receber_da_troca(self):
        pasta = IT.pasta_de_troca()
        caminho, _ = QFileDialog.getOpenFileName(
            self.janela, "Receber da pasta de troca", str(pasta), "Modelos (*.ifc *.igz *.dxf *.dwg);;Todos os arquivos (*)")
        if caminho:
            self.janela.open_path(Path(caminho))

    def abrir_pasta_de_troca(self):
        os.startfile(str(IT.pasta_de_troca()))

    def programas_instalados(self):
        linhas = [f"{n}: {'instalado em ' + str(c) if c else 'não encontrado'}\n    {p}" for n, p, c in IT.situacao()]
        QMessageBox.information(self.janela, "Programas parceiros",
                                "\n".join(linhas) + f"\n\nPasta de troca: {IT.pasta_de_troca()}")

    def _abridores(self):
        """Duplo clique, linha de comando e Abrir recentes também passam por aqui."""
        for ext in (".ifc", *FECHADOS, ".obj", ".stl", ".glb", ".gsm", ".rfa", ".lcf", ".libpack", ".3dm", ".kmz"):
            self.janela.file_openers[ext] = self.abrir_arquivo

    # ---- ferramentas e caixa de informações ------------------------------
    def ferramenta(self, tipo):
        vp = self.janela.viewport
        if tipo == "revolucao":                             # tem janela e ferramenta próprias
            self._janela_revolver().carregar(self.parametros[tipo])
            return self.revolver()
        if tipo == "laje" and self.parametros[tipo].get("metodo") not in FUROS:
            self.parametros[tipo]["shaft"] = False
        vp.set_active_tool(FerramentaBIM(tipo, self.janela, self.parametros[tipo]))
        vp.setFocus()
        self.atualizar()

    def _selecao(self):
        """Os elementos selecionados, se forem todos do mesmo tipo."""
        achados = [g for g in self.cena.selection if E.dados(g)]
        return achados if len({E.dados(g)["tipo"] for g in achados}) == 1 else []

    def _reaver_selecao(self):
        """Desfazer troca o elemento editado pelo de antes: a seleção passa para ele em vez de se perder."""
        cena = self.cena
        vivos = {id(g) for g in cena.groups}
        if getattr(self, "_cena_escolhida", None) is cena:
            sumidos = [i for g, i in self._escolhidos if id(g) not in vivos]
            if sumidos:
                for g, d in E.todos(cena):
                    if d["id"] in sumidos and not g.hidden:
                        cena.selection.add(g)
        self._cena_escolhida = cena
        self._escolhidos = [(g, E.dados(g)["id"]) for g in cena.selection if hasattr(g, "ext") and E.dados(g)]

    def _duas_linhas(self):
        """A base rearruma as barras depois de montar a janela; as duas de baixo ficam em linhas próprias."""
        a, b = self.barra_rapidas, self.barra_auxilios
        if a.isVisible() and b.isVisible() and a.y() == b.y():
            self.janela.insertToolBarBreak(a if a.x() > b.x() else b)

    def atualizar(self):
        self._duas_linhas()
        if reforma.aplicar(self.cena, self.filtro_reforma):
            self.janela.viewport.update()
        ativa = self.janela.viewport.active_tool
        tipo = ativa.tipo if isinstance(ativa, FerramentaBIM) else None
        self._reaver_selecao()
        self.selecionados = [] if tipo else self._selecao()
        self.selecionado = self.selecionados[0] if self.selecionados else None
        pavs = E.projeto(self.cena)
        estado = (tipo, tuple(sorted(map(id, self.selecionados))), id(self.cena), self.cena.version, json.dumps(pavs),
                  len(self.cena.section_planes), tuple(v.name for v in self.cena.saved_views),
                  tuple((c.name, len(c.frames)) for c in self.cena.compositions))
        self.materiais.atualizar()
        if estado == self._visto:
            self.propriedades.atualizar()
            return
        self._visto = estado
        aberto = (id(self.cena), getattr(self.janela, "_current_path", None))
        if aberto != self._projeto_aberto:
            self._projeto_aberto = aberto
            AC.ao_abrir(self.cena)
            if aberto[1]:
                aba_integracao.conferir(self)
        self.janela.viewport.archbim_linhas_finas = self.acao_linhas_finas.isChecked()
        if not self.combo_escala.lineEdit().hasFocus():        # quem está digitando não perde o texto
            self._mostrar_escala()
        self.acao_ver_guias.setChecked(self.cena.display_style.show_guides)
        for t in MODOS:
            if t in self.botoes:
                self.botoes[t].setChecked(t == tipo)
        self.ultimo_tipo = tipo or self.ultimo_tipo
        criar = self.ultimo_tipo
        # a de edição é montada por último: com seleção, self.campos passa a ser o dela
        self._montar_info(criar, self.parametros[criar] if criar else {},
                          f"Ferramenta: {E.TIPOS[criar][0]}" if criar
                          else "Escolha uma ferramenta ou selecione um elemento", False)
        if self.selecionado is not None:
            d = E.dados(self.selecionado)
            n = len(self.selecionados)
            nome = E.TIPOS[d["tipo"]][0]
            self._montar_info(d["tipo"], d, f"Editar: {nome}" if n == 1 else f"Editar: {n} × {nome}", True)
        self.barra_edicao.setVisible(self.selecionado is not None)
        if self.selecionado is not None and E.dados(self.selecionado)["tipo"] in MODOS:
            self.janela_edicao.mostrar(self.selecionados)
        else:
            self.janela_edicao.chave = None
            self.janela_edicao.hide()
        self._seguir_revolucao(ativa)
        self._encher_navegador(pavs)
        self.mapas.encher()
        self.propriedades.atualizar()

    def _montar_info(self, tipo, valores, titulo, editando):
        pagina = QWidget(objectName="info")
        h = QHBoxLayout(pagina)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(QLabel(titulo, objectName="titulo_info"))
        self.campos, self.iniciais, self.tipo_info = {}, {}, tipo
        if tipo == "escada":                    # logo no começo, para não sumir na rolagem
            self._medidas_da_escada(h, valores)

        def botao(rotulo, fn):
            b = QPushButton(rotulo)
            b.clicked.connect(lambda _=False, f=fn: QTimer.singleShot(0, f))
            h.addWidget(b)

        if editando:                       # no começo: no fim da linha ficava fora da tela
            botao("Aplicar", self.aplicar)
            if tipo == "anotacao":
                self.campos_cota = {}
            else:
                self._campos_de_cota(h)
        elif tipo and cotas.parametro(tipo) in E.TIPOS[tipo][3]:       # em todas as ferramentas, à vista
            w, ler, sinal = campo_cota(valores.get("cota_zero"), True)
            sinal.connect(lambda _=None, d=self.parametros[tipo], f=ler: d.__setitem__("cota_zero", f()))
            h.addWidget(QLabel("Base ao nível 0:"))
            h.addWidget(w)
        if tipo in BARRA:
            self._barra_estrutural(h, tipo, valores, editando)
        if tipo in ("telhado", "moldura", "guarda", "cortina", "membrana", "morph", "massa", "subregiao", "divisa", "ambiente") and not editando:
            metodo = QComboBox()
            metodo.addItems(METODOS[tipo])
            metodo.setCurrentText(valores.get("metodo") or METODOS[tipo][0])
            metodo.currentTextChanged.connect(          # recomeça o desenho com o novo método
                lambda texto: (self.parametros[tipo].__setitem__("metodo", texto),
                               QTimer.singleShot(0, lambda: self.ferramenta(tipo))))
            h.addWidget(QLabel("Método:"))
            h.addWidget(metodo)
        for chave, padrao in ([(k, v) for k, v in campos_de(tipo, valores).items() if k in E.TIPOS[tipo][3]][:NA_CAIXA_DE.get(tipo, NA_CAIXA)] if tipo and tipo not in BARRA else ()):
            if chave == "fechada" and not editando:
                continue
            w, ler, sinal = novo_campo(chave, padrao, valores.get(chave, padrao))
            if not editando:
                destino = self.parametros[tipo]
                sinal.connect(lambda _=None, k=chave, f=ler, d=destino: d.__setitem__(k, f()))
                if chave == "modelo":                   # o modelo traz as medidas dele
                    sinal.connect(lambda _=None, f=ler: self._medidas_do_modelo(f()))
                if chave == "material":                 # o material traz o tipo de degrau e de apoio
                    sinal.connect(lambda _=None, f=ler: self._material_da_escada(f()))
                if chave == "modelo_luminaria":         # o modelo traz as medidas e a lâmpada dele
                    sinal.connect(lambda _=None, f=ler: self._modelo_da_luminaria(f()))
                if chave == "modelo_guarda":
                    sinal.connect(lambda _=None, f=ler, t=tipo: self._medidas_da_guarda(t, f()))
            self.campos[chave], self.iniciais[chave] = ler, ler()
            if tipo == "telhado" and chave == "inclinacao":
                geral = sinal
            if tipo == "telhado" and chave == "forma" and not editando:
                sinal.connect(lambda _=None: (setattr(self, "_visto", None), QTimer.singleShot(0, self.atualizar)))
            h.addWidget(QLabel(ROTULOS[chave] + ":"))
            h.addWidget(w)
        if tipo == "telhado" and valores.get("forma") == "quatro águas" and (
                editando and len(valores.get("pontos", ())) == 2
                or not editando and valores.get("metodo") != "poligonal"):
            self._aguas_do_telhado_na_barra(h, valores, geral, None if editando else self.parametros[tipo])
        if tipo in E.VAOS and E.graus_aberta(tipo, valores):
            self._folha_aberta(h, tipo, valores, editando)
        if tipo:
            botoes = [] if tipo in BARRA else [("Todos os parâmetros…", lambda e=editando: self.todos_parametros(e))]
            if editando:
                botoes = [*botoes, ("Apagar", self.apagar), ("Copiar para a ferramenta", self.copiar_parametros)]
            if tipo in ("moldura", "guarda", "escada"):
                botoes.insert(0, ("Lista de materiais…", self.lista_de_materiais))
            if tipo in ("guarda", "escada"):
                botoes.insert(0, ("Guarda-corpo e modelos…", lambda e=editando: self.modelos_de_guarda(e)))
            if tipo == "laje" and editando:
                botoes[:0] = [("Ajustar perímetro…", self.ajustar_perimetro), ("Furos…", self.furos_da_laje)]
            if tipo == "telhado":
                botoes.insert(0, ("Lista de materiais…", self.lista_de_materiais))
                if editando:
                    botoes.insert(0, ("Águas…", self.aguas_do_telhado))
            if tipo == "moldura":
                if not editando:
                    botoes.insert(0, ("Em todos os ambientes", lambda: self.moldura_em_todos()))
                botoes.insert(0, ("Perfil e modelos…", lambda e=editando: self.modelos_de_moldura(e)))
            botoes.append(("Guardar na biblioteca", lambda t=tipo, e=editando: self.guardar(t, e)))
            for rotulo, fn in botoes:
                botao(rotulo, fn)
        h.addStretch(1)
        (self.edicao_rolagem if editando else self.criacao_rolagem).setWidget(pagina)

    def _aguas_do_telhado_na_barra(self, h, valores, geral, destino):
        """Quatro águas: a inclinação de cada uma; só as mexidas (ou já próprias) vão para «inclinacoes»."""
        proprias = TH.inclinacoes_por_lado(valores.get("inclinacoes"), 4)
        tocadas, campos = set(proprias), []

        def guardar():
            if destino is not None:
                destino["inclinacoes"] = ler()
        base = float(valores.get("inclinacao") or 30.0)
        for i, nome in enumerate(("Frente", "Direita", "Fundo", "Esquerda")):
            sp = QDoubleSpinBox()
            sp.setRange(1.0, 84.0)
            sp.setDecimals(1)
            sp.setSuffix(" °")
            sp.setValue(proprias.get(i, base))
            sp.setAccessibleName(f"Inclinação {nome}")
            sp.valueChanged.connect(lambda _=0, k=i: (tocadas.add(k), guardar()))
            campos.append(sp)
            h.addWidget(QLabel(f"{nome}:"))
            h.addWidget(sp)

        def segue_a_geral(*_):                  # as águas que ninguém mexeu acompanham a inclinação geral
            novo = self.campos["inclinacao"]()
            for k, sp in enumerate(campos):
                if k not in tocadas:
                    sp.blockSignals(True)
                    sp.setValue(novo)
                    sp.blockSignals(False)
        geral.connect(segue_a_geral)

        def ler():
            return "; ".join(f"{k + 1}={campos[k].value():g}" for k in sorted(tocadas))
        self.campos["inclinacoes"], self.iniciais["inclinacoes"] = ler, ler()

    def _folha_aberta(self, h, tipo, valores, editando):
        """Porta ou janela fechada ou aberta no modelo; o ângulo exato fica em «Todos os parâmetros»."""
        graus = float(valores.get("graus", 0.0))
        folha = QComboBox()
        folha.addItems(("fechada", "aberta"))
        folha.setCurrentIndex(1 if graus > 0 else 0)
        folha.setAccessibleName("Folha")

        def ler():                          # já aberta num ângulo próprio: esse ângulo fica
            return (graus or E.graus_aberta(tipo, valores)) if folha.currentIndex() else 0.0

        if editando:
            self.campos["graus"], self.iniciais["graus"] = ler, ler()
        else:
            folha.currentIndexChanged.connect(lambda _=0: self.parametros[tipo].__setitem__("graus", ler()))
        h.addWidget(QLabel("Folha:"))
        h.addWidget(folha)

    # ---- rodapés e rodatetos ----------------------------------------------
    def modelos_de_moldura(self, editando=None):
        """A janela dos modelos; com um rodapé selecionado, mostra o perfil dele."""
        if editando is None:
            editando = bool(self.selecionado is not None and E.dados(self.selecionado)["tipo"] == "moldura")
        elemento = E.dados(self.selecionado) if editando and self.selecionado is not None else None
        dialogo = DialogoMolduras(self.janela, self, elemento, self.parametros["moldura"].get("modelo"))
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def _medidas_do_modelo(self, nome):
        achado = M.modelos().get(nome)
        if achado:
            saliencia, altura = M.medidas(achado[1])
            self.parametros["moldura"].update(modelo=nome, altura_perfil=altura / 1000, saliencia=saliencia / 1000)
            self._visto = None
            QTimer.singleShot(0, self.atualizar)

    def modelos_mudaram(self):
        self._visto = None
        QTimer.singleShot(0, self.atualizar)

    def usar_modelo(self, nome, metodo):
        self._medidas_do_modelo(nome)
        self.parametros["moldura"]["metodo"] = metodo
        self.cena.selection.clear()
        self.ferramenta("moldura")

    def moldura_em_todos(self, nome=None):
        """Um rodapé (ou rodateto) em cada ambiente do pavimento ativo."""
        if nome:
            self._medidas_do_modelo(nome)
        extra = {k: v for k, v in self.parametros["moldura"].items()
                 if v not in (None, "") and k not in ("metodo", "fechada", "face")}
        try:
            feitos = E.molduras_nos_ambientes(self.cena, self.historia, **extra)
        except ValueError as erro:
            self._avisar(str(erro))
            return False
        self.janela.viewport.update()
        self.janela.viewport.flash_status(
            f"{len(feitos)} ambiente(s) receberam" if feitos else "Os ambientes já têm um igual", 5000)
        return True

    def aplicar_modelo_na_selecao(self, nome):
        self.selecionados = [g for g in self._selecao() if E.dados(g)["tipo"] == "moldura"]
        self._editar_selecionados({"modelo": nome})

    # ---- escadas, guarda-corpos e corrimãos ---------------------------------
    def _medidas_da_escada(self, h, valores):
        """O que resulta dos parâmetros: quantos degraus, espelho e a regra 2e+p."""
        d = {**valores, "altura": valores.get("altura") or E.pavimento(self.cena)["altura"]}
        try:
            texto = escadas.resumo(d)
        except (ValueError, KeyError, ZeroDivisionError):
            return
        h.addWidget(QLabel(texto))

    def _material_da_escada(self, material):
        self.parametros["escada"].update(escadas.PRESETS.get(material, {}), material=material)
        self.modelos_mudaram()

    def modelos_de_guarda(self, editando=None):
        """A janela dos modelos; com guarda-corpo ou escada selecionados, mostra o aplicado."""
        selecionado = self.selecionado is not None and E.dados(self.selecionado)["tipo"] in ("guarda", "escada")
        elemento = E.dados(self.selecionado) if selecionado and editando is not False else None
        dialogo = DialogoGuardas(self.janela, self, elemento, self.parametros["guarda"].get("modelo_guarda"))
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def _medidas_da_guarda(self, tipo, nome):
        modelo = guarda.modelos().get(nome)
        if not modelo:
            return
        if tipo == "guarda":
            self.parametros["guarda"].update({k: v for k, v in modelo.items() if k != "perfil_corrimao"})
        else:
            self.parametros[tipo]["altura_guarda"] = modelo["altura_guarda"]
        self.parametros[tipo]["modelo_guarda"] = nome
        self.modelos_mudaram()

    def _modelo_da_luminaria(self, modelo):
        self.parametros["luminaria"].update(E.N.LU.medidas(modelo))
        self.modelos_mudaram()

    def acender_luminarias(self):
        """Leva as luminárias ligadas para as luzes da renderização."""
        n, comando = E.N.LU.comando_das_luzes(self.cena, E.todos(self.cena))
        self.historia.execute(comando)
        self.janela.viewport.flash_status(
            f"{n} luz(es) das luminárias na renderização; em Extensões > renderizar, escolha o ambiente de noite" if n
            else "Não há luminárias visíveis no projeto", 8000)

    def usar_guarda(self, nome, metodo):
        self._medidas_da_guarda("guarda", nome)
        self.parametros["guarda"]["metodo"] = metodo
        self.cena.selection.clear()
        self.ferramenta("guarda")

    def usar_guarda_na_escada(self, nome):
        """A próxima escada já sai com este modelo."""
        self._medidas_da_guarda("escada", nome)
        if self.parametros["escada"].get("guarda_corpo", "nenhum") == "nenhum":
            self.parametros["escada"]["guarda_corpo"] = "ambos"
        self.cena.selection.clear()
        self.ferramenta("escada")

    def aplicar_guarda_na_selecao(self, nome):
        self.selecionados = [g for g in self._selecao() if E.dados(g)["tipo"] in ("guarda", "escada")]

        def mudanca(g):
            d = E.dados(g)
            novo = {"modelo_guarda": nome}
            if d["tipo"] == "escada" and d.get("guarda_corpo", "nenhum") == "nenhum":
                novo["guarda_corpo"] = "ambos"
            return novo
        self._editar_selecionados(mudanca)

    def _barra_estrutural(self, h, tipo, valores, editando):
        """Definição padrão, camada, método de geometria, referência e estrutura, como no ArchiCAD."""
        destino = None if editando else self.parametros[tipo]

        def botao(rotulo, fn):
            b = QPushButton(rotulo)
            b.clicked.connect(lambda _=False: QTimer.singleShot(0, fn))
            h.addWidget(b)

        def juntar(chave, rotulo, widget, ler, sinal, refaz=False):
            def guardar(*_):
                destino[chave] = ler()
                if chave in ("composicao", "perfil") and tipo in ("parede", "laje"):
                    self.esquecer_montagem(tipo)
                if refaz:                          # a escolha muda quais campos aparecem
                    self._visto = None
                    QTimer.singleShot(0, self.atualizar)
            if destino is not None:
                sinal.connect(guardar)
            if chave != "metodo":
                self.campos[chave], self.iniciais[chave] = ler, ler()
            h.addWidget(QLabel(rotulo + ":"))
            h.addWidget(widget)

        botao("Definição padrão…" if not editando else "Definições…", lambda: self.todos_parametros(editando))
        camadas = QComboBox()
        camadas.setEditable(True)
        camadas.setMinimumWidth(110)
        camadas.addItems([SEM_CAMADA] + [c.name for c in self.cena.layers])
        camadas.setCurrentText(self.selecionado.layer if editando else valores.get("camada") or SEM_CAMADA)
        juntar("camada", "Camada", camadas,
               lambda: "" if camadas.currentText() == SEM_CAMADA else camadas.currentText().strip(),
               camadas.currentTextChanged)
        if not editando:
            metodo = QComboBox(objectName="metodo")
            for nome in METODOS[tipo]:
                metodo.addItem(icone(ICONES_METODO[nome]) if tipo == "parede" else QIcon(), nome)
            metodo.setCurrentText(valores.get("metodo") or METODOS[tipo][0])
            if tipo == "parede":                    # a espessura no fim só aparece na trapezoidal
                metodo.currentTextChanged.connect(lambda nome: (
                    setattr(self, "_visto", None), nome != "trapezoidal" or destino.get("espessura_fim")
                    or destino.__setitem__("espessura_fim", 2 * (destino.get("espessura") or 0.15))))
            juntar("metodo", "Método geométrico" if tipo == "parede" else "Método", metodo, metodo.currentText, metodo.currentTextChanged)
            metodo.currentTextChanged.connect(          # recomeça o desenho com o novo método
                lambda *_: QTimer.singleShot(0, lambda: self.ferramenta(tipo)))
        if tipo == "pilar":
            botao("Planta e corte…", self.planta_e_corte)
        if tipo in ("parede", "laje"):
            botao("Montagem…", lambda: self.editar_montagem(None if editando else tipo))

        estrutura = valores.get("estrutura", "básica")
        if tipo == "viga" and estrutura != "composta":
            estrutura = "básica" if valores.get("secao", "retangular") in SECOES_BASICAS else "perfil complexo"
        for chave in BARRA[tipo]:
            padrao = E.TIPOS[tipo][3][chave]
            valor = estrutura if chave == "estrutura" else valores.get(chave, padrao)
            if not editando and (
                    chave == "composicao" and estrutura != "composta"
                    or chave == "perfil" and estrutura != "perfil complexo"
                    or chave == "espessura" and estrutura == "composta"
                    or chave == "espessura_fim" and valores.get("metodo") != "trapezoidal"
                    or chave == "secao" and tipo == "viga" and estrutura == "composta"
                    or chave == "altura_pico" and valores.get("forma_topo", "reto") == "reto"):
                continue
            if chave == "espessura_fim" and editando and not valor:
                continue
            w, ler, sinal = novo_campo(chave, padrao, valor, tipo)
            if tipo == "viga" and chave == "estrutura" and destino is not None:
                # na viga, básica ou perfil complexo é a escolha da seção
                sinal.connect(lambda *_, f=ler: self._secao_da_viga(destino, f()))
            juntar(chave, ROTULOS[chave], w, ler, sinal, refaz=chave in ("estrutura", "forma_topo"))

    @staticmethod
    def _secao_da_viga(destino, estrutura):
        secao = destino.get("secao", "retangular")
        if estrutura == "básica" and secao not in SECOES_BASICAS:
            destino["secao"] = "retangular"
        elif estrutura == "perfil complexo" and secao in SECOES_BASICAS:
            destino["secao"] = "perfil I"

    def planta_e_corte(self):
        """Altura do plano de corte da planta, medida a partir do piso do pavimento."""
        altura, ok = QInputDialog.getDouble(self.janela, "Planta e corte", "Plano de corte da planta (m acima do piso):",
                                            E.corte_da_planta(self.cena), 0.05, 50, 2)
        if ok:
            E.definir_corte_da_planta(self.cena, self.historia, altura)
            self.planta()

    def _avisar(self, texto):
        self.janela.viewport.flash_status(texto, 6000)
        QMessageBox.warning(self.janela, "ArchBIM", texto)

    def aplicar(self):
        # só o que foi mexido: com vários selecionados, o resto de cada um fica como estava
        mudancas = {k: f() for k, f in self.campos.items() if f() != self.iniciais[k] and f() is not None}
        if self.tipo_info == "viga" and mudancas.get("estrutura") in ("básica", "perfil complexo"):
            atual = {"secao": mudancas.get("secao", E.dados(self.selecionado)["secao"])}
            self._secao_da_viga(atual, mudancas["estrutura"])
            mudancas.update(atual)
        pedidos = {q: w.value() for q, (w, inicial) in self.campos_cota.items() if abs(w.value() - inicial) > 5e-4}
        ref = self.ref_cota
        if self.tipo_info == "parede" and not (mudancas or pedidos):
            mudancas = lambda _g: {}                      # sem mudança, refaz a parede e os vãos dela
        with E.um_passo(self.historia):
            self._editar_selecionados(mudancas)
            for qual, valor in pedidos.items():           # a base antes do topo
                self._editar_selecionados(lambda g, q=qual, v=valor: cotas.mudanca(
                    g, q, v + (cotas.piso(self.cena, g) if ref == "pavimento" else 0.0)))

    def _campos_de_cota(self, h):
        """Base e topo do elemento, ao zero do projeto ou ao piso do pavimento."""
        g = self.selecionados[0]
        chao = cotas.piso(self.cena, g) if self.ref_cota == "pavimento" else 0.0
        self.campos_cota = {}
        for qual, valor in zip(("base", "topo"), cotas.cotas(g)):
            w = QDoubleSpinBox(objectName="cota_" + qual)
            w.setRange(-1000.0, 1000.0)
            w.setDecimals(3)
            w.setSingleStep(0.05)
            w.setValue(valor - chao)
            self.campos_cota[qual] = (w, w.value())
            h.addWidget(QLabel("Base:" if qual == "base" else "Topo:"))
            h.addWidget(w)
        ref = QComboBox(objectName="cota_ref")
        ref.addItem("ao nível 0", "zero")
        ref.addItem("ao pavimento", "pavimento")
        ref.setCurrentIndex(ref.findData(self.ref_cota))
        ref.currentIndexChanged.connect(lambda _=0, c=ref: self._trocar_ref(c.currentData()))
        h.addWidget(ref)

    def _trocar_ref(self, ref):
        self.ref_cota, self._visto = ref, None
        QTimer.singleShot(0, self.atualizar)

    def mudar_cota(self, grupo, qual, valor):
        """Usado pelo clique e pelo arraste das cotas na vista."""
        self.selecionados = [grupo]
        self._editar_selecionados(lambda g: cotas.mudanca(g, qual, valor))

    def menu_do_botao_direito(self, menu):
        """Abrir, fechar e espelhar as portas e janelas selecionadas, no alto do menu."""
        aba_modelagem.sem_dobradica(self, menu)
        todos = [(g, d) for g in self.cena.selection for d in (E.dados(g),) if d and d["tipo"] in E.VAOS]
        if not todos:
            return
        inicio = menu.actions()[0] if menu.actions() else None
        for eixo in "xy":
            acao = QAction(f"Espelhar no eixo {eixo.upper()}", menu)
            acao.triggered.connect(lambda _=False, e=eixo: QTimer.singleShot(0, lambda: self.espelhar_vaos(e)))
            menu.insertAction(inicio, acao)
        menu.insertSeparator(inicio)
        vaos = [(g, d) for g, d in todos if E.graus_aberta(d["tipo"], d)]
        if not vaos:
            return
        tipos = {d["tipo"] for _, d in vaos}
        nome = E.TIPOS[tipos.pop()][0].lower() if len(vaos) == 1 else f"{len(vaos)} folhas"
        antes = menu.actions()[0] if menu.actions() else None
        for rotulo, abrir in (("Abrir", True), ("Fechar", False)):
            alvos = [g for g, d in vaos if (d.get("graus", 0.0) > 0) != abrir]
            if not alvos:
                continue
            acao = QAction(f"{rotulo} {nome}", menu)
            acao.triggered.connect(
                lambda _=False, a=alvos, x=abrir: QTimer.singleShot(0, lambda: self.abrir_folhas(a, x)))
            menu.insertAction(antes, acao)
        menu.insertSeparator(antes)

    def espelhar_vaos(self, eixo):
        """Espelha as portas e janelas selecionadas no eixo do mundo, cada uma no próprio vão da parede."""
        grupos = [g for g in self.cena.selection if (E.dados(g) or {}).get("tipo") in E.VAOS]
        if not grupos:
            self.janela.viewport.flash_status("Selecione a porta (ou janela) que quer espelhar", 5000)
            return
        novos, erros = [], []
        for g in grupos:
            try:
                novos.append(MD.espelhar_vao(self.cena, self.historia, g, eixo))
            except ValueError as erro:
                novos.append(g)
                erros.append(f"{g.name}: {erro}")
        self.cena.selection.clear()
        for g in novos:
            self.cena.selection.add(g)
        self._visto = None
        self.janela.viewport.update()
        self.atualizar()
        if erros:
            self._avisar("\n".join(erros[:8]))
        else:
            self.janela.viewport.flash_status(f"{len(novos)} peça(s) espelhada(s) no eixo {eixo.upper()}", 4000)

    def abrir_folhas(self, grupos, abrir):
        def mudanca(g):
            d = E.dados(g)
            return {"graus": E.graus_aberta(d["tipo"], d) if abrir else 0.0}
        self.selecionados = grupos
        self._editar_selecionados(mudanca)

    def abrir_matriz(self):
        """Matriz linear, polar, radial ou por traçado; sobre uma matriz já feita, refaz com os novos valores."""
        selecao = [g for g in self.cena.selection if (E.dados(g) if hasattr(g, "ext") else None)]
        linhas = [e for e in self.cena.selection if hasattr(e, "v0")]
        if not selecao:
            self._avisar("Selecione os elementos a copiar (e, para seguir um traçado, também as linhas dele).")
            return
        achado = MZ.da_selecao(self.cena, selecao)
        antes = {**MZ.PADRAO, **(achado[0]["parametros"] if achado else {"modo": "traçado" if linhas else "polar"})}
        if linhas:
            antes["modo"] = "traçado"
        modos = [antes["modo"], *(m for m in MZ.MODOS if m != antes["modo"])]
        campos = [("modo", "Tipo de matriz", modos),
                  ("copias", "Número de cópias (por raio, na radial)", int(antes["copias"])),
                  ("distancia", "Distância entre as cópias (m; 0 = distribuir)", float(antes["distancia"])),
                  ("angulo", "Ângulo entre cópias ou raios (°; 0 = a volta toda)", float(antes["angulo"])),
                  ("raios", "Raios (matriz radial)", int(antes["raios"])),
                  ("girar", "Cópias giradas (desligado: ficam retas)", bool(antes["girar"])),
                  ("giro", "Rotação a mais em cada cópia (°)", float(antes["giro"])),
                  ("dx", "Deslocar cada cópia em X (m)", float(antes["dx"])),
                  ("dy", "Deslocar cada cópia em Y (m)", float(antes["dy"])),
                  ("dz", "Deslocar cada cópia em Z (m)", float(antes["dz"]))]
        if achado:
            campos.insert(0, ("acao", "A seleção já é uma matriz",
                              ["editar a matriz (refaz as cópias)", "criar outra matriz"]))
        p = self._perguntar("Matriz", campos)
        if p is None:
            return
        editar = p.pop("acao", "").startswith("editar")
        receita, originais, copias = achado if editar else (None, selecao, [])
        if linhas:
            try:
                caminho = MZ.caminho_das_linhas(linhas)
            except ValueError as erro:
                self._avisar(str(erro))
                return
        else:
            caminho = [QVector3D(*q) for q in receita["caminho"]] if receita and receita["caminho"] else None

        def fazer(centro=None):
            try:
                novos = MZ.criar(self.cena, self.historia, originais, p, centro, caminho, apagar=copias)
            except ValueError as erro:
                self._avisar(str(erro))
                return
            self.cena.selection.clear()
            for g in novos:
                self.cena.selection.add(g)
            self.cena.version += 1
            self._visto = None
            self.atualizar()
            self.janela.viewport.flash_status(f"{len(novos)} cópias criadas", 6000)
            self.janela.viewport.update()

        if p["modo"] in ("linear", "traçado"):
            fazer()
        elif receita and receita["centro"]:
            fazer(QVector3D(*receita["centro"], 0))
        else:
            self.janela.viewport.set_active_tool(CentroDaMatriz(fazer))
            self.janela.viewport.flash_status("Matriz: clique o centro", 10000)
            self.janela.viewport.setFocus()

    def levantar_paredes(self, paredes, dz):
        """Soma ``dz`` à altura de cada parede (Empurrar/Puxar); devolve os erros."""
        novas, erros = [], []
        with E.um_passo(self.historia):
            for g in paredes:
                g = E.atual(self.cena, g) or g
                try:
                    novas.append(E.editar(self.cena, self.historia, g, altura=round(E.dados(g)["altura"] + dz, 3)))
                except ValueError as erro:
                    novas.append(g)
                    erros.append(f"{g.name}: {erro}")
        self.cena.selection.clear()
        for g in novas:
            self.cena.selection.add(g)
        self.cena.version += 1
        self._visto = None
        self.atualizar()
        return erros

    def _editar_selecionados(self, mudancas):
        """``mudancas``: o mesmo para todos, ou uma função que diz o de cada grupo."""
        if not (self.selecionados and mudancas):
            return
        novos, erros = [], []
        with E.um_passo(self.historia):
            for g in list(self.selecionados):
                g = E.atual(self.cena, g) or g
                try:
                    novos.append(E.editar(self.cena, self.historia, g,
                                          **(mudancas(g) if callable(mudancas) else mudancas)))
                except ValueError as erro:
                    novos.append(g)
                    erros.append(f"{g.name}: {erro}")
        if len(erros) == len(novos):                      # nada mudou: o que foi digitado fica nos campos
            self._avisar("Não foi possível aplicar:\n" + "\n".join(erros[:8]))
            return
        self.cena.selection.clear()
        for g in novos:
            self.cena.selection.add(g)
        self.cena.version += 1
        self.janela.viewport.update()
        self._visto = None
        self.atualizar()
        if erros:
            self._avisar("Não foi possível aplicar:\n" + "\n".join(erros[:8]))

    def todos_parametros(self, editando=None):
        """A janela com a lista inteira; sem dizer qual barra pediu, vale a seleção, se houver."""
        if editando is None:
            editando = self.selecionado is not None
        tipo = getattr(self, "tipo_info", None) if editando else self.ultimo_tipo
        if tipo is None:
            self.janela.viewport.flash_status("Escolha uma ferramenta ou selecione um elemento", 4000)
            return None
        if editando:
            d = E.dados(self.selecionado)
            valores = d
            extras = extras_de(d) if len(self.selecionados) == 1 else {}
        else:
            valores, extras = self.parametros[tipo], None
        dialogo = DialogoParametros(self.janela, tipo, valores, f"Parâmetros - {E.TIPOS[tipo][0]}", extras)

        def aceitar():
            mudancas = dialogo.mudancas()
            if editando:
                QTimer.singleShot(0, lambda: self._editar_selecionados(mudancas))
            else:
                self.parametros[tipo].update(mudancas)
                self._visto = None
                QTimer.singleShot(0, self.atualizar)

        dialogo.accepted.connect(aceitar)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def conta_gotas(self):
        """Com um elemento selecionado captura dele; sem seleção, espera o clique."""
        if self.selecionado is not None:
            self.capturar_parametros(self.selecionado)
        else:
            self.janela.viewport.set_active_tool(parametros.FerramentaParametros(self, False))
            self._visto = None
            self.atualizar()

    def seringa(self):
        if self.selecionados and self.capturado:
            self.aplicar_parametros(list(self.selecionados))
        else:
            self.janela.viewport.set_active_tool(parametros.FerramentaParametros(self, True))
            self._visto = None
            self.atualizar()

    def aplicar_parametros(self, grupos):
        """A seringa: as definições da ferramenta capturada vão para elementos do mesmo tipo."""
        vp = self.janela.viewport
        if self.capturado is None:
            vp.flash_status("Capture primeiro: Alt+clique no elemento de origem", 6000)
            return 0
        feitos, outros, erros = 0, 0, []
        for g in grupos:
            g = E.atual(self.cena, g) or g
            if E.dados(g)["tipo"] != self.capturado:
                outros += 1
                continue
            muda = parametros.mudancas(self.parametros[self.capturado], g)
            if not muda:
                continue
            escolhido = g in self.cena.selection
            try:
                novo = E.editar(self.cena, self.historia, g, **muda)
            except ValueError as erro:
                erros.append(f"{g.name}: {erro}")
                continue
            self.cena.selection.discard(g)
            if escolhido:
                self.cena.selection.add(novo)
            feitos += 1
        self.cena.version += 1
        self._visto = None
        self.atualizar()
        vp.update()
        nome = E.TIPOS[self.capturado][0]
        vp.flash_status(f"Parâmetros aplicados a {feitos} elemento(s)" if feitos or not outros
                        else f"Os parâmetros capturados são de {nome}: clique num igual", 5000)
        if erros:
            self._avisar("Não foi possível aplicar:\n" + "\n".join(erros[:8]))
        return feitos

    def copiar_parametros(self):
        if self.selecionado is not None:
            self.capturar_parametros(self.selecionado)

    def capturar_parametros(self, grupo):
        """Conta-gotas do ArchiCAD: a ferramenta passa a desenhar igual ao elemento."""
        d = E.dados(grupo)
        self.capturado = d["tipo"]
        tipo = d["tipo"]
        self.parametros[tipo].clear()
        self.parametros[tipo].update({k: d.get(k, v) for k, v in parametros_de(tipo).items() if k != "fechada"})
        self.cena.selection.clear()
        self._visto = None
        self.ferramenta(tipo)

    def apagar(self):
        escolhidos = self._selecao()
        if not escolhidos:
            self.janela.viewport.flash_status("Selecione um elemento do ArchBIM", 4000)
            return
        with E.um_passo(self.historia):
            for g in escolhidos:
                g = E.atual(self.cena, g)           # a parede apagada já pode ter levado o vão
                if g is not None:
                    E.apagar(self.cena, self.historia, g)
        self.cena.selection.clear()
        self.janela.viewport.update()
        self.atualizar()

    def unir_paredes(self, ligar=True):
        """Une as paredes selecionadas às que tocam nelas, ou as separa."""
        try:
            mudou = juntas.unir(self.cena, self.historia, self._selecao(), bool(ligar))
        except ValueError as erro:
            self.janela.viewport.flash_status(f"Unir paredes: {erro}", 5000)
            return
        texto = "unidas às que tocam nelas" if ligar else "separadas das vizinhas"
        self.janela.viewport.flash_status(f"Paredes {texto}" if mudou else f"As paredes já estão {texto}", 5000)
        self.janela.viewport.update()

    def agrupar(self, juntar=True):
        """Põe os elementos selecionados num grupo novo, ou os tira do grupo."""
        try:
            juntas.agrupar(self.cena, self.historia, list(self.cena.selection), juntar)
        except ValueError as erro:
            self.janela.viewport.flash_status(f"Agrupar: {erro}", 5000)
            return
        self.janela.viewport.flash_status("Grupo criado: «Selecionar o grupo» escolhe todos de uma vez" if juntar
                                          else "Os elementos saíram do grupo", 5000)

    def selecionar_grupo(self):
        """Seleciona todos os do grupo dos elementos selecionados (para editar ou mover juntos)."""
        todos = {id(x): x for g in list(self.cena.selection) for x in juntas.do_conjunto(self.cena, g)}
        self.cena.selection.clear()
        for g in todos.values():
            self.cena.selection.add(g)
        self.cena.version += 1
        self.janela.viewport.update()
        self.atualizar()

    def parede_em_trechos(self):
        """Parede de vários trechos (de projeto antigo) vira uma parede por trecho, agrupadas."""
        feitos = 0
        for g in [g for g in self._selecao() if E.dados(g)["tipo"] == "parede"]:
            try:
                E.separar_em_trechos(self.cena, self.historia, E.atual(self.cena, g) or g)
                feitos += 1
            except ValueError:
                pass
        self.janela.viewport.flash_status(f"{feitos} parede(s) partidas em trechos" if feitos
                                          else "Selecione uma parede com mais de um trecho", 5000)
        self.cena.selection.clear()
        self.atualizar()

    def _paredes_encostaram(self, cena, movidas, vizinhas):
        """Uma parede foi movida para cima de outra: a pergunta não trava o programa e vale por este movimento."""
        if cena is not self.cena or getattr(self, "_perguntando_uniao", False):
            return
        self._perguntando_uniao = True

        def responder(botao):
            self._perguntando_uniao = sim = botao is unir
            presentes = [g for g in (*movidas, *vizinhas) if any(g is x for x in cena.groups)]
            movidas_ainda = [g for g in movidas if any(g is x for x in presentes)]
            try:
                if cena is self.cena and movidas_ainda:
                    juntas.unir(cena, self.historia, presentes if sim else movidas_ainda, sim,
                                alinhar=movidas_ainda if sim else ())
            finally:
                self._perguntando_uniao = False
            self.janela.viewport.update()

        caixa = self._pergunta_uniao = QMessageBox(QMessageBox.Question, "Unir paredes",
                                                   "A parede encostou em outra. Deseja unir as paredes?", parent=self.janela)
        caixa.setInformativeText("Unidas, elas formam um volume só, sem linhas no encontro, e cada uma continua editável.")
        unir = caixa.addButton("Unir", QMessageBox.AcceptRole)
        caixa.addButton("Manter separadas", QMessageBox.RejectRole)
        caixa.setDefaultButton(unir)
        caixa.setAttribute(Qt.WA_DeleteOnClose)
        caixa.buttonClicked.connect(responder)
        QTimer.singleShot(0, caixa.open)                  # depois que a ferramenta Mover terminar

    # ---- modificar (matriz, espelhar, alinhar, aparar, dividir) -------------------------
    def _perguntar(self, titulo, campos):
        """Diálogo de formulário: campos = [(chave, rótulo, padrão ou lista de opções)]; None se cancelar."""
        dialogo = QDialog(self.janela)
        dialogo.setWindowTitle(titulo)
        forma = QFormLayout(dialogo)
        entradas = []
        for chave, rotulo, padrao in campos:
            if isinstance(padrao, str):
                w = QLineEdit(padrao)
                leitura = w.text
            elif isinstance(padrao, (list, tuple)):
                w = QComboBox()
                w.addItems(list(padrao))
                leitura = w.currentText
            elif isinstance(padrao, bool):
                w = QCheckBox()
                w.setChecked(padrao)
                leitura = w.isChecked
            elif isinstance(padrao, int):
                w = QSpinBox()
                w.setRange(-100000, 100000)
                w.setValue(padrao)
                leitura = w.value
            else:
                w = QDoubleSpinBox()
                w.setRange(-1e6, 1e6)
                w.setDecimals(3)
                w.setValue(padrao)
                leitura = w.value
            forma.addRow(rotulo, w)
            entradas.append((chave, leitura))
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(dialogo.accept)
        botoes.rejected.connect(dialogo.reject)
        forma.addRow(botoes)
        if not dialogo.exec():
            return None
        return {chave: leitura() for chave, leitura in entradas}

    def laje_por_paredes(self):
        """As paredes selecionadas fecham um recinto: laje de piso, de teto ou as duas, no pavimento delas."""
        paredes = [(g, E.dados(g)) for g in self.cena.selection if (E.dados(g) or {}).get("tipo") == "parede"]
        if not paredes:
            self._avisar("Selecione as paredes do recinto (Seta, clique ou janela de seleção) "
                         "ou clique nelas com a ferramenta Laje, método «por paredes».")
            return None
        laje = self.parametros["laje"]
        resposta = self._perguntar("Laje por paredes", [
            ("modo", "Contorno", list(LP.CONTORNOS)), ("quais", "Criar", list(LP.QUAIS)[::-1]),
            ("espessura", "Espessura (m)", float(laje.get("espessura") or 0.12))])
        if resposta is None:
            return None
        try:
            grupos = LP.criar(self.cena, self.historia, paredes, resposta["modo"], resposta["quais"],
                              **{**laje, "espessura": resposta["espessura"]})
        except ValueError as erro:
            self._avisar(str(erro).capitalize() + ".")
            return None
        self.cena.selection.clear()
        self.janela.viewport.flash_status(f"{len(grupos)} laje(s) criada(s) pelo contorno das paredes", 6000)
        self.janela.viewport.update()
        self.atualizar()
        return grupos

    def prancha_atual(self):
        """A prancha aberta no compositor; sem ele, a escolhida no livro de layouts ou a primeira."""
        compositor = getattr(self.janela, "_composer", None)
        if compositor is not None and compositor.comp in self.cena.compositions:
            return compositor.comp
        return self.mapas.layout_atual() or (self.cena.compositions[0] if self.cena.compositions else None)

    def editor_de_carimbo(self):
        from .janela_carimbo import DialogoCarimbo, modelo_da_prancha
        comp = self.prancha_atual()
        if comp is None:
            self._avisar("Crie uma prancha primeiro (Navegador > Layouts > Novo layout).")
            return None
        dialogo = DialogoCarimbo(self, comp, modelo_da_prancha(self.cena, comp))
        dialogo.exec()
        return dialogo

    def furo_na_laje(self, shaft=False):
        """A ferramenta Laje num método de furo: o contorno desenhado vaza a laje sob ele; ``shaft`` = todas elas."""
        self.parametros["laje"]["shaft"] = shaft
        if self.parametros["laje"].get("metodo") not in FUROS:
            self.parametros["laje"]["metodo"] = FUROS[0]
        self.ferramenta("laje")

    def _laje_selecionada(self):
        lajes = [g for g in self.cena.selection if (E.dados(g) or {}).get("tipo") == "laje"]
        if len(lajes) != 1:
            self._avisar("Selecione uma laje (só uma).")
            return None
        return lajes[0]

    def furos_da_laje(self):
        """Mover, redimensionar ou remover um furo da laje selecionada."""
        laje = self._laje_selecionada()
        if laje is None:
            return None
        furos = E.dados(laje).get("furos") or []
        if not furos:
            self._avisar("Esta laje não tem furos. Use «Furo na laje» para abrir um.")
            return None
        nomes = []
        for i, h in enumerate(furos, 1):
            xs, ys = [p[0] for p in h], [p[1] for p in h]
            nomes.append(f"Furo {i}: {max(xs) - min(xs):.2f} × {max(ys) - min(ys):.2f} m em "
                         f"({(min(xs) + max(xs)) / 2:.2f}; {(min(ys) + max(ys)) / 2:.2f})".replace(".", ","))
        r = self._perguntar("Furos da laje", [
            ("furo", "Furo", nomes), ("acao", "Ação", ["mover / redimensionar", "remover"]),
            ("dx", "Deslocar em X (m)", 0.0), ("dy", "Deslocar em Y (m)", 0.0),
            ("largura", "Nova largura em X (m; 0 = manter)", 0.0),
            ("profundidade", "Nova profundidade em Y (m; 0 = manter)", 0.0)])
        if r is None:
            return None
        i = nomes.index(r["furo"])
        try:
            if r["acao"] == "remover":
                novo = E.remover_furo(self.cena, self.historia, laje, i)
            else:
                novo = E.editar_furo(self.cena, self.historia, laje, i, r["dx"], r["dy"],
                                     r["largura"] or None, r["profundidade"] or None)
        except ValueError as erro:
            self._avisar(str(erro).capitalize() + ".")
            return None
        self._reselecionar(novo)
        return novo

    def ajustar_perimetro(self):
        """Alonga ou encurta a laje selecionada em X e Y pela medida digitada (ex.: +0,20 em X)."""
        laje = self._laje_selecionada()
        if laje is None:
            return None
        r = self._perguntar("Ajustar perímetro da laje", [
            ("dx", "Alongar em X (m; negativo encurta)", 0.0), ("dy", "Alongar em Y (m; negativo encurta)", 0.0),
            ("ancora", "Fica parado", list(E.ANCORAS))])
        if r is None:
            return None
        try:
            novo = E.ajustar_perimetro(self.cena, self.historia, laje, r["dx"], r["dy"], r["ancora"])
        except ValueError as erro:
            self._avisar(str(erro).capitalize() + ".")
            return None
        self._reselecionar(novo)
        return novo

    def _reselecionar(self, grupo):
        self.cena.selection.clear()
        if grupo is not None:
            self.cena.selection.add(grupo)
        self.janela.viewport.update()
        self.atualizar()

    def _centro_da_selecao(self, grupos):
        caixas = [MD._caixa_do_mundo(g) for g in grupos]
        return ((min(c[0][0] for c in caixas) + max(c[0][1] for c in caixas)) / 2,
                (min(c[1][0] for c in caixas) + max(c[1][1] for c in caixas)) / 2)

    # ---- preferências do projeto e ambiente de trabalho -------------------------------------
    def preferencias_do_projeto(self):
        prefs = AM.ler(self.cena)
        dialogo = QDialog(self.janela)
        dialogo.setWindowTitle("Preferências do projeto")
        dialogo.resize(600, 520)
        abas = QTabWidget()
        info = InfoDoProjeto(prefs["info"], prefs["grupos_info"])
        abas.addTab(info, "Informações")
        un = QWidget()
        f2 = QFormLayout(un)
        combo = QComboBox()
        for codigo, nome in regua.NOMES.items():
            combo.addItem(nome, codigo)
        combo.setCurrentIndex(max(0, combo.findData(prefs["unidades"]["comprimento"])))
        casas = QSpinBox()
        casas.setRange(0, 4)
        casas.setValue(prefs["unidades"]["casas"])
        casas_a = QSpinBox()
        casas_a.setRange(0, 3)
        casas_a.setValue(prefs["unidades"]["angulo_casas"])
        f2.addRow("Unidade de comprimento (régua e cotas)", combo)
        f2.addRow("Casas decimais do comprimento", casas)
        f2.addRow("Casas decimais dos ângulos", casas_a)
        abas.addTab(un, "Unidades")
        ref = QWidget()
        f3 = QFormLayout(ref)
        zero = QDoubleSpinBox()
        zero.setRange(-1e5, 1e5)
        zero.setDecimals(3)
        zero.setValue(prefs["referencia"]["cota_zero"])
        norte = QDoubleSpinBox()
        norte.setRange(-360, 360)
        norte.setValue(prefs["referencia"]["norte"])
        f3.addRow("Cota do zero do projeto (m)", zero)
        f3.addRow("Norte do projeto (° da direção +Y)", norte)
        abas.addTab(ref, "Referência")
        padroes = QPlainTextEdit(AM.padroes_em_texto(prefs["padroes"]))
        padroes.setPlaceholderText("uma por linha:  parede.espessura = 0.15\nporta.largura = 0.9")
        abas.addTab(padroes, "Padrões dos elementos")
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(dialogo.accept)
        botoes.rejected.connect(dialogo.reject)
        v = QVBoxLayout(dialogo)
        v.addWidget(abas)
        v.addWidget(botoes)
        if not dialogo.exec():
            return
        try:
            valores, grupos_info = info.ler()
            novas = {"info": valores, "grupos_info": grupos_info,
                     "unidades": {"comprimento": combo.currentData(), "casas": casas.value(), "angulo_casas": casas_a.value()},
                     "referencia": {"cota_zero": zero.value(), "norte": norte.value()},
                     "padroes": AM.padroes_de_texto(padroes.toPlainText())}
            AM.gravar(self.cena, self.historia, novas)
        except ValueError as erro:
            self._avisar(str(erro))
            return
        self.aplicar_preferencias()

    def aplicar_preferencias(self):
        """Faz valer as preferências gravadas: régua, padrões das ferramentas e cotas."""
        prefs = AM.ler(self.cena)
        self.regua.definir(unidade=prefs["unidades"]["comprimento"])
        AM.aplicar_padroes(self.parametros, prefs)
        self.janela.viewport.update()
        self.atualizar()

    def _pasta_ambientes(self):
        return user_log_dir() / "ambientes"

    def aplicar_ambiente(self, nome):
        perfil = AM.carregar_perfil(self._pasta_ambientes(), nome)
        unidade, snaps = AM.aplicar_perfil(perfil, self.parametros)
        if unidade:
            self.regua.definir(unidade=unidade)
        if snaps is not None:
            set_disabled_snap_toggles(snaps)
            self._mostrar_snaps()
        AM.aplicar_padroes(self.parametros, AM.ler(self.cena))        # o projeto manda sobre o ambiente
        self.salvar_layout()                                           # o atual guarda a sua arrumação
        QSettings().setValue("archbim/ambiente", nome)
        self.restaurar_layout(nome)
        self.janela.viewport.update()
        self.atualizar()

    def salvar_ambiente(self, nome):
        perfil = AM.perfil_do_usuario(self.parametros, self.regua.unidade, disabled_snap_toggles())
        AM.salvar_perfil(self._pasta_ambientes(), nome, perfil)
        QSettings().setValue("archbim/ambiente", nome)
        self.salvar_layout(nome)

    def ambiente_de_trabalho(self):
        pasta = self._pasta_ambientes()
        dialogo = QDialog(self.janela)
        dialogo.setWindowTitle("Ambiente de trabalho")
        dialogo.resize(420, 380)
        lista = QListWidget()
        atual = str(QSettings().value("archbim/ambiente", "Padrão"))

        def recarregar():
            lista.clear()
            for n in AM.listar_perfis(pasta):
                lista.addItem(n + ("   (em uso)" if n == atual else ""))

        def nome_escolhido():
            item = lista.currentItem()
            return item.text().replace("   (em uso)", "") if item else None

        def executar(fn, *args):
            try:
                fn(*args)
            except (ValueError, OSError) as erro:
                self._avisar(str(erro))
                return False
            return True

        def carregar():
            nonlocal atual
            n = nome_escolhido()
            if n and executar(self.aplicar_ambiente, n):
                atual = n
                recarregar()

        def salvar():
            nonlocal atual
            n, ok = QInputDialog.getText(dialogo, "Salvar ambiente", "Nome do ambiente:", text=nome_escolhido() or "")
            if ok and n.strip() and executar(self.salvar_ambiente, n.strip()):
                atual = n.strip()
                recarregar()

        def excluir():
            n = nome_escolhido()
            if n and executar(AM.excluir_perfil, pasta, n):
                recarregar()

        def exportar():
            n = nome_escolhido()
            if not n:
                return
            arq, _ = QFileDialog.getSaveFileName(dialogo, "Exportar ambiente", f"{n}.json", "Ambiente (*.json)")
            if arq:
                executar(lambda: Path(arq).write_text(json.dumps(AM.carregar_perfil(pasta, n), ensure_ascii=False, indent=1),
                                                      encoding="utf-8"))

        def importar():
            arq, _ = QFileDialog.getOpenFileName(dialogo, "Importar ambiente", "", "Ambiente (*.json)")
            if not arq:
                return

            def ler():
                perfil = AM.validar_perfil(json.loads(Path(arq).read_text(encoding="utf-8")))
                AM.salvar_perfil(pasta, Path(arq).stem, perfil)
            if executar(ler):
                recarregar()

        def padrao():
            nonlocal atual
            if executar(self.aplicar_ambiente, "Padrão"):
                atual = "Padrão"
                recarregar()

        v = QVBoxLayout(dialogo)
        v.addWidget(QLabel("O ambiente guarda os parâmetros das ferramentas, a unidade da régua, os snaps do usuário "
                           "e a arrumação dos painéis."))
        v.addWidget(lista)
        linha = QHBoxLayout()
        for rotulo, fn in (("Carregar", carregar), ("Salvar atual como…", salvar), ("Excluir", excluir),
                           ("Importar…", importar), ("Exportar…", exportar), ("Restaurar padrão", padrao)):
            b = QPushButton(rotulo)
            b.clicked.connect(lambda _=False, f=fn: f())
            linha.addWidget(b)
        v.addLayout(linha)
        fechar = QDialogButtonBox(QDialogButtonBox.Close)
        fechar.rejected.connect(dialogo.reject)
        fechar.accepted.connect(dialogo.accept)
        v.addWidget(fechar)
        recarregar()
        dialogo.exec()

    def editar_trelica(self):
        """«Edit Truss»: tabela das barras (remover) e dos nós (deslocar) da treliça selecionada."""
        alvo = [g for g in self.cena.selection if (E.dados(g) or {}).get("tipo") == "trelica"]
        if len(alvo) != 1:
            self.janela.viewport.flash_status("Selecione uma treliça", 4000)
            return
        grupo = alvo[0]
        try:
            barras, nos = E.N.TR.tabelas(E.dados(grupo))
        except ValueError as erro:
            self._avisar(str(erro))
            return
        dialogo = QDialog(self.janela)
        dialogo.setWindowTitle("Editar treliça")
        dialogo.resize(560, 520)
        abas = QTabWidget()
        tb = QTableWidget(len(barras), 4)
        tb.setHorizontalHeaderLabels(["Barra", "Papel", "Comprimento (m)", "Remover"])
        for r, (k, papel, comp, fora) in enumerate(barras):
            for c, texto in enumerate((str(k), papel, f"{comp:.3f}")):
                item = QTableWidgetItem(texto)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                tb.setItem(r, c, item)
            caixa = QTableWidgetItem()
            caixa.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            caixa.setCheckState(Qt.Checked if fora else Qt.Unchecked)
            tb.setItem(r, 3, caixa)
        tn = QTableWidget(len(nos), 5)
        tn.setHorizontalHeaderLabels(["Nó", "x base", "z base", "Deslocar ds (m)", "Deslocar dz (m)"])
        for r, (k, x, z, ds, dz) in enumerate(nos):
            for c, texto in enumerate((str(k), f"{x:.3f}", f"{z:.3f}")):
                item = QTableWidgetItem(texto)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                tn.setItem(r, c, item)
            tn.setItem(r, 3, QTableWidgetItem(f"{ds:g}"))
            tn.setItem(r, 4, QTableWidgetItem(f"{dz:g}"))
        abas.addTab(tb, "Barras")
        abas.addTab(tn, "Nós")
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(dialogo.accept)
        botoes.rejected.connect(dialogo.reject)
        caixa_v = QVBoxLayout(dialogo)
        caixa_v.addWidget(QLabel("Marque as barras a remover e digite os deslocamentos dos nós."))
        caixa_v.addWidget(abas)
        caixa_v.addWidget(botoes)
        if not dialogo.exec():
            return
        try:
            removidas = [int(tb.item(r, 0).text()) for r in range(tb.rowCount()) if tb.item(r, 3).checkState() == Qt.Checked]
            desloc = {}
            for r in range(tn.rowCount()):
                desloc[int(tn.item(r, 0).text())] = (float((tn.item(r, 3).text() or "0").replace(",", ".")),
                                                     float((tn.item(r, 4).text() or "0").replace(",", ".")))
            rem, nos_t = E.N.TR.textos(removidas, desloc)
            novo = E.editar(self.cena, self.historia, grupo, removidos_texto=rem, nos_texto=nos_t)
        except ValueError as erro:
            self._avisar(str(erro))
            return
        self.cena.selection.clear()
        self.cena.selection.add(novo)
        self.janela.viewport.update()
        self.atualizar()

    def chanfrar(self):
        """Arestas de sólidos e elementos, ou cantos de segmentos: corte reto ou boleado."""
        vp = self.janela.viewport
        vp.set_active_tool(FerramentaChanfro(self))
        vp.setFocus()
        self.atualizar()

    def esquecer_montagem(self, tipo):
        """Outra composição ou outro perfil na barra: a ferramenta larga a montagem que trazia."""
        for chave in MO.CHAVES:
            if chave in self.parametros[tipo]:
                self.parametros[tipo][chave] = type(self.parametros[tipo][chave])()

    def editar_montagem(self, tipo=None):
        """Camadas, contorno, saliências e frisos: das paredes ou lajes selecionadas, ou da ferramenta ``tipo``."""
        grupos = [g for g in self.cena.selection if (E.dados(g) or {}).get("tipo") in ("parede", "laje")]
        if self.janela_montagem is None:
            self.janela_montagem = JanelaMontagem(self)
        if tipo is None and grupos:
            d = E.dados(self.selecionado if self.selecionado in grupos else grupos[0])
            ids = [d["id"]] + [E.dados(g)["id"] for g in grupos if E.dados(g)["tipo"] == d["tipo"] and E.dados(g)["id"] != d["id"]]
            self.janela_montagem.abrir(d["tipo"], d, ids)
        else:
            tipo = tipo or (self.ultimo_tipo if self.ultimo_tipo in ("parede", "laje") else "parede")
            self.janela_montagem.abrir(tipo, self.parametros[tipo])

    def _janela_revolver(self):
        if self.janela_revolver is None:
            self.janela_revolver = JanelaRevolver(self)
        return self.janela_revolver

    def revolver(self, modo=None):
        """Um perfil que gira em torno de um eixo: abre a janela da ferramenta; ``modo`` = como o elemento nasce."""
        jan, vp = self._janela_revolver(), self.janela.viewport
        jan.soltar()
        jan.marcar_modo(modo or jan.modo())
        jan.abrir()
        vp.set_active_tool(FerramentaRevolver(self, jan.modo()))
        vp.setFocus()
        self.atualizar()

    def localizar(self):
        """Elementos por tipo e critérios, para selecionar de uma vez."""
        velha = getattr(self, "janela_localizar", None)
        if velha is not None:
            velha.close()
        self.janela_localizar = JanelaLocalizar(self)
        self.janela_localizar.show()
        return self.janela_localizar

    def controle_de_tempo(self):
        if getattr(self, "janela_tempo", None) is None:
            self.janela_tempo = JanelaTempo(self, AM.ler(self.cena)["info"]["nome"])
        self.janela_tempo.show()
        self.janela_tempo.raise_()
        return self.janela_tempo

    def _seguir_revolucao(self, ativa):
        """A janela Revolver acompanha a seleção: abre com o elemento e fecha sem ele, se a ferramenta não está em uso."""
        if self.selecionado is not None and E.dados(self.selecionado)["tipo"] == "revolucao":
            self._janela_revolver().mostrar(self.selecionados)
        elif self.janela_revolver is not None and self.janela_revolver.isVisible():
            self.janela_revolver.soltar()
            if isinstance(ativa, FerramentaRevolver):
                self.janela_revolver.mostrar_estado()
            else:
                self.janela_revolver.hide()

    def _modificar_conjunto(self, qual, grupos):
        """Os comandos que perguntam uma medida ou esperam o clique no elemento de referência."""
        cena, historia = self.cena, self.historia
        if qual == "deslocar":
            r = self._perguntar("Deslocar", [("distancia", "Distância entre eixos (m)", 1.0),
                                             ("lado", "Lado do traçado", MD.LADOS_DO_TRACADO), ("copiar", "Manter o original", True)])
            return r and self._executar_conjunto(lambda: MD.deslocar(cena, historia, grupos, **r))
        if qual == "pavimentos":
            pavs, aqui = E.projeto(cena)["pavimentos"], E.pavimento(cena)["cota"]
            opcoes = [(i, f"{p['nome']} ({p['cota']:+.2f} m)", False) for i, p in enumerate(pavs) if p["cota"] != aqui]
            if not opcoes:
                raise ValueError("crie outro pavimento antes (Projeto, Pavimentos)")
            r = self._perguntar("Copiar para pavimentos", opcoes)
            return r and self._executar_conjunto(
                lambda: MD.copiar_para_pavimentos(cena, historia, grupos, [i for i, sim in r.items() if sim]))
        if qual == "soltar":
            return self._executar_conjunto(lambda: HO.soltar(cena, historia, grupos))
        if qual == "hospedar":
            presas = [E.dados(g)["hospedeira"] for g in grupos if E.dados(g).get("hospedeira")]
            atual = presas[0] if presas else {"lado": "externa", "afastamento": 0.0, "altura": True}
            lados = sorted(HO.LADOS, key=lambda x: x != atual["lado"])
            campos = [("lado", "Face da hospedeira", lados), ("afastamento", "Afastamento da face (m)", float(atual["afastamento"])),
                      ("altura", "Acompanhar a base e a altura", bool(atual["altura"]))]
            if presas:                                      # já hospedadas: muda a posição delas
                r = self._perguntar("Parede hospedada", campos)
                return r and self._executar_conjunto(lambda: HO.mudar(cena, historia, grupos, **r))
            r = self._perguntar("Hospedar parede em outra", [
                ("tipo", "Parede nova", ["básica", *novas_opcoes("composicao", "parede")]),
                ("espessura", "Espessura, se básica (m)", 0.05), *campos])
            if r is None:
                return None
            tipo, espessura = r.pop("tipo"), r.pop("espessura")
            r.update({"espessura": espessura} if tipo == "básica" else {"estrutura": "composta", "composicao": tipo})
            return self._executar_conjunto(lambda: HO.hospedar(cena, historia, grupos, **r))
        titulo, fazer = {
            "estender": ("Estender: clique na parede ou viga que serve de limite", MD.estender),
            "anexar_topo": ("Anexar o topo: clique na laje, viga ou telhado", MD.anexar),
            "anexar_base": ("Anexar a base: clique no elemento de apoio", lambda *a: MD.anexar(*a, "base"))}[qual]
        ids = [E.dados(g)["id"] for g in grupos]
        self.janela.viewport.set_active_tool(EscolherElemento(titulo, lambda alvo: self._executar_conjunto(
            lambda: fazer(cena, historia, [g for g in (E.por_id(cena, i) for i in ids) if g is not None], alvo))))
        return None

    def _executar_conjunto(self, fazer):
        """Faz e seleciona o resultado; o que falha no meio volta como estava."""
        pilha = self.historia.undo_stack
        antes = pilha[-1] if pilha else None
        try:
            novos = fazer()
        except ValueError as erro:
            if pilha and pilha[-1] is not antes:
                self.historia.undo()
            self._avisar(str(erro))
            return
        self.cena.selection.clear()
        self.cena.selection.update(g for g in (E.atual(self.cena, g) or g for g in novos) if g in self.cena.groups)
        self._visto = None
        self.janela.viewport.update()
        self.atualizar()

    def modificar(self, qual):
        if qual == "matriz":
            return self.abrir_matriz()
        grupos = [g for g in self.cena.selection if E.dados(g)]
        if not grupos:
            self.janela.viewport.flash_status("Selecione os elementos do ArchBIM antes", 4000)
            return
        try:
            cx, cy = self._centro_da_selecao(grupos)
            if qual in ("deslocar", "estender", "anexar_topo", "anexar_base", "pavimentos", "hospedar", "soltar"):
                return self._modificar_conjunto(qual, grupos)
            if qual == "espelhar" and all(E.dados(g)["tipo"] in E.VAOS for g in grupos):
                r = self._perguntar("Espelhar no vão", [("eixo", "Eixo (reta pelo centro da porta ou janela)",
                                                         ["X", "Y"])])
                return None if r is None else self.espelhar_vaos(r["eixo"].lower())
            if qual == "espelhar":
                r = self._perguntar("Espelhar", [("eixo", "Eixo (reta pelo centro da seleção)", ["vertical", "horizontal", "ângulo"]),
                                                 ("ang", "Ângulo do eixo (°), se «ângulo»", 45.0),
                                                 ("x", "Passa por X", round(cx, 3)), ("y", "Passa por Y", round(cy, 3)),
                                                 ("copiar", "Manter o original", True)])
                if r is None:
                    return
                a = {"vertical": 90.0, "horizontal": 0.0}.get(r["eixo"], r["ang"])
                p2 = (r["x"] + math.cos(math.radians(a)), r["y"] + math.sin(math.radians(a)))
                MD.espelhar(self.cena, self.historia, grupos, (r["x"], r["y"]), p2, r["copiar"])
            elif qual == "alinhar":
                r = self._perguntar("Alinhar", [("lado", "Alinhar pela", list(MD.LADOS))])
                if r is None:
                    return
                MD.alinhar(self.cena, self.historia, grupos, r["lado"])
            elif qual == "aparar":
                if len(grupos) != 2:
                    raise ValueError("selecione exatamente duas paredes (ou vigas)")
                MD.aparar_para_canto(self.cena, self.historia, *grupos)
            elif qual == "dividir":
                if len(grupos) != 1:
                    raise ValueError("selecione uma parede ou viga")
                comp = math.dist(*MD._reta_do_mundo(grupos[0]))
                r = self._perguntar("Dividir", [("d", f"Distância desde o início (0 a {comp:.2f} m)", round(comp / 2, 3))])
                if r is None:
                    return
                MD.dividir(self.cena, self.historia, grupos[0], r["d"])
        except ValueError as erro:
            self._avisar(str(erro))
            return
        self.cena.selection.clear()
        self.janela.viewport.update()
        self.atualizar()

    # ---- telhados ----------------------------------------------------------
    def atualizar_telhados(self):
        try:
            n = E.atualizar_telhados(self.cena, self.historia)
        except ValueError as erro:
            self._avisar(str(erro))
            return
        self.janela.viewport.update()
        self.janela.viewport.flash_status(f"{n} telhado(s) atualizados", 4000)

    def aguas_do_telhado(self):
        """Inclinação (e empena) de cada lado do telhado selecionado."""
        escolhidos = [g for g in self._selecao() if E.dados(g)["tipo"] == "telhado"]
        if len(escolhidos) != 1:
            self.janela.viewport.flash_status("Selecione um telhado", 4000)
            return None
        grupo = escolhidos[0]
        try:
            dialogo = DialogoAguas(self.janela, E.dados(grupo))
        except ValueError as erro:
            self._avisar(str(erro))
            return None

        def aceitar():
            mudancas = dialogo.mudancas()
            if mudancas:
                self.selecionados = [grupo]
                QTimer.singleShot(0, lambda: self._editar_selecionados(mudancas))

        dialogo.accepted.connect(aceitar)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def lista_de_materiais(self):
        """Madeira, telhas e metro linear: do que está selecionado, ou do projeto inteiro."""
        escolhidos = [g for g in self.cena.selection if E.dados(g)]
        telhados = [g for g in escolhidos if E.dados(g)["tipo"] == "telhado"]

        def calcular(perda):
            lineares = E.lineares(self.cena, escolhidos)
            de_escada = E.escadas_por_material(self.cena, escolhidos)
            if escolhidos and not any(E.dados(g)["tipo"] == "escada" for g in escolhidos):
                de_escada = []
            madeira = ([], [], [])
            if telhados or not escolhidos:
                try:
                    madeira = E.materiais(self.cena, telhados, perda)
                except ValueError:
                    pass
            return (*madeira, lineares, de_escada)

        if not any(calcular(0.0)):
            self._avisar("Não há telhado montado, escada, rodapé, rodateto, guarda-corpo nem corrimão para listar.")
            return None
        dialogo = DialogoMateriais(self.janela, calcular)
        if escolhidos:
            dialogo.setWindowTitle("Lista de materiais - seleção")
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    # ---- converter em BIM ------------------------------------------------
    def converter_em_bim(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            itens = converter.analisar(self.cena, list(self.cena.selection))
        finally:
            QApplication.restoreOverrideCursor()
        if not itens:
            self._avisar("Nenhum objeto reconhecido. O reconhecimento usa grupos (geometria solta fica de fora): "
                         "dê nomes como «Parede», «Laje» ou «Pilar» aos grupos e tente de novo.")
            return None
        janela = Conferencia(self.janela, itens)
        janela.accepted.connect(lambda: QTimer.singleShot(0, lambda: self._converter(itens)))
        janela.setAttribute(Qt.WA_DeleteOnClose)
        janela.open()
        return janela

    def _converter(self, itens):
        try:
            convertidos, classificados = converter.converter(self.cena, self.historia, itens)
        except ValueError as erro:
            self._avisar(f"Não foi possível converter: {erro}")
            return
        self.janela.viewport.update()
        self.atualizar()
        self.janela.viewport.flash_status(
            f"{convertidos} convertido(s) em elemento, {classificados} só classificado(s). Ctrl+Z desfaz.", 8000)

    # ---- biblioteca ------------------------------------------------------
    def _encher_biblioteca(self):
        self.biblioteca.clear()
        nos = {}

        def no(caminho):
            """O ramo «A/B», criando o que faltar."""
            if caminho not in nos:
                pai, _, nome = caminho.rpartition("/")
                nos[caminho] = QTreeWidgetItem(no(pai) if pai else self.biblioteca, [nome])
            return nos[caminho]

        itens = list(E.BIBLIOTECA) + [("Meus itens", n, t, p) for n, t, p in minha_biblioteca()]
        for categoria, nome, tipo, params in itens:
            item = QTreeWidgetItem(no(categoria), [nome])
            item.setIcon(0, icone(tipo))
            item.setData(0, Qt.UserRole, (tipo, params))

        def arquivos(pai, conteudo):
            for nome, filho in conteudo["pastas"].items():
                arquivos(QTreeWidgetItem(pai, [nome]), filho)
            for caminho in conteudo["arquivos"]:
                item = QTreeWidgetItem(pai, [caminho.stem])
                item.setIcon(0, icone("objeto"))
                item.setToolTip(0, str(caminho))
                item.setData(0, Qt.UserRole, ("arquivo", str(caminho)))

        for titulo, pasta in bibliotecas.pastas():
            fundo = 8 if titulo.startswith("Biblioteca ArchiCAD") else 4      # as da Graphisoft têm mais níveis
            conteudo = bibliotecas.listar(pasta, fundo)
            if conteudo["pastas"] or conteudo["arquivos"]:
                arquivos(QTreeWidgetItem(self.biblioteca, [titulo]), conteudo)
        ajuda = QTreeWidgetItem(self.biblioteca, ["Revit e ArchiCAD: como usar"])
        ajuda.setData(0, Qt.UserRole, ("ajuda", None))

    def filtrar_biblioteca(self, texto):
        alvo = texto.strip().casefold()

        def filtrar(item, dentro):
            bate = dentro or alvo in item.text(0).casefold()
            filhos = [filtrar(item.child(i), bate and bool(alvo)) for i in range(item.childCount())]
            visivel = not alvo or bate or any(filhos)
            item.setHidden(not visivel)
            if alvo and any(filhos):
                item.setExpanded(True)
            return visivel

        for i in range(self.biblioteca.topLevelItemCount()):
            filtrar(self.biblioteca.topLevelItem(i), False)

    def adicionar_pasta(self):
        pasta = QFileDialog.getExistingDirectory(self.janela, "Pasta com componentes (.skp, .gsm, .rfa, .3dm, .ifc, .igz…)")
        if not pasta:
            return
        try:
            bibliotecas.adicionar_pasta(pasta)
        except OSError as erro:
            self._avisar(f"Não foi possível guardar a pasta: {erro}")
            return
        self._encher_biblioteca()
        if not bibliotecas.listar(pasta)["arquivos"] and not bibliotecas.listar(pasta)["pastas"]:
            self._avisar("A pasta não tem arquivos que o ArchBIM abra.\n\n" + bibliotecas.SEM_LEITURA)

    def inserir_arquivo(self, caminho: Path):
        """Lê um arquivo da biblioteca e o entrega à ferramenta de colocar da base."""
        if caminho.suffix.lower() == ".rfa":                # o Revit lê; daqui em diante é a peça convertida
            caminho = aba_integracao.peca_do_revit(self, caminho)
            if caminho is None:
                return None
        escala = 1.0
        if caminho.suffix.lower() in (".obj", ".stl"):
            escala = self.janela._obj_unit(caminho)
            if escala is None:
                return None
        avisos = []
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.janela.viewport.end_group_edit()
            comp = bibliotecas.componente(self.cena, caminho, escala, avisos)
        except Exception as erro:  # noqa: BLE001 - arquivo de terceiros: mostrar, não derrubar
            comp, falha = None, str(erro)
        else:
            falha = "o arquivo não tem geometria"
        finally:
            QApplication.restoreOverrideCursor()
        if comp is None:
            self._avisar(f"Não foi possível usar {caminho.name}: {falha}")
            return None
        if avisos:
            self._avisar(f"{caminho.name} foi lido, mas pode estar incompleto:\n\n- " + "\n- ".join(avisos))
        self.janela._start_place(comp, anchor=QVector3D(0, 0, 0))
        self.janela.viewport.setFocus()
        self.janela.viewport.flash_status(f"{comp.name}: clique onde quer colocar", 6000)
        return comp

    def _usar_item(self, item, _coluna=0):
        dado = item.data(0, Qt.UserRole)
        if not dado:
            return
        tipo, params = dado
        if tipo == "ajuda":
            QMessageBox.information(self.janela, "Revit e ArchiCAD", bibliotecas.SEM_LEITURA)
            return
        if tipo == "arquivo":
            self.inserir_arquivo(Path(params))
            return
        alvo = [g for g in self.cena.selection if (E.dados(g) or {}).get("tipo") == tipo]
        if alvo:                       # com um elemento do mesmo tipo selecionado, o item o substitui
            self.selecionados = alvo
            self._editar_selecionados(mudancas_do_item(tipo, params))
            return
        self.criar_do_item(tipo, params)

    def criar_do_item(self, tipo, params):
        """A ferramenta do item da biblioteca, pronta para criar um elemento novo."""
        self.parametros[tipo].clear()
        self.parametros[tipo].update({**parametros_de(tipo), **params})
        self._visto = None
        self.cena.selection.clear()
        self.ferramenta(tipo)

    def guardar(self, tipo, editando):
        nome, ok = QInputDialog.getText(self.janela, "Guardar na biblioteca", "Nome do item:")
        if not (ok and nome.strip()):
            return
        origem = E.dados(self.selecionado) if editando else self.parametros[tipo]
        valores = {k: origem[k] for k in parametros_de(tipo) if origem.get(k) not in (None, "") and k != "fechada"}
        if editando:               # os campos de criação já gravam direto em self.parametros
            valores.update({k: f() for k, f in self.campos.items() if f() not in (None, "") and k != "fechada"})
        try:
            guardar_na_biblioteca(nome.strip(), tipo, valores)
        except OSError as erro:
            self._avisar(f"Não foi possível guardar: {erro}")
            return
        self._encher_biblioteca()

    # ---- navegador, pavimentos e vistas ----------------------------------
    def _encher_navegador(self, pavs):
        self.combo_pavimento.clear()
        for p in pavs["pavimentos"]:
            self.combo_pavimento.addItem(f"{p['nome']}  ({p['cota']:+.2f})")
        self.combo_pavimento.setCurrentIndex(pavs["ativo"])
        t = self.navegador
        t.clear()

        def ramo(titulo, itens):
            r = QTreeWidgetItem(t, [titulo])
            for texto, dado, ic in itens:
                i = QTreeWidgetItem(r, [texto])
                i.setIcon(0, icone(ic))
                i.setData(0, Qt.UserRole, dado)
                if dado == ("pavimento", pavs["ativo"]):
                    f = i.font(0)
                    f.setBold(True)
                    i.setFont(0, f)
            r.setExpanded(True)

        ramo("Pavimentos", [(p["nome"], ("pavimento", i), "planta") for i, p in
                            reversed(list(enumerate(pavs["pavimentos"])))])
        ramo("Plantas de forro", [(p["nome"], ("forro", i), "planta") for i, p in
                                  reversed(list(enumerate(pavs["pavimentos"])))])
        ramo("Vistas 3D", [("Perspectiva", ("3d", None), "tres_d")] +
             [(n, ("camera", n), "tres_d") for n in ("Frontal", "Posterior", "Esquerda", "Direita")])
        ramo("Elevações", [(e["nome"], ("elevacao", e["id"]), "corte") for e in elevacoes.listar(self.cena)])
        ramo("Cortes", [(f"{s.name or f'Corte {i + 1}'}  ({cortes.angulo(s):.0f}°)" if cortes.vertical(s)
                         else s.name or f"Corte {i + 1}", ("corte", s.uid), "corte")
                        for i, s in enumerate(p for p in self.cena.section_planes
                                              if not NP.interno(p.name))])
        ramo("Documentos", [("Compositor de pranchas", ("pranchas", None), "pranchas")])

    # ---- abas ----------------------------------------------------------------
    def _barra_das_abas(self):
        """Cada planta, elevação, corte ou vista aberta ganha uma aba acima do desenho."""
        self.janela.addToolBarBreak(Qt.TopToolBarArea)
        barra = self._barra("Vistas abertas", "ab_vistas")
        self.barra_vistas = QTabBar()
        self.barra_vistas.setTabsClosable(True)
        self.barra_vistas.setExpanding(False)
        self.barra_vistas.setDocumentMode(True)
        self.barra_vistas.setDrawBase(False)
        self.barra_vistas.tabBarClicked.connect(self._ir_para_aba)
        self.barra_vistas.tabCloseRequested.connect(self._fechar_aba)
        barra.addWidget(self.barra_vistas)
        self._cena_das_abas = None

    def _aba(self, que, qual, titulo):
        """Traz para a frente (ou cria) a aba da vista recém-aberta e centraliza o projeto nela."""
        if self.cena is not self._cena_das_abas:             # outro arquivo: as abas eram do anterior
            self._cena_das_abas = self.cena
            while self.barra_vistas.count():
                self.barra_vistas.removeTab(0)
        chave = [que, qual]
        i = next((i for i in range(self.barra_vistas.count()) if list(self.barra_vistas.tabData(i)) == chave), None)
        if i is None:
            i = self.barra_vistas.addTab(titulo)
            self.barra_vistas.setTabData(i, chave)
        self.barra_vistas.setTabText(i, titulo)
        self.barra_vistas.setCurrentIndex(i)
        self._mostrar_escala()
        self._mostrar_cotas_da_aba()
        self._enquadrar()

    def _ir_para_aba(self, i):
        if i >= 0:
            que, qual = self.barra_vistas.tabData(i)
            if not self._abrir_vista(que, qual):
                self.barra_vistas.removeTab(i)                       # o pavimento, a elevação ou o corte foi excluído

    def _fechar_aba(self, i):
        era_a_atual = i == self.barra_vistas.currentIndex()
        self.barra_vistas.removeTab(i)
        if era_a_atual and self.barra_vistas.count():
            self._ir_para_aba(self.barra_vistas.currentIndex())

    def _navegar(self, item, _coluna=0):
        dado = item.data(0, Qt.UserRole)
        if dado:
            self._abrir_vista(*dado)

    def _abrir_vista(self, que, qual):
        """Abre a vista pedida pelo navegador ou por uma aba; False se ela não existe mais."""
        if que == "pavimento":
            if qual >= len(E.projeto(self.cena)["pavimentos"]):
                return False
            self._ativar(qual)
            self.planta()
        elif que == "forro":
            if qual >= len(E.projeto(self.cena)["pavimentos"]):
                return False
            self._ativar(qual)
            self.planta_forro()
        elif que == "3d":
            self.tres_d()
        elif que == "elevacao":
            if elevacoes.por_id(self.cena, qual) is None:
                return False
            self.abrir_elevacao(qual)
        elif que == "camera":
            aba_passeio.sair(self)
            self._sem_corte()
            self.menus[f"Câmera/Visualizações Padrão/{qual}"].trigger()
            self._aba(que, qual, qual)
        elif que == "corte":
            plano = next((s for s in self.cena.section_planes if s.uid == qual), None)
            if plano is None:
                return False
            self.abrir_corte(plano)
        else:
            self.menus["Arquivo/Compositor de folhas"].trigger()
        return True

    def _ativar(self, indice):
        E.ativar_pavimento(self.cena, self.historia, indice)
        self.atualizar()

    def novo_pavimento(self):
        pavs = E.projeto(self.cena)["pavimentos"]
        topo = max(pavs, key=lambda p: p["cota"])
        nome, ok = QInputDialog.getText(self.janela, "Novo pavimento", "Nome:", text=f"{len(pavs)}º pavimento")
        if not ok:
            return
        cota, ok = QInputDialog.getDouble(self.janela, "Novo pavimento", "Cota (m):",
                                          topo["cota"] + topo["altura"], -100, 1000, 2)
        if not ok:
            return
        altura, ok = QInputDialog.getDouble(self.janela, "Novo pavimento", "Altura (m):", topo["altura"], 0.5, 50, 2)
        if not ok:
            return
        try:
            E.novo_pavimento(self.cena, self.historia, nome, cota, altura)
        except ValueError as erro:
            self._avisar(str(erro))
        self.atualizar()

    # ---- elevações -----------------------------------------------------------
    def abrir_elevacao(self, ident):
        """Vista plana, de frente, com as linhas de nível; a linha do marcador corta o que está antes dela."""
        e = elevacoes.por_id(self.cena, ident)
        if e is None:
            return
        self._sem_corte()
        self._suspender_3d(True)
        vp = self.janela.viewport
        if e["a"] is not None:
            ponto = QVector3D(e["a"][0], e["a"][1], 0)
            para_o_olho = QVector3D(-e["f"][0], -e["f"][1], 0)
            plano = next((s for s in self.cena.section_planes if s.name == elevacoes.CORTE_ELEVACAO), None)
            if plano is None:
                plano = SectionPlane(ponto, para_o_olho, name=elevacoes.CORTE_ELEVACAO, hidden=True)
                self.historia.execute(PlaceSectionPlaneCommand(plano))
            else:
                plano.point, plano.normal = ponto, para_o_olho
                self.historia.execute(SetActiveSectionCommand(plano))
            self.cena.bump_sections()
        if vp.active_tool is not None and isinstance(vp.active_tool, elevacoes.MarcaElevacao):
            vp.set_active_tool(None)
        vp.set_projection("parallel")
        vp.camera.yaw, vp.camera.pitch = elevacoes.guinada(e), 0.0
        self.elevacao_aberta = ident
        self._aba("elevacao", ident, e["nome"])
        vp.flash_status(f"{e['nome']}: selecione um elemento para ver e editar as cotas na barra", 6000)
        vp.update()

    def nova_elevacao(self):
        self.planta()
        self.janela.viewport.set_active_tool(elevacoes.MarcaElevacao(self))
        self.janela.viewport.setFocus()

    def elevacao_criada(self, ident):
        self._visto = None
        self.atualizar()
        QTimer.singleShot(0, lambda: self.abrir_elevacao(ident))

    def renomear_elevacao(self):
        e = elevacoes.por_id(self.cena, self.elevacao_aberta) if self.elevacao_aberta else None
        if e is None or e["a"] is None:
            self._avisar("Abra uma elevação criada por você para renomear.")
            return
        nome, ok = QInputDialog.getText(self.janela, "Elevação", "Nome:", text=e["nome"])
        if ok:
            try:
                elevacoes.renomear(self.cena, self.historia, e["id"], nome)
            except ValueError as erro:
                self._avisar(str(erro))
        self._visto = None
        self.atualizar()

    def excluir_elevacao(self):
        try:
            elevacoes.excluir(self.cena, self.historia, self.elevacao_aberta)
        except ValueError as erro:
            self._avisar("Abra a elevação que quer excluir. " + str(erro).capitalize() + ".")
            return
        self.elevacao_aberta = None
        self.tres_d()
        self._visto = None
        self.atualizar()

    def pavimentos(self):
        dialogo = elevacoes.DialogoPavimentos(self.janela, self.cena, self.historia)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.accepted.connect(self.modelos_mudaram)
        dialogo.open()
        return dialogo

    # ---- cortes --------------------------------------------------------------
    def abrir_corte(self, plano):
        """Ativa o corte; sendo vertical, mostra de frente, em projeção paralela."""
        self.historia.execute(SetActiveSectionCommand(plano))
        self._suspender_3d(True)
        vp = self.janela.viewport
        if cortes.vertical(plano):
            self.corte_aberto, self.elevacao_aberta = plano.uid, None
            vp.set_projection("parallel")
            vp.camera.yaw, vp.camera.pitch = cortes.guinada(plano), 0.0
        self._aba("corte", plano.uid, plano.name)
        vp.update()

    def corte_criado(self, plano):
        self.corte_aberto, self._visto = plano.uid, None
        self.janela._activate_tool("select")
        self.atualizar()
        self.janela.viewport.flash_status(f"{plano.name} criado. Clique nele no Navegador > Cortes para ver.", 8000)

    def _corte_atual(self):
        """O corte em que o menu age: o ativo, o último aberto ou o único que existe."""
        todos = cortes.cortes(self.cena)
        ativo = self.cena.active_section()
        if ativo in todos:
            return ativo
        achado = next((s for s in todos if s.uid == self.corte_aberto), None)
        if achado is None and len(todos) == 1:
            achado = todos[0]
        if achado is None:
            self._avisar("Abra o corte no Navegador > Cortes.")
        return achado

    def ajustar_corte(self):
        plano = self._corte_atual()
        if plano is None:
            return None
        dialogo = cortes.DialogoCorte(self.janela, plano)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)

        def aceitar():
            aberto = self.cena.active_section() is plano and not self.janela.viewport.camera.perspective \
                and abs(self.janela.viewport.camera.pitch) < 0.02
            cortes.ajustar(self.cena, self.historia, plano, dialogo.graus.value(), dialogo.deslocar.value(),
                           dialogo.inverter.isChecked())
            self._visto = None
            if aberto:
                self.abrir_corte(plano)
            self.atualizar()
            self.janela.viewport.update()

        dialogo.accepted.connect(aceitar)
        dialogo.open()
        return dialogo

    def mover_corte(self, plano, desloca):
        """Desloca o corte ``desloca`` metros no sentido da normal (arrasto da linha na planta)."""
        E._executar(self.historia, MoveSectionPlanesCommand([plano], plano.normal * desloca))
        self._visto = None
        self.atualizar()
        self.janela.viewport.update()
        self.janela.viewport.flash_status(f"{plano.name} deslocado {abs(desloca):.2f} m".replace(".", ","), 5000)

    def excluir_corte(self):
        plano = self._corte_atual()
        if plano is None:
            return
        self.historia.execute(DeleteSectionPlanesCommand([plano]))
        self.corte_aberto, self._visto = None, None
        self.atualizar()
        self.janela.viewport.update()

    # ---- corte 3D ------------------------------------------------------------
    def cortes_3d(self):
        if self.painel3d is None:
            self.painel3d = cortes3d.Painel(self)
        self._suspender_3d(False)
        self.painel3d.encher()
        self.painel3d.show()
        self.painel3d.raise_()
        return self.painel3d

    def marcar_corte3d(self, pontos=2):
        vp = self.janela.viewport
        self._suspender_3d(False)
        vp.set_active_tool(cortes3d.Marcar(self, pontos))
        vp.setFocus()
        self._visto = None
        self.atualizar()

    def corte3d_mudou(self):
        if self.painel3d is not None:
            QTimer.singleShot(0, self.painel3d.encher)
        self.janela.viewport.update()

    def _suspender_3d(self, suspender):
        """Planta, elevações e cortes mostram o desenho sem os cortes 3D."""
        aba_passeio.sair(self)
        self.cena.archbim_cortes_suspensos = suspender
        self.cena.bump_sections()
        self.janela.viewport.update()

    def _sem_corte(self):
        ativo = self.cena.active_section()
        if ativo is not None and (NP.interno(ativo.name)
                                  or (ativo.hidden and cortes.vertical(ativo))):
            self.historia.execute(SetActiveSectionCommand(None))

    def planta(self):
        """Corte horizontal a 1,20 m do piso, visto de cima em projeção paralela."""
        z = E.pavimento(self.cena)["cota"] + E.corte_da_planta(self.cena)
        plano = next((s for s in self.cena.section_planes if s.name == CORTE_PLANTA), None)
        if plano is None:
            plano = SectionPlane(QVector3D(0, 0, z), QVector3D(0, 0, 1), name=CORTE_PLANTA, hidden=True)
            self.historia.execute(PlaceSectionPlaneCommand(plano))
        else:
            plano.point = QVector3D(0, 0, z)
            self.historia.execute(SetActiveSectionCommand(plano))
        self.cena.selection.clear()
        self._suspender_3d(True)
        vp = self.janela.viewport
        vp.camera.set_view("top")
        vp.set_projection("parallel")
        self._aba("pavimento", E.projeto(self.cena)["ativo"], f"Planta · {E.pavimento(self.cena)['nome']}")
        vp.update()

    def planta_forro(self):
        """Planta de forro: corte horizontal logo abaixo da laje que cobre o pavimento, visto de baixo.

        shortcut: é a vista de baixo, espelhada em Y em relação à planta (o norte fica embaixo); para
        sair na orientação da planta (convenção de forro refletido) falta um espelho na projeção do viewport.
        """
        z = E.cota_do_forro(self.cena)
        plano = next((s for s in self.cena.section_planes if s.name == CORTE_FORRO), None)
        if plano is None:          # a normal aponta para o lado que some: o de baixo
            plano = SectionPlane(QVector3D(0, 0, z), QVector3D(0, 0, -1), name=CORTE_FORRO, hidden=True)
            self.historia.execute(PlaceSectionPlaneCommand(plano))
        else:
            plano.point = QVector3D(0, 0, z)
            self.historia.execute(SetActiveSectionCommand(plano))
        self.cena.bump_sections()
        self.cena.selection.clear()
        self._suspender_3d(True)
        vp = self.janela.viewport
        vp.camera.set_view("bottom")
        vp.set_projection("parallel")
        self._aba("forro", E.projeto(self.cena)["ativo"], f"Forro · {E.pavimento(self.cena)['nome']}")
        vp.update()

    def tres_d(self):
        self._sem_corte()
        self._suspender_3d(False)
        vp = self.janela.viewport
        vp.set_projection("perspective")
        vp.camera.set_view("iso")
        self._aba("3d", None, "3D")
        vp.update()

    # ---- arquivos --------------------------------------------------------
    def abrir(self):
        todos = " ".join(f"*{e}" for e in (*ABRIVEIS, *FECHADOS))
        caminho, _ = QFileDialog.getOpenFileName(
            self.janela, "Abrir", "", f"Todos os formatos ({todos});;Todos os arquivos (*)")
        if caminho:
            self.janela.open_path(Path(caminho))

    def abrir_arquivo(self, caminho: Path) -> bool:
        """Os formatos que o ``open_path`` da base não trata."""
        ext = caminho.suffix.lower()
        if ext in FECHADOS:
            programa, saida = FECHADOS[ext]
            QMessageBox.information(
                self.janela, "Formato fechado",
                f"«{caminho.name}» é um formato fechado do {programa}; o ArchBIM não consegue lê-lo.\n\n"
                f"No {programa}, exporte como {saida} e abra o arquivo exportado.")
            return False
        if ext in (".lcf", ".libpack"):
            return aba_integracao.importar_lcf(self, caminho) is not None
        if ext in (".gsm", ".rfa", ".3dm", ".kmz"):
            return self.inserir_arquivo(caminho) is not None
        try:
            if ext == ".ifc":
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    n = ifc_importar.importar(self.cena, self.historia, caminho)
                finally:
                    QApplication.restoreOverrideCursor()
                self.janela.viewport.flash_status(f"{n} elementos IFC importados", 6000)
            elif ext == ".glb":
                return self.janela._import_glb_path(caminho)
            else:
                escala = self.janela._obj_unit(caminho)
                if escala is None:
                    return False
                if ext == ".obj":
                    return self.janela._import_obj_path(caminho, escala)
                return self.janela._import_stl_path(caminho, escala)
        except Exception as erro:  # noqa: BLE001 - arquivo de terceiros: mostrar, não derrubar
            self._avisar(f"Não foi possível abrir {caminho.name}: {erro}")
            return False
        self.menus["Câmera/Zoom Extensões"].trigger()
        return True

    def abrir_no_ingetrazo(self):
        exe = ingetrazo_exe()
        if exe is None:
            self._avisar("O IngeTrazo não foi encontrado neste computador.")
            return
        self.menus["Arquivo/Salvar"].trigger()
        caminho = getattr(self.janela, "_current_path", None)
        if not caminho:
            self._avisar("Salve o projeto antes de abri-lo no IngeTrazo.")
            return
        subprocess.Popen([str(exe), str(caminho)])

    def sobre(self):
        from core.version import __version__ as base
        QMessageBox.about(
            self.janela, "Sobre o ArchBIM",
            f"<h3>ArchBIM {__version__}</h3>BIM, 3D e desenho.<br><br>Baseado no <b>IngeTrazo {base}</b>, "
            "© 2026 Marco Sumari Tellez e colaboradores.<br>Software livre, GPL-3.0-or-later, sem qualquer "
            "garantia.<br><br>Perfis metálicos são valores de referência: confira com o fabricante.")


def montar(janela) -> Casca:
    if getattr(janela, "_casca", None) is None:
        janela._casca = Casca(janela)
        if janela._casca.faltando:
            import logging
            logging.getLogger("archbim").error("comandos sem ação de origem: %s", janela._casca.faltando)
    return janela._casca
