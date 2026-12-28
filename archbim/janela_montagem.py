# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela flutuante «Editar montagem»: camadas, contorno, saliências e frisos de paredes e lajes.

O desenho da seção sai das mesmas contas do sólido: o que não pode ser construído aparece como aviso antes de aplicar.
"""
from __future__ import annotations

import copy

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from . import acabamentos as AC
from . import elementos as E
from . import geometria as G
from . import molduras as M
from . import montagem as MO
from .janela_molduras import Desenho
from .painel_materiais import amostra

_DA_PAREDE = "(da parede)"
_RETO = "reto"


class Secao(QWidget):
    """A seção em pé (parede) ou deitada (laje), com a largura ampliada para se ler cada camada."""

    def __init__(self):
        super().__init__()
        self.pecas, self.camadas, self.laje, self.marcada = [], [], False, None
        self.setMinimumSize(260, 320)
        self.setAccessibleName("Desenho da seção")

    def definir(self, pecas, camadas, laje):
        self.pecas, self.camadas, self.laje = pecas, camadas, laje
        self.update()

    def paintEvent(self, _ev):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.fillRect(self.rect(), QColor("#ffffff"))
        if not self.pecas:
            return
        us = [p[0] for c, _cor in self.pecas for p in c]
        vs = [p[1] for c, _cor in self.pecas for p in c]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
        area = QRectF(70, 30, self.width() - 110, self.height() - 74)
        ku, kv = area.width() / (u1 - u0), area.height() / (v1 - v0)

        def tela(u, v):
            return QPointF(area.left() + (u - u0) * ku, area.bottom() - (v - v0) * kv)

        for contorno, cor in self.pecas:
            g.setPen(QPen(QColor("#37474f"), 1.2))
            g.setBrush(cor)
            g.drawPolygon(QPolygonF([tela(*p) for p in contorno]))
        g.setPen(QColor("#37474f"))
        g.drawText(QRectF(0, 4, self.width(), 18), Qt.AlignCenter,
                   "de cima para baixo" if self.laje else "externa   ←   seção   →   interna")
        ande = 0.0
        total = sum(c["espessura"] for c in self.camadas)
        for i, c in enumerate(self.camadas):                # número e medida de cada camada, no desenho
            meio = ande + c["espessura"] / 2
            ande += c["espessura"]
            if self.laje:
                p = QPointF(area.left() - 12, tela(u0, v1 - meio).y() + 5)
            else:
                p = QPointF(tela(-total / 2 + meio, v0).x() - 4, area.bottom() + 15)
            g.setPen(QColor("#c62828" if i == self.marcada else "#37474f"))
            g.drawText(p, str(i + 1))
        g.setPen(QColor("#37474f"))
        texto = f"{(v1 - v0 if self.laje else u1 - u0) * 1000:.0f} mm" + ("" if self.laje else f"  ·  altura {v1 - v0:.2f} m")
        g.drawText(QRectF(0, self.height() - 22, self.width(), 18), Qt.AlignCenter, texto)


def _cor(cor, padrao):
    if isinstance(cor, dict):
        cor = cor.get("color")
    return QColor.fromRgbF(*[min(max(float(c), 0.0), 1.0) for c in cor[:3]]) if cor else QColor(padrao)


class JanelaMontagem(QDialog):
    """Fica aberta sobre o programa; Aplicar muda os elementos (ou a ferramenta) para os quais foi aberta."""

    def __init__(self, casca):
        super().__init__(casca.janela, Qt.Tool)
        self.casca, self.tipo, self.alvos, self.d = casca, "parede", [], {}
        self.camadas, self.saliencias, self.nome = [], [], ""
        self._enchendo = False
        self.setObjectName("janela_montagem")
        self.resize(1040, 620)
        v = QVBoxLayout(self)
        topo = QHBoxLayout()
        self.modelo = QComboBox()
        self.modelo.setMinimumWidth(230)
        self.modelo.activated.connect(lambda _i: self._do_modelo(self.modelo.currentData()))
        self.estrutura = QComboBox()
        self.estrutura.currentTextChanged.connect(self._mudou_estrutura)
        topo.addWidget(QLabel("Montagem:"))
        topo.addWidget(self.modelo)
        topo.addWidget(self._botao("Salvar na biblioteca…", self.salvar))
        topo.addWidget(self._botao("Excluir da biblioteca", self.excluir))
        topo.addStretch(1)
        topo.addWidget(QLabel("Estrutura:"))
        topo.addWidget(self.estrutura)
        v.addLayout(topo)
        divisao = QSplitter(Qt.Horizontal)
        self.secao = Secao()
        divisao.addWidget(self.secao)
        self.abas = QTabWidget()
        divisao.addWidget(self.abas)
        divisao.setStretchFactor(1, 1)
        divisao.setSizes([300, 740])
        v.addWidget(divisao, 1)
        self.t_camadas = self._tabela(("Função", "Material", "Espessura (mm)", "Núcleo"), 1)
        self.t_camadas.currentCellChanged.connect(lambda linha, *_: self._marcar(linha))
        self.abas.addTab(self._pagina(self.t_camadas, "A 1ª camada é a externa (na laje, a de cima).", (
            ("Inserir", self.inserir_camada), ("Apagar", self.apagar_camada),
            ("Subir", lambda: self.mover_camada(-1)), ("Descer", lambda: self.mover_camada(1)))), "Camadas")
        self.contorno = Desenho()
        self.contorno.passo = 5.0
        self.contorno.mudou.connect(self._do_contorno)
        self.pontos = QTableWidget(0, 2)
        self.pontos.setHorizontalHeaderLabels(["X (mm)", "Altura (mm)"])
        self.pontos.setMaximumWidth(210)
        self.pontos.cellChanged.connect(self._do_ponto)
        pagina = QWidget()
        pv = QVBoxLayout(pagina)
        linha = QHBoxLayout()
        linha.addWidget(QLabel("Começar de:"))
        for nome in ("retangular", *G.PERFIS_PAREDE):
            linha.addWidget(self._botao(nome, lambda n=nome: self._contorno_de(n)))
        linha.addStretch(1)
        pv.addLayout(linha)
        meio = QHBoxLayout()
        meio.addWidget(self.contorno, 1)
        meio.addWidget(self.pontos)
        pv.addLayout(meio, 1)
        pv.addWidget(QLabel("Arraste um ponto, clique numa linha para criar outro e use o botão direito para apagar. "
                            "Acima do meio, o contorno acompanha o topo da parede."))
        self.abas.addTab(pagina, "Contorno")
        self.t_saliencias = self._tabela(
            ("Tipo", "Lado", "Perfil", "A partir de", "Distância (mm)", "Altura (mm)", "Profundidade (mm)", "Material"), 7)
        self.abas.addTab(self._pagina(self.t_saliencias, "Portas e janelas interrompem as saliências e os frisos.", (
            ("Inserir saliência", lambda: self.inserir_saliencia("saliência")),
            ("Inserir friso", lambda: self.inserir_saliencia("friso")), ("Apagar", self.apagar_saliencia))),
            "Saliências e frisos")
        self.resumo = QLabel()
        self.resumo.setWordWrap(True)
        self.resumo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.resumo)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet("color: #b71c1c;")
        v.addWidget(self.aviso)
        baixo = QHBoxLayout()
        self.iguais = QCheckBox()
        baixo.addWidget(self.iguais)
        baixo.addStretch(1)
        self.b_aplicar = self._botao("Aplicar", self.aplicar)
        baixo.addWidget(self.b_aplicar)
        baixo.addWidget(self._botao("Fechar", self.hide))
        v.addLayout(baixo)

    # ---- peças da janela ---------------------------------------------------------
    @staticmethod
    def _botao(rotulo, fn):
        b = QPushButton(rotulo)
        b.setAutoDefault(False)
        b.clicked.connect(lambda _=False: fn())
        return b

    @staticmethod
    def _tabela(titulos, larga):
        t = QTableWidget(0, len(titulos))
        t.setHorizontalHeaderLabels(titulos)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(larga, QHeaderView.Stretch)
        return t

    def _pagina(self, tabela, dica, botoes):
        p = QWidget()
        v = QVBoxLayout(p)
        linha = QHBoxLayout()
        for rotulo, fn in botoes:
            linha.addWidget(self._botao(rotulo, fn))
        linha.addStretch(1)
        v.addLayout(linha)
        v.addWidget(tabela, 1)
        v.addWidget(QLabel(dica))
        return p

    def _lista(self, itens, valor, ao_mudar):
        c = QComboBox()
        c.addItems([*itens, *([] if valor in itens else [valor])])
        c.setCurrentText(valor)
        c.currentTextChanged.connect(ao_mudar)
        return c

    def _materiais(self, valor, ao_mudar, antes=()):
        c = QComboBox()
        nomes = AC.nomes(self.casca.cena.materials)
        for nome in [*antes, *([] if valor in nomes or valor in antes else [valor])]:
            c.addItem(nome)
        for nome in nomes:
            c.addItem(amostra(AC.ficha(self.casca.cena, nome)), nome)
        c.setCurrentText(valor)
        c.currentTextChanged.connect(ao_mudar)
        return c

    @staticmethod
    def _medida(valor, ao_mudar, minimo=0.0):
        c = QDoubleSpinBox()
        c.setRange(minimo, 20000)
        c.setDecimals(1)
        c.setKeyboardTracking(False)
        c.setValue(valor * 1000)
        c.valueChanged.connect(lambda x: ao_mudar(x / 1000))
        return c

    # ---- abrir ----------------------------------------------------------------------
    def abrir(self, tipo, dados, ids=()):
        """``ids``: os elementos que recebem a montagem; vazio = a ferramenta de desenho."""
        self.tipo, self.alvos = tipo, list(ids)
        self.d = {**E.TIPOS[tipo][3], "altura": 3.0, **{k: v for k, v in dados.items() if v is not None}, "tipo": tipo}
        d, nome = self.d, E.TIPOS[tipo][0]
        self.setWindowTitle(f"Editar montagem: {nome}" + ("" if len(ids) == 1 else f" ({len(ids)} selecionados)" if ids
                                                          else " (próximos desenhos)"))
        self.camadas, self.saliencias = MO.camadas_de(d), copy.deepcopy(d.get("saliencias") or [])
        self.nome = d.get("composicao", "") if d["estrutura"] == "composta" else d.get("perfil", "")
        self.mexida = bool(d.get("camadas_def") or d.get("perfil_def") or self.saliencias)
        self._enchendo = True
        self.estrutura.clear()
        self.estrutura.addItems(G.ESTRUTURAS if tipo == "parede" else G.ESTRUTURAS_LAJE)
        self.estrutura.setCurrentText(d["estrutura"])
        self.abas.setTabVisible(2, tipo == "parede")
        self._enchendo = False
        perfil = d.get("perfil_def")
        self.contorno.definir(perfil["pontos"] if perfil else self._pontos_de(d.get("perfil")), "corrimão")
        iguais = self._iguais()
        self.iguais.setVisible(bool(ids) and len(iguais) > len(ids))
        self.iguais.setText(f"Aplicar às {len(iguais)} {'paredes' if tipo == 'parede' else 'lajes'} com esta mesma montagem")
        self.iguais.setChecked(False)
        self._mostrar(mexeu=False)
        self.show()
        self.raise_()

    @staticmethod
    def _assinatura(d):
        nome = {"composta": "composicao", "perfil complexo": "perfil"}.get(d.get("estrutura"), "espessura")
        return repr([d.get("estrutura"), d.get(nome), *(d.get(c) or None for c in MO.CHAVES)])

    def _iguais(self):
        eu = self._assinatura(self.d)
        return [d["id"] for _g, d in E.todos(self.casca.cena) if d["tipo"] == self.tipo and self._assinatura(d) == eu]

    def _pontos_de(self, nome):
        t, h = self.d["espessura"], self.d["altura"]
        desenho = G.PERFIS_PAREDE.get(nome) or (lambda t, h: [(0, 0), (t, 0), (t, h), (0, h)])
        pts = desenho(t, h)
        x0 = min(p[0] for p in pts)
        return [[round((x - x0) * 1000, 1), round(y * 1000, 1)] for x, y in pts]

    # ---- mostrar ------------------------------------------------------------------------
    def _mostrar(self, mexeu=True, linha=None):
        """Refaz as tabelas a partir dos dados."""
        self._enchendo = True
        try:
            t = self.t_camadas
            linha = max(t.currentRow(), 0) if linha is None else linha
            t.setRowCount(len(self.camadas))
            for i, c in enumerate(self.camadas):
                t.setCellWidget(i, 0, self._lista(MO.FUNCOES, c["funcao"], self._em(c, "funcao")))
                t.setCellWidget(i, 1, self._materiais(c["nome"], self._em(c, "nome")))
                t.setCellWidget(i, 2, self._medida(c["espessura"], self._em(c, "espessura"), 0.5))
                n = QCheckBox()
                n.setChecked(c["nucleo"])
                n.toggled.connect(self._em(c, "nucleo"))
                t.setCellWidget(i, 3, n)
            t.setCurrentCell(min(linha, len(self.camadas) - 1), 1)
            t = self.t_saliencias
            t.setRowCount(len(self.saliencias))
            for i, s in enumerate(self.saliencias):
                perfis = [_RETO] if s["tipo"] == "friso" else [_RETO, *M.modelos()]
                for k, w in enumerate((
                        self._lista(MO.TIPOS_SALIENCIA, s["tipo"], self._em(s, "tipo")),
                        self._lista(MO.LADOS, s["lado"], self._em(s, "lado")),
                        self._lista(perfis, s.get("perfil") or _RETO, lambda n, s=s: self._perfil(s, n)),
                        self._lista(MO.DE, s["de"], self._em(s, "de")),
                        self._medida(s["distancia"], self._em(s, "distancia")),
                        self._medida(s["altura"], self._em(s, "altura"), 1.0),
                        self._medida(s["profundidade"], self._em(s, "profundidade"), 1.0),
                        self._materiais(s.get("nome") or _DA_PAREDE, self._em(s, "nome"), (_DA_PAREDE,)))):
                    t.setCellWidget(i, k, w)
                t.cellWidget(i, 7).setEnabled(s["tipo"] == "saliência")
            self._encher_pontos()
        finally:
            self._enchendo = False
        self._conferir(mexeu)

    def _encher_pontos(self):
        self.pontos.blockSignals(True)
        self.pontos.setRowCount(len(self.contorno.pontos))
        for i, p in enumerate(self.contorno.pontos):
            for k in (0, 1):
                self.pontos.setItem(i, k, QTableWidgetItem(f"{p[k]:g}"))
        self.pontos.blockSignals(False)

    def _em(self, dono, chave):
        def guardar(valor):
            if self._enchendo:
                return
            dono[chave] = valor
            if chave == "nome":
                dono.pop("receita", None)
            if chave == "tipo":                             # friso não tem perfil nem material
                for k in ("perfil", "contorno", "nome", "receita"):
                    dono.pop(k, None)
                QTimer.singleShot(0, self._mostrar)
            self._conferir()
        return guardar

    def _perfil(self, s, nome):
        if self._enchendo:
            return
        s.pop("contorno", None)
        s["perfil"] = nome
        if nome != _RETO:
            pts = M.validar(M.modelos()[nome][1])
            w, h = M.medidas(pts)
            s.update(contorno=[[x / w, y / h] for x, y in pts], altura=h / 1000, profundidade=w / 1000)
        QTimer.singleShot(0, self._mostrar)

    def _marcar(self, linha):
        self.secao.marcada = linha
        self.secao.update()

    def _encher_modelos(self):
        estrutura = self.estrutura.currentText()
        prontos = {"composta": list(G.COMPOSICOES[self.tipo]), "perfil complexo": list(G.PERFIS_PAREDE)}.get(estrutura, [])
        self.modelo.clear()
        if self.mexida or self.nome not in prontos:
            self.modelo.addItem(MO.PROPRIA if estrutura != "básica" else "(sem montagem)", "")
        for n in prontos:
            self.modelo.addItem(n, n)
        for n in MO.nomes(self.tipo, estrutura):
            self.modelo.addItem(n + "  (minha)", n)
        if self.nome in MO.nomes(self.tipo, estrutura) and self._igual(MO.minhas(self.tipo)[self.nome]):
            self.modelo.setCurrentIndex(self.modelo.findData(self.nome))
        elif not self.mexida:
            self.modelo.setCurrentIndex(max(self.modelo.findData(self.nome), 0))

    def _igual(self, m):
        try:
            minha = self.montagem()
        except ValueError:                                  # contorno a meio caminho
            return False
        return all((m.get(c) or None) == (minha.get(c) or None) for c in MO.CHAVES)

    def _conferir(self, mexeu=True):
        """Redesenha a seção e o resumo; o que não dá para construir vira aviso e trava o Aplicar."""
        if self._enchendo:
            return
        self.mexida = self.mexida or mexeu
        estrutura = self.estrutura.currentText()
        self.abas.setTabVisible(0, estrutura == "composta")
        self.abas.setTabVisible(1, estrutura == "perfil complexo")
        self.modelo.blockSignals(True)
        self._encher_modelos()
        self.modelo.blockSignals(False)
        cena, laje = self.casca.cena, self.tipo == "laje"
        erro, pecas = "", []
        try:
            p = {**self.d, **self.montagem(), "pontos": [[0, 0], [1, 0], [1, 1], [0, 1]] if laje else [[0, 0], [1, 0]],
                 "fechada": False, "referencia": "eixo", "z": 0.0, "elevacao": 0.0, "nivel": 0.0, "forma_topo": "reto",
                 "furos": [], "cotas": None, "espessura_fim": 0.0, "forma_planta": None, "pontas": None}
            MO.preparar(cena, p, ("camadas_def",))
            if estrutura == "composta":
                p["espessura"] = sum(c[1] for c in G.camadas(self.tipo, p))
            padrao = AC.hexa(E.TIPOS[self.tipo][2])
            for faces, cor in getattr(G, "pecas_" + self.tipo)(p):
                pecas += [([(q[1] if laje else -q[1], q[2]) for q in f], _cor(cor, padrao)) for f in faces
                          if all(abs(q[0]) < 1e-9 for q in f)]
        except ValueError as e:
            erro = str(e)
        composta = estrutura == "composta"
        self.secao.definir(pecas, self.camadas if composta else [], laje)
        if composta:
            r = MO.resumo(cena, self.camadas, laje)
            numeros = (
                f"<b>Espessura total {r['espessura'] * 1000:.1f} mm</b> &nbsp; Resistência das camadas "
                f"{r['resistencia']:.3f} m²·K/W &nbsp; Transmitância U = {r['u']:.2f} W/m²·K &nbsp; Massa {r['massa']:.0f} kg/m²"
                + (f" &nbsp; Carbono {r['carbono']:.0f} kg CO₂e/m²" if r["carbono"] else ""))
            self.resumo.setText(
                numeros.replace(".", ",")
                + (f"<br>Sem condutividade informada: {', '.join(dict.fromkeys(r['faltam']))}." if r["faltam"] else "")
                + "<br>Cálculo preliminar, com valores usuais da NBR 15220-2.")
        else:
            self.resumo.setText("Escolha a estrutura «composta» para montar camadas"
                                + (" ou «perfil complexo» para desenhar o contorno." if not laje else "."))
        self.aviso.setText(erro and erro[0].upper() + erro[1:])
        self.b_aplicar.setEnabled(not erro)

    # ---- edição --------------------------------------------------------------------------
    def _mudou_estrutura(self, _texto):
        if self._enchendo:
            return
        if self.estrutura.currentText() == "composta" and [c["nome"] for c in self.camadas] == ["corpo"]:
            self.camadas[0]["nome"] = "Bloco cerâmico" if self.tipo == "parede" else "Concreto armado"
        self._mostrar()

    def _do_modelo(self, nome):
        if not nome:
            return
        estrutura, m = self.estrutura.currentText(), MO.minhas(self.tipo).get(nome, {})
        d = {**self.d, "estrutura": estrutura, "composicao": nome, "camadas_def": m.get("camadas_def")}
        if estrutura == "composta":
            self.camadas = MO.camadas_de(d)
        elif estrutura == "perfil complexo":
            self.contorno.definir(m["perfil_def"]["pontos"] if m else self._pontos_de(nome), "corrimão")
        self.saliencias = copy.deepcopy(m.get("saliencias") or [])
        self.nome, self.mexida = nome, bool(m)
        self._mostrar(mexeu=False, linha=0)

    def inserir_camada(self):
        i = max(self.t_camadas.currentRow(), 0)
        self.camadas.insert(i, {"funcao": "substrato", "nome": "Reboco", "espessura": 0.02, "nucleo": False})
        self._mostrar(linha=i)

    def apagar_camada(self):
        i = self.t_camadas.currentRow()
        if i >= 0 and len(self.camadas) > 1:
            del self.camadas[i]
            self._mostrar()

    def mover_camada(self, passo):
        i = self.t_camadas.currentRow()
        if 0 <= i < len(self.camadas) and 0 <= i + passo < len(self.camadas):
            self.camadas.insert(i + passo, self.camadas.pop(i))
            self._mostrar(linha=i + passo)

    def inserir_saliencia(self, tipo):
        self.saliencias.append({"tipo": tipo, "lado": "externa", "de": "base", "distancia": 1.0,
                                "altura": 0.10 if tipo == "saliência" else 0.02,
                                "profundidade": 0.03 if tipo == "saliência" else 0.01})
        self._mostrar()
        self.t_saliencias.setCurrentCell(len(self.saliencias) - 1, 0)

    def apagar_saliencia(self):
        i = self.t_saliencias.currentRow()
        if 0 <= i < len(self.saliencias):
            del self.saliencias[i]
            self._mostrar()

    def _contorno_de(self, nome):
        self.contorno.definir(self._pontos_de(nome), "corrimão")
        self._do_contorno()

    def _do_contorno(self):
        self._encher_pontos()
        self._conferir()

    def _do_ponto(self, linha, coluna):
        try:
            self.contorno.pontos[linha][coluna] = max(0.0, float(self.pontos.item(linha, coluna).text().replace(",", ".")))
        except ValueError:
            pass
        self.contorno.definir(self.contorno.pontos, "corrimão")
        self._do_contorno()

    # ---- o resultado ---------------------------------------------------------------------
    def montagem(self, com_receita=False):
        """O que vai para o elemento; ``com_receita`` põe no projeto os materiais escolhidos."""
        cena, estrutura = self.casca.cena, self.estrutura.currentText()

        def vestir(item, livre=()):
            item = copy.deepcopy(item)
            nome = item.get("nome")
            if nome in livre:
                item.pop("nome", None)
            elif nome in cena.materials or nome in AC.biblioteca():
                cor = [*AC.rgba(AC.ficha(cena, nome)["cor"])]
                item["receita"] = AC.receita(cena, nome) if com_receita else {"mat": nome, "color": cor}
            return item

        saida = dict.fromkeys(MO.CHAVES)
        saida["estrutura"] = estrutura
        if self.saliencias and self.tipo == "parede":
            saida["saliencias"] = [vestir(s, (_DA_PAREDE, None)) for s in self.saliencias]
        if estrutura == "composta" and (self.mexida or self.nome not in G.COMPOSICOES[self.tipo]):
            saida["camadas_def"] = [vestir(c) for c in self.camadas]
        if estrutura == "perfil complexo" and (self.mexida or self.nome not in G.PERFIS_PAREDE):
            pontos = MO.validar_contorno(self.contorno.pontos)
            saida["perfil_def"] = {"pontos": pontos, "altura": max(p[1] for p in pontos)}
        return saida

    def mudancas(self):
        m = self.montagem(com_receita=True)
        chave = {"composta": "composicao", "perfil complexo": "perfil"}.get(m["estrutura"])
        if chave:
            m[chave] = self.modelo.currentData() or MO.PROPRIA
        return m

    def aplicar(self):
        casca = self.casca
        try:
            m = self.mudancas()
        except ValueError as erro:
            casca._avisar(f"Montagem: {erro}")
            return
        if not self.alvos:
            casca.parametros[self.tipo].update(m)
            casca._visto = None
            casca.ferramenta(self.tipo)
            return
        ids = self._iguais() if self.iguais.isChecked() else self.alvos
        grupos = [g for g in (E.por_id(casca.cena, i) for i in ids) if g is not None]
        if not grupos:
            casca._avisar("Montagem: os elementos não existem mais")
            return
        casca.cena.selection.clear()
        for g in grupos:
            casca.cena.selection.add(g)
        casca.atualizar()
        casca._editar_selecionados(m)
        g = E.por_id(casca.cena, ids[0])
        if g is not None:
            self.abrir(self.tipo, E.dados(g), self.alvos)

    def salvar(self):
        atual = self.modelo.currentData() if self.modelo.currentData() in MO.minhas() else ""
        nome, ok = QInputDialog.getText(self, "Salvar montagem", "Nome na sua biblioteca:", text=atual or "")
        if ok:
            self.guardar(nome.strip())

    def guardar(self, nome):
        m = self.montagem()
        if m["estrutura"] == "básica":
            self.casca._avisar("Montagem: a estrutura básica não tem o que guardar; escolha composta ou perfil complexo")
            return
        if m["estrutura"] == "composta":
            m["camadas_def"] = m["camadas_def"] or copy.deepcopy(self.camadas)
        elif not m["perfil_def"]:
            pontos = MO.validar_contorno(self.contorno.pontos)
            m["perfil_def"] = {"pontos": pontos, "altura": max(p[1] for p in pontos)}
        if nome in MO.minhas() and nome != self.nome and QMessageBox.question(
                self, "Salvar montagem", f"Já existe «{nome}» na biblioteca. Substituir?") != QMessageBox.Yes:
            return
        try:
            MO.guardar(nome, self.tipo, m)
        except ValueError as erro:
            self.casca._avisar(f"Montagem: {erro}")
            return
        self.nome, self.mexida = nome, True
        self._conferir()

    def excluir(self):
        nome = self.modelo.currentData()
        if nome not in MO.minhas():
            self.casca._avisar("Montagem: escolha uma montagem sua; as que vêm com o programa não se excluem")
        elif QMessageBox.question(self, "Excluir montagem", f"Excluir «{nome}» da sua biblioteca? "
                                  "Os elementos que já a usam continuam iguais.") == QMessageBox.Yes:
            MO.excluir(nome)
            self._conferir()
