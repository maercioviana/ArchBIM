# SPDX-License-Identifier: GPL-3.0-or-later
"""Laje por paredes: contorno pela face externa, pelo eixo ou pela face interna; piso e teto."""
import pytest

from archbim import elementos as E
from archbim import laje_paredes as LP
from core.history import History
from core.scene import Scene


def _caixa(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)


@pytest.fixture
def sala():
    """Quatro paredes soltas de 20 cm, eixos de (0, 0) a (4, 3), encontradas pelo eixo."""
    s = Scene()
    h = History(s)
    for a, b in (((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 3)), ((0, 3), (0, 0))):
        E.criar(s, h, "parede", pontos=[list(a), list(b)], espessura=0.2)
    return s, h


@pytest.mark.parametrize("modo,caixa", [("face externa", (-0.1, -0.1, 4.1, 3.1)), ("eixo", (0, 0, 4, 3)),
                                        ("face interna", (0.1, 0.1, 3.9, 2.9))])
def test_contornos(sala, modo, caixa):
    s, _h = sala
    pts = LP.contorno(E.todos(s), modo)
    assert len(pts) == 4 and _caixa(pts) == caixa


def test_parede_fechada_de_um_traco_so(sala):
    s = Scene()
    E.criar(s, History(s), "parede", pontos=[[0, 0], [5, 0], [5, 5], [0, 5]], fechada=True, espessura=0.1)
    assert _caixa(LP.contorno(E.todos(s), "face interna")) == (0.05, 0.05, 4.95, 4.95)


def test_contorno_aberto_avisa(sala):
    s, _h = sala
    tres = [x for x in E.todos(s)][:3]
    with pytest.raises(ValueError, match="não fecham"):
        LP.contorno(tres)


def test_piso_e_teto_no_pavimento_das_paredes(sala):
    s, h = sala
    grupos = LP.criar(s, h, E.todos(s), "face externa", "piso e teto", espessura=0.12)
    assert len(grupos) == 2

    def zs(g):
        return [v.position.z() for v in g.mesh.vertices]
    piso, teto = grupos
    assert max(zs(piso)) == pytest.approx(0.0) and min(zs(piso)) == pytest.approx(-0.12)
    assert min(zs(teto)) == pytest.approx(3.0) and max(zs(teto)) == pytest.approx(3.12)
    h.undo()
    assert not [d for _g, d in E.todos(s) if d["tipo"] == "laje"]      # um Ctrl+Z desfaz as duas


def test_pela_ferramenta_clicando_as_paredes_e_enter(app):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QVector3D as V
    from conftest import abrir_janela, fechar_janela
    from tools.base import ToolContext
    w, c = abrir_janela()
    s, h = c.cena, c.historia
    for a, b in (((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 3)), ((0, 3), (0, 0))):
        E.criar(s, h, "parede", pontos=[list(a), list(b)], espessura=0.2)
    avisos = []
    c._avisar = avisos.append
    c._perguntar = lambda titulo, campos: {"modo": "face interna", "quais": "piso", "espessura": 0.1}
    s.selection.clear()                                         # a última parede criada fica selecionada
    c.parametros["laje"]["metodo"] = "por paredes"
    c.ferramenta("laje")
    vp = w.viewport
    for x, y in ((2, 0), (4, 1.5), (2, 3)):                    # três: ainda não fecha
        vp.active_tool.on_click(ToolContext(vp, V(x, y, 0), QPointF(0, 0), Qt.NoModifier, None))
    vp.active_tool.on_key(vp, Qt.Key_Return, Qt.NoModifier)
    assert avisos and "não fecham" in avisos[-1]
    vp.active_tool.on_click(ToolContext(vp, V(0, 1.5, 0), QPointF(0, 0), Qt.NoModifier, None))
    vp.active_tool.on_key(vp, Qt.Key_Return, Qt.NoModifier)
    lajes = [d for _g, d in E.todos(s) if d["tipo"] == "laje"]
    assert len(lajes) == 1 and lajes[0]["espessura"] == 0.1 and _caixa(lajes[0]["pontos"]) == (0.1, 0.1, 3.9, 2.9)
    c.parametros["laje"]["metodo"] = "poligonal"
    vp.set_active_tool(None)
    fechar_janela(w)
