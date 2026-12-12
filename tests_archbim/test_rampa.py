# SPDX-License-Identifier: GPL-3.0-or-later
"""Rampa: lances pela NBR 9050, sólidos fechados nas três formas, guarda-corpo e edição."""
import math
from types import SimpleNamespace as NS

import pytest

from archbim import elementos as E
from archbim import rampa as RP


def _p(**mais):
    return {**RP.TIPO[3], "altura": 1.6, "z": 0.0, "pontos": [[0, 0], [1, 0]], **mais}


def test_lances_pela_norma():
    assert RP.lances(_p())[0] == 2                                        # 1,60 em lances de 0,80
    assert RP.lances(_p(inclinacao_pct=5.0, altura=1.5))[0] == 1
    n, sobe, comp = RP.lances(_p(inclinacao_pct=6.25, altura=3.0))
    assert (n, sobe, comp) == (3, 1.0, pytest.approx(16))
    assert RP.avisos(_p()) == []
    assert len(RP.avisos(_p(inclinacao_pct=10.0, largura=1.0, patamar_rampa=1.0))) == 3
    assert RP.avisos(_p(desnivel_lance=1.6))                              # um lance só: passa do máximo
    for ruim in ({"altura": 0}, {"inclinacao_pct": 0}, {"espessura": -1}, {"vao_central": -1}):
        with pytest.raises(ValueError):
            RP.lances(_p(**ruim))


@pytest.mark.parametrize("corpo", RP.CORPOS)
@pytest.mark.parametrize("forma", RP.FORMAS)
@pytest.mark.parametrize("lado", ("esquerda", "direita"))
def test_corpo_fechado_e_volume(forma, corpo, lado):
    from archbim.molduras import _volume
    p = _p(tipo_rampa=forma, corpo_rampa=corpo, lado_curva=lado, altura=2.4)
    faces = RP.corpo(p)
    assert _volume(faces) > 0
    topo = max(q[2] for f in faces for q in f)
    assert topo == pytest.approx(2.4) and min(q[2] for f in faces for q in f) == pytest.approx(0)
    n, sobe, comp = RP.lances(p)
    if corpo == "maciça" and forma == "reta":
        w = p["largura"]
        esperado = sum(w * comp * (i + .5) * sobe for i in range(n)) + sum(
            w * p["patamar_rampa"] * (i + 1) * sobe for i in range(n - 1))
        assert _volume(faces) == pytest.approx(esperado)
    # o guarda-corpo acompanha o piso: nenhum trecho mais inclinado que a rampa
    for pts, _lado in RP.caminhos(p, 0.02):
        for a, b in zip(pts, pts[1:]):
            assert abs(b[2] - a[2]) <= math.dist(a[:2], b[:2]) * 0.0834 + 1e-9


def test_criar_editar_listar():
    from core.history import History
    from core.scene import Scene
    from archbim import documentacao as DOC
    cena = Scene()
    h = History(cena)
    g = E.criar(cena, h, "rampa", pontos=[[0, 0], [0, 1]], altura=0.8)
    assert g.ifc["class"] == "IfcRamp" and E.dados(g)["guarda_dados"]
    g = E.editar(cena, h, g, tipo_rampa="em U", altura=1.6, guarda_corpo="nenhum")
    assert E.dados(g)["altura"] == 1.6
    cab, linhas = DOC.listar(cena, "Rampas")
    assert linhas[0][cab.index("Lances")] == 2 and linhas[0][-1] == "atende"
    h.undo()
    h.undo()
    assert not E.todos(cena)
