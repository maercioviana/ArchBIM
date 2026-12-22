# SPDX-License-Identifier: GPL-3.0-or-later
"""Backspace volta um ponto por toque, pela tecla de verdade na vista."""
import math

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QVector3D as V
from PySide6.QtTest import QTest

from archbim import elementos as E
from archbim.cortes import Corte
from archbim.elevacoes import MarcaElevacao
from archbim.ferramentas import METODOS
from conftest import abrir_janela, fechar_janela
from tools.base import ToolContext


@pytest.fixture(scope="module")
def tela(app):
    w, c = abrir_janela()
    yield w, c, w.viewport
    w.viewport.set_active_tool(None)
    fechar_janela(w)


def _clicar(vp, *pontos):
    vp.camera.pitch = math.pi / 2                            # de cima: vale o ponto dado, sem o raio do cursor
    for x, y in pontos:
        ctx = ToolContext(vp, V(x, y, 0), QPointF(0, 0), Qt.NoModifier, None)
        vp.active_tool.on_hover(ctx)
        vp.active_tool.on_click(ctx)


def _voltar(vp, vezes=1):
    for _ in range(vezes):
        QTest.keyClick(vp, Qt.Key_Backspace)


def _tipos(c, tipo):
    return [d for _g, d in E.todos(c.cena) if d["tipo"] == tipo]


@pytest.mark.parametrize("tipo", ["parede", "laje", "cortina", "moldura", "guarda", "divisa", "massa"])
def test_volta_um_ou_mais_pontos_e_continua_dali(tela, tipo):
    w, c, vp = tela
    c.ferramenta(tipo)
    f = vp.active_tool
    if f.metodo:
        f.parametros["metodo"] = "encadeada" if "encadeada" in METODOS[tipo] else "poligonal"
    _clicar(vp, (0, 0), (4, 0), (4, 3), (9, 9))
    _voltar(vp)
    assert f.pontos == [[0, 0], [4, 0], [4, 3]] and len(f.alturas) == 3
    _voltar(vp, 2)
    assert f.pontos == [[0, 0]] and f.start_point is not None
    _clicar(vp, (5, 0), (5, 2))
    antes = len(_tipos(c, tipo))
    QTest.keyClick(vp, Qt.Key_Return)
    novo = _tipos(c, tipo)
    if tipo == "parede":                                 # uma parede por trecho
        assert len(novo) == antes + 2 and all(len(d["pontos"]) == 2 for d in novo[-2:])
    else:
        assert len(novo) == antes + 1 and len(novo[-1]["pontos"]) == 3
    _clicar(vp, (0, 0))
    _voltar(vp)
    assert f.pontos == [] and vp.active_tool is f
    _voltar(vp)                                              # parado: não desfaz o elemento pronto
    assert len(_tipos(c, tipo)) == antes + 1


def test_primeiro_apaga_o_numero_digitado(tela):
    w, c, vp = tela
    c.ferramenta("parede")
    vp.active_tool.parametros["metodo"] = "poligonal"
    _clicar(vp, (0, 0), (4, 0))
    QTest.keyClick(vp, Qt.Key_3)
    _voltar(vp)
    assert len(vp.active_tool.pontos) == 2 and not vp._value_buffer
    _voltar(vp)
    assert len(vp.active_tool.pontos) == 1


def test_vigas_em_sequencia_voltam_uma_a_uma(tela):
    w, c, vp = tela
    c.ferramenta("viga")
    f = vp.active_tool
    f.parametros["metodo"] = "poligonal"
    antes = len(_tipos(c, "viga"))
    _clicar(vp, (0, 0), (4, 0), (4, 3), (8, 3))
    assert len(_tipos(c, "viga")) == antes + 3
    _voltar(vp, 2)
    assert len(_tipos(c, "viga")) == antes + 1 and f.pontos == [[4, 0]]
    _clicar(vp, (4, 5))
    assert len(_tipos(c, "viga")) == antes + 2
    _voltar(vp, 2)
    assert len(_tipos(c, "viga")) == antes and f.pontos == [[0, 0]]
    _voltar(vp)
    assert f.pontos == []


@pytest.mark.parametrize("nome, ponto", [("arc", "end_point"), ("arc3", "mid_point"), ("center_arc", "arm_point"),
                                         ("rotated_rect", "base_point"), ("dimension", "b"), ("protractor", "ref_point")])
def test_ferramentas_de_tres_cliques(tela, nome, ponto):
    w, c, vp = tela
    w._activate_tool(nome)
    f = vp.active_tool
    _clicar(vp, (0, 20), (3, 20))
    assert getattr(f, ponto) is not None
    _voltar(vp)
    assert getattr(f, ponto) is None and f.start_point is not None
    _clicar(vp, (2, 21))
    assert getattr(f, ponto) is not None
    _voltar(vp, 2)
    assert f.start_point is None


def test_linha_da_base_e_corte(tela):
    w, c, vp = tela
    w._activate_tool("line")
    antes = len(vp.scene.mesh.edges)
    _clicar(vp, (20, 20), (24, 20), (24, 23))
    _voltar(vp)
    assert len(vp.scene.mesh.edges) == antes + 1 and vp.active_tool.start_point == V(24, 20, 0)
    _voltar(vp, 2)
    assert len(vp.scene.mesh.edges) == antes and vp.active_tool.start_point is None
    vp.set_active_tool(Corte(c))
    _clicar(vp, (0, 0), (4, 0))
    assert vp.active_tool.d is not None
    _voltar(vp)
    assert vp.active_tool.d is None and vp.active_tool.a is not None
    _voltar(vp)
    assert vp.active_tool.a is None
    vp.set_active_tool(MarcaElevacao(c))
    _clicar(vp, (0, 0), (4, 0))
    _voltar(vp)
    assert len(vp.active_tool.pontos) == 1
    _voltar(vp)
    assert vp.active_tool.pontos == []


@pytest.mark.parametrize("tipo", ["parede", "laje"])
def test_cota_temporaria_em_todos_os_trechos(tela, tipo):
    """A cota junto do cursor só aparecia no 1º trecho: depois do 2º ponto havia mais de um traço na prévia."""
    w, c, vp = tela
    c.ferramenta(tipo)
    f = vp.active_tool
    f.parametros["metodo"] = "poligonal"
    _clicar(vp, (0, 30), (4, 30), (4, 33))
    for x, y, esperado in ((1, 33, 3.0), (1, 37, 5.0)):
        ctx = ToolContext(vp, V(x, y, 0), QPointF(0, 0), Qt.NoModifier, None)
        f.on_hover(ctx)
        texto, onde = f.value_label()
        assert texto.replace(",", ".").startswith(f"{esperado:.2f}") and onde.y() >= 33 and onde.x() < 4
    f.on_cancel(vp)
