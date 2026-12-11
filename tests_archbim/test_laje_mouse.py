# SPDX-License-Identifier: GPL-3.0-or-later
"""Laje pelo mouse de verdade (QTest no viewport): o 1º clique no topo da parede, em 3D, fixa a cota 3,00."""
import math

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QVector3D as V
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from archbim import elementos as E
from conftest import abrir_janela, fechar_janela


@pytest.fixture
def sala(app):
    w, c = abrir_janela()
    s, h = c.cena, c.historia
    E.criar(s, h, "parede", pontos=[[0, 0], [0, 3], [4, 3], [4, 0]], fechada=True, espessura=0.2)
    s.selection.clear()
    c.tres_d()
    yield w, c
    w.viewport.set_active_tool(None)
    c.parametros["laje"]["metodo"] = "poligonal"
    fechar_janela(w)


def _pixel(vp, p):
    x, y = vp._world_to_pixel(p)[:2]
    return QPoint(round(x), round(y))


def _clicar(vp, p):
    QTest.mouseMove(vp, p)
    QApplication.processEvents()
    QTest.mouseMove(vp, p + QPoint(1, 0))
    QTest.mouseMove(vp, p)
    QApplication.processEvents()
    QTest.qWait(300)                 # o relógio da casca (250 ms) roda entre os cliques, como na mão
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, p)
    QTest.qWait(300)


def _lajes(s):
    return [d for _g, d in E.todos(s) if d["tipo"] == "laje"]


#: as capturas que o usuário deixou desligadas na máquina dele (registro, «inference/disabled»)
DESLIGADAS_NO_DELL = {"center", "eixo_parede", "endpoint", "face_center", "intersection", "midpoint", "on_edge",
                      "origin", "perpendicular"}


@pytest.fixture(params=["todas ligadas", "como no DELL"])
def capturas(request):
    from core.snap import disabled_snap_toggles, set_disabled_snap_toggles
    antes = set(disabled_snap_toggles())
    set_disabled_snap_toggles(set() if request.param == "todas ligadas" else DESLIGADAS_NO_DELL)
    yield request.param
    set_disabled_snap_toggles(antes)


@pytest.mark.parametrize("perspectiva", [True, False])
@pytest.mark.parametrize("metodo", ["retangular", "poligonal"])
@pytest.mark.parametrize("onde", ["vertice", "aresta", "face"])
def test_primeiro_clique_no_topo_da_parede(sala, capturas, perspectiva, metodo, onde):
    w, c = sala
    vp = w.viewport
    vp.set_projection("perspective" if perspectiva else "parallel")
    vp.camera.target, vp.camera.distance = V(2, 1.5, 1.5), 12
    vp.camera.yaw, vp.camera.pitch = math.radians(-60), math.radians(35)
    vp.update()
    QApplication.processEvents()
    c.parametros["laje"]["metodo"] = metodo
    c.ferramenta("laje")
    QApplication.processEvents()
    primeiro = {"vertice": V(-0.1, -0.1, 3.0), "aresta": V(2.0, -0.1, 3.0), "face": V(2.0, 0.0, 3.0)}[onde]
    _clicar(vp, _pixel(vp, primeiro))
    assert vp.active_tool.nivel == pytest.approx(3.0, abs=1e-3), (onde, vp.last_snap and vp.last_snap.kind)
    for p in ([V(4.1, 3.1, 3.0)] if metodo == "retangular" else [V(4.1, -0.1, 3.0), V(4.1, 3.1, 3.0)]):
        _clicar(vp, _pixel(vp, p))
    if metodo == "poligonal":
        QTest.keyClick(vp, Qt.Key_Return)
        QApplication.processEvents()
    (d,) = _lajes(c.cena)
    assert d["z"] + d["nivel"] == pytest.approx(3.0, abs=1e-3)
