"""Telhado montado: espaçamentos, empilhamento das espessuras, tesouras e montagem na cena."""
import math

import pytest

from core.history import History
from core.scene import Scene
from archbim import elementos as E
from archbim import geometria as G
from archbim import telhado as T


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def base(**mais):
    p = {k: v for k, v in E.TIPOS["telhado"][3].items()}
    p.update(pontos=[[0, 0], [8, 6]], z=0.0, base=3.0, beiral=0.5, **mais)
    return p


def da_cor(pecas, cor):
    return [faces for faces, c in pecas if c == cor]


def pontos(faces):
    return [v for f in faces for v in f]


def test_camadas_empilhadas_pela_espessura_na_perpendicular():
    p = base()
    pecas = T.pecas_telhado(p)
    cos, t = math.cos(math.radians(30)), math.tan(math.radians(30))

    def distancias(cor):            # perpendicular à água da frente (beiral em y = -0,5)
        v = [pt for faces in da_cor(pecas, cor) for pt in pontos(faces) if pt[1] < 2.0]
        d = [(z - 3.0 - (y + 0.5) * t) * cos for _x, y, z in v]
        return min(d), max(d)

    assert distancias(T._CAIBRO) == pytest.approx((0.0, 0.06), abs=1e-6)
    assert distancias(T._RIPA) == pytest.approx((0.0605, 0.0755), abs=1e-6)
    assert distancias(T.TELHAS["cerâmica romana"][3]) == pytest.approx((0.076, 0.106), abs=1e-6)
    assert distancias(T._TERCA)[1] == pytest.approx(-0.0005, abs=1e-6)


def test_espacamentos_sao_respeitados():
    pecas = T.pecas_telhado(base(caibro_espacamento=0.60))
    xs = sorted({round(sum(v[0] for v in pontos(f)) / len(pontos(f)), 4) for f in da_cor(pecas, T._CAIBRO)})
    assert len(xs) > 2 and max(b - a for a, b in zip(xs, xs[1:])) <= 0.60 + 1e-6
    assert len(da_cor(pecas, T._CAIBRO)) == 2 * len(xs)


@pytest.mark.parametrize("modelo", T.TESOURAS[1:])
def test_tesoura_simetrica_e_dentro_do_vao(modelo):
    barras = T.barras_da_tesoura(modelo, 0.0, 6.0, lambda x: min(x, 6 - x) * 0.5)
    assert len(barras) >= 5
    pontas = {(round(x, 6), round(z, 6)) for barra in barras for x, z in barra}
    assert pontas == {(round(6 - x, 6), z) for x, z in pontas}
    assert all(0 <= x <= 6 and -1e-9 <= z <= 1.5 + 1e-9 for x, z in pontas)


@pytest.mark.parametrize("forma", ["duas águas", "quatro águas", "uma água"])
@pytest.mark.parametrize("tesoura", ["nenhuma", "Howe"])
def test_monta_na_cena(cena, forma, tesoura):
    s, h = cena
    g = E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]], forma=forma, tesoura=tesoura)
    esperado = sum(len(f) for f, _c in T.pecas_telhado(E.dados(g)))
    assert len(g.mesh.faces) == esperado        # nenhuma face recusada ou fundida


def test_peca_a_peca_e_cumeeira_em_y(cena):
    s, h = cena
    g = E.criar(s, h, "telhado", pontos=[[0, 0], [3, 5]], telhas="peça a peça")
    assert len(g.mesh.faces) == sum(len(f) for f, _c in T.pecas_telhado(E.dados(g)))


def test_editar_troca_montagem_e_recusa_passo_minusculo(cena):
    s, h = cena
    g = E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]])
    volume = E.editar(s, h, g, montagem="volume")
    assert len(volume.mesh.faces) == len(G.telhado(E.dados(volume))) == 5
    with pytest.raises(ValueError):
        E.editar(s, h, volume, montagem="completo", caibro_espacamento=0.001)
