# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas temporárias do Mover: a distância livre em cada direção que a vista mostra."""
import math

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QVector3D as V
from PySide6.QtWidgets import QApplication

from archbim import cotas_mover as CM
from archbim import elementos as E
from conftest import abrir_janela, fechar_janela
from tools.base import ToolContext


@pytest.fixture
def sala(app):
    """Sala de 5,80 x 3,80 por dentro, paredes de 0,20 e 3,00 m; laje em cima; pilar de 0,20 no meio."""
    w, c = abrir_janela()
    s, h = c.cena, c.historia
    parede = E.criar(s, h, "parede", pontos=[[0, 0], [0, 4], [6, 4], [6, 0]], fechada=True, espessura=0.2)
    E.criar(s, h, "laje", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], nivel=3.2)
    pilar = E.criar(s, h, "pilar", ponto=[2, 1], largura=0.2, profundidade=0.2, altura=1.0)
    yield w, c, w.viewport, parede, pilar
    w.viewport.set_active_tool(None)
    fechar_janela(w)


def _vista(vp, guinada, inclinacao, projecao="parallel"):
    vp.set_projection(projecao)
    vp.camera.target, vp.camera.distance = V(3, 2, 1.5), 14
    vp.camera.yaw, vp.camera.pitch = math.radians(guinada), math.radians(inclinacao)


def _levar(w, vp, g, de, ate):
    vp.scene.selection.clear()
    vp.scene.selection.add(g)
    w._activate_tool("move")
    vp.active_tool.on_click(ToolContext(vp, de, QPointF(0, 0), Qt.NoModifier, None))
    vp.active_tool.on_hover(ToolContext(vp, ate, QPointF(0, 0), Qt.NoModifier, None))
    vp.grab()
    QApplication.processEvents()
    saida = {}
    for eixo, d, p, q in CM.em_curso(vp):
        saida["xyz"[eixo] + ("+" if q[eixo] > p[eixo] else "-")] = round(float(d), 3)
    return saida


def test_cada_vista_mostra_as_suas_direcoes(sala):
    w, c, vp, _parede, pilar = sala
    x, y = {"x-": 2.8, "x+": 2.8}, {"y-": 1.3, "y+": 2.3}            # centro de (2; 1) para (3; 1,5)
    z = {"z-": 0.5}
    achadas = {}
    for nome, vista in (("planta", (-90, 90)), ("frente", (-90, 0)), ("lado", (0, 0)), ("3d", (-60, 35, "perspective"))):
        _vista(vp, *vista)
        achadas[nome] = _levar(w, vp, pilar, V(2, 1, 0), V(3, 1.5, 0.5))
        vp.active_tool.on_cancel(vp)
    teto = {"z+": achadas["3d"]["z+"]}
    assert 1.2 < teto["z+"] < 1.75                                     # do topo do pilar (1,50) à laje
    assert achadas["planta"] == {**x, **y}
    assert achadas["frente"] == {**x, **z, **teto}
    assert achadas["lado"] == {**y, **z, **teto}
    assert achadas["3d"] == {**x, **y, **z, **teto}
    assert CM.em_curso(vp) is None


def test_janela_mede_ate_os_cantos_da_parede_e_a_outra_janela(sala):
    w, c, vp, parede, _pilar = sala
    s, h = c.cena, c.historia
    a = E.inserir_vao(s, h, "janela", parede, V(1.5, 0, 1.2), largura=1.0)
    parede = next(g for g, d in E.todos(s) if d["tipo"] == "parede")
    E.inserir_vao(s, h, "janela", parede, V(4.5, 0, 1.2), largura=1.0)
    a = next(g for g, d in E.todos(s) if d["tipo"] == "janela" and E._matriz(g).map(V(0, 0, 0)).x() < 3)
    _vista(vp, -90, 0)
    r = _levar(w, vp, a, V(1.5, 0, 1.2), V(2.0, 0, 1.2))
    assert r["x-"] in (1.4, 1.6) and r["x+"] == 1.5                   # canto da parede; a outra janela
    assert r["z-"] > 0.5 and r["z+"] > 0.5


def test_copia_mede_ate_o_original_e_objeto_comum_tambem_tem_cotas(sala):
    w, c, vp, _parede, pilar = sala
    _vista(vp, -90, 90)
    vp.scene.selection.clear()
    vp.scene.selection.add(pilar)
    w._activate_tool("move")
    f = vp.active_tool
    f.on_click(ToolContext(vp, V(2, 1, 0), QPointF(0, 0), Qt.NoModifier, None))
    f._toggle_copy(vp, say=False)
    f.on_hover(ToolContext(vp, V(3, 1, 0), QPointF(0, 0), Qt.NoModifier, None))
    assert {round(float(d), 3) for e, d, p, q in CM.em_curso(vp) if e == 0 and q[0] < p[0]} == {0.8}
    f.on_cancel(vp)
    # faces soltas, sem ser elemento do ArchBIM
    vp.scene.selection.clear()
    face = vp.scene.mesh.add_face([V(4, 1, 0), V(5, 1, 0), V(5, 2, 0), V(4, 2, 0)])
    vp.scene.selection.add(face)
    w._activate_tool("move")
    f = vp.active_tool
    f.on_click(ToolContext(vp, V(4, 1, 0), QPointF(0, 0), Qt.NoModifier, None))
    f.on_hover(ToolContext(vp, V(4.5, 1, 0), QPointF(0, 0), Qt.NoModifier, None))
    r = {("xy"[e], bool(q[e] > p[e])): round(float(d), 3) for e, d, p, q in CM.em_curso(vp)}
    assert r[("x", True)] == 0.4 and r[("y", False)] == 0.9 and r[("y", True)] == 1.9
