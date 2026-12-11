# SPDX-License-Identifier: GPL-3.0-or-later
"""Porta e janela abertas ou fechadas."""
from archbim import elementos as E


def test_angulo_ao_abrir():
    assert E.graus_aberta("porta", {}) == 90.0
    assert E.graus_aberta("porta", {"abertura": "vão livre"}) is None
    assert E.graus_aberta("janela", {}) == 90.0
    assert E.graus_aberta("janela", {"folhas": 1}) is None          # uma folha só não tem para onde correr
    assert E.graus_aberta("janela", {"esquadria": "fixa"}) is None
    assert E.graus_aberta("janela", {"esquadria": "maxim-ar", "folhas": 1}) == 30.0
