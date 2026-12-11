# SPDX-License-Identifier: GPL-3.0-or-later
"""Furo passante na laje (todas as camadas) e ajuste do perímetro em X/Y."""
import pytest

from archbim import documentacao as DOC
from archbim import elementos as E
from archbim import geometria as G
from core.history import History
from core.scene import Scene


@pytest.fixture
def laje():
    s = Scene()
    h = History(s)
    g = E.criar(s, h, "laje", pontos=[[0, 0], [4, 0], [4, 3], [0, 3]], espessura=0.2)
    return s, h, g


def _so(s):
    (g,) = [g for g, d in E.todos(s) if d["tipo"] == "laje"]
    return g


def test_furo_vaza_a_laje_e_desconta_area_e_volume(laje):
    s, h, g = laje
    E.furar_laje(s, h, [[1, 1], [2, 1], [2, 2], [1, 2]])
    g = _so(s)
    d = E.dados(g)
    assert len(d["furos"]) == 1
    assert DOC._area_poligono(d) == pytest.approx(11.0)
    assert DOC.volume_do_grupo(g) == pytest.approx(11.0 * 0.2)
    furadas = [f for f in g.mesh.faces if f.hole_loops]
    assert len(furadas) == 2                       # topo e fundo
    assert len(g.mesh.faces) == 2 + 4 + 4          # topo, fundo, 4 lados de fora, 4 do furo


def test_furo_atravessa_todas_as_camadas():
    d = {"pontos": [[0, 0], [4, 0], [4, 3], [0, 3]], "espessura": 0.3, "nivel": 0.0, "z": 0.0,
         "estrutura": "composta", "composicao": "piso + contrapiso + concreto 17", "furos": [[[1, 1], [2, 1], [1.5, 2]]]}
    pecas = G.pecas_laje(d)
    assert len(pecas) > 1 and all(sum(1 for f in faces if getattr(f, "furos", None)) == 2 for faces, _c in pecas)


def test_furo_redondo_e_remocao(laje):
    import math
    s, h, g = laje
    E.furar_laje(s, h, [[2 + 0.3 * math.cos(a / 16 * math.tau), 1.5 + 0.3 * math.sin(a / 16 * math.tau)] for a in range(16)])
    g = _so(s)
    assert len(E.dados(g)["furos"][0]) == 16
    E.remover_furo(s, h, g, 0)
    assert not E.dados(_so(s))["furos"]
    h.undo()
    assert len(E.dados(_so(s))["furos"]) == 1


@pytest.mark.parametrize("contorno,erro", [([[3, 1], [4.5, 1], [4.5, 2], [3, 2]], "dentro"),
                                           ([[5, 5], [6, 5], [6, 6]], "sobre uma laje")])
def test_furo_fora_da_laje_avisa(laje, contorno, erro):
    s, h, _g = laje
    with pytest.raises(ValueError, match=erro):
        E.furar_laje(s, h, contorno)


def test_furos_nao_se_tocam(laje):
    s, h, _g = laje
    E.furar_laje(s, h, [[1, 1], [2, 1], [2, 2], [1, 2]])
    with pytest.raises(ValueError, match="tocar"):
        E.furar_laje(s, h, [[1.5, 1.5], [2.5, 1.5], [2.5, 2.5], [1.5, 2.5]])


@pytest.mark.parametrize("ancora,caixa", [("centro", (-0.1, 0, 4.1, 3)), ("lado esquerdo (−X)", (0, 0, 4.2, 3)),
                                          ("lado direito (+X)", (-0.2, 0, 4, 3))])
def test_ajustar_perimetro_em_x(laje, ancora, caixa):
    s, h, g = laje
    E.ajustar_perimetro(s, h, g, 0.20, 0.0, ancora)
    pts = E.dados(_so(s))["pontos"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    assert (round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)) == caixa


def test_perimetro_leva_o_furo_sem_mudar_a_medida(laje):
    s, h, _g = laje
    E.furar_laje(s, h, [[3, 1], [3.5, 1], [3.5, 2], [3, 2]])
    E.ajustar_perimetro(s, h, _so(s), 1.0, -1.0, "lado esquerdo (−X)")
    (furo,) = E.dados(_so(s))["furos"]
    xs, ys = [p[0] for p in furo], [p[1] for p in furo]
    assert max(xs) - min(xs) == pytest.approx(0.5) and max(ys) - min(ys) == pytest.approx(1.0)
    assert (min(xs) + max(xs)) / 2 == pytest.approx(3.25 * 5 / 4)
    with pytest.raises(ValueError):
        E.ajustar_perimetro(s, h, _so(s), -5.0, 0.0)


def test_converter_aceita_placa_com_furo():
    from archbim import converter as C
    from shapely.geometry import Polygon
    pts = lambda pol, z: [(x, y, z) for x, y in pol]       # noqa: E731
    fora, furo = [(0, 0), (4, 0), (4, 3), (0, 3)], [(1, 1), (1, 2), (2, 2), (2, 1)]
    f = {"H": 0.15, "z0": 0.0, "pts": pts(fora, 0.0) + pts(fora, 0.15),
         "faces": [(pts(fora, 0.15), [pts(furo, 0.15)])], "volume": Polygon(fora, [furo]).area * 0.15}
    d = C._plano_laje(f)
    assert len(d["furos"]) == 1 and G.area_laje(d) == pytest.approx(11.0)


def _vp(s, h):
    from types import SimpleNamespace
    avisos = []
    return SimpleNamespace(scene=s, history=h, update=lambda: None,
                           flash_status=lambda t, *_: avisos.append(t), avisos=avisos)


@pytest.mark.parametrize("metodo,cliques,area", [
    ("furo retangular", [(1, 1), (2, 2)], 11.0),
    ("furo circular", [(2, 1.5), (2.5, 1.5)], 12 - 32 / 2 * 0.25 * __import__("math").sin(__import__("math").tau / 32)),
    ("furo poligonal", [(1, 1), (2, 1), (1.5, 2), (1, 1)], 11.5)])
def test_ferramenta_laje_nos_metodos_de_furo(laje, metodo, cliques, area):
    from archbim.ferramentas import FerramentaBIM
    s, h, _g = laje
    from types import SimpleNamespace
    vp = _vp(s, h)
    t = FerramentaBIM("laje", SimpleNamespace(viewport=vp), {"metodo": metodo})
    for p in cliques:
        t._ponto(vp, p)
    assert not vp.avisos
    assert DOC._area_poligono(E.dados(_so(s))) == pytest.approx(area)


def test_comandos_da_janela(app):
    from conftest import abrir_janela, fechar_janela
    w, c = abrir_janela()
    s, h = c.cena, c.historia
    E.criar(s, h, "laje", pontos=[[0, 0], [4, 0], [4, 3], [0, 3]], espessura=0.2)
    c.furo_na_laje()
    assert w.viewport.active_tool.tipo == "laje" and w.viewport.active_tool.metodo == "furo retangular"
    assert "Furo na laje" in [a.text() for a in c.botoes.values()]
    E.furar_laje(s, h, [[1, 1], [2, 1], [2, 2], [1, 2]])
    w.viewport.set_active_tool(None)
    s.selection.clear()
    s.selection.add(_so(s))
    respostas = iter([{"furo": "Furo 1: 1,00 × 1,00 m em (1,50; 1,50)", "acao": "mover / redimensionar",
                       "dx": 1.0, "dy": 0.0, "largura": 0.5, "profundidade": 0.0},
                      {"dx": 0.2, "dy": 0.0, "ancora": "lado esquerdo (−X)"}])
    c._perguntar = lambda titulo, campos: next(respostas)
    c._avisar = lambda t: pytest.fail(t)
    c.furos_da_laje()
    (furo,) = E.dados(_so(s))["furos"]
    assert sorted({p[0] for p in furo}) == [2.25, 2.75]
    c.ajustar_perimetro()
    assert max(p[0] for p in E.dados(_so(s))["pontos"]) == pytest.approx(4.2)
    c.parametros["laje"]["metodo"] = "poligonal"
    fechar_janela(w)
