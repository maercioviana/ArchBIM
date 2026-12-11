# SPDX-License-Identifier: GPL-3.0-or-later
"""A estrutura da escada é contínua do pé à chegada, passando pelo patamar ou pelo leque."""
import math

import pytest

from archbim import escadas as ES

W, LW = 1.0, 0.06
FORMAS = ("com patamar", "em L", "em U", "em L com leque", "em U com leque")
APOIOS = {
    "laje": {"degraus": "laje inclinada"},
    "cascata": {"degraus": "cascata", "espessura_degrau": 0.03},
    "longarinas": {"degraus": "vazados", "apoio": "longarinas laterais", "longarina_largura": LW},
    "viga central": {"degraus": "vazados", "apoio": "viga central", "longarina_largura": LW},
}


def _parametros(forma, extra, lado):
    return {"tipo_escada": forma, "altura": 3.0, "largura": W, "piso": 0.28, "espelho_max": 0.18,
            "vao_central": 0.10, "espessura_laje": 0.12, "espessura_degrau": 0.05, "lado_curva": lado,
            "longarina_altura": 0.20, **extra}


def _faixa(faces, x, y):
    """(mais baixo, mais alto) do que a vertical em (x, y) atravessa, ou None."""
    zs = []
    for f in faces:
        dentro = False
        for (ax, ay, _), (bx, by, _) in zip(f, f[1:] + f[:1]):
            if (ay > y) != (by > y) and x < ax + (y - ay) / (by - ay) * (bx - ax):
                dentro = not dentro
        if not dentro:
            continue
        n = [0.0, 0.0, 0.0]
        for a, b in zip(f, f[1:] + f[:1]):
            n[0] += (a[1] - b[1]) * (a[2] + b[2])
            n[1] += (a[2] - b[2]) * (a[0] + b[0])
            n[2] += (a[0] - b[0]) * (a[1] + b[1])
        if abs(n[2]) > 1e-9:
            zs.append(f[0][2] - (n[0] * (x - f[0][0]) + n[1] * (y - f[0][1])) / n[2])
    return (min(zs), max(zs)) if zs else None


def _percurso(p, afastado):
    """Linha em planta a ``afastado`` do meio do lance, para o lado de fora da curva."""
    lances, _ = ES.planta(p)
    s = -1 if p["lado_curva"] == "direita" else 1
    x = lances[0][3] * p["piso"]
    fim2 = lances[1][3] * p["piso"]
    pe = (0.01, -s * afastado)
    if p["tipo_escada"] == "com patamar":
        return [pe, (x + W + fim2 - 0.01, -s * afastado)]
    canto = x + W / 2 + afastado
    if p["tipo_escada"].startswith("em L"):
        return [pe, (canto, -s * afastado), (canto, s * (W / 2 + fim2 - 0.01))]
    y2 = s * (W + p["vao_central"] + afastado)
    return [pe, (canto, -s * afastado), (canto, y2), (x - fim2 + 0.01, y2)]


@pytest.mark.parametrize("lado", ("esquerda", "direita"))
@pytest.mark.parametrize("apoio", APOIOS)
@pytest.mark.parametrize("forma", FORMAS)
def test_estrutura_sem_interrupcao(forma, apoio, lado):
    p = _parametros(forma, APOIOS[apoio], lado)
    faces = ES._estrutura(p)
    pontos = _percurso(p, W / 2 - LW / 2 if apoio == "longarinas" else 0.0)
    anterior = None
    for a, b in zip(pontos, pontos[1:]):
        n = int(math.dist(a, b) / 0.007) + 1
        for i in range(n):
            x = a[0] + (b[0] - a[0]) * i / n + 0.000137
            y = a[1] + (b[1] - a[1]) * i / n + 0.000071
            faixa = _faixa(faces, x, y)
            assert faixa, f"vazio em ({x:.2f}, {y:.2f})"
            if anterior:                                    # o que há num ponto encosta no do vizinho
                folga = max(faixa[0] - anterior[1], anterior[0] - faixa[1])
                assert folga < 0.005, f"degrau solto em ({x:.2f}, {y:.2f}): {anterior} -> {faixa}"
            anterior = faixa


@pytest.mark.parametrize("forma", FORMAS)
def test_fundo_da_laje_sem_dente(forma):
    p = _parametros(forma, APOIOS["laje"], "esquerda")
    faces = ES._estrutura(p)
    pontos = _percurso(p, 0.0)
    fundo = []
    for a, b in zip(pontos, pontos[1:]):
        n = int(math.dist(a, b) / 0.02) + 1
        fundo += [_faixa(faces, a[0] + (b[0] - a[0]) * i / n + 0.000137,
                         a[1] + (b[1] - a[1]) * i / n + 0.000071)[0] for i in range(n)]
    assert max(abs(u - v) for u, v in zip(fundo, fundo[1:])) < 0.06
    assert M_positivo(faces)


def M_positivo(faces):
    from archbim.molduras import _volume
    return _volume(faces) > 0.1


def test_fundo_do_leque_sem_riscos():
    from archbim import elementos as E
    from core.history import History
    from core.scene import Scene
    s = Scene()
    g = E.criar(s, History(s), "escada", pontos=[[0, 0], [1, 0]], tipo_escada="em L com leque", altura=3.0,
                degraus="laje inclinada")
    suaves = [a for a in g.mesh.edges if a.soft]
    assert suaves and all(sum(1 for f in a.faces) >= 2 for a in suaves)
