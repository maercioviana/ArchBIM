# SPDX-License-Identifier: GPL-3.0-or-later
"""Informações do projeto em grupos: campos do programa e campos próprios, com busca e arrastar para reordenar."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import carimbo as CB

FIXOS = {"nome": "Projeto", "cliente": "Cliente", "endereco": "Endereço", "autor": "Autor", "numero": "Número do projeto",
         "revisao": "Revisão"}
CHAVE = Qt.UserRole
_RESERVADOS = {m.strip("{}") for _r, m in CB.VINCULOS} | set(FIXOS)


def nome_livre(nome, usados):
    """Confere o nome de um campo próprio: vira o vínculo {nome} do carimbo."""
    nome = nome.strip()
    if not nome or "{" in nome or "}" in nome:
        raise ValueError("escreva o nome do campo, sem chaves")
    if nome.casefold() in {u.casefold() for u in usados} | _RESERVADOS:
        raise ValueError(f"já existe um campo «{nome}»")
    return nome


class InfoDoProjeto(QWidget):
    def __init__(self, info, grupos):
        super().__init__()
        v = QVBoxLayout(self)
        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Procurar campo ou valor…")
        self.busca.setClearButtonEnabled(True)
        self.busca.textChanged.connect(self.filtrar)
        v.addWidget(self.busca)
        self.arvore = a = QTreeWidget()
        a.setHeaderLabels(("Campo", "Valor"))
        a.setColumnWidth(0, 200)
        a.setSelectionMode(QAbstractItemView.ExtendedSelection)
        a.setDragDropMode(QAbstractItemView.InternalMove)
        a.setEditTriggers(QAbstractItemView.NoEditTriggers)
        a.invisibleRootItem().setFlags(Qt.ItemIsEnabled)    # campo não fica solto fora dos grupos
        a.itemDoubleClicked.connect(self._editar)
        a.itemActivated.connect(self._editar)
        a.itemChanged.connect(self._conferir)
        v.addWidget(a, 1)
        postos = set()
        for nome, chaves in grupos:
            g = self._grupo(nome)
            for c in chaves:
                if (c in FIXOS or c in info) and c not in postos:
                    postos.add(c)
                    self._campo(g, c, info.get(c, ""))
        faltam = [c for c in (*FIXOS, *info) if c not in postos]
        if faltam:                                          # projeto antigo, ou campo que ficou sem grupo
            g = self.arvore.topLevelItem(0) or self._grupo("Projeto")
            for c in dict.fromkeys(faltam):
                self._campo(g, c, info.get(c, ""))
        self.aviso = QLabel("Dois cliques editam. Arraste para mudar a ordem ou o grupo. Os campos com • são seus "
                            "e entram no carimbo como {nome do campo}.")
        self.aviso.setWordWrap(True)
        v.addWidget(self.aviso)
        h = QHBoxLayout()
        for rotulo, fn in (("+ Grupo", self.novo_grupo), ("+ Campo", self.novo_campo), ("Excluir", self.excluir),
                           ("Grupo ↑", lambda: self.mover(-1)), ("Grupo ↓", lambda: self.mover(1))):
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            h.addWidget(b)
        v.addLayout(h)

    # ---- itens -----------------------------------------------------------------
    def _grupo(self, nome):
        g = QTreeWidgetItem([nome, ""])
        g.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDropEnabled | Qt.ItemIsEditable)
        f = g.font(0)
        f.setBold(True)
        g.setFont(0, f)
        self.arvore.addTopLevelItem(g)
        g.setExpanded(True)
        return g

    def _campo(self, grupo, chave, valor):
        i = QTreeWidgetItem([FIXOS.get(chave) or "• " + chave, valor])
        i.setData(0, CHAVE, chave)
        i.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsEditable)
        grupo.addChild(i)
        return i

    def _todos(self):
        a = self.arvore
        return [(a.topLevelItem(n), [a.topLevelItem(n).child(k) for k in range(a.topLevelItem(n).childCount())])
                for n in range(a.topLevelItemCount())]

    def _editar(self, item, coluna):
        chave = item.data(0, CHAVE)
        if chave is None:
            coluna = 0
        elif chave in FIXOS:
            coluna = 1
        self.arvore.editItem(item, coluna)

    def _conferir(self, item, coluna):
        """Campo próprio renomeado: guarda o nome novo, ou volta o antigo se ele não servir."""
        chave = item.data(0, CHAVE)
        if coluna or chave is None or chave in FIXOS or item.text(0) == "• " + chave:
            return
        outros = [c.data(0, CHAVE) for _g, cs in self._todos() for c in cs if c is not item]
        try:
            chave = nome_livre(item.text(0).lstrip("• "), outros)
        except ValueError as erro:
            self.aviso.setText(str(erro)[:1].upper() + str(erro)[1:] + ".")
        item.setData(0, CHAVE, chave)
        item.setText(0, "• " + chave)

    def _nome(self, base, usados):
        n = 1
        while f"{base} {n}".casefold() in {u.casefold() for u in usados}:
            n += 1
        return f"{base} {n}"

    def novo_grupo(self):
        g = self._grupo(self._nome("Grupo", [g.text(0) for g, _c in self._todos()]))
        self.arvore.setCurrentItem(g)
        self.arvore.editItem(g, 0)
        return g

    def novo_campo(self):
        atual = self.arvore.currentItem() or self.arvore.topLevelItem(0) or self._grupo("Projeto")
        i = self._campo(atual.parent() or atual, self._nome("Campo", [c.data(0, CHAVE) for _g, cs in self._todos() for c in cs]), "")
        self.arvore.setCurrentItem(i)
        self.arvore.editItem(i, 0)
        return i

    def excluir(self):
        """Campos próprios e grupos vazios de campos do programa; os do programa não se apagam."""
        for i in self.arvore.selectedItems():
            fixo = i.data(0, CHAVE) in FIXOS or any(i.child(k).data(0, CHAVE) in FIXOS for k in range(i.childCount()))
            if fixo:
                self.aviso.setText("Os campos do programa não podem ser excluídos: mude-os de grupo antes de excluir o grupo.")
            elif i.parent() is not None:
                i.parent().removeChild(i)
            elif i.data(0, CHAVE) is None and self.arvore.indexOfTopLevelItem(i) >= 0:
                self.arvore.takeTopLevelItem(self.arvore.indexOfTopLevelItem(i))

    def mover(self, passo):
        g = self.arvore.currentItem()
        if g is None:
            return
        g = g.parent() or g
        n = self.arvore.indexOfTopLevelItem(g)
        if 0 <= n + passo < self.arvore.topLevelItemCount():
            aberto = g.isExpanded()
            self.arvore.insertTopLevelItem(n + passo, self.arvore.takeTopLevelItem(n))
            g.setExpanded(aberto)
            self.arvore.setCurrentItem(g)

    def filtrar(self, texto):
        t = texto.strip().casefold()
        for g, campos in self._todos():
            no_grupo = t in g.text(0).casefold()
            for c in campos:
                c.setHidden(bool(t) and not no_grupo and t not in c.text(0).casefold() and t not in c.text(1).casefold())
            g.setHidden(bool(t) and not no_grupo and all(c.isHidden() for c in campos))
            if t:
                g.setExpanded(True)

    def ler(self):
        """(info, grupos) para gravar nas preferências."""
        todos = self._todos()
        return ({c.data(0, CHAVE): c.text(1) for _g, cs in todos for c in cs},
                [[g.text(0), [c.data(0, CHAVE) for c in cs]] for g, cs in todos])
