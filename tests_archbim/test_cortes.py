# SPDX-License-Identifier: GPL-3.0-or-later
"""Cortes verticais: ângulo em torno de Z, lado, ajuste e desfazer."""
import math

import pytest
from PySide6.QtGui import QVector3D

from archbim import cortes as CT
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


@pytest.mark.parametrize("graus", [0, 30, 90, 135, 179])
def test_o_plano_contem_z_e_segue_o_angulo(cena, graus):
    s, h = cena
    d = CT.direcao(graus)
    lado = (-d[1], d[0])                                     # à esquerda da linha
    p = CT.criar(s, h, (0, 0), d, lado)
    assert CT.vertical(p) and CT.angulo(p) == pytest.approx(graus, abs=1e-3)
    assert p.side(QVector3D(d[0] * 5, d[1] * 5, 7)) == pytest.approx(0, abs=1e-4)      # a linha e o Z estão no plano
    assert p.side(QVector3D(lado[0], lado[1], 0)) < 0        # o lado clicado fica visível
    # a câmera fica do lado escondido
    olho = QVector3D(math.cos(CT.guinada(p)), math.sin(CT.guinada(p)), 0)
    assert p.side(olho) > 0


def test_nomes_ativacao_e_desfazer(cena):
    s, h = cena
    a = CT.criar(s, h, (0, 0), (1, 0), (0, 1))
    assert a.name == "Corte A-A" and s.active_section() is a
    b = CT.criar(s, h, (0, 0), (0, 1), (1, 0), ativar=False)      # marcado na planta: a vista não muda
    assert b.name == "Corte B-B" and s.active_section() is a and CT.cortes(s) == [a, b]
    h.undo()
    assert CT.cortes(s) == [a] and s.active_section() is a
    with pytest.raises(ValueError):
        CT.criar(s, h, (0, 0), (1, 0), (5, 0))               # clique em cima da linha


def test_ajustar_gira_em_z_desloca_e_inverte(cena):
    s, h = cena
    p = CT.criar(s, h, (2, 1), (1, 0), (2, 3))               # ao longo de X, olhando para +Y
    CT.ajustar(s, h, p, 45.0, deslocar=1.0)
    assert CT.angulo(p) == pytest.approx(45, abs=1e-3) and CT.vertical(p)
    olha = -p.normal
    assert (olha.x(), olha.y()) == pytest.approx((-math.sqrt(0.5), math.sqrt(0.5)), abs=1e-4)
    assert (p.point.x(), p.point.y()) == pytest.approx((2 - math.sqrt(0.5), 1 + math.sqrt(0.5)), abs=1e-4)
    CT.ajustar(s, h, p, 45.0, inverter=True)
    assert (-p.normal).y() == pytest.approx(-math.sqrt(0.5), abs=1e-4)
    h.undo()
    h.undo()
    assert CT.angulo(p) == pytest.approx(0, abs=1e-3) and (p.point.x(), p.point.y()) == pytest.approx((2, 1), abs=1e-4)
