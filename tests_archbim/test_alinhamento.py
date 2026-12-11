# SPDX-License-Identifier: GPL-3.0-or-later
"""Alinhamento ao traçar: o ponto gruda no X e/ou Y de pontos já existentes."""
import math

from PySide6.QtGui import QVector3D as V

from core.inference import align_to_points, parallel_to


def tela(p):                       # 100 px por metro: a tolerância de 10 px é 0,10 m
    return (p.x() * 100, p.y() * 100)


def alinhar(ponto, refs, inicio=None, direcao=None):
    return align_to_points(ponto, refs, tela, *tela(ponto), inicio, direcao)


def perto(p, x, y):
    return math.isclose(p.x(), x, abs_tol=1e-5) and math.isclose(p.y(), y, abs_tol=1e-5)


def test_um_eixo_e_os_dois():
    p, linhas = alinhar(V(0.05, 3.0, 0), [V(0, 0, 0)])
    assert perto(p, 0, 3) and [e for _r, e in linhas] == ["y"]
    p, linhas = alinhar(V(0.05, 2.95, 0), [V(0, 0, 0), V(4, 3, 0)])
    assert perto(p, 0, 3) and sorted(e for _r, e in linhas) == ["x", "y"]


def test_longe_nao_alinha():
    assert alinhar(V(0.5, 3.0, 0), [V(0, 0, 0)]) is None


def test_direcao_travada_acha_o_cruzamento():
    # saindo de (4, 3) para a esquerda, para em x = 0 sem sair da horizontal
    p, linhas = alinhar(V(0.06, 3.0, 0), [V(0, 0, 0), V(4, 3, 0)], inicio=V(4, 3, 0), direcao=V(-1, 0, 0))
    assert perto(p, 0, 3) and len(linhas) == 1
    d = V(1, 1, 0).normalized()
    p, _ = alinhar(V(2.04, 2.04, 0), [V(2, 5, 0)], inicio=V(0, 0, 0), direcao=d)
    assert perto(p, 2, 2)


def na_linha(cursor):
    """O ponto da reta mais perto do cursor, como a vista faz em planta."""
    return lambda s, d: s + d * V.dotProduct(cursor - s, d)


def test_paralela_a_trecho_inclinado():
    ref = (V(0, 0, 0), V(4, 2, 0))
    inicio, cursor = V(0, 3, 0), V(2.02, 3.97, 0)
    p, achado = parallel_to([ref], inicio, na_linha(cursor), tela, *tela(cursor))
    assert math.isclose((p.y() - 3) / p.x(), 0.5, abs_tol=1e-5) and achado == ref
    longe = V(2.0, 4.6, 0)
    assert parallel_to([ref], inicio, na_linha(longe), tela, *tela(longe)) is None
    eixo = (V(0, 0, 0), V(4, 0, 0))              # reta no eixo X: quem avisa é o ímã de eixo
    perto_x = V(2, 3.01, 0)
    assert parallel_to([eixo], inicio, na_linha(perto_x), tela, *tela(perto_x)) is None


def test_ferramenta_lista_os_pontos():
    from archbim import ferramentas as F
    from core.scene import Scene

    t = F.FerramentaBIM("parede", object(), {})
    t.pontos, t.alturas = [[1.0, 2.0]], [0.0]
    assert [(p.x(), p.y()) for p in t.alignment_points(Scene())] == [(1.0, 2.0)]
    assert F.FerramentaBIM("porta", object(), {}).alignment_points is None
