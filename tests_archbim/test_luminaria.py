# SPDX-License-Identifier: GPL-3.0-or-later
"""Luminária: todos os modelos, altura pelo forro, encosto na parede, símbolo e luzes da renderização."""
import math

import pytest

from archbim import elementos as E
from archbim import luminaria as LU


def _cena():
    from core.history import History
    from core.scene import Scene
    cena = Scene()
    return cena, History(cena)


@pytest.mark.parametrize("modelo", LU.MODELOS)
def test_modelos(modelo):
    from archbim.molduras import _volume
    d = {"z": 0.0, "ponto": [2.0, 3.0], **LU.TIPO[3], "modelo_luminaria": modelo, **LU.medidas(modelo)}
    partes = LU.pecas(d)
    assert any(cor == "luz" for _f, cor in partes)
    for faces, _cor in partes:
        assert _volume(faces) > 0
    assert LU.simbolo(d)
    cena, h = _cena()
    g = E.criar(cena, h, "luminaria", ponto=[0, 0], **{**LU.TIPO[3], "modelo_luminaria": modelo, **LU.medidas(modelo)})
    z = [v.position.z() for v in g.mesh.vertices]
    if LU.onde_fixa(d) == "teto":
        assert E.dados(g)["elevacao"] == pytest.approx(E.pavimento(cena)["altura"])
    assert min(z) > -0.11


def test_forro_da_laje_parede_e_troca_de_modelo():
    cena, h = _cena()
    E.criar(cena, h, "laje", pontos=[[0, 0], [4, 0], [4, 4], [0, 4]], plano="base", nivel=2.6, espessura=0.1)
    g = E.criar(cena, h, "luminaria", ponto=[2, 2], modelo_luminaria="plafon")
    assert E.dados(g)["elevacao"] == pytest.approx(2.6) and E.dados(g)["potencia"] == 24
    g = E.editar(cena, h, g, modelo_luminaria="arandela")
    assert E.dados(g)["elevacao"] == 1.8 and E.dados(g)["largura"] == 0.12
    E.criar(cena, h, "parede", pontos=[[0, 0], [4, 0]], espessura=0.2)
    ponto, ang = E.luminaria_na_parede(cena, (1.0, 0.4), 0.0)
    assert ponto == pytest.approx([1.0, 0.1]) and math.cos(math.radians(ang)) == pytest.approx(-1)     # costas para -y
    ponto, ang = E.luminaria_na_parede(cena, (1.0, -0.4), 0.0)
    assert ponto == pytest.approx([1.0, -0.1]) and math.cos(math.radians(ang)) == pytest.approx(1)
    assert E.luminaria_na_parede(cena, (1.0, 3.0), 0.0) is None
    with pytest.raises(ValueError):
        E.criar(cena, h, "luminaria", ponto=[0, 0], potencia=-1)


def test_luzes_na_renderizacao():
    from core.render_blender import clean_lights
    cena, h = _cena()
    a_mao = {"kind": "point", "pos": [0, 0, 5], "name": "minha"}
    cena.plugin_data["render_blender"] = {"ambience": "night", "lights": [a_mao]}
    E.criar(cena, h, "luminaria", ponto=[2, 2], modelo_luminaria="spot embutido")
    for _ in range(2):                              # repetir não duplica
        n, comando = LU.comando_das_luzes(cena, E.todos(cena))
        h.execute(comando)
    guardado = cena.plugin_data["render_blender"]
    limpas = clean_lights(guardado["lights"])
    assert n == 1 and len(limpas) == 2 and guardado["ambience"] == "night"
    assert limpas[1]["kind"] == "spot" and limpas[1]["dir"][2] == pytest.approx(-1) and limpas[1]["pos"][2] < E.pavimento(cena)["altura"]
    h.undo()
    h.undo()
    assert len(cena.plugin_data["render_blender"]["lights"]) == 1
