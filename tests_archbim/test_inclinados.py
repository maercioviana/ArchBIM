"""Paredes e vigas entre cotas diferentes; cor das auxiliares."""
from PySide6.QtGui import QVector3D as V

from archbim import elementos as E, ferramentas as F, geometria as G
from core.guide import Guide
from core.history import History
from core.scene import Scene
from core.snap import AXIS_COLORS
from views.viewport import _guide_vertices


def _zs(faces):
    return [p[2] for f in faces for p in f]


def test_viga_e_parede_seguem_as_cotas():
    base = {"pontos": [[0, 0], [4, 0]], "z": 0.0, "cotas": [0.0, 1.5]}
    viga = G.viga({**base, "secao": "retangular", "largura": 0.2, "profundidade": 0.4, "topo": 3.0})
    assert abs(min(_zs(viga)) - 2.6) < 1e-9 and abs(max(_zs(viga)) - 4.5) < 1e-9
    parede = G.parede({**base, "espessura": 0.2, "altura": 3.0})
    assert min(_zs(parede)) == 0.0 and max(_zs(parede)) == 4.5


def test_parede_em_L_inclinada_so_tem_faces_planas():
    faces = G.parede({"pontos": [[0, 0], [4, 0], [4, 3]], "z": 0.0, "cotas": [0, 1, 2],
                      "espessura": 0.3, "altura": 3.0})
    assert all(len(G._planas(f)) == 1 for f in faces)


def test_porta_em_parede_inclinada_e_edicao_do_desnivel():
    s = Scene()
    h = History(s)
    p = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]], espessura=0.2, altura=3.0, cotas=[0.0, 0.6])
    porta = E.inserir_vao(s, h, "porta", p, V(3.0, -0.1, 1.5))
    z = porta.xform.map(V(0, 0, 0)).z()
    assert 0.3 < z < 0.4, z                      # base no lado mais alto do vão
    nova = E.editar(s, h, p, desnivel=1.0)
    assert E.dados(nova)["cotas"] == [0.0, 1.0] and len(E.todos(s)) == 2


def test_cor_das_auxiliares():
    cores = {}
    guias = [Guide(V(0, 0, 0), V(1, 0, 0)), Guide(V(0, 0, 0), V(0, 0, -1)), Guide(V(0, 0, 0), V(1, 1, 0))]
    _c, trechos = _guide_vertices(guias, 1.0, colors=cores)
    assert [cores.get(i) for i, _n, _s in trechos] == [AXIS_COLORS["x"], AXIS_COLORS["z"], None]
    assert F.cor_do_eixo(V(0, 5, 0)) == AXIS_COLORS["y"] and F.cor_do_eixo(V(1, 2, 3)) is None
