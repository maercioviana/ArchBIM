# SPDX-License-Identifier: GPL-3.0-or-later
"""Revolver: sólido fechado e com o volume certo, desenho no espaço, janela, edição e desfazer."""
import math
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QVector3D as V
from PySide6.QtTest import QTest

from archbim import elementos as E
from archbim import janela_revolver as J
from archbim import revolver as R
from core.history import History
from core.mesh import Mesh
from core.scene import Scene
from tests_archbim.conftest import abrir_janela, fechar_janela


def dado(**k):
    return {**R.TIPO[3], "ponto": [0.0, 0.0], "z": 0.0, **k}


def malha(d):
    m = Mesh()
    for f in R.faces(d):
        m.add_face([V(*p) for p in f], [[V(*p) for p in h] for h in getattr(f, "furos", ())])
    return m


def volume(m):
    """Com sinal: positivo só se as faces olham para fora."""
    return sum(V.dotProduct(t[0], V.crossProduct(t[1], t[2])) for f in m.faces for t in f.triangulate()) / 6


@pytest.mark.parametrize("nome", R.MODELOS)
def test_modelos_fechados_e_para_fora(nome):
    nos, fechado, proprios = R.MODELOS[nome]
    for giro in ({}, {"sentido_giro": "horário", "inclinacao_eixo": 40.0, "angulo": 30.0, "inicio": 20.0},
                 {"angulo_giro": 130.0, "sentido_giro": "para os dois lados"} if not proprios.get("subida") else {}):
        d = dado(perfil=nos, perfil_fechado=fechado, **{**proprios, **giro})
        m = malha(d)
        assert all(len(e.faces) == 2 for e in m.edges), giro
        assert volume(m) == pytest.approx(R.medidas(d)[0], rel=1e-2) and volume(m) > 0


def test_volume_da_esfera_e_corpos():
    esfera = dado(perfil=R.MODELOS["esfera"][0], segmentos=180, facetas_arco=45)
    assert volume(malha(esfera)) == pytest.approx(math.pi / 6, rel=2e-3)
    casca = malha(dado(corpo_rev="casca", segmentos=180))
    assert volume(casca) == pytest.approx(math.pi * (0.25 - 0.45 ** 2), rel=2e-3)
    meia = R.medidas(dado(angulo_giro=180.0))[0]
    assert meia == pytest.approx(R.medidas(dado())[0] / 2, rel=1e-6)
    # sem tampa a malha fica aberta só na borda da tampa
    assert sum(len(e.faces) == 1 for e in malha(dado(tampa_topo=False)).edges) == 48


@pytest.mark.parametrize("mudanca, trecho", [
    ({"angulo_giro": 720.0}, "subida"), ({"perfil": [[-0.2, 0, 0], [1, 1, 0]]}, "outro lado"),
    ({"corpo_rev": "casca", "espessura_casca": 0.0}, "espessura"), ({"subida": 0.5}, "encostar"),
    ({"perfil": [[0.2, 0, 0], [0.4, 0, 0], [0.4, 0.3, 0], [0.2, 0.3, 0]], "perfil_fechado": True, "angulo_giro": 720.0,
      "subida": 0.1}, "entraria"), ({"segmentos": 360, "angulo_giro": 36000.0, "subida": 1.0, "corpo_rev": "superfície"}, "faces")])
def test_recusa_com_motivo(mudanca, trecho):
    with pytest.raises(ValueError, match=trecho):
        R.faces(dado(**mudanca))


def test_do_desenho_volta_aos_pontos_clicados():
    pts = [V(1, 2, 0.5), V(2, 2, 0.5), V(2, 4, 0.5)]
    d = dado(**R.do_desenho(pts, V(0, 1, 0.5), V(0, 5, 0.5)))
    o, x, _y, z = R.matriz(d)
    for p, (r, h, _b) in zip(pts, d["perfil"]):
        assert (V(*(o[i] + x[i] * r + z[i] * h for i in range(3))) - p).length() < 1e-4
    em_pe = R.do_desenho(pts, V(0, 1, 0.5), V(0, 5, 0.5), em_pe=True)
    assert em_pe["inclinacao_eixo"] == 0
    with pytest.raises(ValueError, match="corta"):
        R.do_desenho(pts, V(1.5, 0, 0.5), V(1.5, 9, 0.5))
    with pytest.raises(ValueError, match="mesmo plano"):
        R.do_desenho(pts, V(0, 0, 1), V(0, 1, 3))


def test_curva_do_trecho():
    a, b = [0.0, 0.0, 0.0], [1.0, 0.0, 0.0]
    a[2] = R.curva_por(a, b, (0.5, -0.5))
    assert R.meio_do_trecho(a, b) == pytest.approx((0.5, -0.5))


def test_espelhar_elemento_troca_o_lado():
    from archbim import modificar
    cena = Scene()
    h = History(cena)
    g = E.criar(cena, h, "revolucao", ponto=[2.0, 0.0], angulo_giro=90.0, inclinacao_eixo=30.0, angulo=20.0, inicio=10.0)
    antes = [g.xform.map(v.position) if g.xform else v.position for v in g.mesh.vertices]
    novo = modificar.espelhar(cena, h, [g], (0, 0), (0, 1))[0]
    depois = [novo.xform.map(v.position) if novo.xform else v.position for v in novo.mesh.vertices]
    for p in antes:
        assert min((V(-p.x(), p.y(), p.z()) - q).length() for q in depois) < 1e-4


@pytest.fixture(scope="module")
def janela(app):
    w, c = abrir_janela()
    yield c
    fechar_janela(w)


@pytest.fixture
def casca(janela):
    c = janela
    c.janela.viewport.set_active_tool(None)
    c.cena.groups.clear()
    c.cena.selection.clear()
    c.revolver("pronto")
    c.janela_revolver.usar_modelo("cilindro")
    c.janela_revolver.plano.setCurrentIndex(0)
    c.janela_revolver.eixo.setCurrentIndex(0)
    yield c
    c.janela_revolver.reject()


def ctx(c, p):
    return SimpleNamespace(viewport=c.janela.viewport, world=V(*p), snap=None, screen=QPointF(0, 0))


def unico(c):
    (g, d), = [(g, d) for g, d in E.todos(c.cena) if d["tipo"] == "revolucao"]
    return g, d


def test_um_clique_cria_e_edita_ao_vivo(casca):
    c, jan = casca, casca.janela_revolver
    c.janela.viewport.active_tool.on_click(ctx(c, (3, 4, 0)))
    g, d = unico(c)
    assert d["ponto"] == [3, 4] and jan.alvos == [d["id"]] and jan.isVisible()
    passos = len(c.historia.undo_stack)
    jan.widgets["angulo_giro"].setValue(200.0)
    jan.aplicar()
    jan.widgets["corpo_rev"].setCurrentIndex(1)
    jan.aplicar()
    _g, d = unico(c)
    assert d["angulo_giro"] == 200 and d["corpo_rev"] == "casca" and d["ponto"] == [3, 4]
    assert len(c.historia.undo_stack) == passos + 1          # as duas mudanças são um passo só
    c.historia.undo()
    assert unico(c)[1]["angulo_giro"] == 360


def test_centro_e_raio(casca):
    c = casca
    c.revolver("raio")
    f = c.janela.viewport.active_tool
    f.on_click(ctx(c, (0, 0, 0)))
    f.on_hover(ctx(c, (0, 1, 0)))
    assert f.rubber_band_lines()
    f.on_value(c.janela.viewport, 2.0)
    d = unico(c)[1]
    assert max(n[0] for n in d["perfil"]) == pytest.approx(2.0) and d["inicio"] == pytest.approx(90)


def test_desenhar_em_pe_com_eixo_vertical(casca):
    c, jan = casca, casca.janela_revolver
    jan.plano.setCurrentText("em pé, ao longo de X")
    jan.eixo.setCurrentText("vertical (um clique)")
    c.revolver("desenhar")
    f = c.janela.viewport.active_tool
    for p in ((1, 0, 0), (2, 0, 0), (1.5, 0, 2)):
        f.on_click(ctx(c, p))
    f.on_key(c.janela.viewport, Qt.Key_Return, Qt.NoModifier)
    f.on_hover(ctx(c, (0, 0, 0)))
    assert len(f.rubber_band_lines()) > 10
    f.on_click(ctx(c, (1.7, 0, 0)))                          # corta o perfil: explica e espera outro eixo
    assert "corta" in jan.estado.text() and f.perfil
    f.on_click(ctx(c, (0, 0, 0)))
    d = unico(c)[1]
    assert [n[:2] for n in d["perfil"]] == [[1, 0], [2, 0], [1.5, 2]] and d["inclinacao_eixo"] == 0


def test_linhas_selecionadas(casca):
    c, jan = casca, casca.janela_revolver
    a, b, p = V(1, 0, 0), V(1, 0, 1), V(2, 0, 1)
    arestas = [c.cena.mesh.add_edge(a, b), c.cena.mesh.add_edge(b, p)]
    c.cena.selection.update(x for x in arestas)
    jan.eixo.setCurrentText("dois cliques")
    c.revolver("linhas")
    f = c.janela.viewport.active_tool
    f.on_click(ctx(c, (0, 0, 0)))
    f.on_click(ctx(c, (0, 0, 3)))
    assert sorted(n[0] for n in unico(c)[1]["perfil"]) == pytest.approx([1, 1, 2])
    c.cena.mesh.clear() if hasattr(c.cena.mesh, "clear") else None


def test_editor_do_perfil(casca):
    jan = casca.janela_revolver
    ed = jan.editor
    ed.resize(360, 300)
    n = len(ed.nos)
    pos = ed._tela(ed.nos[1]).toPoint()
    QTest.mousePress(ed, Qt.LeftButton, Qt.NoModifier, pos)
    QTest.mouseMove(ed, pos - QPoint(40, 0))
    QTest.mouseRelease(ed, Qt.LeftButton, Qt.NoModifier, pos - QPoint(40, 0))
    assert ed.nos[1][0] < 0.5 and jan.no_r.value() == pytest.approx(ed.nos[1][0], abs=1e-3)
    ed.inserir(0)
    assert len(ed.nos) == n + 1
    jan.no_c.setValue(90.0)
    assert jan.d["perfil"][ed.no][2] == pytest.approx(math.tan(math.pi / 8))
    ed.remover()
    jan.raio.setValue(1.5)
    assert jan._extremos()[0][1] == pytest.approx(1.5, abs=1e-3)
    for operacao in (ed.virar, ed.espelhar, ed.girar, ed.continuar):
        operacao()
        assert not jan.erro, operacao.__name__
    jan.contorno.setChecked(True)
    assert jan.d["perfil_fechado"] and not jan.erro


def test_erro_fica_na_janela_e_nao_no_modelo(casca):
    c, jan = casca, casca.janela_revolver
    c.janela.viewport.active_tool.on_click(ctx(c, (0, 0, 0)))
    jan.widgets["angulo_giro"].setValue(720.0)
    assert "subida" in jan.estado.text() and not jan.relogio.isActive() and not jan.botao.isEnabled()
    jan.aplicar()
    assert unico(c)[1]["angulo_giro"] == 360


def test_todo_parametro_tem_desenho_e_rotulo():
    from archbim.formulario import ROTULOS
    chaves = [k for ks in J.PAGINAS.values() for k in ks]
    assert set(R.TIPO[3]) - {"perfil", "perfil_fechado"} <= set(chaves) and set(chaves) <= set(ROTULOS)
    vazio = J.ilustrar("nada").toImage()
    for k in (*chaves, *J.MODOS, *R.MODELOS):
        assert J.ilustrar(k).toImage() != vazio, k
    for k in ("sentido_giro", "corpo_rev", "lado_casca"):
        assert len({J.ilustrar(k, v).toImage().cacheKey() for v in R.ESCOLHAS[k]}) == 3


def test_salva_e_abre(casca, tmp_path):
    from formats.igz import load_into, save_scene
    casca.janela.viewport.active_tool.on_click(ctx(casca, (1, 1, 0)))
    save_scene(casca.cena, tmp_path / "r.igz")
    outra = Scene()
    load_into(outra, tmp_path / "r.igz")
    (_g, d), = E.todos(outra)
    assert d["tipo"] == "revolucao" and d["perfil"] == unico(casca)[1]["perfil"]


def test_material_na_janela(casca):
    c, jan = casca, casca.janela_revolver
    c.janela.viewport.active_tool.on_click(ctx(c, (0, 0, 0)))
    w = jan.widgets["mat_corpo"]
    w.setCurrentIndex(w.findData("Concreto armado"))
    jan.aplicar()
    g, d = unico(c)
    assert d["mat_corpo"] == "Concreto armado" and all(f.attrs["mat"] == "Concreto armado" for f in g.mesh.faces)
