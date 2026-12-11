"""Planta: a parte da escada acima do corte vira linha tracejada."""
from archbim import cotas
from archbim import elementos as E
from core.history import History
from core.scene import Scene


def test_so_o_que_passa_do_corte():
    s = Scene()
    g = E.criar(s, History(s), "escada", pontos=[[0, 0], [4, 0]])
    trechos = cotas.acima_do_corte(g, 1.2)
    assert trechos and all(a.z() >= 1.2 - 1e-4 and b.z() >= 1.2 - 1e-4 for a, b in trechos)
    assert not cotas.acima_do_corte(g, 20.0)
