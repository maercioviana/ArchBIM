"""Cotas automáticas: cadeias externas e vãos internos na planta; alturas em elevação e corte."""
import pytest
from PySide6.QtGui import QVector3D as V

from archbim import cotagem
from archbim import elementos as E
from core.history import History
from core.scene import Scene


@pytest.fixture
def casa():
    s = Scene()
    h = History(s)
    pts = [[0, 0], [8, 0], [8, 6], [0, 6]]
    g = E.criar(s, h, "parede", pontos=pts, fechada=True)
    E.criar(s, h, "parede", pontos=[[4, 0], [4, 6]])
    E.inserir_vao(s, h, "janela", g, V(2.0, -0.07, 1.0))
    return s


def medida(c):
    a, b, _d, eixo = c
    return abs(getattr(b, eixo)() - getattr(a, eixo)())


def test_planta_externas_e_internas(casa):
    fora = cotagem.planta(casa, 1.2, "externas")
    dentro = cotagem.planta(casa, 1.2, "internas")
    assert len(cotagem.planta(casa, 1.2, "ambas")) == len(fora) + len(dentro)
    assert max(medida(c) for c in fora if c[3] == "x") == pytest.approx(8.15, abs=0.01)
    assert sorted(round(medida(c), 3) for c in dentro if c[3] == "x") == [3.85, 3.85]
    assert sorted(round(medida(c), 3) for c in dentro if c[3] == "y") == [5.85, 5.85]


def test_elevacao_cota_so_em_z(casa):
    cotas = cotagem.vertical(casa, V(1, 0, 0), V(0, 1, 0), "externas")
    assert cotas and all(c[3] == "z" and c[0].x() == c[1].x() and c[0].y() == c[1].y() for c in cotas)
    assert sum(medida(c) for c in cotas if c[2] == cotas[0][2]) == pytest.approx(3.0)
    assert all(c[0].y() < -0.05 for c in cotas)                       # na frente do modelo


def test_vao_aparece_na_cadeia_da_fachada_e_nas_alturas(casa):
    d = next(d for _g, d in E.todos(casa) if d["tipo"] == "janela")
    embaixo = [c for c in cotagem.planta(casa, 1.2, "externas") if c[3] == "x" and c[2].y() < 0]
    assert any(medida(c) == pytest.approx(d["largura"]) for c in embaixo)
    alturas = [medida(c) for c in cotagem.vertical(casa, V(1, 0, 0), V(0, 1, 0), "internas")]
    assert [round(a, 3) for a in alturas] == [d["peitoril"], d["altura"], round(3 - d["peitoril"] - d["altura"], 3)]
