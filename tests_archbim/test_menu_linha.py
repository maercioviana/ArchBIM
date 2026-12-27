# SPDX-License-Identifier: GPL-3.0-or-later
"""Segurar o clique numa linha: a caixa abre, e cada opção do ArchiCAD faz o que diz, com um passo de desfazer."""
import math

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QVector3D as V
from PySide6.QtTest import QTest

from archbim import janela_linha as J
from archbim import linha as L
from conftest import abrir_janela, fechar_janela
from tools.base import ToolContext


@pytest.fixture(scope="module")
def aberta(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


@pytest.fixture
def janela(aberta, monkeypatch):
    """Uma janela só para o arquivo (abrir leva segundos), com o desenho vazio a cada teste."""
    w, c = aberta
    w._activate_tool("select")
    m = c.cena.mesh
    for f in list(m.faces):
        m.remove_face(f)
    for e in list(m.edges):
        m.remove_edge(e)
    m.prune_orphan_vertices()
    c.cena.selection.clear()
    c.historia.undo_stack.clear()
    monkeypatch.setattr(J.FerramentaLinha, "multi", dict(L.MULTIPLICAR))
    return w, c


def abrir(c, e, pega, modo=None):
    vp = c.janela.viewport
    f = J.FerramentaLinha(c, e, V(*pega), vp.active_tool)
    vp.set_active_tool(f)
    if modo:
        f.escolher(modo)
    return f


def clicar(f, *pontos):
    vp = f.casca.janela.viewport
    for p in pontos:
        ctx = ToolContext(viewport=vp, world=V(*p), screen=QPointF(0, 0), snap=None, modifiers=Qt.NoModifier)
        f.on_hover(ctx)
        f.rubber_band_lines(), f.value_label(), f.status_clause()
        f.on_click(ctx)


def linha(c, a=(0, 0, 0), b=(4, 0, 0)):
    return c.cena.mesh.add_edge(V(*a), V(*b))


def tracos(c):
    r = lambda p: tuple(round(x, 3) + 0.0 for x in p.toTuple())  # noqa: E731
    return sorted(tuple(sorted((r(e.a), r(e.b)))) for e in c.cena.mesh.edges)


def quadrado(c, lado=4):
    ps = [V(0, 0, 0), V(lado, 0, 0), V(lado, lado, 0), V(0, lado, 0)]
    f = c.cena.mesh.add_face(ps)
    return f, c.cena.mesh.find_edge(f.loop[0], f.loop[1])


def test_segurar_abre_e_clicar_ou_arrastar_nao(janela):
    w, c = janela
    vp = w.viewport
    w._activate_tool("select")
    seta = vp.active_tool
    linha(c)
    c.cena.version += 1
    c.tres_d()
    w._on_zoom_extents()

    def pixel():                                           # os painéis se acomodam e a vista muda de tamanho
        tamanho = None
        while tamanho != vp.size():
            tamanho = vp.size()
            QTest.qWait(700)
        return QPointF(*vp._world_to_pixel(V(1, 0, 0))).toPoint()
    p = pixel()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, p)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, p)
    QTest.qWait(J.ESPERA + 150)
    assert vp.active_tool is seta
    p = pixel()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, p)
    QTest.qWait(J.ESPERA + 150)
    f = vp.active_tool
    assert isinstance(f, J.FerramentaLinha) and f.dialogo.isVisible() and f.modo == "no"
    assert (f.pega - V(1, 0, 0)).length() < 0.1
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, p)
    assert vp.active_tool is f and len(c.cena.mesh.edges) == 1
    assert [b.text() for b in f.dialogo.botoes.values()] == [
        "Inserir novo nó", "Curvar aresta", "Editar segmento usando tangente", "Arrastar", "Girar", "Espelhar", "Multiplicar…"]
    vp.escape()
    assert vp.active_tool is seta
    # do começo ao fim com o mouse: segurar, soltar, levar e clicar
    p = pixel()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, p)
    QTest.qWait(J.ESPERA + 150)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, p)
    alvo = QPointF(*vp._world_to_pixel(V(1.3, -0.9, 0))).toPoint()
    QTest.mouseMove(vp, alvo)
    QTest.qWait(100)
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, alvo)
    assert vp.active_tool is seta and len(c.cena.mesh.edges) == 2
    no = next(v.position for v in c.cena.mesh.vertices if len(v.edges) == 2)
    assert (no - V(1.3, -0.9, 0)).length() < 0.1


def test_novo_no_curva_e_tangente(janela):
    _w, c = janela
    e = linha(c)
    clicar(abrir(c, e, (1, 0, 0), "no"), (1, 2, 0))
    assert tracos(c) == [((0, 0, 0), (1, 2, 0)), ((1, 2, 0), (4, 0, 0))]
    c.historia.undo()
    assert tracos(c) == [((0, 0, 0), (4, 0, 0))]
    clicar(abrir(c, c.cena.mesh.edges[0], (1, 0, 0), "curva"), (2, 2, 0))
    arco = list(c.cena.mesh.edges)
    assert len(arco) == L.FACETAS and len({x.curve for x in arco}) == 1 and arco[0].curve is not None
    assert all(abs((x.a - V(2, 0, 0)).length() - 2) < 1e-3 for x in arco)
    # novo nó num arco: dois arcos
    clicar(abrir(c, arco[0], (2, 2, 0), "no"), (2, 3, 0))
    assert len({x.curve for x in c.cena.mesh.edges}) == 2
    c.historia.undo()
    c.historia.undo()
    f = abrir(c, c.cena.mesh.edges[0], (0.5, 0, 0), "tangente")
    clicar(f, (0, 1, 0))                                   # tangente a 90 graus: meia volta
    assert all(abs((x.a - V(2, 0, 0)).length() - 2) < 1e-3 for x in c.cena.mesh.edges)
    c.historia.undo()
    f = abrir(c, c.cena.mesh.edges[0], (1, 0, 0), "curva")
    f.cursor = V(2, -1, 0)
    f.on_value(c.janela.viewport, 1.0)
    assert "raio mínimo" in f.erro and len(c.cena.mesh.edges) == 1
    f.on_value(c.janela.viewport, 2.5)
    assert min(x.a.y() for x in c.cena.mesh.edges) == pytest.approx(-1.0, abs=1e-3)


def test_borda_de_face_e_quina_de_solido(janela):
    _w, c = janela
    _f, e = quadrado(c)
    clicar(abrir(c, e, (2, 0, 0), "no"), (2, -1, 0))
    assert len(c.cena.mesh.faces) == 1 and len(c.cena.mesh.faces[0].loop) == 5
    c.historia.undo()
    e = next(x for x in c.cena.mesh.edges if abs(x.a.y()) + abs(x.b.y()) < 1e-6)
    clicar(abrir(c, e, (2, 0, 0), "curva"), (2, -1, 0))
    assert len(c.cena.mesh.faces[0].loop) == 3 + L.FACETAS
    c.historia.undo()
    c.cena.mesh.add_face([V(0, 0, 0), V(4, 0, 0), V(4, 0, 3), V(0, 0, 3)])
    e = next(x for x in c.cena.mesh.edges if len(x.faces) == 2)
    f = abrir(c, e, (2, 0, 0))
    assert f.modo == "arrastar" and not f.dialogo.botoes["curva"].isEnabled()


def test_arrastar_girar_e_espelhar(janela):
    _w, c = janela
    base = ((0, 0, 0), (4, 0, 0))
    e = linha(c)
    linha(c, (4, 0, 0), (4, 3, 0))
    vizinha = ((4, 0, 0), (4, 3, 0))
    clicar(abrir(c, e, (1, 0, 0), "arrastar"), (1, 5, 0))
    assert tracos(c) == [((0, 5, 0), (4, 5, 0)), vizinha]
    c.historia.undo()

    def de_novo(modo):
        x = next(x for x in c.cena.mesh.edges if x.a.y() == x.b.y())
        return abrir(c, x, (1, 0, 0), modo)
    clicar(de_novo("arrastar_copia"), (1, 5, 0))
    assert tracos(c) == [base, ((0, 5, 0), (4, 5, 0)), vizinha]
    c.historia.undo()
    f = de_novo("arrastar_copias")
    clicar(f, (1, 5, 0), (1, 6, 0))
    assert len(tracos(c)) == 4 and c.janela.viewport.active_tool is f
    f.on_key(c.janela.viewport, Qt.Key_Return, Qt.NoModifier)
    assert c.janela.viewport.active_tool is not f
    c.historia.undo()
    c.historia.undo()
    f = de_novo("girar")
    clicar(f, (0, 0, 0), (1, 0, 0))
    f.on_value(c.janela.viewport, 90)
    assert ((0, 0, 0), (0, 4, 0)) in tracos(c) and base not in tracos(c)
    c.historia.undo()
    f = de_novo("girar_copias")
    clicar(f, (0, 0, 0), (1, 0, 0), (0, 1, 0), (-1, 0, 0))
    assert {base, ((0, 0, 0), (0, 4, 0)), ((-4, 0, 0), (0, 0, 0))} <= set(tracos(c))
    c.historia.undo()
    c.historia.undo()
    clicar(de_novo("espelhar"), (0, 1, 0), (1, 1, 0))
    assert tracos(c) == [((0, 2, 0), (4, 2, 0)), vizinha] or ((0, 2, 0), (4, 2, 0)) in tracos(c) and base not in tracos(c)
    c.historia.undo()
    clicar(de_novo("espelhar_copia"), (-1, 0, 0), (-1, 1, 0))
    assert {base, ((-6, 0, 0), (-2, 0, 0))} <= set(tracos(c))


def test_face_selecionada_vai_junto(janela):
    _w, c = janela
    face, e = quadrado(c, 1)
    c.cena.select([face, e])
    clicar(abrir(c, e, (0, 0, 0), "arrastar_copia"), (3, 0, 0))
    assert len(c.cena.mesh.faces) == 2 and len(c.cena.mesh.edges) == 8
    c.historia.undo()
    c.cena.select([c.cena.mesh.faces[0]])
    c.cena.selection.add(c.cena.mesh.edges[0])
    clicar(abrir(c, c.cena.mesh.edges[0], (0, 0, 0), "espelhar_copia"), (2, 0, 0), (2, 1, 0))
    assert len(c.cena.mesh.faces) == 2 and all(f.normal().z() > 0.9 for f in c.cena.mesh.faces)


def test_elevar(janela, monkeypatch):
    _w, c = janela
    e = linha(c)
    monkeypatch.setattr(c, "_perguntar", lambda *_: {"dz": 2.5})
    abrir(c, e, (1, 0, 0), "elevar")
    assert tracos(c) == [((0, 0, 2.5), (4, 0, 2.5))]


@pytest.mark.parametrize("p,cliques,esperado", [
    ({"metodo": "inc_ext"}, [(0, 1, 0), (0, 3.5, 0)], [1, 2, 3]),
    ({"metodo": "inc", "copias": 2}, [(0, 1.5, 0)], [1.5, 3]),
    ({"metodo": "ext", "espaco": 2.0}, [(0, 5, 0)], [2, 4]),
    ({"metodo": "dist", "copias": 4}, [(0, 4, 0)], [1, 2, 3, 4]),
    ({"metodo": "dist", "copias": 4, "menos1": True}, [(0, 4, 0)], [1, 2, 3]),
    ({"tipo": "elevar", "metodo": "inc", "copias": 2, "dz": 3.0}, [], [0, 0]),
    ({"tipo": "matriz", "metodo": "inc", "copias": 1, "copias2": 2}, [(5, 0, 0), (0, 1, 0)], [0, 1, 1, 2, 2]),
])
def test_multiplicar(janela, monkeypatch, p, cliques, esperado):
    _w, c = janela
    e = linha(c)
    monkeypatch.setattr(J.JanelaMultiplicar, "exec", lambda self: 1)
    J.FerramentaLinha.multi = {**L.MULTIPLICAR, **p}
    clicar(abrir(c, e, (0, 0, 0), "multiplicar"), *cliques)
    novos = tracos(c)
    novos.remove(((0, 0, 0), (4, 0, 0)))
    assert sorted(t[0][1] for t in novos) == pytest.approx(esperado)
    if p.get("tipo") == "elevar":
        assert sorted(t[0][2] for t in novos) == [3, 6]
    c.historia.undo()
    assert len(tracos(c)) == 1


def test_multiplicar_em_volta_e_no_caminho(janela, monkeypatch):
    _w, c = janela
    m = c.cena.mesh
    monkeypatch.setattr(J.JanelaMultiplicar, "exec", lambda self: 1)
    e = linha(c, (1, 0, 0), (2, 0, 0))
    J.FerramentaLinha.multi = {**L.MULTIPLICAR, "tipo": "girar", "metodo": "dist", "copias": 4, "menos1": True, "giro": "caminho"}
    f = abrir(c, e, (1, 0, 0), "multiplicar")
    clicar(f, (0, 0, 0), (1, 0, 0))
    f.on_value(c.janela.viewport, 360)
    assert len(m.edges) == 4 and any(abs(x.a.y() + 1) < 1e-2 or abs(x.b.y() + 1) < 1e-2 for x in m.edges)
    c.historia.undo()
    # caminho em L: 2 m para a direita e 2 m para cima; a cópia do canto em diante vira com ele
    linha(c, (0, 5, 0), (2, 5, 0))
    alvo = linha(c, (2, 5, 0), (2, 7, 0))
    e = linha(c, (0, 5, 0), (0, 4, 0))
    J.FerramentaLinha.multi = {**L.MULTIPLICAR, "metodo": "ext", "espaco": 1.5, "caminho": True, "giro": "caminho"}
    f = abrir(c, e, (0, 5, 0), "multiplicar")
    assert f._pede_linha() and f.start_point is None
    monkeypatch.setattr(c.janela.viewport, "pick_visible_edge", lambda *_: alvo)
    antes = len(m.edges)
    clicar(f, (2, 6, 0), (2, 7, 0))
    assert f.erro == "" and len(m.edges) > antes
    t = tracos(c)
    assert ((1.5, 4, 0), (1.5, 5, 0)) in t and ((2, 6, 0), (3, 6, 0)) in t


def test_caixa_multiplicar(app):
    d = J.JanelaMultiplicar(None, dict(L.MULTIPLICAR))
    assert d.medidas() == L.MULTIPLICAR and not d.giros["caminho"].isEnabled()
    d.marcar(d.tipo, "elevar")
    d._mudou()
    assert d.medidas()["metodo"] == "inc" and not d.ok.isEnabled()
    d.dz.setValue(3)
    assert d.ok.isEnabled()
    d.marcar(d.tipo, "matriz")
    d._mudou()
    assert not d.copias2.isHidden() and not d.caixa_giro.isEnabled()


def test_giro_aleatorio_nao_treme():
    p = {**L.MULTIPLICAR, "metodo": "inc", "copias": 3, "giro": "aleatorio"}
    um, dois = (L.em_linha(p, V(), V(0, 0, 1), V(1, 0, 0), [1.0]) for _ in range(2))
    assert um == dois and math.isclose(um[2].map(V()).x(), 3, abs_tol=1e-4)
