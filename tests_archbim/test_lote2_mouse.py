# SPDX-License-Identifier: GPL-3.0-or-later
"""Com o mouse e o arrasto de verdade: espelhar porta no vão, mover a linha de corte, faixa e navegador da prancha."""
import math

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QVector3D as V
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QToolButton

from archbim import cortes as CT
from archbim import elementos as E
from archbim import elevacoes as EL
from archbim import navegador_pranchas as NP
from conftest import abrir_janela, fechar_janela
from core.snap import disabled_snap_toggles, set_disabled_snap_toggles
from test_laje_mouse import DESLIGADAS_NO_DELL


@pytest.fixture(params=["todas ligadas", "como no DELL"])
def casa(app, request):
    antes = set(disabled_snap_toggles())
    set_disabled_snap_toggles(set() if request.param == "todas ligadas" else DESLIGADAS_NO_DELL)
    w, c = abrir_janela()
    c.parede = E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], fechada=True, espessura=0.2)
    c.cena.selection.clear()
    yield w, c
    set_disabled_snap_toggles(antes)
    w.viewport.set_active_tool(None)
    fechar_janela(w)


def _mundo(g):
    return [g.xform.map(v.position) for v in g.mesh.vertices]


def _mesmos_pontos(a, b):
    return len(a) == len(b) and all(min(math.dist(p, q) for q in b) < 1e-4 for p in a)


# ---- espelhar porta -------------------------------------------------------------------------------
@pytest.mark.parametrize("ponto", [(2, 0), (6, 2), (3, 4), (0, 1.5)])
@pytest.mark.parametrize("eixo", ["x", "y"])
@pytest.mark.parametrize("sentido", ["esquerda", "direita"])
def test_espelhar_porta_e_um_reflexo_exato_no_vao(casa, ponto, eixo, sentido):
    w, c = casa
    g = E.inserir_vao(c.cena, c.historia, "porta", c.parede, V(*ponto, 0), sentido=sentido, graus=60.0)
    d = E.dados(g)
    antes, (cx, cy) = _mundo(g), ponto
    c.cena.selection.clear()
    c.cena.selection.add(g)
    c.espelhar_vaos(eixo)
    (novo,) = [x for x in c.cena.selection]
    espelho = [(p.x(), 2 * cy - p.y(), p.z()) if eixo == "x" else (2 * cx - p.x(), p.y(), p.z()) for p in antes]
    assert _mesmos_pontos(espelho, [(p.x(), p.y(), p.z()) for p in _mundo(novo)])
    n = E.dados(novo)
    assert (n["parede"], n["segmento"], n["posicao"], n["id"]) == (d["parede"], d["segmento"], d["posicao"], d["id"])
    c.historia.undo()
    assert {k: E.dados(E.atual(c.cena, novo) or g)[k] for k in ("lado", "sentido")} == {k: d[k] for k in ("lado", "sentido")}


def test_botao_direito_e_comando_sem_selecao(casa):
    w, c = casa
    c.cena.selection.clear()
    c.espelhar_vaos("x")                                   # só avisa
    g = E.inserir_vao(c.cena, c.historia, "porta", c.parede, V(2, 0, 0))
    c.cena.selection.add(g)
    menu = QMenu()
    menu.addAction("Excluir")
    c.menu_do_botao_direito(menu)
    textos = [a.text() for a in menu.actions()]
    assert "Espelhar no eixo X" in textos and "Espelhar no eixo Y" in textos and textos[-1] == "Excluir"


# ---- linha de corte -------------------------------------------------------------------------------
def _planta(w, c):
    c.planta()
    QTest.qWait(300)
    assert EL._em_planta(w.viewport.camera)


def _px(vp, x, y):
    q = vp._world_to_pixel(V(x, y, 0))
    return QPoint(round(q[0]), round(q[1]))


def _arrastar(vp, a, b, soltar=True):
    QTest.mouseMove(vp, a)
    QTest.qWait(50)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, a)
    for i in range(1, 6):
        p = a + (b - a) * i / 5
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent
        QApplication.sendEvent(vp, QMouseEvent(QEvent.MouseMove, QPointF(p), QPointF(vp.mapToGlobal(p)), Qt.NoButton,
                                               Qt.LeftButton, Qt.NoModifier))
        QTest.qWait(60)                                    # o relógio da casca roda no meio do arrasto
    if soltar:
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, b)
        QTest.qWait(300)


@pytest.mark.parametrize("direcao", [(1, 0), (0, 1), (1, 1)])
@pytest.mark.parametrize("ferramenta", [None, "select"])
def test_arrastar_a_linha_move_o_corte(casa, direcao, ferramenta):
    w, c = casa
    vp = w.viewport
    plano = CT.criar(c.cena, c.historia, (3, 2), direcao, (3 - direcao[1], 2 + direcao[0]), ativar=False)
    _planta(w, c)
    w._activate_tool("select") if ferramenta else vp.set_active_tool(None)
    n0, p0 = V(plano.normal), V(plano.point)
    a, b = _px(vp, 3, 2), _px(vp, 3 + plano.normal.x(), 2 + plano.normal.y())
    _arrastar(vp, a, b)
    assert V.dotProduct(plano.point - p0, n0) == pytest.approx(1.0, abs=0.04)
    assert (plano.normal - n0).length() < 1e-6 and vp._archbim_corte is None and c.arrastar_corte.preso is None
    c.historia.undo()
    assert (plano.point - p0).length() < 1e-6


def test_esc_cancela_e_clique_parado_seleciona_o_que_esta_sob_a_linha(casa):
    w, c = casa
    vp = w.viewport
    plano = CT.criar(c.cena, c.historia, (3, 0), (1, 0), (3, 5), ativar=False)          # em cima da parede de baixo
    _planta(w, c)
    w._activate_tool("select")
    p0 = V(plano.point)
    _arrastar(vp, _px(vp, 3, 0), _px(vp, 3, 1), soltar=False)
    assert vp._archbim_corte[1]
    QTest.keyClick(vp, Qt.Key_Escape)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, _px(vp, 3, 1))
    assert vp._archbim_corte is None and (plano.point - p0).length() < 1e-9
    c.cena.selection.clear()
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, _px(vp, 3, 0))
    QTest.qWait(300)
    assert (plano.point - p0).length() < 1e-9
    assert any((E.dados(g) or {}).get("tipo") == "parede" for g in c.cena.selection if hasattr(g, "ext"))


def test_desenhando_a_linha_nao_rouba_o_clique(casa):
    w, c = casa
    CT.criar(c.cena, c.historia, (3, 2), (1, 0), (3, 5), ativar=False)
    _planta(w, c)
    c.ferramenta("parede")
    QTest.mousePress(w.viewport, Qt.LeftButton, Qt.NoModifier, _px(w.viewport, 3, 2))
    assert c.arrastar_corte.preso is None
    QTest.mouseRelease(w.viewport, Qt.LeftButton, Qt.NoModifier, _px(w.viewport, 3, 2))


# ---- navegador do compositor -----------------------------------------------------------------------
def test_soltar_cada_tipo_na_folha(casa):
    w, c = casa
    CT.criar(c.cena, c.historia, (3, 2), (1, 0), (3, 5), ativar=False)
    E.inserir_vao(c.cena, c.historia, "porta", c.parede, V(2, 0, 0))
    comp = w._ensure_composer()
    comp.resize(1300, 800)
    comp.show()
    comp.show_sheet(0)
    QTest.qWait(200)
    aba, abas = comp.archbim_navegador, comp._tabs
    assert abas.currentWidget() is aba and abas.tabText(0) == NP.TITULO and not abas.tabIcon(0).isNull()
    ramos = {aba.arvore.topLevelItem(i).text(0): i for i in range(aba.arvore.topLevelItemCount())}
    alvo = comp._view.viewport()
    for ramo in ("Plantas", "Plantas de forro", "Elevações", "Cortes", "Vistas 3D", "Documentos"):
        item = aba.arvore.topLevelItem(ramos[ramo]).child(0)
        assert item is not None, ramo
        dados = aba.arvore.mimeData([item])
        pos = QPoint(alvo.width() // 2, alvo.height() // 2)
        n = len(comp.comp.all_items())
        entrou = QDragEnterEvent(pos, Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(alvo, entrou)
        assert entrou.isAccepted(), ramo
        QApplication.sendEvent(alvo, QDropEvent(QPointF(pos), Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier))
        QTest.qWait(100)
        assert len(comp.comp.all_items()) > n, ramo
        assert abas.currentWidget() is aba                 # continua aberta para arrastar o próximo
    QTest.qWait(500)
    assert abas.currentWidget() is aba
    QTest.mouseClick(alvo, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
    comp._show_page("props")                               # depois de clicar na folha, volta ao normal
    assert abas.currentWidget() is comp.props
    textos = [t.text for t in comp.comp.texts]
    assert "PORTAS" in textos and "Largura (m)" in textos
    assert len({t.group_id for t in comp.comp.texts}) == 1
    n = len(comp.comp.all_items())
    comp.history.undo()                                    # a lista inteira é um passo só
    assert not comp.comp.texts and len(comp.comp.all_items()) < n - 5
    indice = aba.arvore.topLevelItem(ramos["Documentos"])
    aba.arvore.itemDoubleClicked.emit(indice.child(indice.childCount() - 1), 0)
    assert len(comp.comp.indices) == 1


# ---- faixa ----------------------------------------------------------------------------------------
def test_faixa_tem_todos_os_comandos_do_menu_e_fica_no_alto(casa):
    w, c = casa
    botoes = {b.defaultAction() for b in c.faixa.findChildren(QToolButton) if b.defaultAction()}
    do_menu = {a for m in (c.menu_archbim, *c.menus_proprios.values()) for a in m.actions() if not a.isSeparator()}
    assert do_menu == botoes and len(botoes) >= 31 and not c.faltando
    assert all(not a.icon().isNull() for a in botoes)
    # arrumação guardada por versão sem a faixa: ela volta para a primeira linha, sozinha
    w.removeToolBar(c.barra_faixa)
    c.barra_faixa.setObjectName("")
    velho = QMainWindow.saveState(w)
    c.barra_faixa.setObjectName("ab_faixa")
    from PySide6.QtCore import QSettings
    QSettings().setValue(c._chave_layout(), velho)
    c.barra_faixa.show()
    assert c.restaurar_layout()
    QTest.qWait(300)
    QSettings().remove(c._chave_layout())
    assert c.barra_faixa.isVisible() and c.barra_faixa.y() < c.barra_padrao.y() and c.barra_faixa.width() > 1000


def test_botao_da_faixa_espelha_e_a_faixa_recolhe(casa):
    w, c = casa
    g = E.inserir_vao(c.cena, c.historia, "porta", c.parede, V(2, 0, 0))
    c.cena.selection.clear()
    c.cena.selection.add(g)
    c.faixa.setCurrentIndex(1)
    QTest.qWait(50)
    b = next(b for b in c.faixa.findChildren(QToolButton) if b.text() == "Espelhar\nem Y")
    QTest.mouseClick(b, Qt.LeftButton)
    QTest.qWait(100)
    assert [E.dados(x)["sentido"] for x in c.cena.selection] == ["direita"]
    alto = c.faixa.height()
    c.faixa.tabBarDoubleClicked.emit(1)
    assert c.faixa.height() < alto / 2
    c.faixa.tabBarDoubleClicked.emit(1)
    assert c.faixa.height() == alto
