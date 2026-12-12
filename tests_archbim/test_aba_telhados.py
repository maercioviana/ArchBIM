# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba e menu Telhados: formas, telhado e platibanda pelas paredes, mudanças na seleção."""
import pytest

from conftest import abrir_janela, fechar_janela


@pytest.fixture
def janela(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


def test_menu_e_faixa_tem_os_mesmos_comandos(janela):
    w, c = janela
    assert not c.faltando
    menu = c.menus_proprios["Telhados"]
    assert any(a.menu() is menu for a in w.menuBar().actions())
    abas = [c.faixa.tabText(i) for i in range(c.faixa.count())]
    assert "Telhados" in abas
    rotulos = [a.text() for a in menu.actions() if a.text() and not a.isSeparator()]
    assert len(rotulos) == len(set(rotulos)) and len(rotulos) >= 18


def test_formas_e_paredes(janela):
    from archbim import aba_telhados as AT, elementos as E
    w, c = janela
    AT.desenhar(c, "uma água")
    assert c.parametros["telhado"]["forma"] == "uma água" and w.viewport.active_tool.tipo == "telhado"
    AT.desenhar(c, "plana")
    assert c.parametros["telhado"]["inclinacao"] == 1.0
    AT.desenhar(c, "quatro águas", "poligonal")
    assert c.parametros["telhado"]["inclinacao"] == 30.0 and w.viewport.active_tool.cliques == 0
    AT.curvo(c, "cúpula")
    assert w.viewport.active_tool.tipo == "membrana"
    w._activate_tool("select")
    with pytest.raises(ValueError):
        AT.telhado_nas_paredes(c.cena, c.historia, AT.paredes_de_apoio(c))
    # planta em L
    E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [8, 0], [8, 4], [4, 4], [4, 8], [0, 8]], fechada=True, altura=2.8)
    c._perguntar = lambda *_a: {"forma": "quatro águas", "inclinacao": 25.0, "beiral": 0.5, "telha": "concreto"}
    t = AT.pelas_paredes(c)
    d = E.dados(t)
    assert len(d["pontos"]) == 6 and d["base"] == pytest.approx(2.8) and d["telha"] == "concreto"
    AT.mudar(c, montagem="volume")
    assert [x["montagem"] for _g, x in E.todos(c.cena) if x["tipo"] == "telhado"] == ["volume"]
    c.cena.selection.clear()
    c._perguntar = lambda *_a: {"altura": 0.6, "espessura": 0.15}
    p = E.dados(AT.platibanda(c))
    assert p["elevacao"] == pytest.approx(2.8) and p["altura"] == 0.6
