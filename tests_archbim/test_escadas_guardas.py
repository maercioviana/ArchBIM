# SPDX-License-Identifier: GPL-3.0-or-later
"""Escadas por tipo, guarda-corpo, corrimão e o metro linear da lista de materiais."""
import math

import pytest

from archbim import elementos as E
from archbim import escadas as ES
from archbim import guarda as GD
from archbim import materiais as MAT
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def alturas(g):
    return [v.position.z() for v in g.mesh.vertices]


@pytest.mark.parametrize("forma", ES.FORMAS)
@pytest.mark.parametrize("modo", ES.DEGRAUS)
@pytest.mark.parametrize("lado", ["esquerda", "direita"])
def test_todo_tipo_chega_na_altura(cena, forma, modo, lado):
    s, h = cena
    g = E.criar(s, h, "escada", pontos=[[0, 0], [0, 1]], altura=2.8, tipo_escada=forma, degraus=modo,
                lado_curva=lado, bocel=0.02, apoio="longarinas laterais", espessura_degrau=0.04)
    assert min(alturas(g)) == pytest.approx(0, abs=1e-4)
    assert max(alturas(g)) == pytest.approx(2.8, abs=1e-4)
    # com guarda-corpo o corrimão fica 0,90 m acima da linha dos bocéis (um espelho acima da chegada)
    g = E.editar(s, h, g, guarda_corpo="ambos")
    assert max(alturas(g)) == pytest.approx(2.8 + 2.8 / 16 + 0.9, abs=1e-3)


def test_curva_vai_para_o_lado_pedido(cena):
    s, h = cena
    for forma in ("em L", "em U"):
        for lado, sinal in (("esquerda", 1), ("direita", -1)):
            g = E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], altura=2.8, tipo_escada=forma, lado_curva=lado)
            ys = [v.position.y() * sinal for v in g.mesh.vertices]
            assert max(ys) > 1.0 and min(ys) == pytest.approx(-0.5, abs=1e-4), (forma, lado)


def test_numero_de_degraus_e_resumo():
    p = {"altura": 2.8, "piso": 0.28, "espelho_max": 0.18, "largura": 1.0}
    assert ES.passos(p) == (16, pytest.approx(0.175))
    assert ES.resumo(p) == "16 degraus · espelho 17,5 cm · 2e+p = 63 cm"
    assert ES.passos({**p, "numero_degraus": 14})[0] == 14
    with pytest.raises(ValueError):
        ES.planta({**p, "numero_degraus": 2, "tipo_escada": "em L"})


def test_balaustres_respeitam_o_vao():
    m = GD.PRONTOS[GD.PADRAO]
    pecas = GD.pecas([(0, 0, 0), (2.4, 0, 0)], False, m)
    finos = []
    for faces, _cor in pecas:
        xs = [p[0] for f in faces for p in f]
        if max(xs) - min(xs) <= m["montante"] + 1e-6:
            finos.append((min(xs), max(xs)))
    finos.sort()
    assert len(finos) > 15
    assert max(b[0] - a[1] for a, b in zip(finos, finos[1:])) <= m["vao_balaustre"] + 1e-6


def test_guarda_desenhado_edita_e_conta_metros(cena):
    s, h = cena
    g = E.criar(s, h, "guarda", pontos=[[0, 0], [3, 0], [3, 4]], cotas=[0.0, 0.0, 3.0])
    assert max(alturas(g)) == pytest.approx(3.0 + 1.05, abs=1e-3) and g.ifc["class"] == "IfcRailing"
    nome, secao, metros, n = E.lineares(s)[0]
    assert (nome, n) == ("Guarda-corpo balaústres de metal", 1)
    assert metros == pytest.approx(3 + 5) and secao == (0.05, 0.05)
    g = E.editar(s, h, g, modelo_guarda="corrimão de madeira")
    d = E.dados(g)
    assert (d["uso"], d["altura_guarda"], d["acabamento"]) == ("corrimão", 0.92, "madeira")
    assert E.dados(E.editar(s, h, g, altura_guarda=1.1))["altura_guarda"] == 1.1


def test_guarda_no_contorno_da_laje(cena):
    s, h = cena
    laje = E.criar(s, h, "laje", pontos=[[0, 0], [0, 3], [4, 3], [4, 0]], nivel=2.8)      # sentido horário
    topo = max(alturas(laje))
    g = E.guarda_na_laje(s, h, (2, 1.5))
    assert min(alturas(g)) == pytest.approx(topo, abs=1e-4)
    xs = [v.position.x() for v in g.mesh.vertices]
    assert 0 < min(xs) < 0.05 and 3.95 < max(xs) < 4                    # por dentro da borda
    assert E.lineares(s)[0][2] == pytest.approx(2 * (3.91 + 2.91), abs=1e-3)
    with pytest.raises(ValueError):
        E.guarda_na_laje(s, h, (9, 9))


def test_metro_linear_na_lista(cena):
    s, h = cena
    E.criar(s, h, "moldura", pontos=[[0, 0], [4, 0]])
    E.criar(s, h, "moldura", pontos=[[0, 1], [2, 1]])
    E.criar(s, h, "escada", pontos=[[0, 5], [1, 5]], altura=2.8, guarda_corpo="esquerdo")
    lista = E.lineares(s)
    assert lista[1] == ("Rodapé reto 7 cm", (0.015, 0.07), pytest.approx(6.0), 2)
    assert lista[0][0] == "Guarda-corpo balaústres de metal (escada)"
    assert lista[0][2] == pytest.approx(math.hypot(16 * 0.28, 16 * 0.175))
    tabela = MAT.linhas([], [], [], lista, perda=10)
    assert tabela[0][0].startswith("METRO LINEAR") and len(tabela) == 3
    assert tabela[2][:5] == ["Rodapé reto 7 cm", "1,5 x 7,0", "6,00", "2", "6,60"]


def test_modelo_do_usuario(cena, monkeypatch, tmp_path):
    monkeypatch.setattr(GD, "user_log_dir", lambda: tmp_path)
    GD.salvar_modelo("meu", {**GD.PRONTOS["vidro temperado"], "altura_guarda": 1.2})
    E.atualizar_modelos()
    assert "meu" in E.ESCOLHAS["modelo_guarda"]
    s, h = cena
    g = E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], altura=2.8, guarda_corpo="ambos")
    g = E.editar(s, h, g, modelo_guarda="meu")
    assert E.dados(g)["altura_guarda"] == 1.2 and E.dados(g)["guarda_dados"]["fechamento"] == "vidro"
    with pytest.raises(ValueError):
        GD.salvar_modelo("vidro temperado", GD.PRONTOS["vidro temperado"])
    with pytest.raises(ValueError):
        GD.salvar_modelo("x", {**GD.PRONTOS[GD.PADRAO], "altura_guarda": 0.05})
    GD.excluir_modelo("meu")
    E.atualizar_modelos()
    assert E.editar(s, h, g, altura_guarda=1.0)                # o projeto guarda as medidas
