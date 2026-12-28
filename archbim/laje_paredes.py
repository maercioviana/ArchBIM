# SPDX-License-Identifier: GPL-3.0-or-later
"""Laje por paredes: o contorno fechado que as paredes selecionadas formam vira laje de piso e/ou teto."""
from __future__ import annotations

from PySide6.QtGui import QVector3D
from shapely.geometry import LinearRing, LineString, Polygon
from shapely.ops import unary_union

from . import elementos as E
from . import formas_parede as FP

CONTORNOS = ("face externa", "eixo", "face interna")
QUAIS = ("piso", "teto", "piso e teto")
#: folga que fecha frestas de desenho entre paredes que deviam se encostar
_FRESTA = 0.01


def _planta(g, d):
    """A pegada da parede em planta (no mundo): o eixo engrossado, com as pontas em esquadro."""
    m = E._matriz(g)
    pts = [(q.x(), q.y()) for q in (m.map(QVector3D(x, y, d["z"])) for x, y in E.eixo(d))]
    if FP.forma(d) == FP.POLIGONAL:
        return Polygon(pts)
    meia = d["espessura"] / 2
    if d.get("fechada") and len(pts) >= 3:
        return LinearRing(pts).buffer(meia, join_style="mitre")
    # pontas em esquadro: paredes separadas que se encontram no eixo fecham o canto de fora
    return LineString(pts).buffer(meia, cap_style="square", join_style="mitre")


def contorno(paredes, modo="face externa"):
    """Os pontos (x, y) do contorno pedido; ValueError se as paredes não fecham um recinto."""
    if modo not in CONTORNOS:
        raise ValueError(f"contorno desconhecido: {modo}")
    paredes = [(g, d) for g, d in paredes if d and d["tipo"] == "parede"]
    if not paredes:
        raise ValueError("selecione as paredes que fecham o recinto")
    uniao = unary_union([_planta(g, d) for g, d in paredes]).buffer(_FRESTA, join_style="mitre") \
        .buffer(-_FRESTA, join_style="mitre")
    partes = list(getattr(uniao, "geoms", [uniao]))
    maior = max(partes, key=lambda p: p.area)
    furos = sorted(maior.interiors, key=lambda r: Polygon(r).area, reverse=True)
    if not furos:
        raise ValueError("as paredes selecionadas não fecham um contorno: confira os cantos e os encontros")
    dentro = Polygon(furos[0])
    if modo == "face externa":
        forma = Polygon(maior.exterior)
    elif modo == "face interna":
        forma = dentro
    else:                           # eixo: o recinto crescido de meia espessura média
        meia = sum(d["espessura"] for _g, d in paredes) / len(paredes) / 2
        forma = dentro.buffer(meia, join_style="mitre")
    forma = forma.simplify(1e-4)
    return [(round(x, 6), round(y, 6)) for x, y in list(forma.exterior.coords)[:-1]]


def _topo(paredes):
    """A cota do topo das paredes (a mais baixa, se forem diferentes)."""
    return min(d["z"] + d.get("elevacao", 0.0) + d["altura"] for _g, d in paredes)


def criar(cena, historia, paredes, modo="face externa", quais="piso e teto", **extra):
    """Cria as lajes no pavimento das paredes, num passo só de desfazer; devolve os grupos."""
    if quais not in QUAIS:
        raise ValueError(f"escolha entre {', '.join(QUAIS)}")
    paredes = [(g, d) for g, d in paredes if d and d["tipo"] == "parede"]
    pontos = contorno(paredes, modo)
    base = min(d["z"] for _g, d in paredes)
    comum = {k: v for k, v in extra.items() if k not in ("metodo", "fechada", "pontos", "z", "nivel", "plano", "cota_zero")}
    comum.setdefault("camada", paredes[0][0].layer or "")
    lista = []
    if quais in ("piso", "piso e teto"):          # o topo no piso do pavimento
        lista.append({**comum, "pontos": pontos, "z": base, "nivel": 0.0, "plano": "topo", "nome": "Laje de piso"})
    if quais in ("teto", "piso e teto"):          # apoiada no topo das paredes
        lista.append({**comum, "pontos": pontos, "z": base, "nivel": _topo(paredes) - base, "plano": "base",
                      "nome": "Laje de teto"})
    return E.criar_varios(cena, historia, "laje", lista)
