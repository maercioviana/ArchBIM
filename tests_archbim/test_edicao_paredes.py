# SPDX-License-Identifier: GPL-3.0-or-later
"""Editar paredes: portas e janelas acompanham, a pintura fica, um passo de desfazer, e a janela sempre atual."""
import pytest
from PySide6.QtGui import QVector3D as V
from PySide6.QtWidgets import QApplication

from archbim import elementos as E
from conftest import abrir_janela, fechar_janela
from core import history as H
from core import openings
from formats import clip


@pytest.fixture(scope="module")
def janela(app):
    w, c = abrir_janela()
    yield c
    clip.flush()                                              # sem isto o Python quebra ao fechar
    QApplication.clipboard().clear()
    fechar_janela(w)


@pytest.fixture
def sala(janela, monkeypatch):
    c, avisos = janela, []
    c.cena.groups.clear()
    c.cena.selection.clear()
    c.historia.clear()
    monkeypatch.setattr(c, "_avisar", avisos.append)
    c.avisos = avisos
    s, h = c.cena, c.historia
    p = [(0, 0), (6, 0), (6, 4), (0, 4)]
    ps = E.criar_varios(s, h, "parede", [{"pontos": [list(p[i]), list(p[(i + 1) % 4])], "altura": 2.8} for i in range(4)])
    E.inserir_vao(s, h, "porta", ps[0], V(1.5, 0, 0))
    E.inserir_vao(s, h, "janela", ps[1], V(6, 2, 1))
    return c, s, h, [E.dados(g)["id"] for g in ps]


def _g(s, i):
    return E.por_id(s, i)


def _meio(v):
    return [round(x, 3) for x in v.xform.map(V(E.dados(v)["largura"] / 2, 0, 0)).toTuple()]


def _escolher(c, *ids):
    c.cena.selection.clear()
    for i in ids:
        c.cena.selection.add(_g(c.cena, i))
    c._visto = None
    c.atualizar()


def _furada(s, parede):
    return all((openings.made(v) or {}).get("host") == parede.uid for v in E.vaos_de(s, parede))


def test_a_porta_vai_com_a_parede_movida_girada_e_volta_ao_desfazer(sala):
    _c, s, h, i = sala
    antes = _meio(E.vaos_de(s, _g(s, i[0]))[0])
    h.execute(H.MoveGroupCommand(_g(s, i[0]), V(0, -1, 0)))
    porta = E.vaos_de(s, _g(s, i[0]))[0]
    assert _meio(porta) == pytest.approx([antes[0], antes[1] - 1, 0], abs=2e-3) and _furada(s, _g(s, i[0]))
    h.undo()
    assert _meio(porta) == antes and _furada(s, _g(s, i[0]))
    h.redo()
    h.execute(H.RotateGroupCommand(_g(s, i[0]), V(0, -1, 0), V(0, 0, 1), 90.0))
    x, y, _z = _meio(porta)
    assert (x, y) == pytest.approx((-antes[1], antes[0] - 1), abs=5e-3) and _furada(s, _g(s, i[0]))


def test_a_porta_escolhida_junto_nao_anda_duas_vezes(sala):
    _c, s, h, i = sala
    porta = E.vaos_de(s, _g(s, i[0]))[0]
    antes = _meio(porta)
    h.execute(H.CompoundCommand([H.MoveGroupCommand(_g(s, i[0]), V(0, -1, 0)), H.MoveGroupCommand(porta, V(0, -1, 0))]))
    assert _meio(porta) == pytest.approx([antes[0], antes[1] - 1, 0], abs=2e-3)


def test_a_porta_levada_ao_longo_da_parede_fica_onde_foi_posta(sala):
    _c, s, h, i = sala
    porta = E.vaos_de(s, _g(s, i[0]))[0]
    x = _meio(porta)[0]
    h.execute(H.MoveGroupCommand(porta, V(1.5, 0, 0)))
    E.editar(s, h, _g(s, i[0]), espessura=0.2)
    assert _meio(E.vaos_de(s, _g(s, i[0]))[0])[0] == pytest.approx(x + 1.5, abs=2e-3)
    h.undo()
    h.undo()
    assert E.dados(E.vaos_de(s, _g(s, i[0]))[0])["posicao"] == pytest.approx(x, abs=2e-3)


def test_apagar_a_parede_leva_os_vaos_e_desfazer_devolve(sala):
    c, s, h, i = sala
    _escolher(c, i[0])
    c.janela._on_delete_selection()
    assert not [d for _g_, d in E.todos(s) if d["tipo"] == "porta"]
    h.undo()
    assert len(E.vaos_de(s, _g(s, i[0]))) == 1 and _furada(s, _g(s, i[0]))


def test_copiar_a_parede_leva_os_vaos(sala):
    c, s, h, i = sala
    copia = __import__("core.group", fromlist=["x"]).copy_group(_g(s, i[0]), V(0, -5, 0))
    h.execute(H.InsertGroupCommand(copia))
    assert len(E.vaos_de(s, copia)) == 1 and _furada(s, copia)
    assert _meio(E.vaos_de(s, copia)[0])[1] == pytest.approx(_meio(E.vaos_de(s, _g(s, i[0]))[0])[1] - 5, abs=2e-3)
    h.undo()
    assert len([1 for _x, d in E.todos(s) if d["tipo"] == "porta"]) == 1
    _escolher(c, i[0])
    c.janela.viewport.cut_selection()
    assert {(E.dados(g) or {}).get("tipo") for g in c.janela.viewport.clipboard["groups"]} == {"parede", "porta"}


def test_editar_conserva_pintura_nome_e_oculta(sala):
    _c, s, h, i = sala
    g = _g(s, i[2])
    face = max(g.mesh.faces, key=lambda f: f.area())
    face.attrs["color"] = (1.0, 0.0, 0.0, 1.0)
    normal = V(face.normal())
    g.hidden, g.name, g.locked = True, "Fachada", True
    novo = E.editar(s, h, g, altura=3.0)
    pintadas = [f for f in novo.mesh.faces if tuple(f.attrs.get("color") or ())[:3] == (1.0, 0.0, 0.0)]
    assert len(pintadas) == 1 and V.dotProduct(pintadas[0].normal(), normal) > 0.99
    assert (novo.hidden, novo.name, novo.locked) == (True, "Fachada", True)
    novo = E.editar(s, h, novo, cor="#00ff00")                # cor nova no elemento inteiro vence a pintura
    assert not [f for f in novo.mesh.faces if tuple(f.attrs.get("color") or ())[:3] == (1.0, 0.0, 0.0)]


def test_varias_paredes_mudam_num_passo_so(sala):
    c, s, h, i = sala
    _escolher(c, *i)
    n = len(h.undo_stack)
    c._editar_selecionados({"altura": 3.2})
    assert len(h.undo_stack) == n + 1 and {E.dados(_g(s, k))["altura"] for k in i} == {3.2}
    h.undo()
    assert {E.dados(_g(s, k))["altura"] for k in i} == {2.8} and all(_furada(s, _g(s, k)) for k in i)
    h.redo()
    assert {E.dados(_g(s, k))["altura"] for k in i} == {3.2} and all(_furada(s, _g(s, k)) for k in i)


def test_a_janela_acompanha_o_desfazer_e_guarda_o_recusado(sala):
    c, s, h, i = sala
    j = c.janela_edicao
    _escolher(c, i[0])
    j.widgets["altura"].setValue(3.5)
    j.aplicar()
    QApplication.processEvents()
    assert E.dados(_g(s, i[0]))["altura"] == 3.5
    h.undo()
    c.atualizar()
    assert [E.dados(g)["id"] for g in s.selection] == [i[0]] and j.leitores["altura"]() == 2.8 and j.isVisible()
    j.widgets["altura"].setValue(1.0)                         # a porta não cabe
    j.aplicar()
    QApplication.processEvents()
    assert c.avisos and E.dados(_g(s, i[0]))["altura"] == 2.8
    assert j.leitores["altura"]() == 1.0 and j.mudancas() == {"altura": 1.0}


def test_o_comprimento_se_muda_na_janela(sala):
    c, s, _h, i = sala
    j = c.janela_edicao
    _escolher(c, i[0])
    assert j.leitores["comprimento"]() == pytest.approx(6.0) and "comprimento" not in j.mudancas()
    j.widgets["comprimento"].setValue(5.0)
    j.aplicar()
    QApplication.processEvents()
    a, b = E.dados(_g(s, i[0]))["pontos"][:2]
    assert abs(b[0] - a[0]) == pytest.approx(5.0)
