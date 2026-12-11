# SPDX-License-Identifier: GPL-3.0-or-later
"""Matriz, espelhar, alinhar, aparar para o canto, dividir e as linhas de estacionamento."""
import math

import pytest
from PySide6.QtGui import QVector3D

from archbim import elementos as E
from archbim import modificar as MD
from archbim import novos as N
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def pts_do_mundo(g):
    return [(round(p[0], 6), round(p[1], 6)) for p in MD._mundo(g)["pontos"]]






def test_espelhar_pontos_e_angulo(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[1, 0], [4, 2]])
    o = E.criar(s, h, "objeto", ponto=[2, 1], angulo=30.0)
    novos = MD.espelhar(s, h, [p, o], (0, 0), (0, 1), copiar=True)               # eixo y
    par = next(g for g in novos if E.dados(g)["tipo"] == "parede")
    assert pts_do_mundo(par) == [(-1.0, 0.0), (-4.0, 2.0)]
    ob = next(E.dados(g) for g in novos if E.dados(g)["tipo"] == "objeto")
    assert ob["ponto"] == pytest.approx([-2.0, 1.0]) and ob["angulo"] == pytest.approx(2 * 90 - 30)
    assert len(E.todos(s)) == 4
    MD.espelhar(s, h, [p], (0, 0), (1, 0), copiar=False)                          # eixo x, sem original
    assert len(E.todos(s)) == 4 and E.por_id(s, E.dados(p)["id"]) is None
    with pytest.raises(ValueError):
        MD.espelhar(s, h, [o], (1, 1), (1, 1))


def test_alinhar_move_ate_o_limite(cena):
    s, h = cena
    a = E.criar(s, h, "pilar", ponto=[0, 0])
    b = E.criar(s, h, "pilar", ponto=[5, 2])
    c = E.criar(s, h, "pilar", ponto=[9, 4])
    MD.alinhar(s, h, [a, b, c], "esquerda")
    assert {round(MD._caixa_do_mundo(g)[0][0], 6) for g in (a, b, c)} == {-0.1}
    MD.alinhar(s, h, [a, b, c], "fundo")
    assert {round(MD._caixa_do_mundo(g)[1][1], 6) for g in (a, b, c)} == {round(MD._caixa_do_mundo(c)[1][1], 6)}
    with pytest.raises(ValueError):
        MD.alinhar(s, h, [a, b, c], "centro em x")                               # já alinhados (mesma largura)
    MD.alinhar(s, h, [a, b, c], "direita")
    with pytest.raises(ValueError):
        MD.alinhar(s, h, [a], "topo")
    for _ in range(3):
        h.undo()
    assert round(MD._caixa_do_mundo(b)[0][0], 3) == 4.9


def test_aparar_para_o_canto(cena):
    s, h = cena
    a = E.criar(s, h, "parede", pontos=[[0, 0], [3, 0]])               # curta: estende até x = 5
    b = E.criar(s, h, "parede", pontos=[[5, -2], [5, 4]])              # atravessa: aparar em y = 0
    canto = MD.aparar_para_canto(s, h, a, b)
    assert canto == pytest.approx((5.0, 0.0))
    a2, b2 = E.atual(s, a), E.atual(s, b)
    assert pts_do_mundo(a2) == [(0.0, 0.0), (5.0, 0.0)]
    assert pts_do_mundo(b2) == [(5.0, 0.0), (5.0, 4.0)]
    p = E.criar(s, h, "parede", pontos=[[0, 5], [4, 5]])
    q = E.criar(s, h, "parede", pontos=[[0, 7], [4, 7]])
    with pytest.raises(ValueError):
        MD.aparar_para_canto(s, h, p, q)                                # paralelas
    curva = E.criar(s, h, "parede", pontos=[[0, 9], [2, 9], [2, 12]])
    with pytest.raises(ValueError):
        MD.aparar_para_canto(s, h, curva, q)


def test_dividir_parede(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [10, 0]], espessura=0.2)
    primeira, segunda = MD.dividir(s, h, p, 4.0)
    assert pts_do_mundo(primeira) == [(0.0, 0.0), (4.0, 0.0)] and pts_do_mundo(segunda) == [(4.0, 0.0), (10.0, 0.0)]
    assert E.dados(segunda)["espessura"] == 0.2 and E.dados(segunda)["id"] != E.dados(primeira)["id"]
    for erro in (0.0, 10.0, 11.0):
        with pytest.raises(ValueError):
            MD.dividir(s, h, segunda, erro - 4 if erro else 0)
    com_porta = E.criar(s, h, "parede", pontos=[[0, 5], [6, 5]])
    E.inserir_vao(s, h, "porta", com_porta, QVector3D(3, 5, 1))
    with pytest.raises(ValueError):
        MD.dividir(s, h, com_porta, 2.0)


# ---- linhas de estacionamento --------------------------------------------------------
def d(**extra):
    return {"tipo": "estacionamento", "z": 0.0, **N.TIPOS["estacionamento"][3], "pontos": [[0, 0], [15, 0]], **extra}


def test_vagas_cabem_no_traçado_e_pcd_e_mais_larga():
    lista = N.vagas(d())
    assert len(lista) == 6 and lista[1][0] == pytest.approx(2.5)                # 15 / 2,5
    pcd = N.vagas(d(pcd=1))
    assert pcd[0][1] == pytest.approx(3.6) and pcd[1][0] == pytest.approx(3.6) and len(pcd) == 5
    inclinada = N.vagas(d(angulo_vaga=45.0))
    assert inclinada[0][1] == pytest.approx(2.5 / math.sin(math.radians(45)))
    assert len(N.vagas(d(angulo_vaga=0.0, comprimento_vaga=6.0))) == 2
    assert len(N.vagas(d(quantidade=3))) == 3
    for erro in ({"largura_vaga": 0}, {"angulo_vaga": 120.0}, {"quantidade": 2.5}, {"pontos": [[0, 0], [1, 0]]}):
        with pytest.raises(ValueError):
            N.vagas(d(**erro))


def test_linhas_do_estacionamento_ficam_do_lado_esquerdo(cena):
    s, h = cena
    g = E.criar(s, h, "estacionamento", pontos=[[0, 0], [15, 0]], pcd=1)
    ys = [v.position.y() for v in g.mesh.vertices]
    assert max(ys) == pytest.approx(5.05, abs=0.01) and min(ys) == pytest.approx(-0.05, abs=0.01)
    pecas = N.pecas_estacionamento(d(pcd=1))
    assert len(pecas) == 2 and pecas[1][1][2] > 0.8                                # quadrado azul da vaga PCD
    assert len(N.pecas_estacionamento(d())) == 1
    paralela = N.pecas_estacionamento(d(angulo_vaga=0.0, comprimento_vaga=6.0))
    assert max(v[1] for f in paralela[0][0] for v in f) == pytest.approx(2.55, abs=0.01)


# ---- copiar (Mover com Ctrl, colar, espelhar da base) não repete identificador ----------------
@pytest.mark.parametrize("ordem", ("parede primeiro", "vão primeiro"))
def test_copia_da_base_renova_identificadores(cena, ordem):
    from core.group import copy_group
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]])
    j = E.inserir_vao(s, h, "janela", p, QVector3D(3, 0, 1))
    copias = {"parede primeiro": [p, j], "vão primeiro": [j, p]}[ordem]
    novas = [copy_group(g, QVector3D(0, 5, 0)) for g in copias]
    nova_p, nova_j = [n for n, g in zip(novas, copias) if g is p][0], [n for n, g in zip(novas, copias) if g is j][0]
    for g in novas:
        s.groups.append(g)
    ids = [d["id"] for _g, d in E.todos(s)]
    assert len(ids) == len(set(ids)) == 4
    assert E.dados(nova_j)["parede"] == E.dados(nova_p)["id"] != E.dados(p)["id"]
    assert E.vaos_de(s, p) == [j] and E.vaos_de(s, nova_p) == [nova_j]
    assert E.dados(j)["parede"] == E.dados(p)["id"]                           # o original não muda


def test_copia_so_do_vao_continua_na_parede_original(cena):
    from archbim import elementos
    from core.group import copy_group
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]])
    j = E.inserir_vao(s, h, "porta", p, QVector3D(3, 0, 1))
    elementos._LOTE["t"] = 0.0                                              # outro gesto
    c = copy_group(j, QVector3D(1, 0, 0))
    assert E.dados(c)["parede"] == E.dados(p)["id"] and E.dados(c)["id"] != E.dados(j)["id"]


def test_janela_de_canto_copiada_mantem_o_par(cena):
    from core.group import copy_group
    s, h = cena
    E.criar(s, h, "parede", pontos=[[0, 0], [5, 0]])
    E.criar(s, h, "parede", pontos=[[5, 0], [5, 4]])
    a, b = E.inserir_janela_de_canto(s, h, E.parede_em(s, QVector3D(4.6, 0, 1.2)), QVector3D(4.6, 0, 1.2))
    ca, cb = copy_group(a), copy_group(b)
    assert E.dados(ca)["canto"] == E.dados(cb)["canto"] != E.dados(a)["canto"]


def test_substituir_no_lugar_mantem_a_identidade(cena):
    from core.group import _independent_copy
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]])
    assert E.dados(_independent_copy(p))["id"] == E.dados(p)["id"]
