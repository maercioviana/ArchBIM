# SPDX-License-Identifier: GPL-3.0-or-later
"""O vão da porta e da janela é da parede: refazer a parede não pode passá-lo para o ambiente ou a massa encostados nela."""
import pytest
from PySide6.QtGui import QVector3D as V

from archbim import elementos as E
from conftest import abrir_janela, fechar_janela


@pytest.fixture
def janela(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


def _casa(c):
    cena, h = c.cena, c.historia
    E.criar(cena, h, "parede", pontos=[[0, 0], [10, 0], [10, 7], [0, 7]], fechada=True, altura=2.8)
    E.criar(cena, h, "parede", pontos=[[5, 0], [5, 7]], altura=2.8)
    for tipo, i, p in (("porta", 0, V(2.5, 0, 0)), ("janela", 0, V(7.5, 0, 0)), ("porta", 1, V(5, 3.5, 0))):
        E.inserir_vao(cena, h, tipo, _paredes(cena)[i], p)
    return cena, h


def _paredes(cena):
    """A de fora (4 pontos) antes da interna."""
    ps = [g for g, d in E.todos(cena) if d["tipo"] == "parede"]
    return sorted(ps, key=lambda g: -len(E.dados(g)["pontos"]))


def _faces(cena):
    return [len(g.mesh.faces) for g in _paredes(cena)]


def _ambientes(cena, h):
    for x in (2.5, 7.5):
        E.criar_ambiente_em(cena, h, (x, 3.5))


def test_telhado_e_edicao_com_ambientes_mantem_os_vaos(janela):
    cena, h = _casa(janela[1])
    com_vaos = _faces(cena)
    _ambientes(cena, h)
    ambientes = [g for g, d in E.todos(cena) if d["tipo"] == "ambiente"]
    inteiros = [len(g.mesh.faces) for g in ambientes]
    E.criar(cena, h, "telhado", pontos=[[-0.4, -0.4], [10.4, 7.4]])
    assert _faces(cena) == com_vaos
    E.editar(cena, h, _paredes(cena)[0], altura=2.7)
    com_degrau = _faces(cena)                          # a interna, mais alta, mostra o degrau sobre a de fora
    E.editar(cena, h, _paredes(cena)[1], altura=2.7)
    assert _faces(cena) == com_vaos
    assert [len(g.mesh.faces) for g in ambientes] == inteiros      # e o ambiente não ganha furo
    h.undo()
    assert _faces(cena) == com_degrau


def test_massa_encostada_nao_toma_o_vao(janela):
    cena, h = _casa(janela[1])
    com_vaos = _faces(cena)
    E.criar(cena, h, "massa", pontos=[[0.075, 0.075], [4.925, 0.075], [4.925, 6.925], [0.075, 6.925]], altura=3.0, andares=1)
    for i in (0, 1):
        E.editar(cena, h, _paredes(cena)[i], altura=2.7)
    assert _faces(cena) == com_vaos


def _aplicar(janela, parede):
    """Seleciona a parede e clica em Aplicar, sem mexer em nenhum campo."""
    from PySide6.QtWidgets import QApplication
    w, c = janela
    c.cena.selection.clear()
    c.cena.selection.add(parede)
    c.cena.version += 1
    c.atualizar()
    assert c.selecionados == [parede]
    c.aplicar()
    QApplication.processEvents()


def test_aplicar_leva_as_portas_da_parede_movida(janela):
    from PySide6.QtGui import QMatrix4x4
    cena, h = _casa(janela[1])
    com_vaos = _faces(cena)
    parede = _paredes(cena)[1]
    m = QMatrix4x4()
    m.translate(1, 0, 0)
    parede.xform = m * parede.xform
    _aplicar(janela, parede)
    porta = next(v for v in E.vaos_de(cena, _paredes(cena)[1]))
    assert abs(porta.xform.column(3).x() - 6) < 0.2
    assert _faces(cena) == com_vaos


def test_aplicar_recupera_a_parede_que_ja_perdeu_o_vao(janela, monkeypatch):
    from core import openings
    cena, h = _casa(janela[1])
    com_vaos = _faces(cena)
    _ambientes(cena, h)
    certo = openings._can_host
    monkeypatch.setattr(openings, "_can_host", lambda g, cutter=None: not openings.wants_opening(g) and bool(g.mesh.faces))
    E.criar(cena, h, "telhado", pontos=[[-0.4, -0.4], [10.4, 7.4]])
    assert _faces(cena) != com_vaos, "o cenário não reproduz mais o projeto estragado"
    monkeypatch.setattr(openings, "_can_host", certo)
    for i in (0, 1):
        _aplicar(janela, _paredes(cena)[i])
    assert _faces(cena) == com_vaos
