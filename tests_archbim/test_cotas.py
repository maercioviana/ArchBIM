# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas de base e topo: todo tipo de elemento vai para a cota pedida."""
import pytest

from archbim import cotas as C
from archbim import elementos as E
from core.history import History
from core.scene import Scene

SOLTOS = {
    "parede": {"pontos": [[0, 0], [4, 0]]},
    "pilar": {"ponto": [1, 1]},
    "viga": {"pontos": [[0, 2], [4, 2]]},
    "laje": {"pontos": [[0, 0], [4, 0], [4, 3], [0, 3]]},
    "telhado": {"pontos": [[0, 0], [4, 3]]},
    "escada": {"pontos": [[0, 5], [1, 5]]},
    "guarda": {"pontos": [[0, 8], [3, 8]]},
    "objeto": {"ponto": [2, 2]},
    "moldura": {"pontos": [[0, 0.1], [3, 0.1]]},
}


def ir(s, h, g, qual, valor):
    return E.editar(s, h, g, **C.mudanca(g, qual, valor))


@pytest.mark.parametrize("tipo", SOLTOS)
def test_base_e_topo_vao_para_a_cota_pedida(tipo):
    s = Scene()
    h = History(s)
    g = E.criar(s, h, tipo, **SOLTOS[tipo])
    base, topo = C.cotas(g)
    g = ir(s, h, g, "base", base + 0.3)
    assert C.cotas(g) == pytest.approx((base + 0.3, topo + 0.3), abs=2e-3)      # a altura se mantém
    g = ir(s, h, g, "topo", topo + 0.7)
    nova_base, novo_topo = C.cotas(g)
    assert novo_topo == pytest.approx(topo + 0.7, abs=2e-3)
    esperada = base + 0.3 if tipo in C._COM_ALTURA else base + 0.7
    assert nova_base == pytest.approx(esperada, abs=2e-3)
    assert C.piso(s, g) == 0.0                                                  # continua no pavimento


def test_janela_porta_e_pavimento_de_cima():
    s = Scene()
    h = History(s)
    E.novo_pavimento(s, h, "1º", 3.0, 3.0)
    parede = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]])
    from PySide6.QtGui import QVector3D
    j = E.inserir_vao(s, h, "janela", parede, QVector3D(3, 0, 4.0))
    assert C.cotas(j) == pytest.approx((4.1, 5.1), abs=2e-3) and C.piso(s, j) == 3.0
    j = ir(s, h, j, "base", 3.9)
    j = ir(s, h, j, "topo", 5.4)
    assert C.cotas(j) == pytest.approx((3.9, 5.4), abs=2e-3)
    assert C.texto(s, j, 3.9) == "+3,90 (pav. +0,90)"
    # subir a base da parede leva a janela junto
    parede = ir(s, h, parede, "base", 3.2)
    j = next(g for g, d in E.todos(s) if d["tipo"] == "janela")
    assert C.cotas(j) == pytest.approx((4.1, 5.6), abs=2e-3)
    with pytest.raises(ValueError):
        C.mudanca(parede, "topo", 3.0)
    assert C.mudanca(parede, "base", C.cotas(parede)[0]) == {}
