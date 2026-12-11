"""Lista de madeira e telhas, e telhados que se unem (várias águas)."""
import math

import pytest

from archbim import elementos as E
from archbim import materiais as M
from archbim import telhado as T
from core.history import History
from core.scene import Scene

COS = math.cos(math.radians(30))


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def test_lista_de_um_telhado_simples(cena, tmp_path):
    s, h = cena
    E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]], beiral=0.5)           # 9 x 7 m em planta
    cortes, totais, telhas = E.materiais(s, perda=0.0)
    caibros = [c for c in cortes if c[0] == "caibro"]
    assert len(caibros) == 1 and caibros[0][3] == pytest.approx(3.5 / COS, abs=0.01)
    assert caibros[0][4] == 2 * (math.ceil((9 - 0.05) / 0.5) + 1)
    nome, area, n, capas, rincao = telhas[0]
    assert area == pytest.approx(63 / COS) and n == math.ceil(area / (0.22 * 0.34))
    assert capas == math.ceil(9 / T.CAPA_UTIL) and rincao == 0
    assert E.materiais(s, perda=10)[2][0][2] > n
    destino = tmp_path / "l.csv"
    M.gravar_csv(destino, M.linhas(cortes, totais, telhas))
    assert "Telha cerâmica romana;;;" in destino.read_text(encoding="utf-8-sig")


def em_l(s, h, **mais):
    """Corpo de 12 x 6 e ala de 5 m que entra até a cumeeira dele."""
    a = E.criar(s, h, "telhado", pontos=[[0, 0], [12, 6]], beiral=0.0, **mais)
    b = E.criar(s, h, "telhado", pontos=[[3, -5], [8, 3]], beiral=0.0, cumeeira="em y", **mais)
    return E.atual(s, a), b


@pytest.mark.parametrize("tesoura", ["nenhuma", "Howe"])
def test_telhados_unidos_formam_rincoes_sem_sobrepor(cena, tesoura):
    s, h = cena
    a, b = em_l(s, h, tesoura=tesoura)
    assert len(E.todos(s)) == 2
    cortes, _t, telhas = E.materiais(s, perda=0.0)
    # área em planta = união dos retângulos (72 + 40 - 15), sem contar duas vezes
    assert telhas[0][1] * COS == pytest.approx(97.0, abs=0.05)
    # dois rincões, do beiral do corpo (y = 0) até a cumeeira da ala (2,5 m adiante)
    sobe = 2.5 * math.tan(math.radians(30))
    assert telhas[0][4] == pytest.approx(2 * math.dist((0, 0, 0), (2.5, 2.5, sobe)), abs=0.05)
    assert sum(c[4] for c in cortes if c[0] == "rincão") == 2
    # cumeeira do corpo inteira (12 m) e a da ala até encontrar a água dele (7,5 m)
    assert sorted(round(c[3], 1) for c in cortes if c[0] == "cumeeira") == [7.5, 12.0]
    assert E.materiais(s, [b], perda=0.0)[0] == cortes          # escolher a ala traz o conjunto
    for g in (a, b):                      # nada recusado nem fundido na malha
        d = E.dados(g)
        viz = E.vizinhos_do_telhado(d, g.xform, E._telhados(s))
        assert len(viz) == 1 and len(g.mesh.faces) == sum(len(f) for f, _c in T.pecas_telhado(d, viz))


def test_recorte_nao_inventa_emendas_nem_sobras():
    quadrado = [(0, 0), (10, 0), (10, 1), (0, 1)]
    fora_da_faixa = [(-1, 0, -4), (1, 0, 6), (0, 1, -1)]                 # cobre nada: abaixo da faixa
    assert T._visivel(quadrado, [fora_da_faixa]) == [quadrado]
    # os limites u >= 2 e u <= 8 não podem virar emendas ao lado do que está coberto
    cunha = [(-1, 0, -2), (1, 0, 8), (-1, -1, -5), (1, -1, 5)]
    assert len(T._visivel(quadrado, [cunha])) == 2
    meio = [(-1, 0, -4), (1, 0, 6)]                                      # corta a faixa em duas de verdade
    assert len(T._visivel(quadrado, [meio])) == 2


def test_lista_em_l_nao_traz_sobras(cena):
    s, h = cena
    em_l(s, h)
    assert all(c[3] >= 0.10 for c in E.materiais(s)[0] if c[0] in ("caibro", "ripa", "terça"))


def test_apagar_a_ala_devolve_o_corpo_inteiro_e_desfaz(cena):
    s, h = cena
    sozinho = E.criar(s, h, "telhado", pontos=[[0, 0], [12, 6]], beiral=0.0)
    inteiro = len(sozinho.mesh.faces)
    b = E.criar(s, h, "telhado", pontos=[[3, -5], [8, 3]], beiral=0.0, cumeeira="em y")
    assert len(E.atual(s, sozinho).mesh.faces) != inteiro
    E.apagar(s, h, b)
    assert len(E.todos(s)) == 1 and len(E.atual(s, sozinho).mesh.faces) == inteiro
    h.undo()
    assert len(E.todos(s)) == 2


def test_alturas_inclinacoes_e_telhas_diferentes(cena):
    s, h = cena
    E.criar(s, h, "telhado", pontos=[[0, 0], [10, 8]], forma="quatro águas", inclinacao=35)
    E.criar(s, h, "telhado", pontos=[[7, 2], [15, 6]], inclinacao=22, base=2.6, telha="concreto")
    _c, _t, telhas = E.materiais(s)
    assert {t[0] for t in telhas} == {"cerâmica romana", "concreto"} and sum(t[4] for t in telhas) > 1
    assert E.atualizar_telhados(s, h) == 2


def test_telhado_mais_baixo_que_nao_encosta_fica_inteiro(cena):
    s, h = cena
    E.criar(s, h, "telhado", pontos=[[0, 0], [10, 6]], base=3.0, beiral=0.6)
    varanda = E.criar(s, h, "telhado", pontos=[[0, -2], [10, 0]], base=0.0, forma="uma água", inclinacao=10,
                      beiral=0.5)
    d = E.dados(varanda)
    assert E.vizinhos_do_telhado(d, varanda.xform, E._telhados(s)) == []


def test_dois_iguais_lado_a_lado_no_mesmo_plano(cena):
    s, h = cena
    for x in (0, 5):
        E.criar(s, h, "telhado", pontos=[[x, 0], [x + 8, 6]], beiral=0.0)
    assert E.materiais(s, perda=0)[2][0][1] * COS == pytest.approx(13 * 6, abs=0.05)
