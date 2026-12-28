# SPDX-License-Identifier: GPL-3.0-or-later
"""Método geométrico das paredes: reta, curvas, trapezoidal e poligonal, com união, vãos e edição."""
import math
from types import SimpleNamespace

import pytest
from PySide6.QtGui import QVector3D as V

from archbim import documentacao as DOC
from archbim import elementos as E
from archbim import ferramentas as F
from archbim import formas_parede as FP
from archbim import formulario
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def _vista(s, h):
    return SimpleNamespace(scene=s, history=h, flash_status=lambda *a: s.__dict__.setdefault("avisos", []).append(a[0]),
                           update=lambda: None)


def _desenhar(s, h, metodo, pontos, **params):
    vp = _vista(s, h)
    t = F.FerramentaBIM("parede", SimpleNamespace(viewport=vp), {"metodo": metodo, "altura": 2.8, "espessura": 0.2, **params})
    for p in pontos:
        t._ponto(vp, p)
    if t.cliques == 0:
        t.terminar(vp)
    return [g for g, d in E.todos(s) if d["tipo"] == "parede"]


def _fechada(g):
    """Sólido sem furo na casca: cada aresta com as faces casadas."""
    return all(len(a.faces) != 1 for a in g.mesh.edges)


def test_reta_faz_uma_parede_com_dois_cliques(cena):
    ps = _desenhar(*cena, "reta", [(0, 0), (4, 0), (4, 3), (0, 3)])
    assert len(ps) == 2 and all(len(E.dados(g)["pontos"]) == 2 for g in ps)


@pytest.mark.parametrize("metodo, pontos", [
    ("curva: centro e raio", [(0, 0), (4, 0), (0, 4)]),
    ("curva: três pontos", [(4, 0), (4 * math.cos(.7), 4 * math.sin(.7)), (0, 4)]),
    ("curva: tangente", [(4, 0), (4, 1), (0, 4)])])
def test_as_tres_formas_dao_o_mesmo_arco(cena, metodo, pontos):
    (g,) = _desenhar(*cena, metodo, pontos)
    d = E.dados(g)
    cx, cy, r, _a, giro = FP.do_tracado(d["pontos"])
    assert (cx, cy, r, abs(math.degrees(giro))) == pytest.approx((0, 0, 4, 90), abs=1e-6)
    assert DOC.volume_do_grupo(g) == pytest.approx(math.pi / 2 * 4 * 0.2 * 2.8, rel=5e-3)
    assert _fechada(g)
    faceta = [a for a in g.mesh.edges if a.soft]
    assert len(faceta) == 2 * (len(d["pontos"]) - 2)            # só as emendas entre facetas somem


def test_circulo_inteiro_fecha(cena):
    (g,) = _desenhar(*cena, "curva: centro e raio", [(1, 1), (3, 1), (3, 1)])
    d = E.dados(g)
    assert d["fechada"] and formulario.extras_de(d)["arco_graus"] == pytest.approx(360)
    assert DOC.volume_do_grupo(g) == pytest.approx(math.pi * 4 * 0.2 * 2.8, rel=1e-2)


def test_centro_e_raio_passa_de_meia_volta_com_o_cursor(cena):
    s, h = cena
    vp = _vista(s, h)
    t = F.FerramentaBIM("parede", SimpleNamespace(viewport=vp), {"metodo": "curva: centro e raio"})
    t._ponto(vp, (0, 0))
    t._ponto(vp, (3, 0))
    for a in range(10, 271, 20):
        t._girar((3 * math.cos(math.radians(a)), 3 * math.sin(math.radians(a))))
    t._ponto(vp, (0, -3))
    assert formulario.extras_de(E.todos(s)[0][1])["arco_graus"] == pytest.approx(270)


def test_porta_na_curva_ganha_faceta_e_acompanha_o_raio(cena):
    s, h = cena
    (g,) = _desenhar(s, h, "curva: centro e raio", [(0, 0), (4, 0), (0, 4)])
    meio = 4 / math.sqrt(2)
    E.inserir_vao(s, h, "porta", g, V(meio, meio, 0), largura=0.9)
    E.inserir_vao(s, h, "janela", E.todos(s)[0][0], V(4 * math.cos(.3), 4 * math.sin(.3), 1), largura=1.0)
    (p,) = [x for x, d in E.todos(s) if d["tipo"] == "parede"]
    vaos = E.vaos_de(s, p)
    assert len(vaos) == 2
    porta = next(v for v in vaos if E.dados(v)["tipo"] == "porta")
    centro = porta.xform.map(V(0.45, 0, -0.1))
    assert (centro.x(), centro.y()) == pytest.approx((meio, meio), abs=0.04)
    nova = E.editar(s, h, p, raio_arco=6.0)
    porta = next(v for v in E.vaos_de(s, nova) if E.dados(v)["tipo"] == "porta")
    centro = porta.xform.map(V(0.45, 0, -0.1))
    assert math.atan2(centro.y(), centro.x()) == pytest.approx(math.pi / 4, abs=0.02)
    assert math.hypot(centro.x(), centro.y()) == pytest.approx(6, abs=0.06)
    larga = E.editar(s, h, porta, largura=1.6)
    assert E.dados(larga)["largura"] == 1.6
    with pytest.raises(ValueError, match="não cabe"):
        E.editar(s, h, larga, largura=12.0)
    for _ in range(5):
        h.undo()
    assert not E.todos(s)


def test_curva_une_com_a_reta(cena):
    s, h = cena
    _desenhar(s, h, "curva: tangente", [(4, 0), (4, 1), (0, 4)])
    E.criar_varios(s, h, "parede", [{"pontos": [[4, -3], [4, 0]], "espessura": 0.2, "altura": 2.8}])
    a, b = [g for g, _d in E.todos(s)]
    assert a.ext["archbim_juntas"] and b.ext["archbim_juntas"]
    assert DOC.volume_do_grupo(a) + DOC.volume_do_grupo(b) == pytest.approx((math.pi / 2 * 4 + 3) * .2 * 2.8, rel=5e-3)
    assert any(e.soft for e in a.mesh.edges)
    curva = next(g for g, d in E.todos(s) if d.get("forma_planta") == "curva")
    E.inserir_vao(s, h, "janela", curva, V(3.9, 1.0, 1.2))      # muda a primeira faceta, quase em linha com a reta
    pontas = [{(round(v.position.x(), 5), round(v.position.y(), 5)) for v in g.mesh.vertices if abs(v.position.y()) < 0.05}
              for g, d in E.todos(s) if d["tipo"] == "parede"]
    assert pontas[0] == pontas[1] and len(pontas[0]) == 2       # as faces se encontram: a planta pinta o corte inteiro


def test_trapezoidal(cena):
    s, h = cena
    (g,) = _desenhar(s, h, "trapezoidal", [(5, 0), (0, 0)], espessura_fim=0.5, referencia="face esquerda")
    d = E.dados(g)
    assert (d["pontos"][0], d["espessura"], d["espessura_fim"]) == ([0, 0], 0.5, 0.2)       # invertida, com as pontas certas
    assert DOC.volume_do_grupo(g) == pytest.approx(5 * 0.35 * 2.8, rel=1e-6)
    assert max(v.position.y() for v in g.mesh.vertices) == pytest.approx(0, abs=1e-6)        # a face de referência é reta
    with pytest.raises(ValueError, match="trapezoidal"):
        E.inserir_vao(s, h, "porta", g, V(2, 0, 0))
    E.criar_varios(s, h, "parede", [{"pontos": [[2.5, -3], [2.5, -0.2]], "espessura": 0.15, "altura": 2.8}])
    g, t = [x for x, _d in E.todos(s)]
    assert _fechada(g) and _fechada(t)
    # a face de baixo no meio do vão está a 35 cm: a outra termina nela, sem fresta nem sobra
    assert DOC.volume_do_grupo(g) + DOC.volume_do_grupo(t) == pytest.approx(5 * .35 * 2.8 + (3 - .35) * .15 * 2.8, rel=1e-4)


def test_trapezoidal_so_vale_no_seu_metodo(cena):
    ps = _desenhar(*cena, "poligonal", [(0, 0), (4, 0), (4, 3)], espessura_fim=0.5)
    assert len(ps) == 2 and not any(E.dados(g).get("espessura_fim") for g in ps)


def test_contorno_recebe_parede_e_recusa_porta(cena):
    s, h = cena
    (g,) = _desenhar(s, h, "contorno", [(0, 0), (3, 0), (3, .3), (1, .8), (0, .8)], estrutura="composta")
    area = 0.8 * 1 + (0.8 + 0.3) / 2 * 2
    assert DOC.volume_do_grupo(g) == pytest.approx(area * 2.8, rel=1e-6)
    with pytest.raises(ValueError, match="poligonal"):
        E.inserir_vao(s, h, "porta", g, V(1, 0, 0))
    E.criar_varios(s, h, "parede", [{"pontos": [[0.5, 3], [0.5, 0.8]], "espessura": 0.15, "altura": 2.8}])
    g, t = [x for x, _d in E.todos(s)]
    assert t.ext["archbim_juntas"] and DOC.volume_do_grupo(t) == pytest.approx(2.2 * .15 * 2.8, rel=1e-4)
    alta = E.editar(s, h, g, altura=3.5)
    assert DOC.volume_do_grupo(alta) == pytest.approx(area * 3.5, rel=1e-3)
    with pytest.raises(ValueError):
        E.criar(s, h, "parede", pontos=[[0, 0], [1, 1], [1, 0], [0, 1]], fechada=True, forma_planta="poligonal")


def test_barra_mostra_o_metodo_e_a_espessura_do_fim(app):
    from PySide6.QtWidgets import QApplication, QComboBox
    from conftest import abrir_janela, fechar_janela
    w, c = abrir_janela()
    try:
        c.ferramenta("parede")
        metodo = c.criacao_rolagem.widget().findChild(QComboBox, "metodo")
        assert [metodo.itemText(i) for i in range(metodo.count())] == list(F.METODOS["parede"])
        assert "espessura_fim" not in c.campos
        metodo.setCurrentText("trapezoidal")
        QApplication.processEvents()
        QApplication.processEvents()
        assert c.campos["espessura_fim"]() == pytest.approx(0.30) and w.viewport.active_tool.cliques == 2
        c.parametros["parede"]["metodo"] = "poligonal"
    finally:
        w.viewport.set_active_tool(None)
        fechar_janela(w)
