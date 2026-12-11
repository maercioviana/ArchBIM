# SPDX-License-Identifier: GPL-3.0-or-later
"""Guarda-corpo e corrimão seguem inteiros pelas curvas das escadas."""
import math

import pytest

from archbim import escadas as ES
from archbim import guarda as GD

FORMAS = ("com patamar", "em L", "em U", "em L com leque", "em U com leque")


def _parametros(forma, lado, modelo):
    return {"tipo_escada": forma, "altura": 3.0, "largura": 1.0, "piso": 0.28, "espelho_max": 0.18,
            "vao_central": 0.10, "lado_curva": lado, "guarda_corpo": "ambos", "altura_guarda": 0.92,
            "guarda_dados": dict(GD.PRONTOS[modelo]), "pontos": [[0, 0], [1, 0]], "z": 0.0}


@pytest.mark.parametrize("modelo", ("balaústres de metal", "corrimão tubular", "corrimão de madeira"))
@pytest.mark.parametrize("lado", ("esquerda", "direita"))
@pytest.mark.parametrize("forma", FORMAS)
def test_um_tracado_inteiro_por_lado(forma, lado, modelo):
    p = _parametros(forma, lado, modelo)
    trechos, m = ES.guardas_no_mundo(p)
    assert len(trechos) == 2                                     # um por lado, sem interrupção
    lances, _ = ES.planta(p)
    _n, e = ES.passos(p)
    chegada = lances[-1][2] + (lances[-1][3] + 1) * e
    for pts, pisos, _lado in trechos:
        assert len(pisos) == len(pts) - 1
        assert pts[0][2] == pytest.approx(e) and pts[-1][2] == pytest.approx(chegada)
        for a, b in zip(pts, pts[1:]):
            plano, sobe = math.dist(a[:2], b[:2]), b[2] - a[2]
            assert sobe > -1e-6                                  # nunca desce no meio da subida
            if plano < 1e-3:                                     # só o pescoço do leque é vertical
                assert forma.endswith("leque") and sobe > 0.1
            else:                                                # nada de trecho curto e quase em pé
                assert plano >= 0.06 and sobe / plano < 1.05, (a, b)
        pecas = GD.pecas(pts, False, m, pisos, _lado)
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            if math.dist(a[:2], b[:2]) < 1e-3:                   # existe peça ligando as duas alturas
                topo = m["altura_guarda"]
                assert any(
                    all(math.dist(v[:2], a[:2]) < 0.08 for f in faces for v in f)
                    and min(v[2] for f in faces for v in f) <= a[2] + topo - 0.03
                    and max(v[2] for f in faces for v in f) >= b[2] + topo - 0.03
                    for faces, _cor in pecas)
        for faces, _cor in pecas:
            assert faces
