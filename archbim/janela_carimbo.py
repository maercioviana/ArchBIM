# SPDX-License-Identifier: GPL-3.0-or-later
"""Editor de carimbo: escolhe um modelo (ABNT ou do usuário), edita a grade e as células, mostra a
prévia, aplica na prancha aberta e salva como modelo novo."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import ambiente as AM
from . import carimbo as CB

CHAVE = "archbim_carimbos"          # cena.plugin_data[CHAVE][grupo] = o modelo aplicado naquela prancha
COLUNAS = (("linha", "Linha"), ("coluna", "Coluna"), ("linhas", "Linhas"), ("colunas", "Colunas"),
           ("rotulo", "Rótulo"), ("valor", "Valor / vínculo"), ("fonte", "Fonte"), ("tamanho", "Tamanho (pt)"),
           ("alinhamento", "Alinhamento"), ("negrito", "Negrito"), ("imagem", "Imagem"))
_INTEIROS = ("linha", "coluna", "linhas", "colunas")


def _medidas(texto):
    try:
        return [float(v.replace(",", ".")) for v in texto.replace(";", " ").split()]
    except ValueError as erro:
        raise ValueError("as medidas das linhas e colunas são números em mm, separados por ponto e vírgula") from erro


def _texto(medidas):
    return "; ".join(f"{v:g}".replace(".", ",") for v in medidas)


class Previa(QWidget):
    """O carimbo desenhado em escala, com o número de cada célula."""

    def __init__(self):
        super().__init__()
        self.modelo = None
        self.setMinimumSize(420, 150)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("white"))
        m = self.modelo
        if not m:
            return
        k = min((self.width() - 10) / m["largura"], (self.height() - 10) / m["altura"])
        p.translate(5, 5)
        p.setPen(QPen(QColor("#1e242c"), max(1.0, m.get("borda", 0.5) * k)))
        p.drawRect(QRectF(0, 0, m["largura"] * k, m["altura"] * k))
        for i, c in enumerate(m["celulas"]):
            x, y, w, h = CB.caixa(m, c)
            r = QRectF(x * k, y * k, w * k, h * k)
            p.setPen(QPen(QColor("#1e242c"), 1))
            p.drawRect(r)
            p.setPen(QColor("#5a626c"))
            p.setFont(QFont(c["fonte"], max(5, int(CB.ROTULO_PT * k * 0.35))))
            p.drawText(r.adjusted(3, 2, -3, -2), Qt.AlignLeft | Qt.AlignTop, f"{i + 1}. {c['rotulo']}")
            p.setPen(QColor("#1e242c"))
            f = QFont(c["fonte"], max(6, int(float(c["tamanho"]) * k * 0.35)))
            f.setBold(bool(c["negrito"]))
            p.setFont(f)
            alinha = {"esquerda": Qt.AlignLeft, "centro": Qt.AlignHCenter, "direita": Qt.AlignRight}[c["alinhamento"]]
            p.drawText(r.adjusted(3, 2, -3, -3), alinha | Qt.AlignBottom,
                       "[logotipo]" if c["imagem"] else c["valor"])


class DialogoCarimbo(QDialog):
    def __init__(self, casca, comp, inicial=None):
        super().__init__(casca.janela)
        self.casca, self.comp = casca, comp
        self.setWindowTitle(f"Carimbo da prancha «{comp.name}»")
        self.resize(980, 640)
        v = QVBoxLayout(self)
        topo = QHBoxLayout()
        topo.addWidget(QLabel("Modelo:"))
        self.combo = QComboBox()
        self._modelos = ([inicial] if inicial else []) + CB.modelos()
        for m in self._modelos:
            self.combo.addItem(m["nome"])
        self.combo.currentIndexChanged.connect(lambda i: self.carregar(self._modelos[i]))
        topo.addWidget(self.combo, 1)
        for rotulo, fn in (("Salvar como novo modelo…", self.salvar_como), ("Excluir modelo", self.excluir)):
            b = QPushButton(rotulo)
            b.clicked.connect(fn)
            topo.addWidget(b)
        v.addLayout(topo)

        forma = QFormLayout()
        self.nome = QLineEdit()
        self.largura, self.altura = QDoubleSpinBox(), QDoubleSpinBox()
        for s in (self.largura, self.altura):
            s.setRange(10, 1189)
            s.setDecimals(1)
            s.setSuffix(" mm")
            s.editingFinished.connect(self._medida_total)
        tamanho = QHBoxLayout()
        tamanho.addWidget(self.largura)
        tamanho.addWidget(QLabel("×"))
        tamanho.addWidget(self.altura)
        self.linhas, self.colunas = QLineEdit(), QLineEdit()
        for e in (self.linhas, self.colunas):
            e.editingFinished.connect(self.atualizar_previa)
        self.quadro = QCheckBox("Desenhar o quadro com as margens da NBR 10068 (esquerda 25 mm)")
        forma.addRow("Nome", self.nome)
        forma.addRow("Largura × altura total", tamanho)
        forma.addRow("Alturas das linhas (mm, de cima para baixo)", self.linhas)
        forma.addRow("Larguras das colunas (mm, da esquerda para a direita)", self.colunas)
        forma.addRow("", self.quadro)
        v.addLayout(forma)

        self.tabela = QTableWidget(0, len(COLUNAS))
        self.tabela.setHorizontalHeaderLabels([r for _k, r in COLUNAS])
        self.tabela.itemChanged.connect(lambda *_: self.atualizar_previa())
        v.addWidget(self.tabela, 2)
        celulas = QHBoxLayout()
        for rotulo, fn in (("Adicionar célula", self.adicionar), ("Remover célula", self.remover),
                           ("Escolher imagem (logotipo)…", self.escolher_imagem)):
            b = QPushButton(rotulo)
            b.clicked.connect(fn)
            celulas.addWidget(b)
        celulas.addWidget(QLabel("Inserir vínculo no valor:"))
        self.vinculo = QComboBox()
        proprios = [k for k in AM.ler(casca.cena)["info"] if k not in AM.PADRAO["info"]]
        self.vinculos = [*CB.VINCULOS, *((k, "{" + k + "}") for k in proprios)]
        self.vinculo.addItems([r for r, _m in self.vinculos])
        celulas.addWidget(self.vinculo)
        b = QPushButton("Inserir")
        b.clicked.connect(self.inserir_vinculo)
        celulas.addWidget(b)
        celulas.addStretch(1)
        v.addLayout(celulas)
        v.addWidget(QLabel("Alinhamento: esquerda, centro ou direita. Negrito: sim ou não. "
                           "Linha e coluna começam em 0; «Linhas»/«Colunas» = quantas a célula ocupa."))
        self.previa = Previa()
        v.addWidget(self.previa, 1)
        botoes = QDialogButtonBox()
        self.botao_aplicar = botoes.addButton("Aplicar na prancha", QDialogButtonBox.AcceptRole)
        botoes.addButton("Fechar", QDialogButtonBox.RejectRole)
        botoes.accepted.connect(self.aplicar)
        botoes.rejected.connect(self.reject)
        v.addWidget(botoes)
        do_papel = CB.modelo_abnt(comp.paper)["nome"] if comp.paper in CB.FORMATOS_ABNT else None
        nomes = [m["nome"] for m in self._modelos]
        if not inicial and do_papel in nomes:
            self.combo.setCurrentIndex(nomes.index(do_papel))       # já carrega pelo sinal
        else:
            self.carregar(self._modelos[0])

    # ---- modelo <-> campos ---------------------------------------------------------
    def carregar(self, modelo):
        self._carregando = True
        self.nome.setText(modelo["nome"])
        self.largura.setValue(modelo["largura"])
        self.altura.setValue(modelo["altura"])
        self.linhas.setText(_texto(modelo["linhas"]))
        self.colunas.setText(_texto(modelo["colunas"]))
        self.quadro.setChecked(bool(modelo.get("quadro")))
        self._extra = {k: modelo[k] for k in ("formato", "borda", "traco") if k in modelo}
        self.tabela.setRowCount(0)
        for c in modelo["celulas"]:
            self._linha_da_tabela({**CB.celula(0, 0), **c})
        self._carregando = False
        self.atualizar_previa()

    def _linha_da_tabela(self, c):
        i = self.tabela.rowCount()
        self.tabela.insertRow(i)
        for j, (k, _r) in enumerate(COLUNAS):
            valor = c[k]
            texto = ("sim" if valor else "não") if k == "negrito" else (f"{valor:g}" if k == "tamanho" else str(valor))
            self.tabela.setItem(i, j, QTableWidgetItem(texto))

    def ler(self):
        """O modelo como está nos campos, conferido (ValueError se não fechar)."""
        celulas = []
        for i in range(self.tabela.rowCount()):
            c = {}
            for j, (k, _r) in enumerate(COLUNAS):
                item = self.tabela.item(i, j)
                texto = item.text().strip() if item else ""
                if k in _INTEIROS:
                    try:
                        c[k] = int(texto or 0) if k in ("linha", "coluna") else int(texto or 1)
                    except ValueError as erro:
                        raise ValueError(f"célula {i + 1}: «{texto}» não é um número inteiro") from erro
                elif k == "tamanho":
                    c[k] = float(texto.replace(",", ".") or 8)
                elif k == "negrito":
                    c[k] = texto.lower() in ("sim", "s", "x", "1", "true")
                else:
                    c[k] = texto
            c["fonte"] = c["fonte"] or "Arial"
            c["alinhamento"] = c["alinhamento"] or "esquerda"
            celulas.append(c)
        return CB.validar({**self._extra, "nome": self.nome.text().strip(), "linhas": _medidas(self.linhas.text()),
                           "colunas": _medidas(self.colunas.text()), "quadro": self.quadro.isChecked(),
                           "celulas": celulas})

    def atualizar_previa(self):
        if getattr(self, "_carregando", False):
            return
        try:
            m = self.ler()
        except ValueError as erro:
            self.previa.modelo = None
            self.previa.setToolTip(str(erro))
            self.botao_aplicar.setToolTip(str(erro))
        else:
            self.previa.modelo = m
            self.previa.setToolTip("")
            self.largura.setValue(m["largura"])
            self.altura.setValue(m["altura"])
        self.previa.update()

    def _medida_total(self):
        try:
            m = CB.redimensionar(self.ler(), self.largura.value(), self.altura.value())
        except ValueError:
            return
        self.linhas.setText(_texto(m["linhas"]))
        self.colunas.setText(_texto(m["colunas"]))
        self.atualizar_previa()

    # ---- células ---------------------------------------------------------------------
    def adicionar(self):
        self._linha_da_tabela(CB.celula(0, 0, "NOVO CAMPO", ""))
        self.tabela.setCurrentCell(self.tabela.rowCount() - 1, 0)

    def remover(self):
        i = self.tabela.currentRow()
        if i >= 0:
            self.tabela.removeRow(i)
            self.atualizar_previa()

    def _celula(self, chave, texto):
        i = self.tabela.currentRow()
        if i < 0:
            QMessageBox.information(self, "Carimbo", "Escolha a célula na tabela.")
            return
        j = [k for k, _r in COLUNAS].index(chave)
        atual = self.tabela.item(i, j)
        self.tabela.setItem(i, j, QTableWidgetItem(texto(atual.text() if atual else "")))

    def escolher_imagem(self):
        caminho, _ = QFileDialog.getOpenFileName(self, "Logotipo", "", "Imagens (*.png *.jpg *.jpeg *.bmp *.svg)")
        if caminho:
            self._celula("imagem", lambda _t: caminho)

    def inserir_vinculo(self):
        marcador = self.vinculos[self.vinculo.currentIndex()][1]
        self._celula("valor", lambda t: (t + " " + marcador).strip())

    # ---- modelos -----------------------------------------------------------------------
    def salvar_como(self):
        try:
            m = self.ler()
        except ValueError as erro:
            return QMessageBox.warning(self, "Carimbo", str(erro).capitalize() + ".")
        nome, ok = QInputDialog.getText(self, "Salvar modelo", "Nome do modelo:", text=f"{m['nome']} (meu)")
        if not (ok and nome.strip()):
            return None
        try:
            m = CB.salvar_modelo({**m, "nome": nome.strip()})
        except ValueError as erro:
            return QMessageBox.warning(self, "Carimbo", str(erro).capitalize() + ".")
        self._modelos = [x for x in self._modelos if x["nome"] != m["nome"]] + [m]
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems([x["nome"] for x in self._modelos])
        self.combo.setCurrentIndex(len(self._modelos) - 1)
        self.combo.blockSignals(False)
        self.carregar(m)
        return m

    def excluir(self):
        try:
            CB.apagar_modelo(self.combo.currentText())
        except ValueError as erro:
            return QMessageBox.warning(self, "Carimbo", str(erro).capitalize() + ".")
        i = self.combo.currentIndex()
        del self._modelos[i]
        self.combo.removeItem(i)
        return None

    # ---- aplicar -----------------------------------------------------------------------
    def aplicar(self):
        try:
            m = self.ler()
        except ValueError as erro:
            return QMessageBox.warning(self, "Carimbo", str(erro).capitalize() + ".")
        aplicar(self.casca, self.comp, m)
        self.accept()
        return m


def aplicar(casca, comp, modelo):
    """Troca o carimbo da prancha pelo do modelo (um passo de desfazer do compositor) e guarda o modelo."""
    info = AM.ler(casca.cena)["info"]
    grupo, comando = CB.comando_aplicar(comp, modelo, info)
    guardados = casca.cena.plugin_data.setdefault(CHAVE, {})
    for velho in CB.do_carimbo(comp):
        guardados.pop(velho, None)
    compositor = getattr(casca.janela, "_composer", None)
    if compositor is not None and compositor.comp is comp:
        compositor.history.execute(comando)
        compositor._rebuild_canvas()
    else:
        comando.do()
    guardados[grupo] = CB.validar(modelo)
    marcar = getattr(casca.janela, "set_dirty", None)
    if marcar:
        marcar()
    return grupo


def modelo_da_prancha(cena, comp):
    """O modelo aplicado nesta prancha (para editar e reaplicar), ou None."""
    guardados = cena.plugin_data.get(CHAVE) or {}
    for grupo in CB.do_carimbo(comp):
        if grupo in guardados:
            return {**guardados[grupo], "nome": f"{guardados[grupo]['nome']} — desta prancha"}
    return None
