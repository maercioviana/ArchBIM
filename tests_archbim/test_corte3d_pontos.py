"""Corte 3D: o plano de 2 pontos é a linha riscada na tela, mesmo com os pontos em profundidades diferentes."""
from types import SimpleNamespace as NS

import pytest
from PySide6.QtGui import QVector3D as V

from archbim import cortes3d as C3


def camera(perspectiva):
    olho = V(0, -10, 0)
    return NS(perspective=perspectiva, eye=lambda: olho, forward=lambda: V(0, 1, 0))


def test_dois_pontos_em_perspectiva_passam_pelo_olho():
    a, b = V(1, 0, -1), V(2, 10, 4)                       # na tela: x/profundidade = 0,1 nos dois, uma vertical
    n, lado = C3.plano_do_corte(camera(True), [a, b], V(5, 3, 0))
    assert abs(V.dotProduct(n, V(0, -10, 0) - a)) < 1e-5 and abs(V.dotProduct(n, b - a)) < 1e-5
    longe, perto = V(30, 90, 0), V(1.5, -5, 0)           # o mesmo lugar na tela (x/prof. = 0,3), 2 profundidades
    assert (V.dotProduct(n, longe - camera(True).eye()) > 0) == (lado > 0) == (V.dotProduct(n, perto - camera(True).eye()) > 0)


def test_tres_pontos_e_clique_sobre_o_plano():
    pts = [V(0, 0, 0), V(1, 0, 0), V(0, 1, 0)]
    n, lado = C3.plano_do_corte(camera(True), pts, V(0, 0, 2))
    assert abs(n.z()) == pytest.approx(1) and lado * n.z() > 0
    with pytest.raises(ValueError):
        C3.plano_do_corte(camera(True), pts, V(3, 3, 0))
