# SPDX-License-Identifier: GPL-3.0-or-later
"""Raio X: o objeto em movimento continua transparente, como parado."""
import pytest
from PySide6.QtGui import QMatrix4x4, QVector3D as V
from PySide6.QtWidgets import QApplication

from core.group import Group
from core.mesh import Mesh
from core.style import Style
from tools.base import Tool
from tests.test_edge_rendering import cube_viewport  # noqa: F401 - pytest fixture


def _chapa(y, cor, textura=None):
    m = Mesh()
    f = m.add_face([V(-1, y, -1), V(1, y, -1), V(1, y, 1), V(-1, y, 1)])
    f.attrs["color"] = cor
    if textura:
        f.attrs["texture"] = {"path": textura, "sw": 1, "sh": 1}
    return Group(m)


def _preparar(vp, xray, textura=None):
    vp.scene.clear()
    vp.scene.show_axes = False
    vp.scene.display_style = Style(face_mode="textures", edges=False, profiles=False, sky=False,
                                   background=(1, 1, 1), xray=xray, xray_opacity=40)
    vp.camera.set_view("front")
    vp.camera.perspective = False
    vp.camera.distance = 5
    frente, fundo = _chapa(-1, (1.0, 0.0, 0.0), textura), _chapa(1, (0.0, 0.0, 1.0))
    vp.scene.groups += [fundo, frente]
    vp.scene.version += 1
    return frente


def _centro(vp):
    vp.update()
    QApplication.processEvents()
    img = vp.grabFramebuffer()
    c = img.pixelColor(img.width() // 2, img.height() // 2)
    return c.red(), c.green(), c.blue()


@pytest.mark.parametrize("com_textura", [False, True])
@pytest.mark.parametrize("girando", [False, True])
def test_objeto_movido_fica_transparente_no_raio_x(cube_viewport, tmp_path, com_textura, girando):
    vp = cube_viewport
    textura = None
    if com_textura:
        from PySide6.QtGui import QColor, QImage
        img = QImage(8, 8, QImage.Format_RGB32)
        img.fill(QColor(255, 0, 0))
        textura = str(tmp_path / "vermelho.png")
        assert img.save(textura)
    frente = _preparar(vp, True, textura)
    parado = _centro(vp)
    assert parado[2] > 60                      # o azul de trás aparece
    vp.begin_groups_preview([frente])
    if girando:
        m = QMatrix4x4()
        m.translate(0.1, 0, 0)
        vp.set_groups_preview_matrix(m)
    else:
        vp.set_groups_preview_offset(V(0.1, 0, 0))
    movendo = _centro(vp)
    vp.end_groups_preview()
    assert max(abs(a - b) for a, b in zip(parado, movendo)) <= 4
    assert _centro(vp) == parado


def test_sem_raio_x_o_objeto_movido_continua_opaco(cube_viewport):
    vp = cube_viewport
    frente = _preparar(vp, False)
    vp.begin_groups_preview([frente])
    vp.set_groups_preview_offset(V(0.1, 0, 0))
    movendo = _centro(vp)
    vp.end_groups_preview()
    assert movendo[0] > 150 and movendo[2] < 10


def test_faces_arrastadas_ficam_transparentes_no_raio_x(cube_viewport):
    """O arrasto de faces soltas e vértices usa outra passagem."""
    vp = cube_viewport
    frente = _preparar(vp, True)
    vp.scene.groups.remove(frente)
    vp.scene.version += 1

    class Ferramenta(Tool):
        def on_activate(self, viewport):
            pass

        def on_deactivate(self, viewport):
            pass

        def on_click(self, ctx):
            pass

        def preview_faces(self):
            return list(frente.mesh.faces)

    original = vp.active_tool
    vp.active_tool = Ferramenta()
    try:
        cor = _centro(vp)
    finally:
        vp.active_tool = original
    assert cor[2] > 60 and cor[0] > cor[1]

@pytest.mark.parametrize("modo", ["textures", "shaded", "hidden_line"])
def test_na_vista_a_parede_em_construcao_deixa_ver_o_que_esta_atras(cube_viewport, modo):
    from types import SimpleNamespace

    from archbim.ferramentas import FerramentaBIM
    from core.history import History
    vp = cube_viewport
    vp.history = History(vp.scene)
    vp.scene.clear()
    vp.scene.show_axes = False
    vp.scene.display_style = Style(face_mode=modo, edges=False, profiles=False, sky=False, background=(1, 1, 1))
    vp.camera.set_view("front")
    vp.camera.perspective = False
    vp.camera.distance = 8
    m = Mesh()
    f = m.add_face([V(-9, 3, -9), V(9, 3, -9), V(9, 3, 9), V(-9, 3, 9)])
    f.attrs["color"] = (0.0, 0.0, 1.0)
    vp.scene.groups.append(Group(m))
    vp.scene.version += 1

    def centro():
        vp.update()
        QApplication.processEvents()
        c = vp.grabFramebuffer()
        c = c.pixelColor(c.width() // 2 + 7, c.height() // 2 + 9)
        return c.red(), c.green(), c.blue()

    fundo = centro()
    t = FerramentaBIM("parede", SimpleNamespace(viewport=vp), {"cor": "#ff0000", "altura": 2.8, "elevacao": -1.4})
    vp.active_tool = t
    t._ponto(vp, (-3, 0))
    t.cursor = (3, 0)
    construindo = centro()
    t._ponto(vp, (3, 0))
    t.terminar(vp)
    vp.scene.version += 1
    pronta = centro()
    vp.active_tool = None
    assert construindo != fundo and construindo != pronta
    if modo != "hidden_line":
        assert construindo[0] > fundo[0] + 40 and construindo[2] > pronta[2] + 15
