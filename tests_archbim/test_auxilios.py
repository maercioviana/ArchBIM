"""Rastreamento polar, grade fora da cota zero e linhas auxiliares."""
from PySide6.QtGui import QVector3D as V

from core.inference import perpendicular_foot, polar_directions
from core.scene import Scene
from core.grid import grid_of
from archbim import ferramentas as F


def test_polar_nos_tres_planos():
    plano = polar_directions(45, vertical=False)
    assert len(plano) == 8 and {p for p, _a, _d in plano} == {"XY"}
    tudo = polar_directions(45, vertical=True)
    assert len(tudo) == 24
    subida = next(d for p, a, d in tudo if (p, a) == ("XZ", 90))
    assert (subida - V(0, 0, 1)).length() < 1e-6


def test_perpendicular_em_qualquer_direcao():
    # aresta inclinada nos três eixos: o pé forma 90° com ela
    ini, a, b = V(2, 0, 5), V(0, 0, 0), V(3, 3, 3)
    pe = perpendicular_foot(ini, a, b)
    assert abs(V.dotProduct(pe - ini, b - a)) < 1e-4 and pe.z() > 0
    assert perpendicular_foot(V(9, 9, 9.5), a, V(1, 1, 1)) is None          # cai fora do trecho
    assert perpendicular_foot(V(9, 9, 9.5), a, V(1, 1, 1), infinite=True) is not None
    assert perpendicular_foot(V(1, 1, 1), a, b) is None                     # início já na linha


def test_grade_so_com_encaixe_ligado_e_ponto_livre():
    cena = Scene()
    assert F.grade(cena, (1.23, 4.56), "none") == (1.23, 4.56)
    cena.grid = {**grid_of(cena), "visible": True, "snap": True, "spacing": 0.5}
    assert F.grade(cena, (1.23, 4.56), "none") == (1.0, 4.5)
    assert F.grade(cena, (1.23, 4.56), "endpoint") == (1.23, 4.56)
    assert F.grade(cena, (1.23, 4.56), "axis", "y") == (1.23, 4.5)
