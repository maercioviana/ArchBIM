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


def test_janela_de_porta_tem_paginas_e_modelo_da_biblioteca(janela):
    from PySide6.QtGui import QVector3D as V
    w, c = janela
    E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [5, 0]])
    E.inserir_vao(c.cena, c.historia, "porta", _paredes(c.cena)[0], V(2, 0, 0))
    porta = [g for g, d in E.todos(c.cena) if d["tipo"] == "porta"][0]
    c.cena.selection.add(porta)
    c.cena.version += 1
    c.atualizar()
    j = c.janela_edicao
    assert j.paginas.count() == 6 and "Marco" in j.paginas.itemText(0)
    nome = next(n for n in (j.tipo_lib.itemText(i) for i in range(j.tipo_lib.count())) if "dupla" in n.lower())
    from archbim.painel_propriedades import itens_do_tipo
    j._do_tipo(itens_do_tipo("porta")[nome], "porta")
    assert j.mudancas()["folhas"] == 2                       # o modelo escolhido entra nos campos
    j.desenho.grab()                                        # as três vistas se desenham sem erro


def test_recuo_soleira_e_guarnicao_dos_dois_lados():
    from archbim import geometria as G
    base = {"largura": 0.8, "altura": 2.1, "espessura_parede": 0.2}
    def zmin(pecas, cor):
        return min(z for f, c in pecas if c == cor for face in f for _x, _y, z in face)
    simples = G.porta(base)
    recuada = G.porta({**base, "recuo_folha": 0.08})
    assert abs(zmin(recuada, "folha") - zmin(simples, "folha") + 0.08) < 1e-9
    assert any(c == "pedra" for _f, c in G.porta({**base, "soleira": 0.03}))
    dois = G.janela({**base, "altura": 1.0, "guarnicao": 0.05, "guarnicao_lado": "os dois"})
    um = G.janela({**base, "altura": 1.0, "guarnicao": 0.05})
    assert len(dois) == len(um) + 4
    meio = G.janela({**base, "altura": 1.0})
    assert G.janela({**base, "altura": 1.0, "recuo_folha": None}) == meio      # sem recuo: no meio, como antes
