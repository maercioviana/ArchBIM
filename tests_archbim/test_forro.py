# SPDX-License-Identifier: GPL-3.0-or-later
"""Planta de forro: o plano fica logo abaixo da laje que cobre o pavimento."""
import pytest

from archbim import cortes
from archbim import elementos as E
from core.history import History
from core.scene import Scene
from core.section import SectionPlane
from PySide6.QtGui import QVector3D

QUADRADO = [[0, 0], [4, 0], [4, 4], [0, 4]]


@pytest.fixture
def cena():
    s = Scene()
    h = History(s)
    E.novo_pavimento(s, h, "Superior", 3.0, 3.0)
    return s, h


def test_sem_laje_o_forro_e_o_teto_do_pavimento(cena):
    s, _h = cena
    assert E.cota_do_forro(s, 0) == pytest.approx(2.98)


def test_abaixo_da_laje_de_cima_e_nao_da_laje_do_piso(cena):
    s, h = cena
    E.ativar_pavimento(s, h, 0)
    E.criar(s, h, "laje", pontos=QUADRADO)                       # piso do térreo: fica de fora
    E.ativar_pavimento(s, h, 1)
    E.criar(s, h, "laje", pontos=QUADRADO, espessura=0.15)       # topo em 3,00, fundo em 2,85
    assert E.cota_do_forro(s, 0) == pytest.approx(2.83)
    assert E.cota_do_forro(s, 1) == pytest.approx(5.98)          # nada cobre o superior


def test_o_plano_do_forro_nao_aparece_entre_os_cortes(cena):
    s, _h = cena
    s.section_planes.append(SectionPlane(QVector3D(0, 0, 2.9), QVector3D(0, 0, -1), name="Forro ArchBIM",
                                         hidden=True))
    assert cortes.cortes(s) == []
