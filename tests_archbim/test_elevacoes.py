# SPDX-License-Identifier: GPL-3.0-or-later
"""Elevações: direções, marcadores, níveis e a mudança dos pavimentos."""
import math

import pytest
from PySide6.QtGui import QVector3D

from archbim import elementos as E
from archbim import elevacoes as EL
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def faixa(s, tipo):
    g, _d = next((g, d) for g, d in E.todos(s) if d["tipo"] == tipo)
    c = EL.limites(g)
    return round(c[2], 3), round(c[5], 3)


def test_quatro_padrao_e_do_usuario(cena):
    s, h = cena
    assert [e["nome"] for e in EL.listar(s)] == ["Elevação Norte", "Elevação Sul", "Elevação Leste", "Elevação Oeste"]
    # a câmera da elevação Sul fica ao sul olhando para o norte
    assert EL.guinada(EL.por_id(s, "S")) == pytest.approx(-math.pi / 2)
    ident = EL.criar(s, h, (0, 0), (4, 0), (2, 3))
    e = EL.por_id(s, ident)
    assert e["nome"] == "Elevação E-01" and e["f"] == (0.0, 1.0) and e["a"] == [0, 0]
    outro = EL.por_id(s, EL.criar(s, h, (0, 0), (4, 0), (2, -3)))
    assert outro["f"] == (0.0, -1.0) and outro["a"] == [4, 0]            # esquerda → direita de quem olha
    EL.renomear(s, h, ident, "Fachada principal")
    assert EL.por_id(s, ident)["nome"] == "Fachada principal"
    EL.excluir(s, h, ident)
    assert EL.por_id(s, ident) is None
    with pytest.raises(ValueError):
        EL.excluir(s, h, "N")


def test_marcador_padrao_fica_fora_do_modelo(cena):
    s, h = cena
    E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]])
    caixa = EL.limites(s)
    a, b = EL.marcador(EL.por_id(s, "S"), caixa)
    assert a[1] == b[1] < caixa[1] and a[0] < b[0]
    a, b = EL.marcador(EL.por_id(s, "N"), caixa)
    assert a[1] > caixa[4] and a[0] > b[0]                             # visto do norte, o leste fica à esquerda


def test_textos_e_niveis(cena):
    s, h = cena
    assert [EL.texto_cota(z) for z in (0, 3, -1.2)] == ["±0,00", "+3,00", "-1,20"]
    E.novo_pavimento(s, h, "Superior", 3.0, 2.8)
    assert EL.niveis(s) == [("Térreo", 0.0), ("Superior", 3.0), ("Topo", 5.8)]


def test_mudar_altura_do_pavimento_leva_os_elementos(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    E.inserir_vao(s, h, "porta", p, QVector3D(2, -0.07, 1.0))
    E.criar(s, h, "viga", pontos=[[0, 1], [4, 1]])
    E.novo_pavimento(s, h, "Superior", 3.0, 3.0)
    E.criar(s, h, "laje", pontos=[[0, 0], [4, 0], [4, 3], [0, 3]])
    alta = E.criar(s, h, "parede", pontos=[[0, 3], [4, 3]], altura=1.0)
    E.inserir_vao(s, h, "janela", alta, QVector3D(2, 3.07, 3.5), altura=0.4, peitoril=0.3)
    laje_antes, viga_antes = faixa(s, "laje"), faixa(s, "viga")
    novos = [{"nome": "Térreo", "cota": 0.0, "altura": 3.5, "origem": 0},
             {"nome": "Superior", "cota": 3.5, "altura": 3.0, "origem": 1}]
    n = len(s.groups)
    EL.configurar_pavimentos(s, h, novos)
    assert len(s.groups) == n
    paredes = sorted(faixa_de for faixa_de in (tuple(round(v, 3) for v in (EL.limites(g)[2], EL.limites(g)[5]))
                                              for g, d in E.todos(s) if d["tipo"] == "parede"))
    assert paredes == [(0.0, 3.5), (3.5, 4.5)]                          # a do térreo cresceu; a baixa só subiu
    assert faixa(s, "viga") == (viga_antes[0] + 0.5, viga_antes[1] + 0.5)
    assert faixa(s, "laje") == (laje_antes[0] + 0.5, laje_antes[1] + 0.5)
    assert faixa(s, "porta")[0] == pytest.approx(0.0, abs=0.01)
    assert faixa(s, "janela")[0] == pytest.approx(3.8, abs=0.05)
    assert E.projeto(s)["pavimentos"][1]["cota"] == 3.5
    h.undo()
    assert E.projeto(s)["pavimentos"][1]["cota"] == 3.0 and faixa(s, "laje") == laje_antes
    h.redo()
    # mudar de novo: os elementos movidos continuam presos ao piso
    EL.configurar_pavimentos(s, h, [{**novos[0], "origem": 0}, {**novos[1], "cota": 4.0, "origem": 1}])
    assert faixa(s, "laje") == (laje_antes[0] + 1.0, laje_antes[1] + 1.0)


def test_pavimentos_invalidos(cena):
    s, h = cena
    E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    base = {"nome": "Térreo", "cota": 0.0, "altura": 3.0, "origem": 0}
    for novos in ([], [{**base, "altura": 0}], [base, {**base, "origem": None}],
                  [{**base, "origem": None, "nome": "Outro"}]):           # remove o piso que tem parede
        with pytest.raises(ValueError):
            EL.configurar_pavimentos(s, h, novos)


def test_renomear_a_vista_leva_as_cotas_e_anotacoes():
    from core.history import History
    from core.layers import Layer
    from core.scene import Scene
    s = Scene()
    h = History(s)
    ident = EL.criar(s, h, (0, 0), (5, 0), (0, 5))
    for nome in ("Cotas · Elevação E-01", "Anotações · Elevação E-01", "Anotações · Planta · Térreo"):
        s.layers.append(Layer(nome))
    EL.renomear(s, h, ident, "Fachada")
    EL.configurar_pavimentos(s, h, [{**E.projeto(s)["pavimentos"][0], "nome": "Subsolo", "origem": 0}])
    assert {"Cotas · Fachada", "Anotações · Fachada", "Anotações · Planta · Subsolo"} <= {c.name for c in s.layers}
