# SPDX-License-Identifier: GPL-3.0-or-later
"""Corte 3D (vários planos), capturar/aplicar parâmetros e a graduação da régua."""
import pytest
from PySide6.QtGui import QVector3D as V

from archbim import cortes3d as C3
from archbim import elementos as E
from archbim import parametros as P
from archbim import regua as R
from core.history import History
from core.scene import Scene
from core.section import CutSet, cut_planes


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def test_varios_cortes_em_qualquer_direcao(cena):
    s, h = cena
    C3.adicionar(s, h, V(2, 0, 0), V(1, 0, 0))              # some o que está em x > 2
    C3.adicionar(s, h, V(0, 0, 1), V(0, 0, 1))              # e em z > 1
    C3.adicionar(s, h, V(0, 0, 0), V(-1, -1, -1))           # e um oblíquo
    assert C3.ligado(s) and len(cut_planes(s)) == 3
    corte = CutSet(cut_planes(s))
    assert corte.side(V(1, 1, 0.5)) < 0                     # passa pelos três
    assert corte.side(V(3, 1, 0.5)) > 0 and corte.side(V(1, 1, 2)) > 0 and corte.side(V(-1, -1, -1)) > 0
    az, inc = C3.angulos(V(-1, -1, -1))
    assert az == pytest.approx(225) and inc == pytest.approx(-35.264, abs=1e-3)
    assert cut_planes(s)[0] is cut_planes(s)[0]             # o mesmo objeto entre quadros
    s.archbim_cortes_suspensos = True
    assert cut_planes(s) == []
    s.archbim_cortes_suspensos = False
    C3.definir_modo(s, h, False)
    assert cut_planes(s) == []
    h.undo()
    assert len(cut_planes(s)) == 3


def test_girar_deslocar_inverter_e_limite(cena):
    s, h = cena
    n = C3.adicionar(s, h, V(2, 1, 0), V(1, 0, 0))
    C3.alterar(s, h, n, posicao=3.5)
    assert C3.posicao(C3.listar(s)[0]) == pytest.approx(3.5)
    C3.alterar(s, h, n, az=90.0)                            # gira em torno do ponto marcado
    p = cut_planes(s)[0]
    assert p.side(V(3.5, 1, 0)) == pytest.approx(0, abs=1e-5) and p.side(V(0, 5, 0)) > 0
    C3.alterar(s, h, n, inverter=True)
    assert cut_planes(s)[0].side(V(0, 5, 0)) < 0
    C3.alterar(s, h, n, ligado=False)
    assert cut_planes(s) == []
    for _ in range(C3.MAXIMO - 1):
        C3.adicionar(s, h, V(0, 0, 0), V(0, 1, 0))
    with pytest.raises(ValueError):
        C3.adicionar(s, h, V(0, 0, 0), V(0, 1, 0))
    C3.excluir(s, h)
    assert C3.listar(s) == []
    with pytest.raises(ValueError):
        C3.por_tres_pontos(V(0, 0, 0), V(1, 1, 1), V(2, 2, 2))


def test_definicoes_vao_para_outro_do_mesmo_tipo(cena):
    s, h = cena
    a = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.25, altura=2.6)
    b = E.criar(s, h, "parede", pontos=[[0, 3], [7, 3]])
    origem = P.definicoes(E.dados(a))
    muda = P.mudancas(origem, b)
    assert muda == {"espessura": 0.25, "altura": 2.6}
    b = E.editar(s, h, b, **muda)
    d = E.dados(b)
    assert d["espessura"] == 0.25 and d["pontos"] == [[0, 3], [7, 3]]      # o traçado é de cada um
    assert P.mudancas(origem, b) == {}
    assert not set(P.FORA) & set(origem)


@pytest.mark.parametrize("px_por_unidade, esperado", [(60, 1), (61, 1), (30, 2), (12, 5), (600, 0.1), (0.06, 1000)])
def test_passo_da_regua(px_por_unidade, esperado):
    assert R.passo(px_por_unidade) == pytest.approx(esperado)


def test_texto_da_regua():
    assert R.texto(1.5, 0.5) == "1,5" and R.texto(200, 100) == "200" and R.texto(-1e-12, 0.1) == "0,0"
