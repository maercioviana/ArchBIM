# SPDX-License-Identifier: GPL-3.0-or-later
"""Deslocar, estender, anexar, copiar para pavimentos, shaft e parede hospedada em outra."""
import math

import pytest
from PySide6.QtGui import QVector3D

from archbim import elementos as E, formas_parede as FP, hospedagem as HO, modificar as MD
from archbim.elevacoes import limites
from core import solids
from core.history import History, MoveGroupCommand
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def _volume(g):
    return solids._to_manifold(g, solids._Sources(), 0).volume()


def _hoje(s, g):
    return E.por_id(s, E.dados(g)["id"])


def _sala(s, h, **p):
    c = [[0, 0], [0, 4], [5, 4], [5, 0]]                    # horário: a face externa fica por fora
    return [E.criar(s, h, "parede", pontos=[a, b], altura=3.0, espessura=0.2, **p) for a, b in zip(c, c[1:] + c[:1])]


def test_deslocar_mantem_os_cantos(cena):
    s, h = cena
    sala = _sala(s, h)
    n = len(h.undo_stack)
    novas = MD.deslocar(s, h, sala, 1.0)
    assert len(h.undo_stack) == n + 1
    pts = sorted(tuple(round(v, 6) + 0.0 for v in p) for g in novas for p in E.dados(g)["pontos"])
    assert pts == sorted([(-1, -1), (-1, 5), (6, 5), (6, -1)] * 2)
    laje = E.criar(s, h, "laje", pontos=[[0, 0], [4, 0], [4, 4], [0, 4]])
    menor = MD.deslocar(s, h, [laje], 0.5, MD.LADOS_DO_TRACADO[1], copiar=False)[0]
    assert E.G.area_laje(E.dados(menor)) == pytest.approx(9.0)
    pts, _f = FP.facetar(FP.por_centro((0, 0), (3, 0), math.pi / 2))
    curva = E.criar(s, h, "parede", pontos=[list(p) for p in pts], forma_planta="curva")
    nova = MD.deslocar(s, h, [curva], 1.0)[0]               # a esquerda do arco anti-horário é o centro
    assert FP.do_tracado(E.dados(nova)["pontos"], False)[2] == pytest.approx(2.0)
    with pytest.raises(ValueError):
        MD.deslocar(s, h, [curva], 3.5)


def test_estender_ate_o_limite_com_a_porta_no_lugar(cena):
    s, h = cena
    limite = E.criar(s, h, "parede", pontos=[[0, -3], [0, 3]])
    a = E.criar(s, h, "parede", pontos=[[1, 0], [5, 0]])
    porta = E.inserir_vao(s, h, "porta", a, QVector3D(3, 0, 1))
    antes = limites(_hoje(s, porta))
    b = E.criar(s, h, "parede", pontos=[[4, 2], [-1, 2]])
    MD.estender(s, h, [_hoje(s, a), b, limite], limite)
    assert E.dados(_hoje(s, a))["pontos"] == [[0, 0], [5, 0]] and E.dados(_hoje(s, b))["pontos"] == [[4, 2], [0, 2]]
    assert limites(_hoje(s, porta)) == pytest.approx(antes, abs=1e-5)
    fora = E.criar(s, h, "parede", pontos=[[1, 9], [5, 9]])
    with pytest.raises(ValueError):
        MD.estender(s, h, [fora], _hoje(s, limite))


def test_anexar_topo_e_base(cena):
    s, h = cena
    p = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]], altura=2.0)
    c = E.criar(s, h, "pilar", ponto=[1, 1], altura=2.0)
    cima = E.criar(s, h, "laje", pontos=[[-1, -1], [5, -1], [5, 5], [-1, 5]], nivel=3.1, espessura=0.1)
    baixo = E.criar(s, h, "laje", pontos=[[-1, -1], [5, -1], [5, 5], [-1, 5]], nivel=0.2, espessura=0.1)
    MD.anexar(s, h, [p, c], cima)
    MD.anexar(s, h, [_hoje(s, p), _hoje(s, c)], baixo, "base")
    for g in (p, c):
        lim = limites(_hoje(s, g))
        assert (lim[2], lim[5]) == pytest.approx((0.2, 3.0), abs=1e-5)
    longe = E.criar(s, h, "pilar", ponto=[20, 1])
    with pytest.raises(ValueError):
        MD.anexar(s, h, [longe], cima)
    t = E.criar(s, h, "telhado", pontos=[[-1, -1], [5, 1]], base=3.5, forma="duas águas", montagem="volume")
    q = E.criar(s, h, "parede", pontos=[[2, -0.9], [2, 0.9]], altura=2.0)
    MD.anexar(s, h, [q], E.atual(s, t) or t)
    assert limites(_hoje(s, q))[5] > 3.4


def test_copiar_para_pavimentos_leva_portas(cena):
    s, h = cena
    E.novo_pavimento(s, h, "1º", 3.0, 3.2)
    E.novo_pavimento(s, h, "2º", 6.2, 2.8)
    pavs = E.projeto(s)["pavimentos"]
    E.ativar_pavimento(s, h, 0)
    a = E.criar(s, h, "parede", pontos=[[0, 0], [4, 0]])
    E.inserir_vao(s, h, "porta", a, QVector3D(1.5, -.1, 1), sentido="direita")
    n = len(h.undo_stack)
    novas = MD.copiar_para_pavimentos(s, h, [_hoje(s, a)], range(len(pavs)))
    assert len(novas) == len(pavs) - 1 and len(h.undo_stack) == n + 1
    for g, (cota, alto, nome) in zip(novas, ((3.0, 3.2, "1º"), (6.2, 2.8, "2º"))):
        lim = limites(g)
        assert (lim[2], lim[5]) == pytest.approx((cota, cota + alto), abs=1e-5) and g.layer == nome
        v, = E.vaos_de(s, g)
        original, = E.vaos_de(s, _hoje(s, a))
        assert [E.dados(v)[k] for k in ("posicao", "lado", "sentido")] == [E.dados(original)[k] for k in ("posicao", "lado", "sentido")]
        assert limites(v)[2] == pytest.approx(cota, abs=1e-5)


def test_shaft_vaza_todas_as_lajes(cena):
    s, h = cena
    lajes = [E.criar(s, h, "laje", pontos=[[0, 0], [5, 0], [5, 5], [0, 5]], nivel=z) for z in (0, 3, 6)]
    E.criar(s, h, "laje", pontos=[[10, 0], [15, 0], [15, 5], [10, 5]])
    E.furar_lajes(s, h, [[1, 1], [2, 1], [2, 3], [1, 3]])
    assert [E.G.area_laje(E.dados(_hoje(s, g))) for g in lajes] == pytest.approx([23.0] * 3)
    h.undo()
    assert not E.dados(_hoje(s, lajes[0])).get("furos")
    with pytest.raises(ValueError):
        E.furar_lajes(s, h, [[4, 4], [6, 4], [6, 6], [4, 6]])


def test_hospedada_acompanha_a_hospedeira(cena):
    s, h = cena
    sala = _sala(s, h)
    novas = HO.hospedar(s, h, sala, "externa", 0.02, espessura=0.04)
    por_fora = lambda: sum(_volume(_hoje(s, g)) for g in novas)          # noqa: E731
    anel = lambda x, y, alto: alto * ((x + .32) * (y + .32) - (x + .24) * (y + .24))          # noqa: E731
    assert por_fora() == pytest.approx(anel(5, 4, 3.0), abs=1e-3)
    original = sum(_volume(_hoje(s, g)) for g in sala)
    assert original == pytest.approx(3 * (5.2 * 4.2 - 4.8 * 3.8), abs=1e-3)       # as hospedeiras não mudam

    porta = E.inserir_vao(s, h, "porta", _hoje(s, sala[1]), QVector3D(2, 3.9, 1), largura=0.8, altura=2.0)     # face interna
    assert por_fora() == pytest.approx(anel(5, 4, 3.0) - 0.8 * 2 * 0.04, abs=1e-3)
    E.editar(s, h, _hoje(s, porta), largura=1.0)
    assert por_fora() == pytest.approx(anel(5, 4, 3.0) - 2 * 0.04, abs=1e-3)
    h.undo()
    h.undo()
    assert por_fora() == pytest.approx(anel(5, 4, 3.0), abs=1e-3)

    n = len(h.undo_stack)
    E.editar(s, h, _hoje(s, sala[1]), altura=3.5)
    assert E.dados(_hoje(s, novas[1]))["altura"] == 3.5 and len(h.undo_stack) == n + 1
    h.undo()
    assert E.dados(_hoje(s, novas[1]))["altura"] == 3.0

    s2 = Scene()
    h2 = History(s2)
    a = E.criar(s2, h2, "parede", pontos=[[0, 0], [4, 0]], altura=3.0, espessura=0.2)
    b, = HO.hospedar(s2, h2, [a], "interna", 0.0, espessura=0.05)
    h2.execute(MoveGroupCommand(_hoje(s2, a), QVector3D(0, 2, 0)))
    assert limites(_hoje(s2, b))[1::3] == pytest.approx((1.85, 1.9), abs=1e-5)
    HO.mudar(s2, h2, [_hoje(s2, b)], afastamento=0.1)
    assert limites(_hoje(s2, b))[1::3] == pytest.approx((1.75, 1.8), abs=1e-5)
    HO.soltar(s2, h2, [_hoje(s2, b)])
    h2.execute(MoveGroupCommand(_hoje(s2, a), QVector3D(0, 2, 0)))
    assert limites(_hoje(s2, b))[4] == pytest.approx(1.8, abs=1e-5)
    E.apagar(s2, h2, _hoje(s2, a))
    assert not E.juntas._hospedada({"id": "colada", "hospedeira": {"id": "x", "eu": "original"}})
    assert _hoje(s2, b) is not None


def test_comandos_na_janela(app, monkeypatch):
    from conftest import abrir_janela, fechar_janela
    from archbim.ferramentas import EscolherElemento
    w, c = abrir_janela()
    try:
        a = E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [4, 0]], altura=3.0)
        laje = E.criar(c.cena, c.historia, "laje", pontos=[[-1, -1], [5, -1], [5, 1], [-1, 1]], nivel=4.0)

        def escolher(*gs):
            c.cena.selection.clear()
            c.cena.selection.update(_hoje(c.cena, g) for g in gs)
            c.atualizar()
        respostas = {"Deslocar": {"distancia": 1.0, "lado": MD.LADOS_DO_TRACADO[0], "copiar": True},
                     "Hospedar parede em outra": {"tipo": "drywall 10", "espessura": 0.05, "lado": "externa",
                                                  "afastamento": 0.0, "altura": True}}
        monkeypatch.setattr(c, "_perguntar", lambda titulo, _campos: respostas[titulo])
        escolher(a)
        c.modificar("deslocar")
        assert len(E.todos(c.cena)) == 3 and len(c.cena.selection) == 1
        escolher(a)
        c.modificar("hospedar")
        assert sum(bool(d.get("hospedeira")) for _g, d in E.todos(c.cena)) == 1
        c.modificar("soltar")
        assert not any(d.get("hospedeira") for _g, d in E.todos(c.cena))
        escolher(a)
        c.modificar("anexar_topo")
        t = w.viewport.active_tool
        assert isinstance(t, EscolherElemento)
        t.ao_clicar(laje)
        assert limites(_hoje(c.cena, a))[5] == pytest.approx(3.88)
        c.furo_na_laje(True)
        w.viewport.active_tool._furar(w.viewport, [[0, .3], [1, .3], [1, .8], [0, .8]])
        assert len(E.dados(_hoje(c.cena, laje))["furos"]) == 1
        c.furo_na_laje()
        assert not c.parametros["laje"]["shaft"]
    finally:
        fechar_janela(w)
