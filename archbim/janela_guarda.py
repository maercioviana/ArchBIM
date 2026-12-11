# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela dos modelos de guarda-corpo e corrimão: vista com cotas e perfil do corrimão desenhado."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from . import elementos as E
from . import guarda as GD
from . import molduras as M
from .formulario import ROTULOS, campo
from .janela_molduras import Desenho

CORES = {"ferragem": "#8d9299", "folha": "#8c5c33", "vidro": "#8cbfe6"}
VAO_VISTA = 2.4                              # trecho mostrado na vista, em metros


class Vista(QWidget):
    """A peça de frente, desenhada a partir da própria geometria, com as medidas."""

    def __init__(self):
        super().__init__()
        self.modelo, self.pecas = None, []
        self.setMinimumSize(420, 340)
        self.setAccessibleName("Vista do guarda-corpo")

    def definir(self, modelo):
        self.modelo = modelo
        self.pecas = GD.pecas([(0, 0, 0), (VAO_VISTA, 0, 0)], False, modelo) if modelo else []
        self.update()

    def paintEvent(self, _ev):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.fillRect(self.rect(), QColor("#ffffff"))
        if not self.modelo:
            return
        m, h = self.modelo, self.modelo["altura_guarda"]
        escala = min((self.width() - 150) / VAO_VISTA, (self.height() - 100) / h)
        x0, y0 = 80.0, (self.height() + h * escala) / 2

        def br(texto):
            return texto.replace(".", ",").replace("máx,", "máx.")

        def tela(x, z):
            return QPointF(x0 + x * escala, y0 - z * escala)

        g.setPen(QPen(QColor("#2b2f33"), 1.5))
        g.drawLine(tela(-0.1, 0), tela(VAO_VISTA + 0.1, 0))
        g.drawText(tela(VAO_VISTA, 0) + QPointF(-20, 16), "piso")
        for faces, cor in self.pecas:
            tom = QColor(CORES.get(cor, "#8d9299"))
            if cor == "vidro":
                tom.setAlpha(90)
            g.setPen(QPen(tom.darker(140), 0.6))
            g.setBrush(tom)
            for f in faces:
                g.drawPolygon(QPolygonF([tela(p[0], p[2]) for p in f]))
        g.setPen(QPen(QColor("#1f2327"), 1))

        def cota(a, b, texto, em_pe):
            g.drawLine(a, b)
            risco = QPointF(5, 0) if em_pe else QPointF(0, 5)
            for q in (a, b):
                g.drawLine(q - risco, q + risco)
            meio = (a + b) / 2
            g.drawText(meio + (QPointF(-62, 4) if em_pe else QPointF(-30, -6)), br(texto))

        cota(tela(0, 0) - QPointF(18, 0), tela(0, h) - QPointF(18, 0), f"{h * 100:.1f} cm", True)
        if m["uso"] == "corrimão":
            g.drawText(QRectF(8, self.height() - 26, self.width() - 16, 22), Qt.AlignLeft,
                       br(f"suportes a cada {m['espacamento_montantes'] * 100:.0f} cm (máx.) · "
                          f"{m['afastamento'] * 100:.1f} cm da parede"))
            return
        partes = max(1, -int(-VAO_VISTA / m["espacamento_montantes"] // 1))
        cota(tela(0, h) - QPointF(0, 16), tela(VAO_VISTA / partes, h) - QPointF(0, 16),
             f"{VAO_VISTA / partes * 100:.0f} cm", False)
        linha = f"montante {m['montante'] * 100:.1f} cm · folga da base {m['folga_base'] * 100:.1f} cm"
        if m["fechamento"] == "balaústres":
            linha += f" · balaústre {m['balaustre'] * 100:.1f} cm, vão máx. {m['vao_balaustre'] * 100:.1f} cm"
        elif m["fechamento"] == "barras horizontais":
            linha += f" · {m['barras']} barras de {m['barra'] * 100:.1f} cm"
        elif m["fechamento"] == "vidro":
            linha += f" · vidro {m['vidro_espessura'] * 1000:.0f} mm"
        g.drawText(QRectF(8, self.height() - 44, self.width() - 16, 40), Qt.AlignLeft | Qt.TextWordWrap, br(linha))


class DialogoGuardas(QDialog):
    """Escolher, ajustar, desenhar o corrimão e aplicar. ``elemento``: o guarda-corpo ou a escada selecionados."""

    def __init__(self, dono, casca, elemento=None, modelo=None):
        super().__init__(dono)
        self.casca, self.elemento = casca, elemento
        self.setWindowTitle("Guarda-corpos e corrimãos - modelos")
        self.resize(1060, 640)
        self._enchendo = False

        self.lista = QListWidget()
        self.lista.setMaximumWidth(220)
        self.lista.currentItemChanged.connect(self._escolher)
        self.vista = Vista()
        self.desenho = Desenho()
        self.desenho.mudou.connect(self._conferir)
        abas = QTabWidget()
        abas.addTab(self.vista, "Vista com medidas")
        abas.addTab(self.desenho, "Perfil do corrimão (mm)")
        self.abas = abas

        self.nome = QLineEdit()
        pagina = QWidget()
        form = QFormLayout(pagina)
        form.addRow("Nome:", self.nome)
        self.campos = {}
        base = GD.PRONTOS[GD.PADRAO]
        for chave in GD.CAMPOS:
            if chave == "perfil_corrimao":
                continue
            w, ler, sinal = campo(chave, base[chave], base[chave])
            w.setAccessibleName(ROTULOS[chave])
            sinal.connect(lambda *_: self._conferir())
            form.addRow(ROTULOS[chave] + ":", w)
            self.campos[chave] = (w, ler)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(pagina)
        rolagem.setMinimumWidth(340)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet("color: #a33;")

        def botao(rotulo, fn, onde):
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False: fn())
            onde.addWidget(b)
            return b

        direita = QVBoxLayout()
        direita.addWidget(rolagem, 1)
        modelos = QHBoxLayout()
        botao("Novo (cópia)", self.novo, modelos)
        botao("Salvar modelo", self.salvar, modelos)
        self.excluir_botao = botao("Excluir", self.excluir, modelos)
        direita.addLayout(modelos)
        meio = QHBoxLayout()
        meio.addWidget(self.lista)
        meio.addWidget(abas, 1)
        meio.addLayout(direita)
        acoes = QHBoxLayout()
        acoes.addStretch(1)
        if elemento is not None:
            botao("Aplicar na seleção", self.aplicar_na_selecao, acoes)
        botao("Desenhar encadeado", lambda: self.usar("encadeada"), acoes)
        botao("No contorno da laje", lambda: self.usar("contorno da laje"), acoes)
        botao("Usar na escada", self.na_escada, acoes)
        botao("Fechar", self.close, acoes)
        v = QVBoxLayout(self)
        v.addLayout(meio, 1)
        v.addWidget(self.aviso)
        v.addLayout(acoes)

        atual = None
        if elemento is not None:
            atual = elemento.get("modelo_guarda")
        self._encher_lista(atual or modelo)
        if elemento is not None:                       # mostra o que está aplicado, já nas medidas dele
            if elemento["tipo"] == "guarda":
                aplicado = elemento
            else:
                aplicado = {**(elemento.get("guarda_dados") or GD.PRONTOS[GD.PADRAO]),
                            "altura_guarda": elemento["altura_guarda"]}
            self._mostrar(atual, {k: aplicado[k] for k in GD.CAMPOS})

    # ---- lista e campos ----------------------------------------------------
    def _encher_lista(self, escolher=None):
        todos = GD.modelos()
        escolher = escolher if escolher in todos else GD.PADRAO
        self.lista.blockSignals(True)
        self.lista.clear()
        for nome in todos:
            item = QListWidgetItem(nome)
            item.setData(Qt.UserRole, nome)
            self.lista.addItem(item)
            if nome == escolher:
                self.lista.setCurrentItem(item)
        self.lista.blockSignals(False)
        self._mostrar(escolher, todos[escolher])

    def _escolher(self, item, _antes=None):
        if item is not None:
            nome = item.data(Qt.UserRole)
            self._mostrar(nome, GD.modelos()[nome])

    def _mostrar(self, nome, modelo):
        self._enchendo = True
        self.nome.setText(nome or "")
        for chave, (w, _ler) in self.campos.items():
            valor = modelo[chave]
            if hasattr(w, "setCurrentIndex"):
                w.setCurrentIndex(max(w.findData(valor), 0))
            else:
                w.setValue(valor)
        self.desenho.definir(modelo["perfil_corrimao"], "corrimão")
        self._enchendo = False
        self.excluir_botao.setEnabled(nome in GD.meus_modelos())
        self._conferir()

    def modelo(self):
        return {**{k: ler() for k, (_w, ler) in self.campos.items()}, "perfil_corrimao": self.desenho.pontos}

    def _conferir(self):
        if self._enchendo:
            return
        try:
            self.vista.definir(GD.validar(self.modelo()))
            self.aviso.setText("")
        except ValueError as erro:
            self.vista.definir(None)
            self.aviso.setText(str(erro))

    # ---- modelos -----------------------------------------------------------
    @staticmethod
    def _nome_livre(base):
        nomes, nome, n = GD.modelos(), base, 2
        while nome in nomes:
            nome, n = f"{base} {n}", n + 1
        return nome

    def novo(self):
        """Parte do que está na tela."""
        self.lista.setCurrentItem(None)
        self.nome.setText(self._nome_livre("meu guarda-corpo"))
        self.excluir_botao.setEnabled(False)
        self.nome.setFocus()
        self.nome.selectAll()

    def salvar(self):
        nome = self.nome.text().strip()
        if nome in GD.PRONTOS:                       # modelo do programa não se altera: vira uma cópia
            nome = self._nome_livre(nome + " (meu)")
        try:
            GD.salvar_modelo(nome, self.modelo())
        except (ValueError, OSError) as erro:
            self.aviso.setText(f"Não foi possível salvar: {erro}")
            return None
        E.atualizar_modelos()
        self._encher_lista(nome)
        self.casca.modelos_mudaram()
        return nome

    def excluir(self):
        try:
            GD.excluir_modelo(self.nome.text().strip())
        except OSError as erro:
            self.aviso.setText(f"Não foi possível excluir: {erro}")
            return
        E.atualizar_modelos()
        self._encher_lista()
        self.casca.modelos_mudaram()

    def modelo_pronto(self):
        """O nome de um modelo guardado igual ao que está na tela, salvando se foi alterado."""
        try:
            atual = GD.validar(self.modelo())
        except ValueError as erro:
            self.aviso.setText(str(erro))
            return None
        nome = self.nome.text().strip()
        guardado = GD.modelos().get(nome)
        if guardado:
            iguais = all(abs(guardado[k] - atual[k]) < 1e-9 if isinstance(atual[k], float) else guardado[k] == atual[k]
                         for k in GD.CAMPOS if k != "perfil_corrimao")
            if iguais and M.validar(guardado["perfil_corrimao"]) == atual["perfil_corrimao"]:
                return nome
        return self.salvar()

    # ---- aplicar -----------------------------------------------------------
    def usar(self, metodo):
        nome = self.modelo_pronto()
        if nome:
            self.casca.usar_guarda(nome, metodo)
            self.close()

    def na_escada(self):
        nome = self.modelo_pronto()
        if nome:
            self.casca.usar_guarda_na_escada(nome)
            self.close()

    def aplicar_na_selecao(self):
        nome = self.modelo_pronto()
        if nome:
            self.casca.aplicar_guarda_na_selecao(nome)
            self.close()
