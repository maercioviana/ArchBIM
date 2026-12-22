# SPDX-License-Identifier: GPL-3.0-or-later
"""Cada trecho desenhado é uma parede; grupos opcionais; janela flutuante de edição."""
import pytest
from PySide6.QtWidgets import QApplication

from archbim import elementos as E
from archbim import juntas
from conftest import abrir_janela, fechar_janela


@pytest.fixture
def janela(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


def _paredes(cena):
    return [g for g, d in E.todos(cena) if d["tipo"] == "parede"]


def test_trechos_partem_a_poligonal_com_desnivel():
    d = {"pontos": [[0, 0], [4, 0], [4, 3], [0, 3]], "fechada": True, "z": 1.0, "cotas": [0, 0.5, 0.5, 0]}
    t = E.trechos(d)
    assert [x["pontos"] for x in t] == [[[0, 0], [4, 0]], [[4, 0], [4, 3]], [[4, 3], [0, 3]], [[0, 3], [0, 0]]]
    assert [x["z"] for x in t] == [1.0, 1.5, 1.5, 1.0]
    assert t[0]["cotas"] == [0.0, 0.5] and "cotas" not in t[1] and t[2]["cotas"] == [0.0, -0.5]
    assert not any(x["fechada"] for x in t)


def test_ferramenta_cria_uma_parede_por_trecho_e_edita_so_uma(janela):
    from archbim.ferramentas import FerramentaBIM
    w, c = janela
    f = FerramentaBIM("parede", w, c.parametros["parede"])
    f._criar(w.viewport, {"pontos": [[0, 0], [5, 0], [5, 4]]})
    a, b = _paredes(c.cena)
    E.editar(c.cena, c.historia, a, espessura=0.25)
    a, b = _paredes(c.cena)
    assert {E.dados(a)["espessura"], E.dados(b)["espessura"]} == {0.25, c.parametros["parede"].get("espessura", 0.15)}


def test_grupos_e_parede_antiga_em_trechos(janela):
    w, c = janela
    E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [4, 0], [4, 3]])
    velha = _paredes(c.cena)[0]
    E.separar_em_trechos(c.cena, c.historia, velha)
    a, b = _paredes(c.cena)
    assert len(juntas.do_conjunto(c.cena, a)) == 2           # as partes ficam juntas, como estavam
    juntas.agrupar(c.cena, c.historia, [a], juntar=False)
    assert juntas.do_conjunto(c.cena, _paredes(c.cena)[0]) == [_paredes(c.cena)[0]]
    c.historia.undo()
    c.historia.undo()
    assert len(_paredes(c.cena)) == 1


def test_janela_flutuante_aparece_e_aplica(janela):
    w, c = janela
    E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [4, 0]])
    g = _paredes(c.cena)[0]
    c.cena.selection.add(g)
    c.cena.version += 1
    c.atualizar()
    j = c.janela_edicao
    assert j.isVisible() and "Parede" in j.windowTitle()
    j.widgets["espessura"].setValue(0.3)
    assert j.widgets["espessura"].styleSheet()                  # o campo mudado fica marcado
    j.aplicar()
    QApplication.processEvents()
    assert E.dados(_paredes(c.cena)[0])["espessura"] == 0.3
    c.cena.selection.clear()
    c.cena.version += 1
    c.atualizar()
    assert not j.isVisible()
