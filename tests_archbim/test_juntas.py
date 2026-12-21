# SPDX-License-Identifier: GPL-3.0-or-later
"""Paredes que se encontram viram um volume só, sem linhas no encontro, e cada uma continua editável."""
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QVector3D as V

from archbim import elementos as E
from archbim import geometria as G
from archbim import juntas as J
from conftest import abrir_janela, fechar_janela
from core import solids
from core.history import History, MoveGroupCommand
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def criar(cena, *tracados, **extra):
    return [E.criar(*cena, "parede", pontos=[list(p) for p in t], **{"altura": 2.8, **extra}) for t in tracados]


def paredes(s):
    return [g for g, d in E.todos(s) if d["tipo"] == "parede"]


def volume(s):
    return round(sum(solids.solid_volume(g) for g in paredes(s)), 4)


def contorno(s, z=2.8):
    """As linhas à vista na cota ``z``, com os trechos em sequência emendados."""
    from shapely.geometry import LineString
    from shapely.ops import linemerge, unary_union
    linhas = []
    for g in paredes(s):
        for a in g.mesh.edges:
            p, q = (g.xform.map(v.position) for v in (a.v0, a.v1))
            if not a.hidden and abs(p.z() - z) < 1e-3 and abs(q.z() - z) < 1e-3:
                linhas.append(LineString([(round(p.x(), 3), round(p.y(), 3)), (round(q.x(), 3), round(q.y(), 3))]))
    return linemerge(unary_union(linhas))


CASOS = {
    "canto": ([(0, 0), (4, 0)], [(4, 0), (4, 3)]),
    "canto pela face": ([(0, 0), (3.925, 0)], [(4, -0.075), (4, 3)]),
    "canto em ângulo": ([(0, 0), (4, 0)], [(4, 0), (6, 3)]),
    "T": ([(0, 0), (4, 0)], [(2, 0), (2, 3)]),
    "T na face, com fresta": ([(0, 0), (4, 0)], [(2, 0.085), (2, 3)]),
    "cruzamento": ([(0, 0), (4, 0)], [(2, -2), (2, 3)]),
    "topo a topo": ([(0, 0), (4, 0)], [(4, 0), (7, 0)]),
    "sobreposta": ([(0, 0), (4, 0)], [(3, 0), (7, 0)]),
    "contida": ([(0, 0), (4, 0)], [(1, 0), (2, 0)]),
}


@pytest.mark.parametrize("nome", CASOS)
def test_encontro_tem_um_contorno_so(cena, nome):
    """O desenho de cima é um anel fechado, e a soma dos volumes é a área dele: nem linha sobrando nem sobreposição."""
    from shapely.geometry import Polygon
    criar(cena, *CASOS[nome])
    s = cena[0]
    anel = contorno(s)
    assert anel.geom_type == "LineString" and anel.is_ring
    assert volume(s) == pytest.approx(Polygon(anel).area * 2.8, abs=5e-3)
    assert all(solids.is_solid(g) for g in paredes(s))


def test_mover_apagar_e_desfazer_refazem_a_vizinha(cena):
    s, h = cena
    a, b = criar(cena, *CASOS["canto"])
    unidas = volume(s)
    h.execute(MoveGroupCommand(b, V(3, 0, 0)))
    assert volume(s) == pytest.approx((4 + 3) * .15 * 2.8, abs=1e-3)
    h.undo()
    assert volume(s) == unidas
    E.apagar(s, h, b)
    assert volume(s) == pytest.approx(4 * .15 * 2.8, abs=1e-3)
    h.undo()
    assert volume(s) == unidas and contorno(s).is_ring


def test_a_uniao_nao_limita_a_edicao_nem_os_vaos(cena):
    s, h = cena
    a, b = criar(cena, *CASOS["T"])
    a = E.por_id(s, E.dados(a)["id"])
    E.inserir_vao(s, h, "porta", a, V(1, 0, 0))
    com_porta = volume(s)
    b = E.editar(s, h, E.por_id(s, E.dados(b)["id"]), espessura=0.2)
    assert contorno(s).is_ring and com_porta < volume(s)
    h.execute(MoveGroupCommand(b, V(0.5, 0, 0)))              # refaz a parede da porta: o vão continua aberto
    assert contorno(s).is_ring
    assert volume(s) == pytest.approx(((4 * .15 + 2.925 * .2) * 2.8) - .8 * 2.1 * .15, abs=2e-3)
    E.apagar(s, h, E.vaos_de(s, a)[0])
    assert volume(s) == pytest.approx((4 * .15 + 2.925 * .2) * 2.8, abs=2e-3)


def test_separar_e_unir_de_novo(cena):
    s, h = cena
    a, b = criar(cena, *CASOS["canto"])
    unidas = volume(s)
    J.unir(s, h, [b], False)
    assert volume(s) == pytest.approx(7 * .15 * 2.8, abs=1e-3)
    assert J.unir(s, h, [a, b]) and volume(s) == unidas
    assert not J.unir(s, h, [a, b])


def test_reforma_diferente_nao_une(cena):
    criar(cena, CASOS["canto"][0])
    criar(cena, CASOS["canto"][1], reforma="demolir")
    assert volume(cena[0]) == pytest.approx(7 * .15 * 2.8, abs=1e-3)


def test_alturas_diferentes_mostram_o_degrau(cena):
    criar(cena, CASOS["canto"][0])
    criar(cena, CASOS["canto"][1], altura=2.0)
    s = cena[0]
    assert volume(s) == pytest.approx(4.075 * .15 * 2.8 + 2.925 * .15 * 2.0, abs=1e-3)
    assert contorno(s).is_ring


def test_pintura_continua_quando_a_vizinha_chega(cena):
    s, h = cena
    a, = criar(cena, CASOS["T"][0])
    face = next(f for f in a.mesh.faces if f.normal().y() < -0.9)
    face.attrs["mat"] = "tijolo"
    criar(cena, CASOS["T"][1])
    assert [f.attrs.get("mat") for f in a.mesh.faces if f.normal().y() < -0.9] == ["tijolo"]
    assert not any(f.attrs.get("mat") for f in a.mesh.faces if f.normal().y() > 0.9)


def test_corte_tem_um_contorno_so_na_folha_e_grava(cena, tmp_path):
    from core.hlr import collect_geometry, section_rings
    from core.section import SectionPlane
    from formats import igz
    s, _h = cena
    criar(cena, *CASOS["T"])
    igz.save_scene(s, tmp_path / "a.igz")
    volta = Scene()
    igz.load_scene_into(volta, tmp_path / "a.igz") if hasattr(igz, "load_scene_into") else igz.load_into(volta, tmp_path / "a.igz")
    for c in (s, volta):
        tris = collect_geometry(c)[0]
        (_plano, aneis), = section_rings(tris, [SectionPlane(V(0, 0, 1.2), V(0, 0, 1))])
        assert len(aneis) == 1


@pytest.mark.parametrize("ida", [[[0, 0], [4, 0]], [[1, 0], [1, 3]], [[0, 0], [4, 0], [4, 3]],
                                 [[0, 0], [0, 3], [4, 3], [4, 0]]])
def test_sentido_do_desenho_nao_muda_o_traçado(ida):
    volta = ida[::-1]
    assert G.desenhado_ao_contrario(ida) != G.desenhado_ao_contrario(volta)


def test_ferramenta_da_o_mesmo_lado_nos_dois_sentidos(app):
    from tools.base import ToolContext
    w, c = abrir_janela()
    try:
        vp, caixas = c.janela.viewport, []
        for pontos in (((0, 0), (4, 0)), ((4, 0), (0, 0))):
            c.parametros["parede"]["referencia"] = "face esquerda"
            c.ferramenta("parede")
            t = vp.active_tool
            for x, y in pontos:
                t.on_click(ToolContext(vp, V(x, y, 0), QPointF(0, 0), Qt.NoModifier, None))
            t.terminar(vp)
            g = paredes(c.cena)[-1]
            caixas.append(sorted({round(v.position.y(), 3) for v in g.mesh.vertices}))
            E.apagar(c.cena, c.historia, g)
        assert caixas[0] == caixas[1] == [-0.15, 0.0]
    finally:
        fechar_janela(w)


@pytest.mark.parametrize("resposta", ["Unir", "Manter separadas"])
def test_mover_sobre_outra_pergunta(app, resposta):
    from PySide6.QtWidgets import QApplication
    w, c = abrir_janela()
    try:
        s, h = c.cena, c.historia
        criar((s, h), [(0, 0), (4, 0)])
        b, = criar((s, h), [(4, 5), (7, 5)])
        assert getattr(c, "_pergunta_uniao", None) is None
        h.execute(MoveGroupCommand(b, V(0, -4.95, 0)))        # 5 cm fora do alinhamento
        QApplication.processEvents()
        caixa = c._pergunta_uniao
        next(x for x in caixa.buttons() if x.text() == resposta).click()
        QApplication.processEvents()
        if resposta == "Unir":
            assert contorno(s).is_ring and len(contorno(s).simplify(1e-3).coords) == 5     # um retângulo: sem ressalto
        else:
            assert not E.dados(b)["unir"] and contorno(s).geom_type != "LineString"
    finally:
        fechar_janela(w)


def test_modelagem_3d_entre_selecao_e_projeto(app):
    from PySide6.QtWidgets import QLabel
    w, c = abrir_janela()
    try:
        titulos = [r.text() for r in c.dock_ferramentas.widget().findChildren(QLabel, "secao")]
        assert titulos[:3] == ["Seleção", "Modelagem 3D", "Projeto"]
    finally:
        fechar_janela(w)
