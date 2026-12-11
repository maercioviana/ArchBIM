# SPDX-License-Identifier: GPL-3.0-or-later
"""Escada com degraus em leque e o material da escada no quantitativo."""
import math

import pytest

from archbim import elementos as E
from archbim import escadas as ES
from archbim import materiais as MAT
from core.history import History
from core.scene import Scene

BASE = {"altura": 2.8, "piso": 0.28, "espelho_max": 0.18, "largura": 1.0}


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def test_divisao_e_leque():
    assert ES._divisao({**BASE, "tipo_escada": "em L com leque"}) == (7, 3, 6)
    assert ES._divisao({**BASE, "tipo_escada": "em U com leque"}) == (5, 6, 5)
    assert ES._divisao({**BASE, "tipo_escada": "em L"}) == (8, 1, 7)
    assert "leque: 3 degraus, piso no meio 26 cm" in ES.resumo({**BASE, "tipo_escada": "em L com leque"})


@pytest.mark.parametrize("forma", ["em L com leque", "em U com leque"])
@pytest.mark.parametrize("lado", ["esquerda", "direita"])
def test_leque_cobre_a_curva_e_cada_degrau_sobe_um(forma, lado):
    p = {**BASE, "tipo_escada": forma, "lado_curva": lado, "vao_central": 0.2}
    c = ES.leque(p)
    area = sum(abs(ES.M._area(ES._contorno_do_degrau(c, i))) for i in range(c["m"]))
    inteiro = 1.0 if forma == "em L com leque" else 1.0 * 2.2 - math.pi * 0.1 ** 2 / 2
    assert area == pytest.approx(inteiro, rel=0.02)
    topos = sorted({round(q[2], 4) for f in ES._degraus_do_leque({**p, "degraus": "vazados"}, c) for q in f})
    assert all(round((c["n1"] + 1 + i) * c["e"], 4) in topos for i in range(c["m"]))
    assert ES.planta(p)[1] == []                                   # não há patamar


def test_corrimao_por_dentro_do_leque_segue_pelo_canto():
    p = {**BASE, "tipo_escada": "em L com leque", "guarda_corpo": "ambos"}
    caminhos = ES.caminhos(p, 0.025)
    assert [lado for _p, _c, lado in caminhos] == [1, -1]
    for pts, _c, _lado in caminhos:
        zs = [q[2] for q in pts]
        assert zs == sorted(zs) and zs[-1] == pytest.approx(2.8 + 0.175)


def test_material_muda_o_jeito_e_a_cor(cena):
    s, h = cena
    g = E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], altura=2.8, material="aço")
    d = E.dados(g)
    assert (d["degraus"], d["apoio"], d["espessura_degrau"]) == ("vazados", "longarinas laterais", 0.006)
    assert next(iter(g.mesh.faces)).attrs["color"][:3] == ES.CORES["aço"]
    d = E.dados(E.editar(s, h, g, material="concreto armado"))
    assert (d["degraus"], d["apoio"]) == ("laje inclinada", "nenhum")


def test_volume_por_material_na_lista(cena):
    s, h = cena
    E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], altura=2.8, degraus="maciços")
    E.criar(s, h, "escada", pontos=[[0, 3], [1, 3]], altura=2.8, material="aço")
    concreto, aco = E.escadas_por_material(s)
    # escada maciça reta: soma dos blocos de cada degrau
    assert concreto[:3] == ("concreto armado", 1, 16)
    assert concreto[3] == pytest.approx(0.28 * 0.175 * sum(range(1, 17)))
    assert concreto[4] == pytest.approx(16 * 0.28)
    assert aco[0] == "aço" and 0.02 < aco[3] < 0.1
    tabela = MAT.linhas([], [], [], [], [concreto, aco], perda=10)
    texto = [linha[0] for linha in tabela]
    assert "Concreto armado: 16 degraus" in texto and any("massa aproximada" in t for t in texto)
    assert tabela[1][5] == MAT._n(concreto[3] * 1.1, 3)


def test_concreto_sai_sobre_laje_inclinada(cena):
    s, h = cena
    g = E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], altura=2.8)             # sem mexer no material
    assert E.dados(g)["degraus"] == "laje inclinada"
    cheia = 0.28 * 0.175 * sum(range(1, 17))
    assert E.escadas_por_material(s)[0][3] < cheia / 2


def test_escada_antiga_sem_material(cena):
    s, h = cena
    g = E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], altura=2.8)
    del E.dados(g)["material"]
    assert E.escadas_por_material(s)[0][0] == "concreto armado"
    assert E.dados(E.editar(s, h, g, largura=1.2))["material"] == "concreto armado"
