# SPDX-License-Identifier: GPL-3.0-or-later
"""Trocar o tipo da parede não desfaz nem deforma a união com as vizinhas."""
import pytest
from PySide6.QtGui import QVector3D as V
from shapely.geometry import LineString, Point
from shapely.ops import polygonize, unary_union

from archbim import casca
from archbim import elementos as E
from archbim.painel_propriedades import itens_do_tipo
from core.history import History
from core.scene import Scene

TALUDE = {"estrutura": "perfil complexo", "perfil": "talude (base larga)"}
FINA = {"espessura": 0.07}


def _cena(*linhas, **base):
    s = Scene()
    h = History(s)
    return s, h, [E.dados(g)["id"] for g in E.criar_varios(
        s, h, "parede", [{"pontos": [list(p) for p in l], "altura": 2.8, **base} for l in linhas])]


def _planta(s, z=1.0):
    """A área cortada de todas as paredes, como sai na planta."""
    partes = []
    for g, d in E.todos(s):
        m, segs = E._matriz(g), []
        for f in g.mesh.faces:
            pts = []
            for anel in (f.vertices, *f.holes):
                a = [m.map(V(v)) for v in anel]
                for p, q in zip(a, a[1:] + a[:1]):
                    if (p.z() - z) * (q.z() - z) < 0:
                        k = (z - p.z()) / (q.z() - p.z())
                        pts.append((round(p.x() + (q.x() - p.x()) * k, 4), round(p.y() + (q.y() - p.y()) * k, 4)))
            pts.sort()
            segs += [LineString(pts[i:i + 2]) for i in range(0, len(pts) - 1, 2) if pts[i] != pts[i + 1]]
        partes.append(unary_union(list(polygonize(unary_union(segs)))).buffer(2e-4, join_style="mitre"))
    return unary_union(partes)


@pytest.mark.parametrize("linhas,canto", [
    ([[(0, 0), (4, 0)], [(2, .075), (2, 2)]], None),
    ([[(0, 0), (3, 0)], [(2.925, .075), (2.925, 2)]], (2.96, -.035)),
    ([[(0, 0), (3, 0)], [(3.075, -.075), (3.075, 2)]], (3.11, -.035))])
def test_tipo_mais_fino_nao_solta_a_vizinha(linhas, canto):
    s, h, ids = _cena(*linhas)
    for i in ids:
        E.editar(s, h, E.por_id(s, i), **FINA)
    planta = _planta(s)
    assert planta.geom_type == "Polygon"
    if canto:                                                # canto vivo, sem sobra depois dele
        assert planta.bounds[2] == pytest.approx(canto[0], abs=2e-3)
        assert planta.bounds[1] == pytest.approx(canto[1], abs=2e-3)
        assert len(planta.simplify(1e-3).exterior.coords) == 7
    h.undo()
    h.undo()
    assert [E.dados(E.por_id(s, i))["pontos"] for i in ids] == [[list(p) for p in l] for l in linhas]


def test_a_porta_da_vizinha_fica_no_lugar():
    s, h, (a, b) = _cena([(0, 0), (4, 0)], [(2, .075), (2, 3)])
    E.inserir_vao(s, h, "porta", E.por_id(s, b), V(2, 1.5, 0))
    antes = E.vaos_de(s, E.por_id(s, b))[0].xform.map(V(0, 0, 0))
    E.editar(s, h, E.por_id(s, a), **FINA)
    assert E.dados(E.por_id(s, b))["pontos"][0][1] == pytest.approx(0, abs=1e-6)
    E.editar(s, h, E.por_id(s, b), altura=3.0)
    assert (E.vaos_de(s, E.por_id(s, b))[0].xform.map(V(0, 0, 0)) - antes).length() < 2e-3


@pytest.mark.parametrize("muda", [{"espessura": 0.25}, FINA, TALUDE,
                                  {"estrutura": "composta", "composicao": "externa com isolamento 25"}])
def test_tres_paredes_no_mesmo_ponto_ficam_sem_fresta(muda):
    s, h, ids = _cena([(0, 0), (2, 0)], [(2, 0), (4, 0)], [(2, 0), (2, 2)])
    E.editar(s, h, E.por_id(s, ids[0]), **muda)
    planta = _planta(s)
    assert planta.geom_type == "Polygon" and not planta.interiors
    assert all(planta.covers(Point(x, y)) for x in (1.93, 1.99, 2.01, 2.07) for y in (0.0, 0.05, 0.09, 0.13))


def test_canto_com_perfil_complexo_sai_sem_dentes():
    s, h, (a, _b) = _cena([(0, 0), (3, 0)], [(3, 0), (3, 2)])
    E.editar(s, h, E.por_id(s, a), **TALUDE)
    assert len(_planta(s).simplify(1e-3).exterior.coords) == 7      # um L: seis cantos


@pytest.mark.parametrize("ref", ["face esquerda", "face direita"])
def test_canto_agudo_une_pela_face(ref):
    s, h, (a, _b) = _cena([(0, 0), (3, 0)], [(3, 0), (1.6, 2)], referencia=ref)
    for muda in ({}, {"espessura": 0.25}, TALUDE):
        if muda:
            E.editar(s, h, E.por_id(s, a), **muda)
        assert h.last_error is None and _planta(s).geom_type == "Polygon"
        assert len(_planta(s).simplify(2e-3).exterior.coords) == 7


def test_tipo_simples_desfaz_a_composta():
    s, h, (a, _b) = _cena([(0, 0), (3, 0)], [(3, 0), (3, 2)], estrutura="composta", composicao="externa com isolamento 25")
    muda = casca.mudancas_do_item("parede", itens_do_tipo("parede")["Alvenaria 15 cm"])
    d = E.dados(E.editar(s, h, E.por_id(s, a), **muda))
    assert (d["espessura"], d["estrutura"]) == (0.15, "básica")
