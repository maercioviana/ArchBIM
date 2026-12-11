"""Paredes sob o telhado: cortadas na face de baixo dos caibros, entalhadas nas terças; terças de fundo reto."""
import math

import pytest
from core import solids

from archbim import elementos as E
from archbim import telhado as T
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def alto(g):
    return max(v.position.z() for v in g.mesh.vertices)


def parede(s):
    return next(g for g, d in E.todos(s) if d["tipo"] == "parede")


def test_parede_cortada_no_caibro_e_devolvida_ao_apagar_o_telhado(cena):
    s, h = cena
    E.criar(s, h, "parede", pontos=[[1, 0], [1, 6]], altura=6.0)          # atravessa o telhado de lado a lado
    t = E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]], beiral=0.4)
    p = parede(s)
    assert solids.is_solid(p)
    cume = 3.0 + (3.0 + 0.4) * math.tan(math.radians(30))
    assert alto(p) < cume - 0.001 + 0.4 and alto(p) < 6.0
    d = E.dados(t)
    baixo = T.partes(d)[0]
    for v in p.mesh.vertices:                                             # nada passa da face de baixo dos caibros
        z = baixo.altura(v.position.x(), v.position.y())
        assert z is None or v.position.z() <= z + 1e-3
    antes = len(p.mesh.faces)
    assert antes > 6                                                       # topo inclinado e entalhes
    E.apagar(s, h, t)
    assert alto(parede(s)) == pytest.approx(6.0)
    h.undo()
    assert alto(parede(s)) < 6.0


def test_parede_levantada_depois_do_telhado_tambem_e_cortada(cena):
    s, h = cena
    E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]])
    g = E.criar(s, h, "parede", pontos=[[0, 0], [0, 6]])
    novo = E.editar(s, h, g, altura=6.0)
    assert alto(novo) < 6.0 and E.dados(novo)["altura"] == 6.0


def test_parede_longe_do_telhado_nao_muda(cena):
    s, h = cena
    g = E.criar(s, h, "parede", pontos=[[20, 0], [20, 6]], altura=6.0)
    E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]])
    assert parede(s) is g


def test_terca_tem_a_face_de_baixo_reta():
    from tests_archbim.test_telhado import base
    pecas = [f for f, cor in T.pecas_telhado(base()) if cor == T._TERCA]
    assert pecas
    inclinadas = 0
    for faces in pecas:
        chao = faces[0]
        zs = {round(p[2], 6) for p in chao}
        inclinadas += len(zs) != 1
    assert inclinadas <= 2                                                 # só a cumeeira segue a aresta
