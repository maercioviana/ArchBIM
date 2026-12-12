# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela «Orçamento e cronograma»: quantidades do modelo, preços da tabela do usuário e arquivos de saída."""
from __future__ import annotations

import copy
import datetime as dt
import uuid
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from core.history import SetPluginDataCommand

from . import elementos as E
from . import orcamento as O
from .gantt import Painel

CAMPOS = (("local", "Local da obra (cidade/UF)", ""), ("base", "Mês-base da tabela (mm/aaaa)", ""),
          ("projeto", "Data do projeto (dd/mm/aaaa)", ""), ("inicio", "Início da obra (dd/mm/aaaa)", ""),
          ("indice", "Correção de preços (% ao mês, ex.: INCC)", "0"), ("bdi", "BDI (%)", "0"),
          ("equipe", "Pessoas na equipe", "4"))
COLUNAS = ("Etapa", "Serviço", "Un.", "Quantidade", "Código", "Preço unit. (R$)", "Hh por un.", "Total na base (R$)")
EDITAVEIS = (3, 4, 5, 6)


def _decimal(texto):
    return O._numero(texto) or 0.0


class DialogoOrcamento(QDialog):
    def __init__(self, pai, cena, historia, aba=0):
        super().__init__(pai)
        self.cena, self.historia, self.tabela_precos = cena, historia, {}
        self.setWindowTitle("Orçamento e cronograma")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.resize(1280, 700)
        salvo = E.projeto(cena).get("orcamento", {})
        cab = salvo.get("cab", {})
        hoje = dt.date.today()
        padrao = {"base": f"{hoje:%m/%Y}", "projeto": f"{hoje:%d/%m/%Y}", "inicio": f"{hoje:%d/%m/%Y}"}
        caixa = QVBoxLayout(self)
        grade = QGridLayout()
        self.campos = {}
        for i, (chave, rotulo, vazio) in enumerate(CAMPOS):
            w = self.campos[chave] = QLineEdit(str(cab.get(chave, padrao.get(chave, vazio))))
            grade.addWidget(QLabel(rotulo), i // 2, 2 * (i % 2))
            grade.addWidget(w, i // 2, 2 * (i % 2) + 1)
        caixa.addLayout(grade)

        self.tabela = QTableWidget(0, len(COLUNAS))
        self.tabela.setHorizontalHeaderLabels(COLUNAS)
        self.tabela.verticalHeader().hide()
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabela.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.itens = []
        guardados = salvo.get("itens", {})
        for item in O.servicos(cena):
            extra = guardados.get(item["chave"], {})
            self._linha({**item, "hh": O.SERVICOS[item["base"]][2], **extra})
        for item in salvo.get("manuais", []):
            self._linha(dict(item))
        self.tabela.itemChanged.connect(self._mudou)
        janela, pagina = caixa, QWidget()
        caixa = QVBoxLayout(pagina)
        caixa.addWidget(self.tabela)
        caixa.addWidget(QLabel("Quantidades, preços e produtividades podem ser editados. Fundações e instalações não "
                               "estão no modelo: inclua com «Adicionar item». Nenhum preço vem de fábrica."))
        self.total = QLabel()
        caixa.addWidget(self.total)
        botoes = QHBoxLayout()
        for rotulo, fn in (("Importar tabela de preços…", self.importar), ("Escolher preço da linha…", self.escolher),
                           ("Adicionar item…", self.adicionar), ("Remover item", self.remover)):
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            botoes.addWidget(b)
        caixa.addLayout(botoes)
        self.cronograma = Painel(salvo.get("cronograma"))
        self.abas = QTabWidget()
        self.abas.addTab(pagina, "Orçamento")
        self.abas.addTab(self.cronograma, "Cronograma (Gantt)")
        janela.addWidget(self.abas, 1)
        fim = QHBoxLayout()
        fim.addStretch(1)
        for rotulo, fn in (("Gerar arquivos…", self.gerar), ("Salvar e fechar", self.accept)):
            b = QPushButton(rotulo)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=fn: f())
            fim.addWidget(b)
        janela.addLayout(fim)
        self._somar()
        self.accepted.connect(self.salvar)
        self._salvo = copy.deepcopy(self._dados())
        self.abas.currentChanged.connect(self._atualizar_cronograma)
        for chave in ("inicio", "equipe"):
            self.campos[chave].editingFinished.connect(self._atualizar_cronograma)
        self.abas.setCurrentIndex(aba)

    def showEvent(self, e):
        super().showEvent(e)
        self._atualizar_cronograma()

    def _atualizar_cronograma(self, *_):
        """O cronograma acompanha o início, a equipe, as quantidades e a produtividade."""
        if self.abas.currentWidget() is not self.cronograma:
            return
        try:
            cab = self.cabecalho()
            if cab["equipe"] < 1:
                raise ValueError("a equipe precisa ter pelo menos 1 pessoa")
        except ValueError as erro:
            self.cronograma.limpar(erro)
            return
        self.cronograma.mostrar(self.itens, O.data(cab["inicio"]), cab["equipe"])

    def reject(self):
        if self._dados() != self._salvo:
            r = QMessageBox.question(self, "ArchBIM", "Guardar no projeto as mudanças do orçamento e do cronograma?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
            if r == QMessageBox.Cancel:
                return
            if r == QMessageBox.Save:
                self.accept()
                return
        super().reject()

    # ---- tabela ------------------------------------------------------------------------------------------
    def _linha(self, item):
        self.itens.append(item)
        i = self.tabela.rowCount()
        self.tabela.blockSignals(True)
        self.tabela.insertRow(i)
        textos = (item["etapa"], item["servico"], item["un"], f"{item['qtd']:.2f}", item.get("codigo", ""),
                  f"{item.get('preco', 0.0):.2f}", f"{item.get('hh', 0.0):g}", "")
        for j, texto in enumerate(textos):
            celula = QTableWidgetItem(str(texto).replace(".", ",") if j in (3, 5, 6) else str(texto))
            if j not in EDITAVEIS:
                celula.setFlags(celula.flags() & ~Qt.ItemIsEditable)
            self.tabela.setItem(i, j, celula)
        self.tabela.blockSignals(False)
        self._total_da_linha(i)

    def _total_da_linha(self, i):
        item = self.itens[i]
        self.tabela.blockSignals(True)
        self.tabela.item(i, 7).setText(f"{item['qtd'] * item.get('preco', 0.0):.2f}".replace(".", ","))
        self.tabela.blockSignals(False)

    def _somar(self):
        soma = sum(i["qtd"] * i.get("preco", 0.0) for i in self.itens)
        sem = sum(1 for i in self.itens if not i.get("preco"))
        self.total.setText(f"<b>Total na base, sem BDI: R$ {O._br(soma)}</b> · {sem} item(ns) sem preço")

    def _mudou(self, celula):
        i, j = celula.row(), celula.column()
        item, texto = self.itens[i], celula.text().strip()
        if j == 4:
            item["codigo"] = texto
            if texto in self.tabela_precos:
                item["preco"] = self.tabela_precos[texto][2]
                self._escrever(i, 5, f"{item['preco']:.2f}")
        elif j == 5:
            item["preco"] = _decimal(texto)
        elif j == 6:
            item["hh"] = _decimal(texto)
        elif j == 3:
            item["qtd"] = _decimal(texto)
            item["qtd_manual"] = True
        self._total_da_linha(i)
        self._somar()

    def _escrever(self, i, j, texto):
        self.tabela.blockSignals(True)
        self.tabela.item(i, j).setText(texto.replace(".", ",") if j != 4 else texto)
        self.tabela.blockSignals(False)

    # ---- ações -------------------------------------------------------------------------------------------
    def cabecalho(self):
        cab = {k: w.text().strip() for k, w in self.campos.items()}
        for chave in ("indice", "bdi"):
            cab[chave] = _decimal(cab[chave])
        cab["equipe"] = int(_decimal(cab["equipe"]))
        for chave in ("base", "projeto", "inicio"):
            O.data(cab[chave])
        return cab

    def importar(self):
        caminho, _ = QFileDialog.getOpenFileName(self, "Tabela de preços (SINAPI ou própria)", "",
                                                 "Planilhas (*.xlsx *.csv *.txt)")
        if caminho:
            self.usar_tabela(caminho)

    def usar_tabela(self, caminho):
        uf = self.campos["local"].text().strip()[-2:].upper()
        try:
            self.tabela_precos = O.ler_precos(caminho, uf)
        except (ValueError, OSError) as erro:
            QMessageBox.warning(self, "ArchBIM", str(erro))
            return
        feitos = 0
        for i, item in enumerate(self.itens):
            achado = self.tabela_precos.get(str(item.get("codigo", "")))
            if achado:
                item["preco"] = achado[2]
                self._escrever(i, 5, f"{achado[2]:.2f}")
                self._total_da_linha(i)
                feitos += 1
        self._somar()
        QMessageBox.information(self, "ArchBIM", f"{len(self.tabela_precos)} preços lidos; {feitos} itens atualizados pelo "
                                "código. Para os demais, selecione a linha e use «Escolher preço da linha».")

    def escolher(self):
        i = self.tabela.currentRow()
        if i < 0 or not self.tabela_precos:
            QMessageBox.information(self, "ArchBIM", "Importe a tabela de preços e selecione uma linha.")
            return
        item = self.itens[i]
        sugestao = O.SERVICOS.get(item.get("base"), (None, None, None, item["servico"]))[3]
        palavras, ok = QInputDialog.getText(self, "Procurar na tabela", "Palavras da descrição:", text=sugestao)
        if not ok:
            return
        codigos = O.procurar(self.tabela_precos, palavras)
        if not codigos:
            QMessageBox.information(self, "ArchBIM", "Nada encontrado; tente menos palavras.")
            return
        opcoes = [f"{c} | {self.tabela_precos[c][0]} | {self.tabela_precos[c][1]} | R$ {O._br(self.tabela_precos[c][2])}"
                  for c in codigos]
        escolha, ok = QInputDialog.getItem(self, f"Preço de «{item['servico']}» ({item['un']})",
                                           "Confira a unidade e o serviço:", opcoes, 0, False)
        if ok:
            self._escrever(i, 4, codigos[opcoes.index(escolha)])
            self._mudou(self.tabela.item(i, 4))

    def adicionar(self):
        etapa, ok = QInputDialog.getItem(self, "Adicionar item", "Etapa:", list(O.ETAPAS), 1, False)
        if not ok:
            return
        nome, ok = QInputDialog.getText(self, "Adicionar item", "Descrição do serviço:")
        if not ok or not nome.strip():
            return
        un, ok = QInputDialog.getText(self, "Adicionar item", "Unidade:", text="un")
        if not ok:
            return
        qtd, ok = QInputDialog.getDouble(self, "Adicionar item", "Quantidade:", 1.0, 0.0, 1e9, 2)
        if not ok:
            return
        self._linha({"chave": f"manual {uuid.uuid4().hex[:8]} {nome.strip()}", "manual": True, "etapa": etapa,
                     "servico": nome.strip(), "un": un.strip(), "qtd": qtd, "hh": 1.0})
        self._somar()

    def remover(self):
        i = self.tabela.currentRow()
        if i < 0 or not self.itens[i].get("manual"):
            QMessageBox.information(self, "ArchBIM", "Selecione um item que você adicionou. Os outros vêm do modelo: "
                                    "apague o elemento no projeto, ou deixe a quantidade em zero.")
            return
        self.cronograma.ajustes.pop(self.itens.pop(i)["chave"], None)
        self.tabela.removeRow(i)
        self._somar()

    def salvar(self):
        """Guarda no projeto o que o usuário digitou (preços, códigos, produtividades, itens a mais, cronograma)."""
        d = E.projeto(self.cena)
        self._salvo = copy.deepcopy(self._dados())
        d["orcamento"] = copy.deepcopy(self._salvo)
        E._executar(self.historia, SetPluginDataCommand(E.CHAVE, d))

    def _dados(self):
        extras = lambda i: {k: i[k] for k in ("codigo", "preco", "hh") if k in i}  # noqa: E731
        return {
            "cab": {k: w.text().strip() for k, w in self.campos.items()},
            "itens": {i["chave"]: {**extras(i), **({"qtd": i["qtd"]} if i.get("qtd_manual") else {}),
                                   **({"qtd_manual": True} if i.get("qtd_manual") else {})}
                      for i in self.itens if not i.get("manual")},
            "manuais": [i for i in self.itens if i.get("manual")],
            "cronograma": self.cronograma.ajustes}

    def gerar(self, pasta=None):
        try:
            cab = self.cabecalho()
            if not pasta:
                pasta = QFileDialog.getExistingDirectory(self, "Pasta para os arquivos")
            if not pasta:
                return None
            arquivos = O.gerar(pasta, cab, self.itens, O.insumos(self.cena, self.itens),
                                ajustes=self.cronograma.ajustes)
        except (ValueError, OSError) as erro:
            QMessageBox.warning(self, "ArchBIM", str(erro))
            return None
        self.salvar()
        QMessageBox.information(self, "ArchBIM", "Arquivos gerados em " + str(Path(pasta)) + ":\n"
                                + "\n".join(a.name for a in arquivos))
        return arquivos
