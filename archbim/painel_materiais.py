# SPDX-License-Identifier: GPL-3.0-or-later
"""Painel «Materiais»: a biblioteca, o espaço onde cada material é editado e a aplicação nos elementos."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea,
                               QSplitter, QVBoxLayout, QWidget)

from . import acabamentos as AC
from . import elementos as E
from .formulario import _escolher_cor, _simples, campo_de_busca

_amostras = {}


def amostra(ficha):
    """O quadradinho do material: a textura ou a cor."""
    t = ficha.get("textura")
    chave = (ficha["cor"], t and t["arquivo"])
    if chave not in _amostras:
        m = QPixmap(28, 28)
        m.fill(QColor(ficha["cor"]))
        if t:
            arquivo = Path(t["arquivo"])
            img = QPixmap(str(arquivo if arquivo.is_absolute() else AC._TEXTURAS / arquivo))
            if not img.isNull():
                m = img.scaled(28, 28, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).copy(0, 0, 28, 28)
        _amostras[chave] = QIcon(m)
    return _amostras[chave]


class PainelMateriais(QWidget):
    def __init__(self, casca):
        super().__init__(objectName="info")
        self.casca, self.nome, self._visto = casca, None, None
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        self.busca = campo_de_busca(lambda _t: self._filtrar())
        self.busca.setPlaceholderText("Procurar material…")
        v.addWidget(self.busca)
        divisao = QSplitter(Qt.Vertical)
        v.addWidget(divisao, 1)
        self.lista = QListWidget()
        self.lista.setIconSize(QSize(28, 28))
        self.lista.currentItemChanged.connect(lambda i, _a: self._mostrar(i.data(Qt.UserRole)) if i else None)
        self.lista.itemDoubleClicked.connect(lambda _i: self.aplicar())
        divisao.addWidget(self.lista)
        pagina = QWidget(objectName="info")
        f = QFormLayout(pagina)
        f.setContentsMargins(4, 4, 4, 4)
        f.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.campo_nome = QLineEdit()
        self.classe = QComboBox()
        self.classe.addItems(AC.CLASSES)
        self.cor = QLineEdit()
        self.cor.setMaxLength(7)
        escolher = QPushButton("Cor…")
        escolher.clicked.connect(lambda _=False: _escolher_cor(self.cor))
        self.textura = QLineEdit(readOnly=True, placeholderText="sem textura")
        abrir, tirar = QPushButton("Textura…"), QPushButton("Tirar")
        abrir.clicked.connect(lambda _=False: self._escolher_textura())
        tirar.clicked.connect(lambda _=False: self.textura.clear())
        self.sw, self.sh = self._numero(0.01, 50, 1.0), self._numero(0.01, 50, 1.0)
        self.opacidade = self._numero(0, 100, 100, 0, " %")
        self.condutividade = self._numero(0, 500, 0, 3)
        self.densidade = self._numero(0, 30000, 0, 0)
        self.carbono = self._numero(0, 100000, 0, 1)
        self.descricao = QLineEdit()
        f.addRow("Nome:", self.campo_nome)
        f.addRow("Classe:", self.classe)
        f.addRow("Cor:", self._linha(self.cor, escolher))
        f.addRow("Textura:", self._linha(self.textura, abrir, tirar))
        f.addRow("Tamanho da imagem (m):", self._linha(self.sw, QLabel("x"), self.sh))
        f.addRow("Opacidade:", self.opacidade)
        f.addRow("Condutividade (W/m·K):", self.condutividade)
        f.addRow("Densidade (kg/m³):", self.densidade)
        f.addRow("Carbono (kg CO₂e/m³):", self.carbono)
        f.addRow("Descrição:", self.descricao)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(pagina)
        divisao.addWidget(rolagem)
        self.botoes = {}
        g = QGridLayout()
        for i, (texto, dica, fn) in enumerate((
                ("Novo", "Começa um material novo a partir do que está nos campos", self.novo),
                ("Gravar", "Grava no projeto e muda todos os elementos que usam o material", self.gravar),
                ("Pôr na biblioteca", "Guarda na sua biblioteca, para os outros projetos", self.na_biblioteca),
                ("Excluir", "Tira da sua biblioteca e do projeto, se nada o usa", self.excluir))):
            b = self.botoes[texto] = QPushButton(texto)
            b.setToolTip(dica)
            b.clicked.connect(lambda _=False, a=fn: self._tentar(a))
            g.addWidget(b, i // 2, i % 2)
        v.addLayout(g)
        self.parte = QComboBox()
        self.parte.setToolTip("A parte dos elementos selecionados que recebe o material")
        por, tira = QPushButton("Aplicar à seleção"), QPushButton("Retirar")
        por.clicked.connect(lambda _=False: QTimer.singleShot(0, self.aplicar))
        tira.clicked.connect(lambda _=False: QTimer.singleShot(0, lambda: self.aplicar(retirar=True)))
        self.botoes.update(aplicar=por, retirar=tira)
        v.addWidget(self._linha(QLabel("Em:"), self.parte))
        v.addWidget(self._linha(por, tira))

    @staticmethod
    def _numero(minimo, maximo, valor, casas=2, sufixo=""):
        w = QDoubleSpinBox()
        w.setDecimals(casas)
        w.setRange(minimo, maximo)
        w.setValue(valor)
        w.setSuffix(sufixo)
        return w

    @staticmethod
    def _linha(*widgets):
        w = QWidget(objectName="info")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        for x in widgets:
            h.addWidget(x, 1 if isinstance(x, (QLineEdit, QComboBox, QDoubleSpinBox)) else 0)
        return w

    def _tentar(self, fn):
        try:
            fn()
        except (ValueError, OSError) as erro:
            self.casca._avisar(str(erro))

    # ---- lista ----------------------------------------------------------------
    def atualizar(self):
        """A cada batida da casca: refaz a lista e as partes só quando mudam."""
        if not self.isVisible():
            return
        cena = self.casca.cena
        tipos = {E.dados(g)["tipo"] for g in cena.selection if E.dados(g)}
        estado = (id(cena), tuple((n, m.color, repr(m.texture), m.opacity) for n, m in sorted(cena.materials.items())),
                  tuple(sorted(AC.meus())), frozenset(tipos))
        if estado == self._visto:
            return
        mudou_lista = self._visto is None or estado[:3] != self._visto[:3]
        self._visto = estado
        antes = self.parte.currentData()
        self.parte.clear()
        partes = [p for p in AC.NOMES_PARTE if any(p in AC.PARTES.get(t, ()) for t in tipos)]
        for p in partes:
            self.parte.addItem(AC.NOMES_PARTE[p], p)
        self.parte.setCurrentIndex(max(self.parte.findData(antes), 0))
        for b in ("aplicar", "retirar"):
            self.botoes[b].setEnabled(bool(partes))
        if mudou_lista:
            self._encher()

    def _encher(self):
        cena, atual = self.casca.cena, self.nome
        self.lista.blockSignals(True)
        self.lista.clear()
        for nome in AC.nomes(cena.materials):
            ficha = AC.ficha(cena, nome)
            item = QListWidgetItem(amostra(ficha), nome)
            item.setData(Qt.UserRole, nome)
            fonte = item.font()
            fonte.setBold(nome in cena.materials)
            item.setFont(fonte)
            item.setToolTip(f"{ficha['classe']}: " + ("usado neste projeto" if nome in cena.materials else "da biblioteca"))
            self.lista.addItem(item)
        self.lista.blockSignals(False)
        self._filtrar()
        self.escolher(atual if atual and AC.ficha(cena, atual) else self.lista.item(0).data(Qt.UserRole))

    def _filtrar(self):
        palavras = _simples(self.busca.text()).split()
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            texto = _simples(item.text() + " " + item.toolTip())
            item.setHidden(not all(p in texto for p in palavras))

    def escolher(self, nome):
        for i in range(self.lista.count()):
            if self.lista.item(i).data(Qt.UserRole) == nome:
                self.lista.setCurrentRow(i)
        self._mostrar(nome)

    # ---- ficha ----------------------------------------------------------------
    def _mostrar(self, nome):
        ficha = AC.ficha(self.casca.cena, nome)
        if ficha is None:
            return
        self.nome = nome
        self.campo_nome.setText(nome)
        self.classe.setCurrentText(ficha["classe"])
        self.cor.setText(ficha["cor"])
        t = ficha.get("textura") or {}
        self.textura.setText(t.get("arquivo", ""))
        self.sw.setValue(t.get("sw", 1.0))
        self.sh.setValue(t.get("sh", 1.0))
        self.opacidade.setValue(100 * (1.0 if ficha.get("opacidade") is None else ficha["opacidade"]))
        for chave in ("condutividade", "densidade", "carbono"):
            getattr(self, chave).setValue(ficha[chave])
        self.descricao.setText(ficha["descricao"])
        self.botoes["Excluir"].setEnabled(nome in self.casca.cena.materials or nome in AC.meus())

    def ficha(self):
        cor = QColor(self.cor.text())
        if not cor.isValid():
            raise ValueError("a cor precisa ser como #c8c8c8")
        arquivo = self.textura.text()
        return {"cor": cor.name(), "opacidade": None if self.opacidade.value() >= 100 else self.opacidade.value() / 100,
                "textura": {"arquivo": arquivo, "sw": self.sw.value(), "sh": self.sh.value()} if arquivo else None,
                "classe": self.classe.currentText(), "condutividade": self.condutividade.value(),
                "densidade": self.densidade.value(), "carbono": self.carbono.value(),
                "descricao": self.descricao.text().strip()}

    def _escolher_textura(self):
        caminho, _ = QFileDialog.getOpenFileName(self, "Textura do material", str(AC._TEXTURAS),
                                                 "Imagens (*.png *.jpg *.jpeg *.bmp)")
        if caminho:
            self.textura.setText(caminho)

    # ---- ações ----------------------------------------------------------------
    def novo(self):
        cena, base, n = self.casca.cena, "Material novo", 2
        nome = base
        while AC.ficha(cena, nome):
            nome, n = f"{base} {n}", n + 1
        AC.salvar(cena, self.casca.historia, nome, self.ficha())
        self._depois(nome)
        self.campo_nome.setFocus()
        self.campo_nome.selectAll()

    def gravar(self):
        c = self.casca
        nome = self.campo_nome.text().strip()
        AC.salvar(c.cena, c.historia, nome, self.ficha(), self.nome if self.nome in c.cena.materials else
                  nome if nome in c.cena.materials else None)
        self._depois(nome)

    def na_biblioteca(self):
        nome = self.campo_nome.text().strip()
        if not nome:
            raise ValueError("dê um nome ao material")
        AC.guardar_na_biblioteca(nome, self.ficha())
        self._depois(nome)
        self.casca.janela.viewport.flash_status(f"«{nome}» está na sua biblioteca de materiais", 4000)

    def excluir(self):
        cena, nome = self.casca.cena, self.nome
        no_projeto = nome in cena.materials
        if no_projeto and (AC.usos(cena, nome) or any(r["mat"] == nome for _g, d in E.todos(cena) for r in AC.receitas(d))):
            raise ValueError(f"«{nome}» está em uso no projeto; troque o material dos elementos antes de excluir")
        if QMessageBox.question(self, "Excluir material", f"Excluir «{nome}»?") != QMessageBox.Yes:
            return
        if no_projeto:
            E._executar(self.casca.historia, AC.Tirar(nome))
        if nome in AC.meus():
            AC.excluir_da_biblioteca(nome)
        self.nome = None
        self._depois(None)

    def _depois(self, nome):
        self.nome, self._visto = nome, None
        self.casca._visto = None
        self.casca.janela.viewport.update()
        self.casca.atualizar()

    def aplicar(self, retirar=False):
        c, parte = self.casca, self.parte.currentData()
        alvos = [g for g in c.cena.selection if E.dados(g) and parte in AC.PARTES.get(E.dados(g)["tipo"], ())]
        if not alvos or not (self.nome or retirar):
            c.janela.viewport.flash_status("Selecione os elementos que vão receber o material", 5000)
            return
        c.selecionados = alvos
        c._editar_selecionados({"mat_" + parte: "" if retirar else self.nome})
