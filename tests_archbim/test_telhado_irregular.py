"""Telhados em ângulo e em planta irregular."""
import math

import pytest

from archbim import elementos as E
from archbim import telhado as T
from core.history import History
from core.scene import Scene

COS = math.cos(math.radians(30))
TAN = math.tan(math.radians(30))
L = [[0, 0], [12, 0], [12, 6], [5, 6], [5, 11], [0, 11]]


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def por_peca(cortes, nome):
    return sorted(round(c[3], 2) for c in cortes if c[0] == nome for _ in range(c[4]))


def faces_conferem(s, g):
    d = E.dados(g)
    viz = E.vizinhos_do_telhado(d, g.xform, E._telhados(s))
    return len(g.mesh.faces) == sum(len(f) for f, _c in T.pecas_telhado(d, viz))


def test_partes_convexas_do_l_e_do_u():
    l = T.partes_convexas([tuple(p) for p in L])
    assert sorted(round(T._area(p)) for p in l) == [55, 72]
    u = [(0, 0), (15, 0), (15, 10), (10, 10), (10, 4), (5, 4), (5, 10), (0, 10)]
    assert sorted(round(T._area(p)) for p in T.partes_convexas(u)) == [50, 50, 60]


def test_planta_em_l_com_quatro_aguas(cena):
    s, h = cena
    g = E.criar(s, h, "telhado", pontos=L, beiral=0.0, forma="quatro águas")
    cortes, _t, telhas = E.materiais(s, perda=0.0)
    _nome, area, _n, _capas, rincao = telhas[0]
    assert area * COS == pytest.approx(12 * 6 + 5 * 5, abs=0.05)          # nada contado duas vezes
    # um rincão, do canto reentrante (5, 6) até onde as cumeeiras das duas alas chegam (2,5; 3,5)
    assert por_peca(cortes, "rincão") == [round(math.dist((5, 6, 0), (2.5, 3.5, 2.5 * TAN)), 2)]
    assert rincao == pytest.approx(math.dist((5, 6, 0), (2.5, 3.5, 2.5 * TAN)), abs=0.02)
    assert por_peca(cortes, "cumeeira") and por_peca(cortes, "espigão")
    assert faces_conferem(s, g)


def test_empenas_escolhidas_por_lado(cena):
    s, h = cena
    # lados 2 (x = 12) e 5 (y = 11) em empena: as pontas das duas alas
    g = E.criar(s, h, "telhado", pontos=L, beiral=0.0, empenas="2,5", tesoura="Howe")
    cortes, _t, telhas = E.materiais(s, perda=0.0)
    cumeeiras = por_peca(cortes, "cumeeira")
    assert max(cumeeiras) == pytest.approx(12 - 3, abs=0.05)             # do espigão à empena
    assert por_peca(cortes, "tesoura")
    assert telhas[0][1] * COS == pytest.approx(97.0, abs=0.05)
    assert faces_conferem(s, g)
    with pytest.raises(ValueError):
        E.editar(s, h, g, empenas="9")
    with pytest.raises(ValueError):
        E.editar(s, h, g, empenas="x")


def test_mesmo_l_desenhado_no_outro_sentido(cena):
    s, h = cena
    E.criar(s, h, "telhado", pontos=L, beiral=0.0, empenas="2,5")
    a = E.materiais(s, perda=0.0)
    s2 = Scene()
    # invertendo a ordem, o lado 2 passa a ser o 4 e o 5 passa a ser o 1
    E.criar(s2, History(s2), "telhado", pontos=L[::-1], beiral=0.0, empenas="4,1")
    b = E.materiais(s2, perda=0.0)
    assert b[2][0][1] == pytest.approx(a[2][0][1])
    assert sum(c[3] * c[4] for c in b[0]) == pytest.approx(sum(c[3] * c[4] for c in a[0]), rel=0.02)


@pytest.mark.parametrize("planta", [
    [[0, 0], [10, 0], [12, 5], [6, 9], [-1, 6]],                                     # pentágono irregular
    [[0, 0], [15, 0], [15, 10], [10, 10], [10, 4], [5, 4], [5, 10], [0, 10]],          # U
    [[0, 0], [10, 0], [10, 6], [6, 6], [10, 12], [6, 14], [2, 6], [0, 6]],            # ala oblíqua
])
def test_plantas_irregulares_montam(cena, planta):
    s, h = cena
    g = E.criar(s, h, "telhado", pontos=planta, beiral=0.4, tesoura="Howe")
    assert g.mesh.faces and faces_conferem(s, g)
    area = abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(planta, planta[1:] + planta[:1]))) / 2
    assert E.materiais(s, perda=0.0)[2][0][1] * COS > area                # o beiral aumenta a área


def test_planta_invalida(cena):
    s, h = cena
    with pytest.raises(ValueError):
        E.criar(s, h, "telhado", pontos=[[0, 0], [4, 4], [4, 0], [0, 4]])     # cruzada
    with pytest.raises(ValueError):
        E.criar(s, h, "telhado", pontos=[[0, 0], [2, 0], [4, 0], [4, 4]])     # três em linha


def test_retangulo_girado_tem_as_mesmas_quantidades(cena):
    s, h = cena
    E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]], tesoura="Howe", forma="quatro águas")
    reto = E.materiais(s, perda=0.0)
    s2 = Scene()
    g = E.criar(s2, History(s2), "telhado", pontos=[[0, 0], [8, 6]], tesoura="Howe", forma="quatro águas",
                angulo=33.0)
    girado = E.materiais(s2, perda=0.0)
    assert girado[2][0][1:] == pytest.approx(reto[2][0][1:], rel=1e-3)
    for peca in ("caibro", "ripa", "terça", "cumeeira", "espigão", "tesoura"):
        a, b = por_peca(reto[0], peca), por_peca(girado[0], peca)
        assert len(a) == len(b) and b == pytest.approx(a, abs=0.011), peca
    ponta = max(g.mesh.vertices, key=lambda v: v.position.y()).position
    assert ponta.y() > 8                                                   # girou de fato


def test_ala_em_angulo_une_e_cria_rincoes(cena):
    s, h = cena
    E.criar(s, h, "telhado", pontos=[[0, 0], [14, 8]], beiral=0.0)
    ala = E.criar(s, h, "telhado", pontos=[[6, 3], [13, 8]], beiral=0.0, angulo=-60.0)
    cortes, _t, telhas = E.materiais(s, perda=0.0)
    assert len(por_peca(cortes, "rincão")) == 2 and len(por_peca(cortes, "cumeeira")) == 2
    assert faces_conferem(s, ala)


def test_volume_em_planta_irregular_e_girado(cena):
    s, h = cena
    g = E.criar(s, h, "telhado", pontos=L, montagem="volume")
    assert g.mesh.faces
    assert E.editar(s, h, g, forma="plana").mesh.faces
    assert len(E.criar(s, h, "telhado", pontos=[[20, 0], [28, 6]], montagem="volume", angulo=20.0).mesh.faces) == 5


@pytest.mark.parametrize("forma", ["duas águas", "uma água", "quatro águas"])
@pytest.mark.parametrize("giro", [0.0, 30.0])
def test_retangulo_poligonal_segue_a_forma_como_o_de_dois_cantos(cena, forma, giro):
    s, h = cena
    a = E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]], forma=forma, angulo=giro)
    c, sn = math.cos(math.radians(giro)), math.sin(math.radians(giro))
    cantos = [[x * c - y * sn, x * sn + y * c] for x, y in ((0, 0), (8, 0), (8, 6), (0, 6))]
    b = E.criar(s, h, "telhado", pontos=cantos, forma=forma)
    za, zb = [v.position.z() for v in a.mesh.vertices], [v.position.z() for v in b.mesh.vertices]
    assert max(zb) == pytest.approx(max(za), abs=0.01) and min(zb) == pytest.approx(min(za), abs=0.01)
    assert len(b.mesh.faces) == pytest.approx(len(a.mesh.faces), rel=0.05)
    assert [d["forma"] for _g, d in E.todos(s)] == [forma, forma]
