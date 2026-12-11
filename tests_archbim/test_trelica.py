# SPDX-License-Identifier: GPL-3.0-or-later
"""Treliça (TrussMaker): modelos, perfis, edição de barras e nós."""
import math

import pytest

from archbim import elementos as E
from archbim import trelica as TR
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def d(**extra):
    return {"tipo": "trelica", "z": 0.0, **TR.TIPO[3], "pontos": [[0, 0], [12, 0]], **extra}


def _conectada(nos, barras):
    """Todo nó usado tem ao menos duas barras (ou é apoio): a malha não deixa barra solta."""
    grau = {}
    for _k, _p, i, j in barras:
        grau[i] = grau.get(i, 0) + 1
        grau[j] = grau.get(j, 0) + 1
    return all(g >= 1 for g in grau.values())


@pytest.mark.parametrize("modelo", TR.MODELOS)
@pytest.mark.parametrize("forma", TR.FORMAS)
def test_todos_os_modelos_geram_malha(modelo, forma):
    p = d(sistema=modelo, silhueta=forma, paineis=6)
    nos, barras = TR.malha(p)
    assert len(barras) >= 8 and _conectada(nos, barras)
    papeis = {b[1] for b in barras}
    assert {"banzo superior", "banzo inferior", "diagonal"} <= papeis
    assert all(math.dist(nos[i], nos[j]) > 1e-6 or p["altura_apoio"] == 0 for _k, _p, i, j in barras)


def test_pratt_e_howe_diagonais_em_sentidos_opostos():
    def diag(modelo):
        nos, barras = TR.malha(d(sistema=modelo, silhueta="paralela", paineis=4))
        return [(nos[i], nos[j]) for _k, papel, i, j in barras if papel == "diagonal"][0]
    (ax, az), (bx, bz) = diag("Pratt")
    assert az > bz                                              # desce do banzo superior para o inferior, rumo ao centro
    (ax, az), (bx, bz) = diag("Howe")
    assert az < bz                                              # sobe do inferior (apoio) para o superior


def test_pratt_exige_paineis_pares_e_limites():
    with pytest.raises(ValueError):
        TR.malha(d(sistema="Pratt", paineis=5))
    TR.malha(d(sistema="Warren", paineis=5))
    for erro in ({"paineis": 1}, {"paineis": 2.5}, {"altura": 0}, {"pontos": [[0, 0]]}, {"altura_apoio": -1}):
        with pytest.raises(ValueError):
            TR.malha(d(**erro))


def test_altura_da_forma():
    nos, _ = TR.malha(d(silhueta="duas águas", altura=2.0, altura_apoio=0.5, paineis=4))
    topo = {round(x, 3): z for x, z in nos[5:]}
    assert topo[0.0] == pytest.approx(0.5) and topo[6.0] == pytest.approx(2.0) and topo[12.0] == pytest.approx(0.5)
    nos, _ = TR.malha(d(silhueta="paralela", altura=1.0, paineis=4))
    assert {round(z, 6) for _x, z in nos[5:]} == {1.0}
    nos, _ = TR.malha(d(silhueta="uma água", altura=2.0, altura_apoio=0.0, paineis=4))
    assert [round(z, 3) for _x, z in nos[5:]] == [0.0, 0.5, 1.0, 1.5, 2.0]


def test_editar_barras_e_nos_pelos_textos(cena):
    s, h = cena
    g = E.criar(s, h, "trelica", pontos=[[0, 0], [12, 0]])
    antes = len(TR.malha(E.dados(g))[1])
    g = E.editar(s, h, g, removidos_texto="3; 5")
    assert E.dados(g)["removidos"] == [3, 5] and len(TR.malha(E.dados(g))[1]) == antes - 2
    g = E.editar(s, h, g, nos_texto="2: 0.1, -0.05")
    assert E.dados(g)["nos"] == {"2": [0.1, -0.05]} and E.dados(g)["nos_texto"] == "2: 0.1, -0.05"
    nos, _ = TR.malha(E.dados(g))
    assert nos[2] == pytest.approx((TR.malha_base(E.dados(g))[0][2][0] + 0.1, -0.05))
    for erro in ({"removidos_texto": "99"}, {"removidos_texto": "a"}, {"nos_texto": "2: 1"}, {"nos_texto": "99: 0, 0"}):
        with pytest.raises(ValueError):
            E.editar(s, h, g, **erro)
    h.undo()
    assert E.dados(E.atual(s, g) or g)["tipo"] == "trelica"


def test_mudar_o_modelo_descarta_edicoes_que_nao_existem_mais(cena):
    s, h = cena
    g = E.criar(s, h, "trelica", pontos=[[0, 0], [12, 0]], sistema="Pratt", paineis=8)
    g = E.editar(s, h, g, removidos_texto="14")
    g = E.editar(s, h, g, sistema="Fink")
    assert all(i < len(TR.malha_base(E.dados(g))[1]) for i in E.dados(g)["removidos"])


def test_tabelas_e_textos_da_janela():
    p = d(removidos=[1], nos={"3": [0.2, 0.0]})
    barras, nos = TR.tabelas(p)
    assert barras[1][3] and not barras[0][3] and nos[3][3:] == (0.2, 0.0)
    assert TR.textos([4, 1], {2: (0.0, 0.0), 3: (0.2, -0.1)}) == ("1; 4", "3: 0.2, -0.1")


def test_solido_da_trelica_por_perfil(cena):
    s, h = cena
    for secao in ("retangular", "perfil I", "tubo retangular", "circular"):
        g = E.criar(s, h, "trelica", pontos=[[0, 5], [8, 5]], secao=secao, paineis=4)
        assert g.mesh.faces and g.ifc["class"] == "IfcMember"
        zs = [v.position.z() for v in g.mesh.vertices]
        assert min(zs) < 0.1 and max(zs) > 1.4                              # banzo inferior no piso, cumeeira em 1,5 m
    ys = [v.position.y() for v in g.mesh.vertices]
    assert min(ys) < 5 < max(ys)                                            # a largura vai para os dois lados do plano
    with pytest.raises(ValueError):
        E.criar(s, h, "trelica", pontos=[[0, 0], [8, 0]], removidos=list(range(200)), paineis=4)
