# SPDX-License-Identifier: GPL-3.0-or-later
"""Platôs, corte e aterro, curvas de nível, terreno de arquivo, prédio pela massa e índices do lote."""
import math

import pytest

from archbim import elementos as E
from archbim import massas as MA
from archbim import terreno as TE
from archbim.novos import relevo_de
from conftest import abrir_janela, fechar_janela

PLANO = {"pontos": [[0, 0], [40, 0], [40, 40], [0, 40]], "cotas": [0.0, 0.0, 0.0, 0.0]}
RAMPA = {"pontos": [[0, 0], [40, 0], [40, 40], [0, 40], [20, 20.5]], "cotas": [0.0, 4.0, 4.0, 0.0, 2.0]}      # 10 % em x


@pytest.fixture
def cena():
    from core.history import History
    from core.scene import Scene
    s = Scene()
    return s, History(s)


def _quadrado(x, y, lado):
    return [[x, y], [x + lado, y], [x + lado, y + lado], [x, y + lado]]


def _z(g, x, y):
    return float(TE.alturas(TE.triangulos(relevo_de(E.dados(g))), [x], [y])[0])


def _fechada(g):
    return all(len(a.faces) == 2 for a in g.mesh.edges if a.faces)


def test_aterro_em_terreno_plano_tem_o_volume_do_tronco(cena):
    s, h = cena
    E.criar(s, h, "malha", **PLANO)
    g = TE.criar_plato(s, h, _quadrado(15, 15, 10), 2.0, 1.5)
    assert _z(g, 20, 20) == pytest.approx(2) and _z(g, 13.5, 20) == pytest.approx(1, abs=0.02) and _z(g, 5, 5) == pytest.approx(0)
    # prisma + quatro taludes + quatro quartos de cone: 100*2 + 4*(10*3*2/2) + pi*9*2/3
    esperado = 200 + 120 + math.pi * 9 * 2 / 3
    d = E.dados(g)
    assert d["aterro_m3"] == pytest.approx(esperado, rel=0.02) and d["corte_m3"] == 0 and d["area_m2"] == 1600
    assert _fechada(g)
    h.undo()
    assert not E.dados(TE.terrenos(s)[0][0]).get("platos")


def test_meia_encosta_equilibra_corte_e_aterro(cena):
    s, h = cena
    E.criar(s, h, "malha", **RAMPA)
    g = TE.criar_plato(s, h, _quadrado(15, 15, 10), 2.0, 1.0)
    d = E.dados(g)
    assert d["corte_m3"] == pytest.approx(d["aterro_m3"], rel=0.05) and d["corte_m3"] > 12.5      # 12,5 só sob o platô
    assert _z(g, 16, 20) == pytest.approx(2) and _z(g, 35, 20) == pytest.approx(3.5, abs=0.02) and _fechada(g)
    g = E.editar(s, h, g, platos=[])
    assert _z(g, 16, 20) == pytest.approx(1.6) and E.dados(g)["corte_m3"] == 0


def test_corte_a_prumo_canto_reentrante_dois_platos_e_borda(cena):
    s, h = cena
    E.criar(s, h, "malha", **PLANO)
    ele = [[10, 10], [20, 10], [20, 14], [14, 14], [14, 20], [10, 20]]
    g = TE.criar_plato(s, h, ele, -2.0, 0.0)
    assert E.dados(g)["corte_m3"] == pytest.approx(64 * 2, rel=0.03) and _z(g, 17, 17) == pytest.approx(0) and _fechada(g)
    g = TE.criar_plato(s, h, ele, 1.0, 1.5)                          # em cima do mesmo: vale o último
    assert _z(g, 12, 12) == pytest.approx(1) and _fechada(g)
    g = TE.criar_plato(s, h, _quadrado(30, 30, 10), 2.0, 2.0)         # encosta no limite do terreno
    assert _z(g, 39.9, 39.9) == pytest.approx(2) and _fechada(g)
    for contorno, cota, talude in ((_quadrado(35, 35, 10), 0, 1), (_quadrado(100, 100, 5), 0, 1), (_quadrado(5, 5, 5), 1, -1),
                                   ([[1, 1], [2, 2]], 0, 1)):
        with pytest.raises(ValueError):
            TE.criar_plato(s, h, contorno, cota, talude)


def test_subregiao_acompanha_o_plato(cena):
    s, h = cena
    E.criar(s, h, "malha", **PLANO)
    sub = E.criar(s, h, "subregiao", pontos=_quadrado(17, 17, 4))
    assert E.dados(sub)["camada"] == "grama"                          # o material de fábrica não se perde
    TE.criar_plato(s, h, _quadrado(15, 15, 10), 2.0)
    nova = next(g for g, d in E.todos(s) if d["tipo"] == "subregiao")
    assert min(v.position.z() for v in nova.mesh.vertices) == pytest.approx(2, abs=0.01)
    h.undo()
    assert sub in s.groups


def test_curvas_de_nivel(cena):
    s, h = cena
    g = E.criar(s, h, "malha", **RAMPA)
    trechos = TE.curvas(relevo_de(E.dados(g)), 1.0)
    assert {z for z, _a, _b in trechos} == {1, 2, 3, 4} or {z for z, _a, _b in trechos} == {1, 2, 3}
    um = [(a, b) for z, a, b in trechos if z == 1]
    assert sum(math.dist(a, b) for a, b in um) == pytest.approx(40) and all(p[0] == pytest.approx(10) for t in um for p in t)
    faces = len(g.mesh.faces)
    com = E.editar(s, h, g, curvas=1.0)
    soltas = [a for a in com.mesh.edges if not a.faces]
    assert len(com.mesh.faces) == faces and len(soltas) == len(trechos)
    with pytest.raises(ValueError):
        E.editar(s, h, com, curvas=0.0001)


@pytest.mark.parametrize("texto", (
    "x;y;z\n0;0;740,5\n10;0;741,25\n0;10;742\n", "0 0 740.5\n10 0 741.25\n0 10 742\n",
    "N,X,Y,Z,DESC\n1,0,0,740.5,poste\n2,10,0,741.25,meio fio\n3,0,10,742,muro\n", "P1;0;0;740,5\nP2;10;0;741,25\nP3;0;10;742\n",
    "0\t0\t740,5\n10\t0\t741,25\n0\t10\t742\n"))
def test_ler_pontos(texto, tmp_path):
    arq = tmp_path / "p.csv"
    arq.write_text(texto, encoding="utf-8")
    assert TE.ler_pontos(arq) == [(0, 0, 740.5), (10, 0, 741.25), (0, 10, 742)]


def test_terreno_de_pontos_utm(cena, tmp_path):
    s, h = cena
    pts = [(250000 + i * 2, 7400000 + j * 2, 740 + i * 0.1) for i in range(60) for j in range(60)]
    dados, desloca = TE.dados_da_malha(pts, zero=740)
    assert desloca == (250000, 7400000) and len(dados["pontos"]) <= TE.MAXIMO_DE_PONTOS
    g = E.criar(s, h, "malha", **dados)
    assert _z(g, 60, 60) == pytest.approx(3, abs=0.02)
    (tmp_path / "ruim.csv").write_text("nome;valor\na;b\n")
    with pytest.raises(ValueError):
        TE.ler_pontos(tmp_path / "ruim.csv")
    with pytest.raises(ValueError):
        TE.dados_da_malha([(0, 0, 1), (1, 0, 1), (0, 1, 1)])


def test_contornos_da_selecao(cena):
    s, h = cena
    laje = E.criar(s, h, "laje", pontos=_quadrado(0, 0, 4))
    s.selection.add(laje)
    (c,) = TE.contornos_da_selecao(s, 1.0)
    assert min(p[0] for p in c) == -1 and max(p[0] for p in c) == 5
    s.selection.clear()
    with pytest.raises(ValueError):
        TE.contornos_da_selecao(s)


def test_massa_afunilada_e_torcida(cena):
    from archbim.documentacao import volume_do_grupo
    s, h = cena
    g = E.criar(s, h, "massa", pontos=_quadrado(0, 0, 10), altura=9.0, andares=3, escala_topo=0.0)
    assert all(len(a.faces) >= 2 for a in g.mesh.edges) and volume_do_grupo(g) == pytest.approx(300)
    assert E.dados(g)["area_m2"] == pytest.approx(100 * (1 + 4 / 9 + 1 / 9), abs=0.01)
    g = E.editar(s, h, g, escala_topo=1.0, giro_topo=30.0)
    assert volume_do_grupo(g) > 800 and E.dados(g)["area_m2"] == 300


def test_predio_pela_massa_e_indices(cena):
    s, h = cena
    E.criar(s, h, "divisa", pontos=_quadrado(-5, -5, 20), fechada=True)
    g = E.criar(s, h, "massa", pontos=_quadrado(0, 0, 10), altura=9.0, andares=3)
    i = MA.indices(s)
    assert (i["lote"], i["projecao"], i["construida"], i["taxa"], i["coeficiente"]) == (400, 100, 300, 25, 0.75)
    antes = len(s.groups)
    feitos, novos = MA.construir(s, h, [(g, E.dados(g))], ("lajes", "paredes", "cobertura"))
    assert len(feitos) == 7 and novos == 3                           # o térreo já existia
    assert [p["cota"] for p in E.projeto(s)["pavimentos"]] == [0, 3, 6, 9]
    assert {x.layer for x in feitos} == {p["nome"] for p in E.projeto(s)["pavimentos"]}
    topo = max(v.position.z() for x in feitos for v in x.mesh.vertices)
    assert topo == pytest.approx(9)
    h.undo()
    assert len(s.groups) == antes and len(E.projeto(s)["pavimentos"]) == 1
    with pytest.raises(ValueError):
        MA.construir(s, h, [], ("lajes",))
    assert MA.construir(s, h, [(g, E.dados(g))], ("fachada",))[0][0].ifc["class"] == "IfcCurtainWall"


def test_na_janela(app):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QVector3D as V
    from archbim import aba_massa as MT
    from tools.base import ToolContext
    w, c = abrir_janela()
    try:
        assert not c.faltando and "Massa e terreno" in [c.faixa.tabText(i) for i in range(c.faixa.count())]
        E.criar(c.cena, c.historia, "malha", **PLANO)
        c.planta()
        c._perguntar = lambda _t, campos: {**{k: v for k, _r, v in campos}, "cota": 1.0, "talude": 1.0}
        MT.plato(c)

        def clicar(x, y):
            ctx = ToolContext(w.viewport, V(x, y, 0), QPointF(0, 0), Qt.NoModifier, None)
            w.viewport.active_tool.on_hover(ctx)
            w.viewport.active_tool.on_click(ctx)
        clicar(10, 10)
        clicar(20, 20)
        d = TE.terrenos(c.cena)[0][1]
        assert len(d["platos"]) == 1 and d["aterro_m3"] > 100
        c._perguntar = lambda _t, campos: {"cota": 2.0, "talude": 0.0, "tirar": False}
        assert E.dados(MT.editar_platos(c))["platos"][0]["cota"] == 2
        c._perguntar = lambda _t, campos: {"cota": 2.0, "talude": 0.0, "tirar": True}
        assert not E.dados(MT.editar_platos(c))["platos"]
        c._perguntar = lambda _t, campos: {"curvas": 0.5}
        assert E.dados(MT.curvas(c))["curvas"] == 0.5
        MT._ligar(c, "malha", metodo="por pontos")                   # o terreno por pontos continua funcionando
        for p in ((50, 0), (60, 0), (60, 10)):
            clicar(*p)
        w.viewport.active_tool.terminar(w.viewport)
        assert len(TE.terrenos(c.cena)) == 2
        E.criar(c.cena, c.historia, "massa", pontos=_quadrado(5, 5, 6), altura=6.0, andares=2)
        assert MT.da_massa(c, ("lajes",))[1] == 1
        MT._objeto(c, 'árvore')()
        assert c.parametros['objeto']['peca'] == 'árvore' and c.parametros['objeto']['altura'] == 3.5
        MT.mostrar_massas(c)
        assert all(g.hidden for g, _d in MA.massas(c.cena))
        assert "divisa fechada" in MT.texto_dos_indices(c.cena)
    finally:
        fechar_janela(w)


def test_numeros_em_portugues():
    from archbim.aba_massa import _n
    assert _n(1234567.891) == "1.234.567,89" and _n(0.5, 1) == "0,5"
