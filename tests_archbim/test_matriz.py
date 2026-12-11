"""Matriz: polar, radial e por traçado; vãos acompanham a parede; refazer com outros números."""
import pytest
from PySide6.QtGui import QVector3D as V

from archbim import elementos as E
from archbim import matriz as MZ
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def pilar(s, h, x, y):
    return E.criar(s, h, "pilar", ponto=[x, y])


def centros(grupos):
    return [tuple(round(c, 3) for c in MZ.referencia([g]).toTuple()) for g in grupos]


def test_polar_e_radial(cena):
    s, h = cena
    g = pilar(s, h, 2, 0)
    copias = MZ.criar(s, h, [g], {"modo": "polar", "copias": 3}, centro=V(0, 0, 0))
    assert centros(copias) == [(0, 2, 0), (-2, 0, 0), (0, -2, 0)]
    assert len({E.dados(c)["id"] for c in copias} | {E.dados(g)["id"]}) == 4
    copias = MZ.criar(s, h, [g], {"modo": "radial", "copias": 1, "raios": 2, "distancia": 1.0, "dz": 0.5},
                      centro=V(0, 0, 0))
    assert centros(copias) == [(3, 0, 0.5), (-2, 0, 0), (-3, 0, 0.5)]


def test_tracado_reto_e_girado_e_refazer(cena):
    s, h = cena
    g = pilar(s, h, 0, 0)
    caminho = [V(0, 0, 0), V(4, 0, 0), V(4, 4, 0)]
    copias = MZ.criar(s, h, [g], {"modo": "traçado", "copias": 4}, caminho=caminho)
    assert centros(copias) == [(2, 0, 0), (4, 0, 0), (4, 2, 0), (4, 4, 0)]
    receita, originais, velhas = MZ.da_selecao(s, [g])
    assert originais == [g] and len(velhas) == 4
    MZ.criar(s, h, originais, {**receita["parametros"], "copias": 2, "distancia": 3.0}, caminho=caminho, apagar=velhas)
    assert len(E.todos(s)) == 3
    h.undo()
    assert len(E.todos(s)) == 5


def test_copia_de_parede_leva_o_vao_e_continua_editavel(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    E.inserir_vao(s, h, "janela", p, V(2, -0.07, 1))
    copias = MZ.criar(s, h, [p], {"modo": "traçado", "copias": 1, "distancia": 5.0},
                      caminho=[V(0, 0, 0), V(0, 20, 0)])
    parede = next(c for c in copias if E.dados(c)["tipo"] == "parede")
    assert len(E.vaos_de(s, parede)) == 1 and len(E.vaos_de(s, p)) == 1
    antes = centros([parede])
    depois = E.editar(s, h, parede, altura=2.8)
    assert centros([depois]) == antes and E.dados(depois)["matriz"]


def test_matriz_de_janelas_fica_na_mesma_parede(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [8, 0]])
    j = E.inserir_vao(s, h, "janela", p, V(1, -0.07, 1))
    copias = MZ.criar(s, h, [j], {"modo": "traçado", "copias": 2, "distancia": 2.0},
                      caminho=[V(0, 0, 0), V(8, 0, 0)])
    assert [round(E.dados(c)["posicao"], 3) for c in copias] == [3.0, 5.0]     # andam na própria parede
    assert len(E.vaos_de(s, p)) == 3


def test_tracado_leva_as_copias_para_cima_da_linha(cena):
    s, h = cena
    g = pilar(s, h, 3, -2)
    copias = MZ.criar(s, h, [g], {"modo": "traçado", "copias": 3, "distancia": 2.0}, caminho=[V(0, 5, 0), V(6, 5, 0)])
    assert centros(copias) == [(0, 5, 0), (2, 5, 0), (4, 5, 0)]


def test_linear(cena):
    s, h = cena
    g = pilar(s, h, 0, 0)
    assert centros(MZ.criar(s, h, [g], {"modo": "linear", "copias": 2, "dy": 3.0, "dz": 0.5})) == [(0, 3, 0.5), (0, 6, 1.0)]
    assert centros(MZ.criar(s, h, [g], {"modo": "linear", "copias": 1, "distancia": 2.0})) == [(2, 0, 0)]
    with pytest.raises(ValueError):
        MZ.criar(s, h, [g], {"modo": "linear", "copias": 1})
