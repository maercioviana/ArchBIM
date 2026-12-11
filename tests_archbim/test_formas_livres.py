# SPDX-License-Identifier: GPL-3.0-or-later
"""Parede cortina, membrana, malha, morph e janela de canto."""
import math

import pytest

from archbim import elementos as E
from archbim import novos as N
from archbim.molduras import _volume
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def _fechado(faces):
    """Cada aresta é usada duas vezes, em sentidos opostos (sólido sem furo), e o volume é positivo."""
    uso = {}
    for f in faces:
        for a, b in zip(f, f[1:] + f[:1]):
            ka, kb = tuple(round(v, 5) for v in a), tuple(round(v, 5) for v in b)
            if ka != kb:
                uso[(ka, kb)] = uso.get((ka, kb), 0) + 1
    return all(uso.get((b, a), 0) == n for (a, b), n in uso.items()) and _volume(faces) > 0


def _faces(pecas):
    return [f for faces, _c in pecas for f in faces]


def d(tipo, **extra):
    return {"tipo": tipo, "z": 0.0, **{k: v for k, v in N.TIPOS[tipo][3].items() if v is not None}, **extra}


def test_cortina_tem_montantes_travessas_e_vidro():
    p = d("cortina", pontos=[[0, 0], [6, 0]], altura=3.0)
    quadro, vidro = N.pecas_cortina(p)
    assert len(quadro[0]) // 6 > 7 + 4 * 3 and len(vidro[0]) // 6 == 4 * 3        # 4 painéis x 3 linhas
    assert max(v[2] for f in vidro[0] for v in f) < 3.0 and min(v[2] for f in vidro[0] for v in f) > 0.0
    fechada = N.pecas_cortina(d("cortina", pontos=[[0, 0], [4, 0], [4, 4], [0, 4]], altura=3.0, fechada=True))
    assert len(fechada[0][0]) > len(quadro[0])
    for erro in ({"painel_largura": 0}, {"travessa_espacamento": -1}, {"pontos": [[0, 0]]}):
        with pytest.raises(ValueError):
            N.pecas_cortina({**p, **erro})


@pytest.mark.parametrize("curvatura", ("plana", "abóbada", "cúpula"))
def test_membrana_e_um_solido_fechado(curvatura):
    p = d("membrana", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], curvatura=curvatura, inclinacao=10.0, flecha=1.5)
    faces = _faces(N.pecas_membrana(p))
    assert _fechado(faces)
    zs = [v[2] for f in faces for v in f]
    if curvatura != "plana":
        assert max(zs) == pytest.approx(1.5, abs=0.02) and min(zs) == pytest.approx(-0.03, abs=1e-6)
    else:
        assert max(zs) > 6 * math.tan(math.radians(10)) - 0.001


def test_membrana_concava_e_invalida():
    ele = d("membrana", pontos=[[0, 0], [4, 0], [4, 4], [2, 1], [0, 4]], curvatura="abóbada")
    assert _fechado(_faces(N.pecas_membrana(ele)))
    for erro in ({"espessura": 0}, {"curvatura": "abóbada", "flecha": 0}, {"pontos": [[0, 0], [1, 1]]}):
        with pytest.raises(ValueError):
            N.pecas_membrana({**ele, **erro})


def test_malha_solida_com_camadas():
    pts = [[0, 0], [10, 0], [10, 10], [0, 10], [5, 5]]
    p = d("malha", pontos=pts, cotas=[0, 1, 2, 1, 3], fundo=3.0, camadas="solo 0.3; aterro 1.2; rocha")
    pecas = N.pecas_malha(p)
    assert [c for _f, c in pecas] == [N.CORES_CAMADA["solo"], N.CORES_CAMADA["aterro"], N.CORES_CAMADA["rocha"]]
    assert all(_fechado(f) for f, _c in pecas)
    volume = sum(_volume(f) for f, _c in pecas)
    assert 100 * 3 < volume < 100 * 6                                     # entre a base e o topo
    assert max(v[2] for f, _c in pecas for fc in f for v in fc) == 3.0       # o ponto mais alto
    assert min(v[2] for f, _c in pecas for fc in f for v in fc) == -3.0      # fundo: 3 m abaixo do mais baixo
    superficie = N.pecas_malha({**p, "modo": "superfície"})
    assert _fechado(superficie[0][0]) and _volume(superficie[0][0]) < 2.0
    for erro in ({"camadas": "solo 5"}, {"camadas": "solo 0; rocha"}, {"pontos": pts[:2]},
                 {"pontos": [[0, 0], [1, 1], [2, 2]], "cotas": [0, 0, 0]}, {"pontos": pts[:4] + [pts[0]]}):
        with pytest.raises(ValueError):
            N.pecas_malha({**p, **erro})


def test_cotas_do_terreno_em_texto(cena):
    s, h = cena
    g = E.criar(s, h, "malha", pontos=[[0, 0], [4, 0], [0, 4]], cotas=[0.0, 1.0, 2.0])
    assert E.dados(g)["cotas_texto"] == "0; 1; 2"
    g = E.editar(s, h, g, cotas_texto="0; 0; 5")
    assert E.dados(g)["cotas"] == [0.0, 0.0, 5.0]
    with pytest.raises(ValueError):
        E.editar(s, h, g, cotas_texto="a; b")
    assert max(v.position.z() for v in g.mesh.vertices) == pytest.approx(5.0)


@pytest.mark.parametrize("escala, giro", ((1.0, 0.0), (0.5, 0.0), (0.0, 0.0), (1.0, 45.0), (0.6, 30.0)))
def test_morph_fechado(escala, giro):
    p = d("morph", pontos=[[0, 0], [4, 0], [4, 3], [0, 3]], altura=2.0, escala_topo=escala, giro_topo=giro)
    faces = _faces(N.pecas_morph(p))
    assert _fechado(faces)
    if escala == 1.0 and giro == 0.0:
        assert _volume(faces) == pytest.approx(24.0)
    if escala == 0.0:
        assert _volume(faces) == pytest.approx(12 * 2 / 3)
    with pytest.raises(ValueError):
        N.pecas_morph({**p, "escala_topo": -1})


def test_criar_todos_pelo_elemento(cena):
    s, h = cena
    feitos = [E.criar(s, h, "cortina", pontos=[[0, 0], [5, 0]]),
              E.criar(s, h, "membrana", pontos=[[0, 0], [4, 0], [4, 4], [0, 4]]),
              E.criar(s, h, "malha", pontos=[[0, 0], [4, 0], [0, 4]], cotas=[0, 0, 1]),
              E.criar(s, h, "morph", pontos=[[0, 0], [4, 0], [0, 4]])]
    assert [g.ifc["class"] for g in feitos] == ["IfcCurtainWall", "IfcBuildingElementProxy", "IfcGeographicElement",
                                                "IfcBuildingElementProxy"]
    h.undo()
    assert len(list(E.todos(s))) == 3


def test_janela_de_canto_nas_duas_paredes(cena):
    s, h = cena
    E.criar(s, h, "parede", pontos=[[0, 0], [5, 0]])
    E.criar(s, h, "parede", pontos=[[5, 0], [5, 4]])
    from PySide6.QtGui import QVector3D
    parede = E.parede_em(s, QVector3D(4.6, 0, 1.2))
    a, b = E.inserir_janela_de_canto(s, h, parede, QVector3D(4.6, 0, 1.2), largura=1.0, largura_b=0.8, peitoril=0.9)
    da, db = E.dados(a), E.dados(b)
    assert da["largura"] == 1.0 and db["largura"] == 0.8 and da["canto"] == db["canto"]
    assert da["posicao"] == pytest.approx(5.0 - 0.075 - 0.5) and db["posicao"] == pytest.approx(0.075 + 0.4)
    h.undo()                                                           # um passo só
    assert [d["tipo"] for _g, d in E.todos(s)] == ["parede", "parede"]
    sozinha = E.criar(s, h, "parede", pontos=[[20, 20], [25, 20]])
    with pytest.raises(ValueError):
        E.inserir_janela_de_canto(s, h, sozinha, QVector3D(24.6, 20, 1.2))


# ---- lote 2: massa, subregião do terreno e linha de divisa ----------------------------
def test_massa_em_andares_empilhados():
    p = d("massa", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], altura=9.0, andares=3)
    pecas = N.pecas_massa(p)
    assert len(pecas) == 3 and all(_fechado(f) for f, _c in pecas)
    assert sum(_volume(f) for f, _c in pecas) == pytest.approx(24 * 9)
    assert pecas[0][1] != pecas[1][1]
    assert min(v[2] for fc in pecas[2][0] for v in fc) == pytest.approx(6.0)
    for erro in ({"andares": 0}, {"andares": 1.5}, {"altura": 0}):
        with pytest.raises(ValueError):
            N.pecas_massa({**p, **erro})


def test_subregiao_acompanha_o_relevo(cena):
    s, h = cena
    E.criar(s, h, "malha", pontos=[[0, 0], [10, 0], [10, 10], [0, 10]], cotas=[0, 0, 2, 2])    # rampa em y
    g = E.criar(s, h, "subregiao", pontos=[[2, 2], [8, 2], [8, 8], [2, 8]], camada="areia", espessura=0.05)
    zs = {}
    for v in g.mesh.vertices:                                      # topo = o maior z na borda y = 2 e y = 8
        for y in (2, 8):
            if abs(v.position.y() - y) < 1e-4:
                zs[y] = max(zs.get(y, -9), v.position.z())
    assert zs[2] == pytest.approx(0.4 + 0.05, abs=0.01) and zs[8] == pytest.approx(1.6 + 0.05, abs=0.01)
    assert E.dados(g)["relevo"] is not None
    with pytest.raises(ValueError):                                   # sai do terreno
        E.criar(s, h, "subregiao", pontos=[[2, 2], [14, 2], [14, 8]])
    solta = E.criar(s, h, "subregiao", pontos=[[30, 0], [34, 0], [34, 4]])         # sem malha: plana
    assert E.dados(solta)["relevo"] is None and len({round(v.position.z(), 6) for v in solta.mesh.vertices}) == 2


def test_divisa_area_perimetro_e_recuo(cena):
    s, h = cena
    g = E.criar(s, h, "divisa", pontos=[[0, 0], [20, 0], [20, 10], [0, 10]], recuo=2.0)
    dd = E.dados(g)
    assert dd["area_m2"] == 200.0 and dd["perimetro_m"] == 60.0
    assert len(N.pecas_divisa({**dd, "z": 0.0})) == 2
    xs = [v.position.x() for v in g.mesh.vertices]
    assert min(xs) < 0 and max(xs) > 20
    aberta = E.editar(s, h, g, fechada=False, recuo=0.0)
    assert E.dados(aberta)["area_m2"] == 0.0 and E.dados(aberta)["perimetro_m"] == 50.0
    with pytest.raises(ValueError):
        E.editar(s, h, aberta, recuo=1.0)                         # recuo exige divisa fechada
    with pytest.raises(ValueError):
        E.editar(s, h, g, recuo=50.0)
