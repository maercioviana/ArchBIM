"""Telhado em 3D: o plano de trabalho é o topo da parede, e só um ponto acima do piso o muda."""
import math
from types import SimpleNamespace as NS

import pytest
from PySide6.QtGui import QVector3D as V

from archbim import elementos as E
from archbim.ferramentas import FerramentaBIM
from core.scene import Scene

EM_3D, EM_PLANTA = 0.5, math.pi / 2


def ferramenta(tipo, **parametros):
    cena = Scene()
    return FerramentaBIM(tipo, NS(viewport=NS(scene=cena)), parametros)


def clique(kind, z, pitch):
    return NS(viewport=NS(camera=NS(pitch=pitch)), world=V(1, 2, z), snap=NS(kind=kind))


def test_plano_do_telhado_e_o_topo_da_parede():
    piso = E.pavimento(Scene())
    assert ferramenta("telhado")._cota() == piso["cota"] + piso["altura"]
    assert ferramenta("telhado", base=2.5)._cota() == piso["cota"] + 2.5
    assert ferramenta("laje")._cota() == piso["cota"]               # as outras seguem no piso


@pytest.mark.parametrize("tipo,kind,z,pitch,esperado", [
    ("telhado", "endpoint", 3.0, EM_3D, 3.0),         # canto do topo da parede
    ("telhado", "endpoint", 0.0, EM_3D, None),        # canto no chão: não é o apoio
    ("telhado", "on_face", 0.0, EM_3D, None),         # laje ou chão sob o cursor
    ("telhado", "on_face", 3.0, EM_3D, None),         # a face não muda o plano: ele já é o topo
    ("telhado", "endpoint", 3.0, EM_PLANTA, None),    # em planta vale o pavimento
    ("laje", "endpoint", 0.0, EM_3D, 0.0),            # as outras ferramentas seguem como eram
])
def test_nivel_do_primeiro_clique(tipo, kind, z, pitch, esperado):
    t = ferramenta(tipo)
    t._nivelar(clique(kind, z, pitch))
    assert t.nivel == esperado


def test_forma_do_telhado_nao_e_trocada_pela_da_trelica():
    from archbim import geometria as G
    assert E.ESCOLHAS["forma"] == G.TELHADOS and "quatro águas" in E.ESCOLHAS["forma"]


@pytest.mark.parametrize("pontos", [[[0, 0], [8, 6]], [[0, 0], [8, 0], [8, 6], [0, 6]],
                                    [[0, 0], [12, 0], [12, 6], [5, 6], [5, 11], [0, 11]]])
@pytest.mark.parametrize("forma", ["uma água", "duas águas", "quatro águas"])
def test_tesoura_e_opcional_em_qualquer_forma_e_metodo(pontos, forma):
    from core.history import History

    def tesouras(tesoura):
        cena = Scene()
        E.criar(cena, History(cena), "telhado", pontos=pontos, forma=forma, tesoura=tesoura)
        return sum(c[4] for c in E.materiais(cena, perda=0.0)[0] if c[0] == "tesoura")
    assert tesouras("nenhuma") == 0 and tesouras("Howe") > 0


def test_centro_de_face_e_ponto_do_modelo():
    t = ferramenta("laje")
    t._nivelar(clique("face_center", 3.0, EM_3D))
    assert t.nivel == 3.0


def test_laje_em_3d_adota_o_nivel_da_face_horizontal_clicada():
    from PySide6.QtCore import QPointF
    from core.mesh import Mesh

    def com_face(pontos):
        m = Mesh()
        face = m.add_face([V(*p) for p in pontos])
        ctx = clique("on_face", 3.0, EM_3D)
        ctx.screen = QPointF(0, 0)
        ctx.viewport.pick_face_placement = lambda x, y: (face, None)
        return ctx

    topo, lado = [(0, 0, 3), (1, 0, 3), (1, 1, 3), (0, 1, 3)], [(0, 0, 0), (1, 0, 0), (1, 0, 3), (0, 0, 3)]
    t = ferramenta("laje")
    t._nivelar(com_face(topo))
    assert t.nivel == 3.0                       # topo da parede
    t = ferramenta("laje")
    t._nivelar(com_face(lado))
    assert t.nivel == 3.0                       # lado da parede: a altura clicada também vale (0.28)
