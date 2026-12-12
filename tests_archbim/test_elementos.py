# SPDX-License-Identifier: GPL-3.0-or-later
"""Elementos paramétricos: sólidos fechados, volumes certos, vãos, edição e IFC."""
import math

import pytest
from PySide6.QtGui import QMatrix4x4, QVector3D

from archbim import elementos as E
from core.bim import face_set_volume
from core.history import History
from core.scene import Scene


def volume(g):
    v = face_set_volume(list(g.mesh.faces))
    assert v is not None, "sólido não está fechado"
    return abs(v)


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def test_parede_reta(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2, altura=3.0)
    assert volume(p) == pytest.approx(4 * 0.2 * 3, rel=1e-4)
    assert p.ifc["class"] == "IfcWall"
    assert p.layer == "Térreo"


def test_parede_fechada_com_meia_esquadria(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0], [4, 3], [0, 3]], fechada=True, espessura=0.2, altura=3.0)
    assert volume(p) == pytest.approx(14 * 0.2 * 3, rel=1e-4)


@pytest.mark.parametrize("tipo,extra,esperado", [
    ("laje", {"pontos": [[0, 0], [4, 0], [4, 3], [0, 3]], "espessura": 0.12}, 4 * 3 * 0.12),
    ("laje", {"pontos": [[0, 3], [4, 3], [4, 0], [0, 0]], "espessura": 0.12}, 4 * 3 * 0.12),   # horário
    ("pilar", {"ponto": [1, 1], "secao": "retangular", "largura": 0.2, "profundidade": 0.4, "altura": 3}, 0.24),
    ("pilar", {"ponto": [0, 0], "secao": "perfil I", "largura": 0.1, "profundidade": 0.2, "alma": 0.0056,
               "mesa": 0.0085, "altura": 1}, 2 * 0.1 * 0.0085 + (0.2 - 2 * 0.0085) * 0.0056),
    ("viga", {"pontos": [[0, 0], [3, 4]], "secao": "retangular", "largura": 0.2, "profundidade": 0.5}, 0.5),
    ("telhado", {"pontos": [[0, 0], [8, 6]], "forma": "plana", "beiral": 0.0, "espessura": 0.1}, 4.8),
    ("telhado", {"pontos": [[0, 0], [8, 6]], "forma": "duas águas", "montagem": "volume", "beiral": 0.0, "inclinacao": 45}, 8 * 6 * 3 / 2),
    ("telhado", {"pontos": [[0, 0], [8, 6]], "forma": "quatro águas", "montagem": "volume", "beiral": 0.0, "inclinacao": 45}, 54.0),
    ("escada", {"pontos": [[0, 0], [1, 0]], "largura": 1.0, "altura": 0.36, "piso": 0.3, "degraus": "maciços"}, 0.3 * 0.18 * 3),
])
def test_solidos(cena, tipo, extra, esperado):
    s, h = cena
    assert volume(E.criar(s, h, tipo, **extra)) == pytest.approx(esperado, rel=1e-3)


def test_porta_abre_vao_e_apagar_fecha(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2, altura=3.0)
    cheio = volume(p)
    porta = E.inserir_vao(s, h, "porta", p, QVector3D(2.0, -0.1, 1.0), largura=0.9, altura=2.1)
    assert porta.ifc["class"] == "IfcDoor"
    parede = E.por_id(s, E.dados(p)["id"])
    assert volume(parede) == pytest.approx(cheio - 0.9 * 2.1 * 0.2, rel=1e-3)
    E.apagar(s, h, porta)
    assert volume(parede) == pytest.approx(cheio, rel=1e-3)


def test_editar_espessura_leva_as_janelas(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.15, altura=3.0)
    E.inserir_vao(s, h, "janela", p, QVector3D(2.0, 0.075, 1.5), largura=1.2, altura=1.0, peitoril=1.0)
    nova = E.editar(s, h, p, espessura=0.25, altura=2.8)
    assert volume(nova) == pytest.approx(4 * 0.25 * 2.8 - 1.2 * 1.0 * 0.25, rel=1e-3)
    h.undo()
    assert volume(E.por_id(s, E.dados(p)["id"])) == pytest.approx(4 * 0.15 * 3 - 1.2 * 0.15, rel=1e-3)


def test_apagar_parede_leva_os_vaos(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    E.inserir_vao(s, h, "porta", p, QVector3D(2.0, 0.0, 1.0))
    E.apagar(s, h, p)
    assert s.groups == []


def test_parede_movida_mantem_posicao_ao_editar(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    m = QMatrix4x4()
    m.translate(10, 0, 0)
    p.xform = m * p.xform
    nova = E.editar(s, h, p, altura=2.5)
    assert nova.xform.map(QVector3D(0, 0, 0)).x() == pytest.approx(10)


def test_vao_maior_que_a_parede_e_recusado(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [1, 0]])
    with pytest.raises(ValueError):
        E.inserir_vao(s, h, "janela", p, QVector3D(0.5, 0, 1), largura=2.0)


@pytest.mark.parametrize("extra", [{"pontos": [[0, 0], [0, 0]]}, {"pontos": [[0, 0], [1, 0]], "espessura": 0},
                                   {"pontos": [[0, 0], [1, 0]], "altura": -1}])
def test_parametros_invalidos(cena, extra):
    s, h = cena
    with pytest.raises(ValueError):
        E.criar(s, h, "parede", **extra)
    assert s.groups == []


def test_pavimentos(cena):
    s, h = cena
    E.novo_pavimento(s, h, "1º andar", 3.0, 3.0)
    p = E.criar(s, h, "parede", pontos=[[0, 0], [1, 0]])
    assert p.layer == "1º andar"
    assert min(v.position.z() for v in p.mesh.vertices) == pytest.approx(3.0)


def test_biblioteca_toda_cria(cena):
    s, h = cena
    parede = E.criar(s, h, "parede", pontos=[[0, 0], [20, 0]], altura=3.5)
    for _cat, nome, tipo, params in E.BIBLIOTECA:
        if tipo == "janela_canto":                  # precisa do canto de duas paredes: test_formas_livres
            assert set(params) <= set(E.TIPOS[tipo][3]), nome
        elif tipo in ("porta", "janela"):
            g = E.inserir_vao(s, h, tipo, E.por_id(s, E.dados(parede)["id"]), QVector3D(10, 0, 1), **params)
            E.apagar(s, h, g)
        else:
            pontos = {"parede": [[0, 5], [3, 5]], "viga": [[0, 8], [3, 8]], "laje": [[0, 0], [1, 0], [1, 1]],
                      "telhado": [[0, 0], [3, 3]], "cortina": [[0, 14], [4, 14]],
                      "rampa": [[0, 20], [3, 20]],
                      "membrana": [[0, 0], [4, 0], [4, 3], [0, 3]], "morph": [[0, 0], [2, 0], [0, 2]],
                      "malha": [[0, 0], [4, 0], [4, 4], [0, 4], [2, 2]], "massa": [[0, 0], [3, 0], [3, 3]],
                      "subregiao": [[0, 0], [2, 0], [2, 2]], "divisa": [[0, 0], [20, 0], [20, 14], [0, 14]], "estacionamento": [[0, 30], [15, 30]], "trelica": [[0, 40], [12, 40]], "ambiente": [[0, 50], [4, 50], [4, 54], [0, 54]], "escada": [[0, 0], [1, 0]], "guarda": [[0, 12], [3, 12]],
                      # um traçado por modelo: igual no mesmo lugar não se repete
                      "moldura": [[0, 10], [2 + len(s.groups) / 1000, 10]]}.get(tipo)
            onde = {"ponto": [0, 0]} if tipo in ("pilar", "objeto", "luminaria") else {"pontos": pontos}
            if tipo == "malha":
                onde["cotas"] = [0, 0.5, 1, 0.2, 2]
            assert E.criar(s, h, tipo, **onde, **params).mesh.faces, nome


def test_ifc_vai_e_volta(cena, tmp_path):
    from archbim import ifc_importar
    from formats import ifc
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2, altura=3.0)
    E.inserir_vao(s, h, "porta", p, QVector3D(2.0, -0.1, 1.0))
    arquivo = tmp_path / "modelo.ifc"
    ifc.save_ifc(s, arquivo)
    grupos = ifc_importar.ler(arquivo)
    classes = sorted(g.ifc["class"] for g in grupos)
    assert classes == ["IfcDoor", "IfcWall"]
    parede = next(g for g in grupos if g.ifc["class"] == "IfcWall")
    zs = [v.position.z() for v in parede.mesh.vertices]
    xs = [v.position.x() for v in parede.mesh.vertices]
    assert (max(zs), max(xs) - min(xs)) == (pytest.approx(3.0, abs=1e-3), pytest.approx(4.0, abs=1e-3))
