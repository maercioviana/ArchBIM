# SPDX-License-Identifier: GPL-3.0-or-later
"""Chanfrar e bolear: medidas, raio mínimo, segmentos, elementos que guardam o corte e paredes unidas."""
import math

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QMatrix4x4, QVector3D as V

from archbim import chanfro as C
from archbim import elementos as E
from archbim import modificar as MD
from conftest import abrir_janela, fechar_janela
from core import solids
from core.group import Group
from core.history import History
from core.mesh import Mesh
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def caixa(x=1.0, y=1.0, z=1.0):
    m = Mesh()
    b = [V(0, 0, 0), V(x, 0, 0), V(x, y, 0), V(0, y, 0)]
    t = [p + V(0, 0, z) for p in b]
    for f in [b[::-1], t] + [[b[i], b[(i + 1) % 4], t[(i + 1) % 4], t[i]] for i in range(4)]:
        m.add_face(f)
    return m


def aresta(m, a, b):
    return m.find_edge(m.vertex_at(V(*a)), m.vertex_at(V(*b)))


def topo(m, z=1.0):
    return [e for e in m.edges if abs(e.a.z() - z) < 1e-6 and abs(e.b.z() - z) < 1e-6]


def volume(x):
    return solids.solid_volume(x if isinstance(x, Group) else Group(x, name="x"))


RETA = {"forma": C.RETO, "medida": "reta", "valor": 0.1}


# ---- sólidos -----------------------------------------------------------------
@pytest.mark.parametrize("m, area", [
    (RETA, 0.1 ** 2 / 4),                                                   # a reta de 10 cm é a hipotenusa
    ({"medida": "distancia", "valor": 0.1}, 0.1 ** 2 / 2),
    ({"medida": "duas", "valor": 0.1, "valor2": 0.3}, 0.1 * 0.3 / 2),
    ({"medida": "angulo", "valor": 0.1, "graus": 60.0}, 0.1 ** 2 * math.tan(math.radians(60)) / 2),
])
def test_medidas_do_chanfro_reto_numa_aresta(cena, m, area):
    s, h = cena
    s.mesh = caixa()
    C.aplicar(s, h, [(None, s.mesh, [aresta(s.mesh, (0, 0, 1), (1, 0, 1))])], {"forma": C.RETO, **m})
    assert volume(s.mesh) == pytest.approx(1 - area, abs=1e-5)
    h.undo()
    assert volume(s.mesh) == pytest.approx(1)
    h.redo()
    assert volume(s.mesh) == pytest.approx(1 - area, abs=1e-5)


def test_inverter_troca_o_lado_das_duas_distancias(cena):
    s, h = cena
    topos = []
    for inverter in (False, True):
        s.mesh = caixa()
        C.aplicar(s, h, [(None, s.mesh, [aresta(s.mesh, (0, 0, 1), (1, 0, 1))])],
                  {"medida": "duas", "valor": 0.1, "valor2": 0.3, "inverter": inverter})
        topos.append(min(v.position.y() for v in s.mesh.vertices if v.position.z() > 0.999))
    assert topos == pytest.approx([0.1, 0.3], abs=1e-5)                     # distância 1 na face deitada


def test_duas_distancias_no_contorno_inteiro(cena):
    s, h = cena
    s.mesh = caixa()
    C.aplicar(s, h, [(None, s.mesh, C.sequencia(s.mesh, topo(s.mesh)[0]))],
              {"medida": "duas", "valor": 0.1, "valor2": 0.2})
    assert volume(s.mesh) == pytest.approx(0.8 + 0.2 / 3 * (1 + 0.64 + 0.8), abs=1e-5)


def test_boleado_em_sequencia_soltas_e_no_canto_de_tres(cena):
    s, h = cena
    s.mesh = caixa()
    C.aplicar(s, h, [(None, s.mesh, topo(s.mesh))], {"forma": C.CURVO, "raio": 0.1, "segmentos": 16})
    assert 1 - volume(s.mesh) == pytest.approx(4 * (1 - math.pi / 4) * 0.01, rel=0.08)
    s.mesh = caixa()                                                        # duas arestas que não se tocam
    soltas = [aresta(s.mesh, (0, 0, 1), (1, 0, 1)), aresta(s.mesh, (0, 1, 0), (1, 1, 0))]
    C.aplicar(s, h, [(None, s.mesh, soltas)], {"forma": C.CURVO, "raio": 0.1, "segmentos": 16})
    assert 1 - volume(s.mesh) == pytest.approx(2 * (1 - math.pi / 4) * 0.01, rel=0.02)
    s.mesh = caixa()
    C.aplicar(s, h, [(None, s.mesh, list(s.mesh.edges))], {"forma": C.CURVO, "raio": 0.1})
    assert solids.is_solid(Group(s.mesh, name="x"))


def test_face_do_chanfro_reto_tem_linhas_e_a_do_boleado_e_lisa(cena):
    s, h = cena
    for m, suaves in ((RETA, 0), ({"forma": C.CURVO, "raio": 0.1, "segmentos": 4}, 5)):
        s.mesh = caixa()
        C.aplicar(s, h, [(None, s.mesh, [aresta(s.mesh, (0, 0, 1), (1, 0, 1))])], m)
        assert sum(e.soft for e in s.mesh.edges) == suaves


@pytest.mark.parametrize("longe", [0.0, 60.0])
def test_raio_minimo_de_meio_milimetro(cena, longe):
    s, h = cena
    s.mesh = caixa()
    g = Group(s.mesh, name="x")
    s.mesh = Mesh()
    for v in list(g.mesh.vertices):
        g.mesh.move_vertex(v, V(longe, longe, 0))
    s.groups.append(g)
    for raio in (0.0, 0.0004, -1.0):
        with pytest.raises(ValueError, match="0,5 mm"):
            C.aplicar(s, h, [(g, g.mesh, topo(g.mesh))], {"forma": C.CURVO, "raio": raio})
    C.aplicar(s, h, [(g, g.mesh, topo(g.mesh))], {"forma": C.CURVO, "raio": 0.0005})
    assert len(g.mesh.faces) == 6 + 4 * 3
    assert solids.is_solid(g)


def test_grande_demais_avisa_e_nao_muda_nada(cena, app):
    s, h = cena
    s.mesh = caixa()
    with pytest.raises(ValueError, match="grande"):
        C.aplicar(s, h, [(None, s.mesh, [aresta(s.mesh, (0, 0, 1), (1, 0, 1))])], {"forma": C.CURVO, "raio": 2.0})
    assert len(s.mesh.faces) == 6 and not h.undo_stack


def test_grupo_em_escala_mede_no_mundo(cena):
    s, h = cena
    g = Group(caixa(), name="x")
    g.xform = QMatrix4x4()
    g.xform.scale(2)
    s.groups.append(g)
    C.aplicar(s, h, [(g, g.mesh, [aresta(g.mesh, (0, 0, 1), (1, 0, 1))])], {"medida": "distancia", "valor": 0.1})
    assert min(v.position.y() for v in g.mesh.vertices if v.position.z() > 0.999) == pytest.approx(0.05)


# ---- segmentos ---------------------------------------------------------------
def linha(s, *pts):
    return [s.mesh.add_edge(V(*a, 0), V(*b, 0)) for a, b in zip(pts, pts[1:])]


def comprimento(m):
    return sum(e.length() for e in m.edges)


def test_cantos_de_linhas_em_sequencia(cena):
    s, h = cena
    segs = linha(s, (0, 0), (1, 0), (1, 1), (2, 1))
    assert C.sequencia(s.mesh, segs[1]) == segs
    C.aplicar(s, h, [(None, s.mesh, segs)], RETA)
    k = 0.1 / math.sqrt(2)
    assert len(s.mesh.edges) == 5 and comprimento(s.mesh) == pytest.approx(3 - 4 * k + 0.2, abs=1e-5)
    h.undo()
    assert len(s.mesh.edges) == 3


def test_retangulo_desenhado_boleado_continua_uma_face(cena):
    s, h = cena
    s.mesh.add_face([V(0, 0, 0), V(2, 0, 0), V(2, 1, 0), V(0, 1, 0)])
    C.aplicar(s, h, [(None, s.mesh, C.sequencia(s.mesh, s.mesh.edges[0]))], {"forma": C.CURVO, "raio": 0.2, "segmentos": 24})
    (f,) = s.mesh.faces
    assert f.area() == pytest.approx(2 - (4 - math.pi) * 0.04, abs=2e-4)
    assert all(len(e.faces) == 1 for e in s.mesh.edges)


def test_segmentos_que_nao_se_tocam_vao_ate_o_canto(cena):
    s, h = cena
    a, b = s.mesh.add_edge(V(0, 0, 0), V(0.7, 0, 0)), s.mesh.add_edge(V(1, 0.3, 0), V(1, 1, 0))
    C.aplicar(s, h, [(None, s.mesh, [a, b])], {"medida": "distancia", "valor": 0.1})
    pontos = {tuple(round(c, 4) for c in v.position.toTuple()[:2]) for v in s.mesh.vertices}
    assert pontos == {(0, 0), (0.9, 0), (1, 0.1), (1, 1)}


def test_segmentos_sem_canto_avisam(cena):
    s, h = cena
    a, b = s.mesh.add_edge(V(0, 0, 0), V(1, 0, 0)), s.mesh.add_edge(V(0, 1, 0), V(1, 1, 0))
    for escolha, texto in (([a], "dois segmentos"), ([a, b], "paralelos")):
        with pytest.raises(ValueError, match=texto):
            C.aplicar(s, h, [(None, s.mesh, escolha)], RETA)
    c = s.mesh.add_edge(V(1, 0, 0), V(1, 0.05, 0))
    with pytest.raises(ValueError, match="maior que um dos segmentos"):
        C.aplicar(s, h, [(None, s.mesh, [a, c])], RETA)


# ---- elementos ---------------------------------------------------------------
def pilar(cena, **extra):
    return E.criar(*cena, "pilar", ponto=[1, 1], largura=0.4, profundidade=0.4, altura=3.0, **extra)


def quinas(g):
    return [e for e in g.mesh.edges if abs(e.a.z() - e.b.z()) > 1]


def test_pilar_guarda_o_chanfro_ao_editar_girar_e_desfazer(cena):
    s, h = cena
    g = pilar(cena)
    C.aplicar(s, h, [(g, g.mesh, quinas(g))], {"medida": "distancia", "valor": 0.05})
    area = 0.16 - 4 * 0.05 ** 2 / 2
    assert volume(g) == pytest.approx(3 * area, abs=1e-4)
    g = E.editar(s, h, g, altura=4.0, largura=0.6)
    assert volume(g) == pytest.approx(4 * (0.24 - 0.005), abs=1e-4)
    g = E.editar(s, h, g, angulo=30.0)
    assert volume(g) == pytest.approx(4 * (0.24 - 0.005), abs=1e-4)
    (copia,) = MD.espelhar(s, h, [g], (3, 0), (3, 1))
    assert volume(copia) == pytest.approx(4 * (0.24 - 0.005), abs=1e-4)
    for _ in range(4):
        h.undo()
    assert not h.undo_stack[1:] and volume(E.todos(s)[0][0]) == pytest.approx(0.48, abs=1e-4)
    for _ in range(3):
        h.redo()
    assert volume(E.todos(s)[0][0]) == pytest.approx(4 * (0.24 - 0.005), abs=1e-4)


def test_remover_e_dois_chanfros_em_ordem(cena):
    s, h = cena
    g = pilar(cena)
    a = quinas(g)
    C.aplicar(s, h, [(g, g.mesh, a[:1])], {"medida": "distancia", "valor": 0.05})
    C.aplicar(s, h, [(g, g.mesh, [e for e in quinas(g) if C.e_solida(e) and all(abs(f.normal().x()) in (0, 1) for f in e.faces)][:1])],
              {"forma": C.CURVO, "raio": 0.05})
    v = volume(g)
    g = E.editar(s, h, g, altura=6.0)
    assert volume(g) == pytest.approx(2 * v, abs=1e-4) and len(E.dados(g)["chanfros"]) == 2
    (g,) = C.remover(s, h, [g])
    assert volume(g) == pytest.approx(0.96, abs=1e-4)


def test_salvar_e_abrir_nao_corta_de_novo(cena, tmp_path):
    from formats import igz
    s, h = cena
    g = pilar(cena)
    C.aplicar(s, h, [(g, g.mesh, quinas(g))], {"forma": C.CURVO, "raio": 0.05})
    v = volume(g)
    igz.save_scene(s, tmp_path / "a.igz")
    nova = Scene()
    igz.load_into(nova, tmp_path / "a.igz")
    (x, _d), = E.todos(nova)
    E.criar(nova, History(nova), "pilar", ponto=[9, 9])
    assert volume(x) == pytest.approx(v, abs=1e-5)


def test_laje_boleada_no_contorno(cena):
    s, h = cena
    g = E.criar(s, h, "laje", pontos=[[0, 0], [5, 0], [5, 4], [0, 4]], espessura=0.2)
    alto = max(v.position.z() for v in g.mesh.vertices)
    borda = C.sequencia(g.mesh, topo(g.mesh, alto)[0])
    assert len(borda) == 4
    C.aplicar(s, h, [(g, g.mesh, borda)], {"forma": C.CURVO, "raio": 0.03})
    antes = volume(g)
    g = E.editar(s, h, g, espessura=0.3)
    assert volume(g) == pytest.approx(antes + 2.0, abs=1e-3)


# ---- paredes unidas ----------------------------------------------------------
def canto(cena):
    s, h = cena
    a, b = (E.criar(s, h, "parede", pontos=p, espessura=0.2, altura=2.8) for p in ([[0, 0], [4, 0]], [[4, 0], [4, 3]]))
    return a, b


def fora(g):
    return next(e for e in g.mesh.edges if C.na_junta(e) and abs(e.a.z() - e.b.z()) > 1
                and all(abs(g.xform.map(p).x() - 4.1) < 1e-3 for p in (e.a, e.b)))


@pytest.mark.parametrize("m, area", [({"medida": "distancia", "valor": 0.05}, 0.05 ** 2 / 2),
                                     ({"medida": "duas", "valor": 0.05, "valor2": 0.1}, 0.05 * 0.1 / 2),
                                     ({"forma": C.CURVO, "raio": 0.1, "segmentos": 24}, (1 - math.pi / 4) * 0.01)])
def test_canto_de_paredes_unidas(cena, m, area):
    s, h = cena
    a, b = canto(cena)
    antes = volume(a) + volume(b)
    e = fora(a)
    ((outra, delas),) = C.par_da_junta(s, a, e)
    assert outra is b and len(delas) == 1
    C.aplicar(s, h, [(a, a.mesh, [e]), (b, b.mesh, delas)], m)
    assert antes - volume(a) - volume(b) == pytest.approx(2.8 * area, rel=0.01)
    em_pe = [x for x in a.mesh.edges if abs(x.a.z() - x.b.z()) > 1 and not C.na_junta(x) and x.a.x() > 3.5]
    assert em_pe and all(x.soft == (m.get("forma") == C.CURVO) for x in em_pe if a.xform.map(x.a).y() < -0.09)
    b = E.editar(s, h, b, comprimento=5.0)                                  # refaz as duas: o canto continua cortado
    a = E.por_id(s, E.dados(a)["id"])
    assert volume(a) + volume(b) == pytest.approx(antes + 2 * 0.2 * 2.8 - 2.8 * area, rel=1e-3)
    a = E.editar(s, h, a, altura=3.0)
    b = E.editar(s, h, E.por_id(s, E.dados(b)["id"]), altura=3.0)
    a = E.por_id(s, E.dados(a)["id"])
    assert volume(a) + volume(b) == pytest.approx(3.0 * (9.0 * 0.2 - area), rel=1e-3)


def test_canto_de_dentro_das_paredes_unidas_avisa(cena):
    s, h = cena
    a, _b = canto(cena)
    dentro = next(e for e in a.mesh.edges if C.na_junta(e) and abs(e.a.z() - e.b.z()) > 1 and e is not fora(a))
    with pytest.raises(ValueError, match="canto de dentro"):
        C.aplicar(s, h, [(a, a.mesh, [dentro])], RETA)


def test_porta_na_parede_chanfrada(cena):
    s, h = cena
    a = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2, altura=2.8)
    C.aplicar(s, h, [(a, a.mesh, C.aresta_inteira(a.mesh, topo(a.mesh, 2.8)[0]))], {"medida": "distancia", "valor": 0.05})
    v = volume(a)
    porta = E.inserir_vao(s, h, "porta", a, V(2, 0, 0))
    a = E.por_id(s, E.dados(a)["id"])
    com_porta = volume(a)
    assert com_porta < v - 0.2
    a = E.editar(s, h, a, espessura=0.25)
    assert E.dados(a)["chanfros"] and a.ext.get(C.FEITO)
    assert volume(a) == pytest.approx(com_porta + 0.05 * (4 * 2.8 - (v - com_porta) / 0.2), abs=0.01)
    E.apagar(s, h, E.vaos_de(s, a)[0])
    assert porta is not None


# ---- o comando com o mouse ----------------------------------------------------
@pytest.fixture
def casa(app):
    w, c = abrir_janela()
    yield w, c
    w.viewport.set_active_tool(None)
    fechar_janela(w)


def clicar(w, p, duplo=False):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    for _ in range(3):                                                      # a barra que some muda a altura da vista
        QApplication.processEvents()
    x, y = w.viewport._world_to_pixel(p)
    q = QPoint(round(x), round(y))
    QTest.mouseMove(w.viewport, q)
    QTest.mouseClick(w.viewport, Qt.LeftButton, Qt.NoModifier, q)
    if duplo:
        QTest.mouseDClick(w.viewport, Qt.LeftButton, Qt.NoModifier, q)
    QApplication.processEvents()


def enquadrar(w):
    from PySide6.QtWidgets import QApplication
    w._on_zoom_extents()
    QApplication.processEvents()


def test_comando_na_laje_com_dois_cliques_enter_e_remover(casa):
    from PySide6.QtTest import QTest
    w, c = casa
    g = E.criar(c.cena, c.historia, "laje", pontos=[[0, 0], [5, 0], [5, 4], [0, 4]], espessura=0.5)
    c.tres_d()
    enquadrar(w)
    alto = max(v.position.z() for v in g.mesh.vertices)
    c.chanfrar()
    f = w.viewport.active_tool
    d = f.dialogo
    assert d.isVisible() and not d.botao.isEnabled()
    vista = [e for e in topo(g.mesh, alto) if f._achar(w.viewport, *w.viewport._world_to_pixel((e.a + e.b) / 2))]
    assert vista
    meio = (vista[0].a + vista[0].b) / 2
    clicar(w, meio)
    assert len(f.escolhidas) == 1 and f._linhas and f._faces
    clicar(w, meio)
    assert not f.escolhidas
    clicar(w, meio, duplo=True)
    assert len(f.escolhidas) == 4
    d.curvo.setChecked(True)
    d.raio.setValue(0.0)
    assert d.raio.value() == 0.5                                            # o mínimo pedido
    assert d.forma.isRowVisible(d.raio) and not d.forma.isRowVisible(d.valor)
    d.raio.setValue(30.0)
    v = volume(g)
    QTest.keyClick(w.viewport, Qt.Key_Return)
    assert volume(g) < v and E.dados(g)["chanfros"][0]["raio"] == pytest.approx(0.03) and not f.escolhidas
    f.remover()
    assert volume(E.todos(c.cena)[0][0]) == pytest.approx(v, abs=1e-5)
    d.reject()
    assert w.viewport.active_tool is not f


def test_comando_em_segmentos_e_medida_grande_demais(casa):
    w, c = casa
    a, b = linha(c.cena, (0, 0), (3, 0), (3, 2))
    c.planta()
    enquadrar(w)
    c.chanfrar()
    f = w.viewport.active_tool
    clicar(w, V(1.5, 0, 0))
    assert "dois segmentos" in f.dialogo.estado.text()
    clicar(w, V(3, 1, 0))
    assert [e for _g, _m, e in f.escolhidas] == [a, b] and f.dialogo.botao.isEnabled()
    f.dialogo.reto.setChecked(True)
    f.dialogo.medida.setCurrentIndex(f.dialogo.medida.findData("duas"))
    f.dialogo.valor.setValue(5000)
    assert not f.dialogo.botao.isEnabled() and "maior" in f.dialogo.estado.text()
    f.dialogo.valor.setValue(500)
    f.dialogo.valor2.setValue(1000)
    f.dialogo.botao.click()
    assert {tuple(round(x, 3) for x in v.position.toTuple()[:2]) for v in c.cena.mesh.vertices} == {(0, 0), (2.5, 0), (3, 1), (3, 2)}
    c.historia.undo()
    assert len(c.cena.mesh.edges) == 2
    f.on_cancel(w.viewport)
    assert w.viewport.active_tool is not f


def test_selecao_anterior_entra_e_paredes_unidas_vao_juntas(casa):
    w, c = casa
    segs = linha(c.cena, (10, 0), (13, 0), (13, 2))
    c.cena.selection.update(segs)
    c.chanfrar()
    assert len(w.viewport.active_tool.escolhidas) == 2
    a, b = canto((c.cena, c.historia))
    e = fora(a)
    conjunto = w.viewport.active_tool._conjunto(a, a.mesh, e, False)
    assert {id(g) for g, _m, _e in conjunto} == {id(a), id(b)}
