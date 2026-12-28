# SPDX-License-Identifier: GPL-3.0-or-later
"""Pilar: os 9 pontos de encaixe, ao criar, ao editar, ao girar, ao espelhar e na escolha com o mouse."""
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from archbim import elementos as E, geometria as G, modificar as MD
from archbim.elevacoes import limites
from core.history import History
from core.scene import Scene


def _caixa(g):
    x0, y0, _z, x1, y1, _t = limites(g)
    return pytest.approx((x0, y0, x1, y1), abs=1e-5)


@pytest.mark.parametrize("encaixe", G.ENCAIXES)
def test_o_ponto_clicado_fica_no_encaixe(encaixe):
    s = Scene()
    g = E.criar(s, History(s), "pilar", ponto=[5, 5], largura=0.2, profundidade=0.6, encaixe=encaixe)
    x0, y0, _z, x1, y1, _t = limites(g)
    lx, ly = G.ENCAIXES[encaixe]
    assert ((x0 + x1) / 2 + lx * 0.1, (y0 + y1) / 2 + ly * 0.3) == pytest.approx((5, 5), abs=1e-5)
    assert (x1 - x0, y1 - y0) == pytest.approx((0.2, 0.6), abs=1e-5)


def test_editar_girar_e_espelhar():
    s = Scene()
    h = History(s)
    g = E.criar(s, h, "pilar", ponto=[0, 0], largura=0.2, profundidade=0.4, encaixe="canto inferior esquerdo")
    assert (0, 0, 0.2, 0.4) == _caixa(g)
    g = E.editar(s, h, g, largura=0.5)                       # cresce a partir do canto encaixado
    assert (0, 0, 0.5, 0.4) == _caixa(g)
    g = E.editar(s, h, g, angulo=90.0)
    assert (-0.4, 0, 0, 0.5) == _caixa(g)
    d = MD._aplicar(MD._mundo(g), lambda x, y: (-x, y), eixo=90.0)      # espelhado no eixo Y
    assert (0, 0, 0.4, 0.5) == _caixa(E.criar(s, h, "pilar", **d))
    velho = {k: v for k, v in E.dados(g).items() if k != "encaixe"}     # pilar de projeto antigo: no centro
    assert G.do_encaixe_ao_centro(velho) == (0, 0)


def test_metodos_que_dizem_o_centro(app):
    from conftest import abrir_janela, fechar_janela
    w, c = abrir_janela()
    try:
        c.parametros["pilar"].update(metodo="dois cliques", encaixe="canto superior direito")
        c.ferramenta("pilar")
        t = w.viewport.active_tool
        for p in ((1, 1), (2, 3)):
            t._ponto(w.viewport, p)
        assert (1, 1, 2, 3) == _caixa(E.todos(c.cena)[0][0])
        c.parametros["pilar"].update(metodo="simples", largura=0.4, profundidade=0.4)
        c.ferramenta("pilar")
        t = w.viewport.active_tool
        t.cursor = (5.0, 5.0)
        xs = [p.x() for linha in t.rubber_band_lines()[:4] for p in linha]
        assert (min(xs), max(xs)) == pytest.approx((4.6, 5.0))          # o contorno mostra onde ele vai ficar
    finally:
        fechar_janela(w)


def test_escolha_com_o_mouse_e_o_teclado(app):
    from archbim.formulario import campo
    w, ler, _sinal = campo("encaixe", "centro", None)
    w.show()
    QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(4, 4))
    assert ler() == "canto superior esquerdo"
    QTest.keyClick(w, Qt.Key_Down)
    QTest.keyClick(w, Qt.Key_Right)
    assert ler() == "centro"
    w.close()
