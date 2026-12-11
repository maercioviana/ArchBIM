"""Inclinação própria de cada água."""
import math

import pytest

from archbim import elementos as E
from archbim import telhado as T
from core.history import History
from core.scene import Scene

T30, T45 = math.tan(math.radians(30)), math.tan(math.radians(45))
C30, C45 = math.cos(math.radians(30)), math.cos(math.radians(45))
CUME = 6 * T45 / (T30 + T45)               # distância da cumeeira ao beiral de 30°, num vão de 6 m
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


def telhado(s, h, **mais):
    extra = {"pontos": [[0, 0], [8, 6]], "beiral": 0.0, "inclinacao": 30.0, **mais}
    return E.criar(s, h, "telhado", **extra)


def test_texto_das_inclinacoes():
    assert T.inclinacoes_por_lado("1=30; 3 = 22,5;", 4) == {0: 30.0, 2: 22.5}
    for ruim in ("1", "x=30", "5=30", "1=90", "1=30, 3=45"):
        with pytest.raises(ValueError):
            T.inclinacoes_por_lado(ruim, 4)


def test_duas_aguas_diferentes(cena):
    s, h = cena
    g = telhado(s, h, inclinacoes="3=45")
    cortes, _t, telhas = E.materiais(s, perda=0.0)
    assert telhas[0][1] == pytest.approx(8 * CUME / C30 + 8 * (6 - CUME) / C45, abs=0.01)
    assert set(por_peca(cortes, "caibro")) == {round(CUME / C30, 2), round((6 - CUME) / C45, 2)}
    assert por_peca(cortes, "cumeeira") == [8.0]
    topo = max(v.position.z() for v in g.mesh.vertices)
    assert topo == pytest.approx(3.0 + CUME * T30, abs=0.35)            # cumeeira fora do meio
    assert faces_conferem(s, g)


def test_camadas_na_perpendicular_de_cada_agua(cena):
    s, h = cena
    g = telhado(s, h, inclinacoes="3=45")
    pecas = T.pecas_telhado(E.dados(g))
    z = 3.0
    for t, cos, distancia, lado in ((T30, C30, lambda y: y, lambda y: y < 2), (T45, C45, lambda y: 6 - y,
                                                                              lambda y: y > 5)):
        for cor, faixa in ((T._CAIBRO, (0.0, 0.06)), (T._RIPA, (0.0605, 0.0755))):
            d = [(v[2] - z - distancia(v[1]) * t) * cos for faces, c in pecas if c == cor
                 for f in faces for v in f if lado(v[1])]
            assert (min(d), max(d)) == pytest.approx(faixa, abs=1e-6)


@pytest.mark.parametrize("modelo", T.TESOURAS[1:])
def test_tesoura_fora_de_centro(cena, modelo):
    s, h = cena
    g = telhado(s, h, inclinacoes="3=45", tesoura=modelo, beiral=0.4)
    assert por_peca(E.materiais(s)[0], "tesoura") and faces_conferem(s, g)
    barras = T.barras_da_tesoura(modelo, 0.0, 6.0, lambda x: min(x * 0.5, (6 - x) * 1.0), False, 4.0)
    pontas = {(round(x, 6), round(z, 6)) for barra in barras for x, z in barra}
    assert (4.0, 2.0) in pontas and (4.0, 0.0) in pontas or modelo == "Fink"
    assert all(0 <= x <= 6 and -1e-9 <= z <= 2 + 1e-9 for x, z in pontas)


def test_quatro_aguas_com_quatro_inclinacoes(cena):
    s, h = cena
    g = telhado(s, h, forma="quatro águas", inclinacoes="1=30; 2=50; 3=40; 4=25", tesoura="Howe",
                pontos=[[0, 0], [12, 8]])
    cortes, _t, telhas = E.materiais(s, perda=0.0)
    assert len(por_peca(cortes, "espigão")) == 4 and len(por_peca(cortes, "cumeeira")) == 1
    assert len(set(por_peca(cortes, "espigão"))) == 4
    t1, t3 = math.tan(math.radians(30)), math.tan(math.radians(40))
    topo = 8 * t1 * t3 / (t1 + t3)
    comprimento = 12 - topo / math.tan(math.radians(50)) - topo / math.tan(math.radians(25))
    assert por_peca(cortes, "cumeeira") == [pytest.approx(comprimento, abs=0.02)]
    assert faces_conferem(s, g)


def test_planta_em_l_com_um_lado_diferente(cena):
    s, h = cena
    g = E.criar(s, h, "telhado", pontos=L, beiral=0.0, inclinacoes="1=45")
    igual = faces_conferem(s, g)
    a = E.materiais(s, perda=0.0)[2][0][1]
    assert igual and a > (12 * 6 + 5 * 5) / C30                   # a água de 45° é maior que a de 30°
    s2 = Scene()
    E.criar(s2, History(s2), "telhado", pontos=L[::-1], beiral=0.0, inclinacoes="5=45")   # mesmo lado
    assert E.materiais(s2, perda=0.0)[2][0][1] == pytest.approx(a)


def test_editar_e_volume(cena):
    s, h = cena
    g = telhado(s, h, montagem="volume", inclinacoes="3=45")
    assert max(v.position.z() for v in g.mesh.vertices) > 3.0 + CUME * T30 - 0.01
    g = E.editar(s, h, g, montagem="completo", inclinacoes="")
    assert por_peca(E.materiais(s)[0], "caibro")[0] == por_peca(E.materiais(s)[0], "caibro")[-1]
    with pytest.raises(ValueError):
        E.editar(s, h, g, inclinacoes="3=84", tesoura="Howe", beiral=0.4)


def test_janela_das_aguas(cena):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from archbim.aguas import DialogoAguas
    s, h = cena
    d = E.dados(E.criar(s, h, "telhado", pontos=L, inclinacoes="1=45"))
    janela = DialogoAguas(None, d)
    assert len(janela.campos) == 6 and janela.mudancas() == {}
    janela.campos[1][0].setCurrentIndex(1)                 # lado 2 em empena
    janela.campos[2][1].setValue(40)
    assert janela.mudancas() == {"empenas": "2", "inclinacoes": "1=45; 3=40"}
    janela.resize(430, 600)
    assert not janela.grab().isNull()
    assert app is not None
