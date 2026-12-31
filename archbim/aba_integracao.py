# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba e menu «Integração»: vincular, importar, carregar da biblioteca e trocar com os programas parceiros."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import bibliotecas, elementos as E, integracao as IT, vinculos as V

FILTRO_CAD = "Desenhos do AutoCAD (*.dwg *.dxf)"
FILTRO_IFC = "Modelo BIM (*.ifc)"
IMPORTAR_3D = ("SKP (.skp)", "Documento IngeTrazo como componente (.igz)", "COLLADA (.dae)", "glTF/GLB (.glb)",
               "Wavefront OBJ (.obj)", "Malha STL (*.stl)")
IMPORTAR_TERRENO = ("Pontos de levantamento CSV (UTM)", "Georreferenciamento (KML / GeoJSON)", "Ortomosaico (GeoTIFF)",
                    "Malha fotogramétrica (WebODM)", "Nuvem de pontos (LAS / PLY / XYZ)")
FILTRO_3D = "Modelos 3D (*.skp *.igz *.dae *.glb *.obj *.stl)"


def _projeto(c):
    return getattr(c.janela, "_current_path", None)


def _nivel(c):
    """A cota do piso do pavimento ativo."""
    return E.pavimento(c.cena)["cota"]


def _tentar(c, o_que, fn):
    """Roda ``fn`` com a ampulheta; o erro vira aviso e devolve None."""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        c.janela.viewport.end_group_edit()
        return fn()
    except Exception as erro:  # noqa: BLE001 - arquivo de terceiros: mostrar, não derrubar
        falha = str(erro)
    finally:
        QApplication.restoreOverrideCursor()
    c._avisar(f"Não foi possível {o_que}: {falha}")
    return None


def _escala(c, caminho):
    """Metros por unidade do arquivo; None se a pessoa cancelar."""
    ext = caminho.suffix.lower()
    if ext in (".obj", ".stl"):
        return c.janela._obj_unit(caminho)
    if ext in V.CAD:
        sugerida = _tentar(c, f"ler {caminho.name}", lambda: bibliotecas.unidade_do_cad(caminho))
        if sugerida is None:
            return None
        opcoes = c.janela._dxf_options(caminho, sugerida or None)
        return None if opcoes is None else opcoes[0]
    return 1.0


def vincular(c, filtro, caminho=None, escala=None):
    if caminho is None:
        caminho, _ = QFileDialog.getOpenFileName(c.janela, "Vincular arquivo", "", f"{filtro};;Todos os arquivos (*)")
        if not caminho:
            return None
    caminho = Path(caminho)
    if caminho.suffix.lower() not in V.MODELOS + V.CAD:
        c._avisar(f"O ArchBIM não vincula arquivos {caminho.suffix or 'sem extensão'}.\n\n" + bibliotecas.SEM_LEITURA)
        return None
    escala = escala or _escala(c, caminho)
    if escala is None:
        return None
    z = _nivel(c) if caminho.suffix.lower() in V.CAD else 0.0       # desenho: no piso em que se trabalha; modelo: na origem
    g = _tentar(c, f"vincular {caminho.name}", lambda: V.vincular(c.cena, c.historia, caminho, escala, z, _projeto(c)))
    if g is not None:
        c._enquadrar()
        c.janela.viewport.flash_status(f"{g.name} vinculado, origem com origem. Use Mover para ajustar a posição; "
                                       "Gerenciar vínculos recarrega quando o arquivo mudar", 9000)
    return g


def conferir(c) -> int:
    """Quantos vínculos mudaram ou sumiram (aviso ao abrir o projeto)."""
    estados = [V.estado(d, _projeto(c)) for _g, d in V.todos(c.cena)]
    mudados, sumidos = estados.count(V.MUDOU), estados.count(V.SUMIU)
    if mudados or sumidos:
        c.janela.viewport.flash_status(
            " e ".join(t for t, n in ((f"{mudados} vínculo(s) mudaram", mudados), (f"{sumidos} não foram encontrados", sumidos)) if n)
            + ": veja Integração > Gerenciar vínculos", 10000)
    return mudados + sumidos


class Gerenciar(QDialog):
    COLUNAS = ("Arquivo", "Situação", "Visível", "Pasta")

    def __init__(self, c):
        super().__init__(c.janela)
        self.c = c
        self.setWindowTitle("Gerenciar vínculos")
        self.resize(820, 360)
        caixa = QVBoxLayout(self)
        self.tabela = QTableWidget(0, len(self.COLUNAS))
        self.tabela.setHorizontalHeaderLabels(self.COLUNAS)
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabela.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        caixa.addWidget(self.tabela)
        linha = QHBoxLayout()
        self.botoes = {}
        for nome, fn in (("Recarregar", self.recarregar), ("Recarregar de…", self.recarregar_de),
                         ("Mostrar ou ocultar", self.alternar), ("Incorporar ao projeto", self.incorporar), ("Remover", self.remover)):
            b = self.botoes[nome] = QPushButton(nome, autoDefault=False)
            b.clicked.connect(lambda _=False, f=fn: f())
            linha.addWidget(b)
        caixa.addLayout(linha)
        caixa.addWidget(QLabel("O conteúdo do vínculo fica gravado no projeto. Recarregar traz a versão nova do arquivo "
                               "e mantém a posição. Tudo aqui pode ser desfeito com Ctrl+Z.", wordWrap=True))
        fechar = QDialogButtonBox(QDialogButtonBox.Close)
        fechar.rejected.connect(self.reject)
        caixa.addWidget(fechar)
        self.tabela.itemSelectionChanged.connect(self._ativar)
        self.encher()

    def encher(self):
        marcadas = {i.row() for i in self.tabela.selectedIndexes()} or {0}
        self.lista = V.todos(self.c.cena)
        self.tabela.setRowCount(len(self.lista))
        for i, (g, d) in enumerate(self.lista):
            for j, texto in enumerate((g.name, V.estado(d, _projeto(self.c)), "não" if g.hidden else "sim", str(Path(d["caminho"]).parent))):
                self.tabela.setItem(i, j, QTableWidgetItem(texto))
        self.tabela.resizeColumnsToContents()
        self.tabela.clearSelection()
        self.tabela.setSelectionMode(QAbstractItemView.MultiSelection)
        for i in marcadas:
            if i < len(self.lista):
                self.tabela.selectRow(i)
        self.tabela.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._ativar()
        self.c.janela.viewport.update()

    def _ativar(self):
        n = len(self.escolhidos())
        for nome, b in self.botoes.items():
            b.setEnabled(n == 1 if nome == "Recarregar de…" else n > 0)

    def escolhidos(self):
        return [self.lista[i][0] for i in sorted({x.row() for x in self.tabela.selectedIndexes()}) if i < len(self.lista)]

    def _cada(self, o_que, fn):
        for g in self.escolhidos():
            _tentar(self.c, f"{o_que} {g.name}", lambda: fn(g))
        self.encher()

    def recarregar(self):
        self._cada("recarregar", lambda g: V.recarregar(self.c.cena, self.c.historia, g, projeto=_projeto(self.c)))

    def recarregar_de(self, caminho=None):
        if caminho is None:
            caminho, _ = QFileDialog.getOpenFileName(self, "Recarregar de", str(Path(V.info(self.escolhidos()[0])["caminho"]).parent),
                                                     f"{FILTRO_CAD};;{FILTRO_IFC};;{FILTRO_3D}")
        if caminho:
            self._cada("recarregar", lambda g: V.recarregar(self.c.cena, self.c.historia, g, caminho, _projeto(self.c)))

    def alternar(self):
        self._cada("mudar", lambda g: V.mostrar(self.c.cena, self.c.historia, g, g.hidden))

    def incorporar(self):
        self._cada("incorporar", lambda g: V.incorporar(self.c.cena, self.c.historia, g))

    def remover(self):
        self._cada("remover", lambda g: V.remover(self.c.cena, self.c.historia, g))


def gerenciar(c):
    if not V.todos(c.cena):
        c._avisar("O projeto não tem arquivos vinculados. Use «Vincular CAD», «Vincular IFC» ou «Vincular modelo 3D».")
        return None
    d = Gerenciar(c)
    d.exec()
    return d


def importar_pdf(c):
    caminho, _ = QFileDialog.getOpenFileName(c.janela, "Importar PDF", "", "PDF (*.pdf)")
    if not caminho:
        return None
    folhas = _tentar(c, f"ler {Path(caminho).name}", lambda: V.paginas_do_pdf(caminho))
    if not folhas:
        return None
    d = QDialog(c.janela)
    d.setWindowTitle(f"Importar {Path(caminho).name}")
    form = QFormLayout(d)
    pagina = QSpinBox(minimum=1, maximum=len(folhas))
    tamanho = QLabel()

    def mostrar(n):
        tamanho.setText(f"{folhas[n - 1][0]:.0f} x {folhas[n - 1][1]:.0f} mm")
    pagina.valueChanged.connect(mostrar)
    mostrar(1)
    escala = QComboBox(editable=True)
    escala.addItems([f"1:{n}" for n in (20, 25, 50, 75, 100, 125, 200, 250, 500, 1000)])
    escala.setCurrentText("1:50")
    form.addRow("Página", pagina)
    form.addRow("Folha", tamanho)
    form.addRow("Escala do desenho", escala)
    form.addRow(QLabel("A página entra como imagem, no tamanho real, no piso do pavimento ativo, para desenhar por cima.", wordWrap=True))
    botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    botoes.accepted.connect(d.accept)
    botoes.rejected.connect(d.reject)
    form.addRow(botoes)
    if not d.exec():
        return None

    def inserir():
        from .navegador_pranchas import escala as ler_escala
        n = ler_escala(escala.currentText())
        if not n:
            raise ValueError("a escala precisa ser como 1:50")
        return V.pdf(c.cena, c.historia, caminho, pagina.value() - 1, n, _nivel(c))
    img = _tentar(c, f"importar {Path(caminho).name}", inserir)
    if img is not None:
        c._enquadrar()
        c.janela.viewport.flash_status("PDF no lugar, em tamanho real, na camada Images", 6000)
    return img


def carregar(c):
    """Um arquivo como componente, preso ao cursor."""
    tipos = " ".join("*" + e for e in bibliotecas.EXTENSOES)
    caminho, _ = QFileDialog.getOpenFileName(c.janela, "Carregar componente", "", f"Componentes ({tipos})")
    return c.inserir_arquivo(Path(caminho)) if caminho else None


def importar_gsm(c):
    caminho, _ = QFileDialog.getOpenFileName(c.janela, "Importar objeto do ArchiCAD", "", "Objeto do ArchiCAD (*.gsm)")
    return c.inserir_arquivo(Path(caminho)) if caminho else None


def importar_ifc(c):
    caminho, _ = QFileDialog.getOpenFileName(c.janela, "Importar IFC", "", FILTRO_IFC)
    return c.abrir_arquivo(Path(caminho)) if caminho else None


def _programas(c, fn, com_formato):
    saida = []
    for nome, dados in IT.PROGRAMAS.items():
        instalado = IT.executavel(nome) is not None
        formato = {"ifc": "IFC", "igz": "modelo 3D", "dxf": "planta em DXF"}[dados["formato"]]
        a = QAction(nome + (f"  ({formato})" if com_formato else "") + ("" if instalado else "  (não instalado)"), c.janela)
        a.setEnabled(instalado)
        a.triggered.connect(lambda _=False, n=nome: fn(n))
        saida.append((nome, a))
    return saida


def grupos(c):
    I = "Arquivo/Importar/"  # noqa: E741
    return [
        ("Vincular", [
            ("Vincular CAD (DWG ou DXF)…", "Vincular\nCAD", "vinculo_cad", lambda: vincular(c, FILTRO_CAD)),
            ("Vincular IFC…", "Vincular\nIFC", "vinculo_ifc", lambda: vincular(c, FILTRO_IFC)),
            ("Vincular modelo 3D (SketchUp, IngeTrazo, DAE, GLB, OBJ, STL)…", "Vincular\nmodelo 3D", "vinculo_3d", lambda: vincular(c, FILTRO_3D)),
            ("Gerenciar vínculos…", "Gerenciar\nvínculos", "vinculos", lambda: gerenciar(c))]),
        ("Importar", [
            ("Importar CAD", "CAD", "cad", [("AutoCAD DWG…", I + "AutoCAD DWG (.dwg)"), ("AutoCAD DXF…", I + "AutoCAD DXF (.dxf)")]),
            ("Importar IFC…", "IFC", "ifc", lambda: importar_ifc(c)),
            ("Importar PDF em escala…", "PDF", "pdf", lambda: importar_pdf(c)),
            ("Importar imagem…", "Imagem", "imagem", I + "Imagem (PNG / JPG)"),
            ("Importar modelo 3D", "Modelo\n3D", "objeto", [(n, I + n) for n in IMPORTAR_3D]),
            ("Importar objeto do ArchiCAD (.gsm)…", "Objeto\nArchiCAD", "objeto", lambda: importar_gsm(c)),
            ("Topografia e mapas", "Topografia", "malha", [(n, I + n) for n in IMPORTAR_TERRENO])]),
        ("Carregar da biblioteca", [
            ("Carregar componente de um arquivo…", "Carregar\ncomponente", "carregar", lambda: carregar(c)),
            ("Adicionar pasta à biblioteca…", "Adicionar\npasta", "pasta", c.adicionar_pasta)]),
        ("Programas parceiros", [
            ("Enviar o modelo para", "Enviar\npara", "exportar", [
                *_programas(c, c.enviar_para, True),
                ("Enviar ao ClashBIM junto com os outros IFC da pasta de troca", lambda: c.enviar_para("ClashBIM", com_outros=True))]),
            ("Abrir programa", "Abrir\nprograma", "programa", _programas(c, c.abrir_parceiro, False)),
            ("Receber da pasta de troca…", "Receber", "receber", c.receber_da_troca),
            ("Abrir a pasta de troca", "Pasta de\ntroca", "abrir", c.abrir_pasta_de_troca),
            ("Programas instalados…", "Programas\ninstalados", "sobre", c.programas_instalados)])]
