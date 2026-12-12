# SPDX-License-Identifier: GPL-3.0-or-later
"""Captura de eixos, ortogonal, parâmetros novos, furo dos vãos e bibliotecas."""
import math

import pytest
from PySide6.QtGui import QVector3D

from archbim import bibliotecas
from archbim import elementos as E
from archbim import geometria as G
from archbim.ferramentas import capturar_eixo, ortogonal, trechos_de_eixo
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


def test_ortogonal():
    assert ortogonal((1, 1), (4, 1.7)) == (4, 1)
    assert ortogonal((1, 1), (1.3, -2)) == (1, -2)


def test_captura_ponta_eixo_e_cruzamento(cena):
    s, h = cena
    E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], referencia="face direita", espessura=0.2)
    trechos = trechos_de_eixo(s)
    assert trechos == [((0, pytest.approx(0.1)), (4, pytest.approx(0.1)))]
    assert capturar_eixo(trechos, (3.9, 0.15), 0.2) == pytest.approx((4, 0.1))          # ponta
    assert capturar_eixo(trechos, (2.0, 0.2), 0.2) == pytest.approx((2.0, 0.1))         # pé no eixo
    assert capturar_eixo(trechos, (2.0, 0.2), 0.2, de=(2.0, 3.0)) == pytest.approx((2.0, 0.1))   # em esquadro
    assert capturar_eixo(trechos, (2.0, 1.0), 0.2) is None


@pytest.mark.parametrize("ref,y", [("eixo", (-0.1, 0.1)), ("face esquerda", (-0.2, 0.0)),
                                   ("face direita", (0.0, 0.2))])
def test_linha_de_referencia_e_elevacao(cena, ref, y):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2, altura=3.0, referencia=ref, elevacao=0.5)
    ys = [v.position.y() for v in p.mesh.vertices]
    zs = [v.position.z() for v in p.mesh.vertices]
    assert (min(ys), max(ys)) == pytest.approx(y)
    assert (min(zs), max(zs)) == pytest.approx((0.5, 3.5))
    porta = E.inserir_vao(s, h, "porta", p, QVector3D(2, y[0], 1.5))
    assert porta.xform.map(QVector3D(0, 0, 0)).z() == pytest.approx(0.5)
    assert volume(E.por_id(s, E.dados(p)["id"])) == pytest.approx((4 * 3 - 0.8 * 2.1) * 0.2, rel=1e-3)


def test_guarnicao_e_folha_aberta_nao_aumentam_o_furo(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2, altura=3.0)
    E.inserir_vao(s, h, "porta", p, QVector3D(2, -0.1, 1), guarnicao=0.07, graus=90.0, visor=True)
    assert volume(E.por_id(s, E.dados(p)["id"])) == pytest.approx((4 * 3 - 0.8 * 2.1) * 0.2, rel=1e-3)


@pytest.mark.parametrize("tipo,extra", [
    ("porta", {"abertura": "de correr", "folhas": 2, "graus": 45.0}),
    ("porta", {"abertura": "vão livre"}),
    ("porta", {"altura": 2.6, "bandeira": 0.4, "sentido": "direita", "graus": 30.0}),
    ("janela", {"esquadria": "maxim-ar", "graus": 30.0, "pingadeira": 0.05}),
    ("janela", {"esquadria": "de abrir", "graus": 60.0, "travessas": 2, "guarnicao": 0.05}),
    ("janela", {"esquadria": "fixa", "folhas": 3}),
])
def test_modelos_de_vao(cena, tipo, extra):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]], altura=3.0)
    assert E.inserir_vao(s, h, tipo, p, QVector3D(3, 0, 1.5), **extra).mesh.faces


@pytest.mark.parametrize("secao", G.SECOES)
def test_secoes_sao_solidos_fechados(cena, secao):
    s, h = cena
    b, hh, a, m = 0.1, 0.2, 0.01, 0.02
    area = {"retangular": b * hh, "circular": 12 * math.sin(math.pi / 12) * (b / 2) ** 2,
            "perfil I": 2 * b * m + (hh - 2 * m) * a, "perfil U": 2 * b * m + (hh - 2 * m) * a,
            "cantoneira L": b * m + (hh - m) * a, "perfil T": b * m + (hh - m) * a,
            "tubo retangular": b * hh - (b - 2 * a) * (hh - 2 * a),
            "tubo circular": 12 * math.sin(math.pi / 12) * ((b / 2) ** 2 - (b / 2 - a) ** 2)}[secao]
    g = E.criar(s, h, "pilar", ponto=[0, 0], secao=secao, largura=b, profundidade=hh, alma=a, mesa=m, altura=2.0)
    assert volume(g) == pytest.approx(area * 2, rel=1e-3)


def test_chapa_cor_nome_e_telhado_de_uma_agua(cena):
    s, h = cena
    g = E.criar(s, h, "pilar", ponto=[0, 0], largura=0.2, profundidade=0.2, altura=1.0, chapa=0.01,
                cor="#ff0000", nome="P1")
    assert g.name == "P1" and next(iter(g.mesh.faces)).attrs["color"] == (1.0, 0.0, 0.0, 1.0)
    assert min(v.position.z() for v in g.mesh.vertices) == pytest.approx(-0.01)
    t = E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]], forma="uma água", beiral=0.0, inclinacao=45,
               montagem="volume")
    assert volume(t) == pytest.approx(8 * 6 * 6 / 2, rel=1e-3)


def test_escada_vazada_com_guarda_corpo(cena):
    s, h = cena
    g = E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], altura=2.88, degraus="vazados", guarda_corpo="ambos")
    assert max(v.position.z() for v in g.mesh.vertices) == pytest.approx(2.88 + 0.18 + 0.9, abs=0.02)


def test_editar_comprimento_posicao_e_face(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    v = E.inserir_vao(s, h, "janela", p, QVector3D(2, 0.07, 1.5))
    lado = E.dados(v)["lado"]
    v = E.editar(s, h, v, posicao=1.0, inverter_face=True)
    assert (E.dados(v)["posicao"], E.dados(v)["lado"]) == (1.0, -lado)
    nova = E.editar(s, h, E.por_id(s, E.dados(p)["id"]), comprimento=6.0)
    assert E.dados(nova)["pontos"][1] == [6.0, 0.0] and "comprimento" not in E.dados(nova)
    c = E.criar(s, h, "pilar", ponto=[0, 0])
    assert E.dados(E.editar(s, h, c, x=2.5))["ponto"] == [2.5, 0]


def test_elemento_da_versao_anterior_ainda_edita(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    for chave in ("referencia", "elevacao", "nome", "cor"):
        del E.dados(p)[chave]
    assert E.editar(s, h, p, altura=2.5).mesh.faces


def test_biblioteca_ampla():
    assert len(E.BIBLIOTECA) > 200
    assert {t for _c, _n, t, _p in E.BIBLIOTECA} == set(E.TIPOS) - {"anotacao"}      # a anotação nasce na aba Documentação


def test_pasta_de_arquivos(tmp_path):
    from formats import skp_out
    s = Scene()
    E.criar(s, History(s), "pilar", ponto=[0, 0])
    (tmp_path / "sub").mkdir()
    skp_out.save_skp(s, tmp_path / "sub" / "peca.skp")
    (tmp_path / "familia.rfa").write_bytes(b"x")
    conteudo = bibliotecas.listar(tmp_path)
    assert conteudo["arquivos"] == [] and [a.name for a in conteudo["pastas"]["sub"]["arquivos"]] == ["peca.skp"]
    destino = Scene()
    assert bibliotecas.componente(destino, tmp_path / "sub" / "peca.skp") is not None
