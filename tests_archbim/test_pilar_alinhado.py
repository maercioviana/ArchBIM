# SPDX-License-Identifier: GPL-3.0-or-later
"""Pilar alinhado à face externa, à face interna ou ao eixo da parede, ou à borda da laje."""
from types import SimpleNamespace

import pytest

from archbim import elementos as E
from archbim.ferramentas import FerramentaBIM
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    h = History(s)
    # traçado da esquerda para a direita: a face esquerda (externa) fica em y = +0,10
    E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2)
    E.criar(s, h, "laje", pontos=[[10, 0], [14, 0], [14, 3], [10, 3]], espessura=0.12)
    return s, h


@pytest.mark.parametrize("modo,y", [("face externa", 0.10 - 0.15), ("face interna", -0.10 + 0.15), ("eixo", 0.0)])
def test_na_parede(cena, modo, y):
    s, _h = cena
    centro, angulo = E.pilar_alinhado(s, (1.3, 0.3), modo, 0.30)
    assert centro == pytest.approx([1.3, y], abs=1e-6) and angulo == pytest.approx(0.0)


@pytest.mark.parametrize("modo,y", [("face externa", 0.15), ("face interna", -0.15), ("eixo", 0.0)])
def test_na_borda_da_laje(cena, modo, y):
    s, _h = cena
    centro, angulo = E.pilar_alinhado(s, (12, 0.2), modo, 0.30)
    assert centro == pytest.approx([12, y], abs=1e-6) and angulo == pytest.approx(0.0)


def test_longe_de_tudo_avisa(cena):
    s, _h = cena
    with pytest.raises(ValueError, match="perto"):
        E.pilar_alinhado(s, (7, 7), "eixo", 0.3)


def test_pela_ferramenta(cena):
    s, h = cena
    avisos = []
    vp = SimpleNamespace(scene=s, history=h, update=lambda: None, flash_status=lambda t, *_: avisos.append(t))
    t = FerramentaBIM("pilar", SimpleNamespace(viewport=vp), {"metodo": "alinhado: face externa",
                                                              "largura": 0.2, "profundidade": 0.4})
    t._ponto(vp, (2.0, -0.2))
    assert not avisos
    (p,) = [d for _g, d in E.todos(s) if d["tipo"] == "pilar"]
    assert p["ponto"] == pytest.approx([2.0, 0.1 - 0.2]) and p["largura"] == 0.2
    t._ponto(vp, (7.0, 7.0))
    assert avisos and "perto" in avisos[-1]


def test_parede_vertical_gira_o_pilar():
    s = Scene()
    E.criar(s, History(s), "parede", pontos=[[0, 5], [0, 9]], espessura=0.2)
    centro, angulo = E.pilar_alinhado(s, (0.05, 6), "face externa", 0.3)
    assert angulo == pytest.approx(90.0) and centro == pytest.approx([-0.1 + 0.15, 6.0], abs=1e-6)
