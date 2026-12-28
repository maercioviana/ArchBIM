# SPDX-License-Identifier: GPL-3.0-or-later
"""Base e topo em relação ao nível 0: ao criar, em qualquer pavimento, e ao editar em cada janela."""
import pytest
from PySide6.QtGui import QVector3D as V

from archbim import cotas, elementos as E
from core.history import History
from core.scene import Scene

P = [[0, 0], [5, 0], [5, 4], [0, 4]]


@pytest.mark.parametrize("tipo, onde", [
    ("parede", {"pontos": P[:2]}), ("viga", {"pontos": P[:2]}), ("laje", {"pontos": P}), ("pilar", {"ponto": [1, 1]}),
    ("objeto", {"ponto": [1, 1]}), ("escada", {"pontos": P[:2]}), ("telhado", {"pontos": P}),
    ("moldura", {"pontos": P[:2]}), ("guarda", {"pontos": P[:2]}), ("rampa", {"pontos": P[:2]})])
def test_criar_com_a_base_no_nivel_pedido(tipo, onde):
    s = Scene()
    h = History(s)
    E.novo_pavimento(s, h, "Superior", 3.0, 2.8)
    E.ativar_pavimento(s, h, 1)
    E.criar(s, h, tipo, **onde)
    antes = cotas.cotas(E.todos(s)[0][0])
    h.undo()
    g = E.criar(s, h, tipo, **onde, cota_zero=1.25)
    base, topo = cotas.cotas(g)
    assert base == pytest.approx(1.25, abs=1e-3) and topo - base == pytest.approx(antes[1] - antes[0], abs=1e-3)
    assert "cota_zero" not in E.dados(g)
    assert cotas.cotas(E.criar(s, h, "pilar", ponto=[20, 20], cota_zero=0.0))[0] == pytest.approx(0.0, abs=1e-6)


def test_vao_no_nivel_pedido():
    s = Scene()
    h = History(s)
    p = E.criar(s, h, "parede", pontos=P[:2], cota_zero=0.5)
    j = E.inserir_vao(s, h, "janela", p, V(2.5, 0, 1), cota_zero=1.7)
    assert E.dados(j)["peitoril"] == pytest.approx(1.2)
    p = E.criar(s, h, "parede", pontos=[[0, 9], [5, 9], [5, 14]])
    with pytest.raises(ValueError):
        E.inserir_vao(s, h, "porta", p, V(2.5, 9, 1), cota_zero=-1.0)


def test_campos_da_barra_do_painel_e_da_janela(app):
    from PySide6.QtWidgets import QDoubleSpinBox
    from conftest import abrir_janela, fechar_janela
    w, c = abrir_janela()
    try:
        w.show()
        for tipo in ("parede", "laje", "viga", "pilar", "objeto", "telhado", "porta"):
            c.ferramenta(tipo)
            c.atualizar()
            campo = next(x for x in w.findChildren(QDoubleSpinBox, "cota_zero") if c.propriedades.isAncestorOf(x) is False)
            assert campo.text() == "do pavimento"
            campo.stepBy(1)
            assert campo.value() == 0.0
            campo.setValue(0.75)
            assert c.parametros[tipo]["cota_zero"] == 0.75
        w.viewport.set_active_tool(None)
        g = E.criar(c.cena, c.historia, "pilar", ponto=[0, 0], altura=3.0)
        c.cena.selection.add(g)
        c.atualizar()
        j = c.janela_edicao
        j.widgets["cota_base"].setValue(0.4)
        j._editar(cotas.passos(j.mudancas()))
        g = E.todos(c.cena)[0][0]
        assert cotas.cotas(g) == pytest.approx((0.4, 3.4), abs=1e-3)
    finally:
        fechar_janela(w)
