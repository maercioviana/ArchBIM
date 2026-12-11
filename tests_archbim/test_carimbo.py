# SPDX-License-Identifier: GPL-3.0-or-later
"""Carimbo: modelos ABNT, grade de células, vínculos, modelos do usuário e o editor."""
import pytest

from archbim import carimbo as CB
from core.composition import Composicion, FormaItem, ImagenItem, TextoItem, expand_fields, set_field_context


@pytest.mark.parametrize("formato,largura", [("A0", 175), ("A1", 175), ("A2", 178), ("A3", 178), ("A4", 178)])
def test_modelos_abnt_por_formato(formato, largura):
    m = CB.validar(CB.modelo_abnt(formato))
    assert m["largura"] == largura and m["formato"] == formato and m["quadro"]
    assert {c["rotulo"] for c in m["celulas"]} >= {"PROJETO", "ESCALA", "DATA", "FOLHA", "RESPONSÁVEL TÉCNICO"}


def test_quadro_e_carimbo_no_canto_da_folha():
    comp = Composicion(name="A-01", paper="A3", landscape=True)
    grupo, pecas = CB.pecas(comp, CB.modelo_abnt("A3"), {"nome": "Casa Silva", "autor": "Fulano"})
    assert all(p.group_id == grupo for p in pecas)
    quadro, contorno = pecas[0], pecas[1]
    assert (quadro.x_mm, quadro.y_mm, quadro.w_mm, quadro.h_mm) == (25, 7, 420 - 32, 297 - 14)
    assert contorno.x_mm + contorno.w_mm == pytest.approx(420 - 7) and contorno.y_mm + contorno.h_mm == pytest.approx(297 - 7)
    textos = {p.text for p in pecas if isinstance(p, TextoItem)}
    assert "Casa Silva" in textos and "Fulano" in textos and "{escala}" in textos
    assert any(isinstance(p, ImagenItem) for p in pecas) is False     # sem logotipo escolhido, sem imagem


def test_vinculos_vivos_continuam_vivos():
    comp = Composicion(name="A-07", paper="A3")
    _g, pecas = CB.pecas(comp, CB.modelo_abnt("A3"), {})
    folha = next(p for p in pecas if isinstance(p, TextoItem) and p.text == "{nombre}")
    set_field_context(comp=comp)
    assert expand_fields(folha.text) == "A-07"


def test_grade_celulas_e_imagem():
    m = {"nome": "Meu", "linhas": [10, 20], "colunas": [30, 70], "celulas": [
        CB.celula(0, 0, "LOGO", linhas=2, imagem="logo.png"),
        CB.celula(0, 1, "TÍTULO", "{projeto}", tamanho=12, alinhamento="centro", negrito=True, fonte="Times"),
        CB.celula(1, 1, "OBS", "texto livre", alinhamento="direita")]}
    m = CB.validar(m)
    assert (m["largura"], m["altura"]) == (100, 30)
    assert CB.caixa(m, m["celulas"][0]) == (0, 0, 30, 30) and CB.caixa(m, m["celulas"][2]) == (30, 10, 70, 20)
    comp = Composicion(paper="A4", landscape=False, margin_mm=10)
    _g, pecas = CB.pecas(comp, m, {"nome": "Obra X"})
    img = next(p for p in pecas if isinstance(p, ImagenItem))
    assert img.path == "logo.png" and img.fit == "contain"
    titulo = next(p for p in pecas if isinstance(p, TextoItem) and p.text == "Obra X")
    assert titulo.align == "center" and titulo.bold and titulo.size_pt == 12 and titulo.family == "Times"
    assert not any(isinstance(p, FormaItem) and p.list_name.endswith("quadro") for p in pecas)


@pytest.mark.parametrize("celulas,erro", [
    ([CB.celula(0, 0, colunas=3)], "sai da grade"),
    ([CB.celula(0, 0, colunas=2), CB.celula(0, 1)], "sobrepõem"),
    ([CB.celula(0, 0, alinhamento="torto")], "alinhamento")])
def test_validacao(celulas, erro):
    with pytest.raises(ValueError, match=erro):
        CB.validar({"nome": "x", "linhas": [10], "colunas": [10, 10], "celulas": celulas})


def test_redimensionar_mantem_proporcao():
    m = CB.redimensionar(CB.validar(CB.modelo_abnt("A3")), largura=356, altura=120)
    assert m["colunas"][0] == pytest.approx(80) and m["linhas"][0] == pytest.approx(24)


def test_aplicar_troca_o_carimbo_anterior():
    comp = Composicion(paper="A3")
    comp.cajetin = comp.default_cajetin()
    for _ in range(2):
        _g, cmd = CB.comando_aplicar(comp, CB.modelo_abnt("A3"), {})
        cmd.do()
    assert len(CB.do_carimbo(comp)) == 1 and comp.cajetin is None
    cmd.undo()
    assert len(CB.do_carimbo(comp)) == 1


def test_modelos_do_usuario(app):
    m = {**CB.modelo_abnt("A4"), "nome": "Escritório"}
    CB.salvar_modelo(m)
    assert "Escritório" in [x["nome"] for x in CB.modelos()]
    with pytest.raises(ValueError, match="fábrica"):
        CB.salvar_modelo(CB.modelo_abnt("A3"))
    CB.apagar_modelo("Escritório")
    assert "Escritório" not in [x["nome"] for x in CB.modelos()]


def test_editor_na_janela(app):
    from conftest import abrir_janela, fechar_janela
    from PySide6.QtWidgets import QTableWidgetItem
    from archbim.janela_carimbo import DialogoCarimbo, modelo_da_prancha
    w, c = abrir_janela()
    comp = c.mapas.novo_layout("A-01")
    d = DialogoCarimbo(c, comp)
    assert d.combo.currentText() == CB.modelo_abnt(comp.paper)["nome"]
    d.combo.setCurrentIndex([m["nome"] for m in d._modelos].index(CB.modelo_abnt("A3")["nome"]))
    d.largura.setValue(200.0)
    d._medida_total()
    assert sum(d.ler()["colunas"]) == pytest.approx(200)
    d.adicionar()
    i = d.tabela.rowCount() - 1
    d.tabela.setItem(i, 0, QTableWidgetItem("0"))           # em cima do logotipo: sobrepõe
    with pytest.raises(ValueError, match="sobrepõem"):
        d.ler()
    d.remover()
    d.tabela.setCurrentCell(1, 0)
    d.inserir_vinculo()                                       # o 1º vínculo: {projeto}
    assert d.ler()["celulas"][1]["valor"].endswith("{projeto}")
    assert d.aplicar() is not None
    assert len(CB.do_carimbo(comp)) == 1 and modelo_da_prancha(c.cena, comp)["largura"] == pytest.approx(200)
    assert c.editor_de_carimbo is not None
    fechar_janela(w)
