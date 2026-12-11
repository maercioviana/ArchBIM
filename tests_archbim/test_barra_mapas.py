"""Estruturas, planos de referência, oitão, retângulos e filtro de reforma."""
from PySide6.QtGui import QVector3D as V

from archbim import elementos as E, ferramentas as F, geometria as G, reforma
from core.history import History
from core.scene import Scene


def _cena():
    s = Scene()
    return s, History(s)


def _zs(faces):
    return [p[2] for f in faces for p in f]


def test_parede_composta_e_um_solido_que_a_janela_recorta():
    s, h = _cena()
    p = E.criar(s, h, "parede", pontos=[[0, 0], [5, 0]], estrutura="composta", composicao="alvenaria rebocada 20")
    assert E.dados(p)["espessura"] == 0.2 and len({f.attrs["color"] for f in p.mesh.faces}) == 2
    E.inserir_vao(s, h, "janela", p, V(2.5, -0.1, 1.5))
    parede = E.todos(s)[0][0]
    assert sum(len(f.holes) for f in parede.mesh.faces) == 2


def test_oitao_tem_base_no_piso_e_pico_no_meio():
    s, h = _cena()
    p = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]], altura=2.8, forma_topo="oitão", altura_pico=4.5)
    pts = [v for f in G.parede(E.dados(p)) for v in f]
    assert min(z for _x, _y, z in pts) == 0 and max((z, x) for x, _y, z in pts) == (4.5, 3.0)
    E.inserir_vao(s, h, "janela", p, V(3.0, -0.07, 1.6))         # bem no meio, sob o pico
    assert sum(len(f.holes) for f in E.todos(s)[0][0].mesh.faces) == 2
    faces = len(E.todos(s)[0][0].mesh.faces)
    E.inserir_vao(s, h, "porta", p, V(1.0, -0.07, 1.0))          # a porta é um entalhe na base
    assert len(E.todos(s)[0][0].mesh.faces) > faces


def test_perfil_complexo_recusa_vao():
    s, h = _cena()
    p = E.criar(s, h, "parede", pontos=[[0, 0], [5, 0]], estrutura="perfil complexo", perfil="talude (base larga)")
    try:
        E.inserir_vao(s, h, "porta", p, V(2.5, -0.1, 1.0))
    except ValueError as erro:
        assert "perfil complexo" in str(erro)
    else:
        raise AssertionError("aceitou porta em perfil complexo")


def test_plano_de_referencia_da_laje():
    base = {"pontos": [[0, 0], [4, 0], [4, 3]], "z": 0.0, "nivel": 3.0, "espessura": 0.12}
    topo = {plano: max(_zs(G.laje({**base, "plano": plano}))) for plano in G.PLANOS}
    assert abs(topo["topo"] - 3.0) < 1e-9 and abs(topo["base"] - 3.12) < 1e-9
    composta = {**base, "estrutura": "composta", "composicao": "piso + contrapiso + concreto 17"}
    assert abs(max(_zs(G.laje({**composta, "plano": "núcleo do topo"}))) - 3.05) < 1e-9
    assert abs(min(_zs(G.laje({**composta, "plano": "núcleo da base"}))) - 3.0) < 1e-9


def test_linha_de_referencia_da_viga():
    base = {"pontos": [[0, 0], [4, 0]], "z": 0.0, "topo": 3.0, "secao": "retangular", "largura": 0.2,
            "profundidade": 0.4}

    def ys(ref):
        return sorted({round(p[1], 3) for f in G.viga({**base, "referencia": ref}) for p in f})

    assert ys("eixo") == [-0.1, 0.1] and ys("face esquerda") == [-0.2, 0.0] and ys("face direita") == [0.0, 0.2]


def test_retangulo_sai_no_sentido_horario():
    for cantos in (F.retangulo((0, 0), (4, 3)), F.retangulo((4, 3), (0, 0)),
                   F.retangulo((0, 0), (4, 0), (1, 3)), F.retangulo((0, 0), (4, 0), (1, -3))):
        area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(cantos, cantos[1:] + cantos[:1]))
        assert abs(area + 24) < 1e-9, cantos


def test_filtro_de_reforma_esconde_pinta_e_devolve():
    s, h = _cena()
    E.criar(s, h, "parede", pontos=[[0, 0], [3, 0]], reforma="demolir")
    E.criar(s, h, "parede", pontos=[[0, 2], [3, 2]], reforma="novo")
    velha, nova = [g for g, _ in E.todos(s)]
    cor = next(iter(velha.mesh.faces)).attrs["color"]
    assert reforma.aplicar(s, "demolição") and nova.hidden and not velha.hidden
    assert next(iter(velha.mesh.faces)).attrs["color"] == reforma.CORES["demolir"]
    assert not reforma.aplicar(s, "demolição")
    reforma.aplicar(s, "mostrar tudo")
    assert not nova.hidden and next(iter(velha.mesh.faces)).attrs["color"] == cor
