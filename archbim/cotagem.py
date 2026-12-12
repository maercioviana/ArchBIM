# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas automáticas: cadeias externas e vãos internos na planta; alturas (eixo Z) em elevações e cortes.

As funções devolvem (a, b, afastamento, eixo); quem chama cria as cotas do programa, que continuam editáveis.
"""
from __future__ import annotations

from PySide6.QtGui import QMatrix4x4, QVector3D as V
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from . import elementos as E

MODOS = ("externas", "internas", "ambas")
PREFIXO = "Cotas · "
#: camadas que pertencem a uma vista: «prefixo + título da aba»
PREFIXOS_DA_VISTA = (PREFIXO, "Anotações · ")
#: segunda linha (cota total) além da cadeia
_PASSO = 0.5
#: distância da 1ª linha de cota à fachada, em mm de papel (0,80 m em 1:50)
AFASTAMENTO_MM = 16.0


def _limites(g):
    m = g.xform if g.xform is not None else QMatrix4x4()
    pts = [m.map(v.position).toTuple() for v in g.mesh.vertices]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def _trechos(cena):
    """[(grupo, dados, segmento, a, b)] de cada trecho reto de parede, no mundo (a, b em x, y)."""
    saida = []
    for g, d in E.todos(cena):
        if d["tipo"] not in ("parede", "cortina") or g.hidden:
            continue
        m = g.xform if g.xform is not None else QMatrix4x4()
        pts = [m.map(V(x, y, d["z"])).toTuple()[:2] for x, y in E.eixo(d)]
        ciclo = pts + pts[:1] if d.get("fechada") else pts
        saida += [(g, d, i, a, b) for i, (a, b) in enumerate(zip(ciclo, ciclo[1:]))
                  if LineString([a, b]).length > 0.05]
    return saida


def _vaos(cena, parede, segmento, a, b):
    """[(dados, início, fim)] dos vãos do trecho, com início e fim (x, y) no eixo da parede."""
    comp = LineString([a, b]).length
    ux, uy = (b[0] - a[0]) / comp, (b[1] - a[1]) / comp
    saida = []
    for _g, v in E.todos(cena):
        if v["tipo"] in ("porta", "janela") and v.get("parede") == parede["id"] and v["segmento"] == segmento:
            i, f = v["posicao"] - v["largura"] / 2, v["posicao"] + v["largura"] / 2
            saida.append((v, (a[0] + ux * i, a[1] + uy * i), (a[0] + ux * f, a[1] + uy * f)))
    return saida


def _unicos(valores, folga=0.01):
    saida = []
    for v in sorted(valores):
        if not saida or v - saida[-1] > folga:
            saida.append(v)
    return saida


def planta(cena, z, modo, afastamento=0.8):
    """Cotas da planta cortada na altura ``z``."""
    paredes = []
    for t in _trechos(cena):
        lo, hi = _limites(t[0])
        if lo[2] - 0.01 <= z <= hi[2] + 0.01:
            paredes.append(t)
    if not paredes:
        raise ValueError("não há paredes neste pavimento para cotar")
    faixas = [LineString([a, b]).buffer(d["espessura"] / 2, cap_style="square", join_style="mitre")
              for _g, d, _i, a, b in paredes]
    tudo = unary_union(faixas)
    cotas = []
    if modo in ("externas", "ambas"):
        cotas += _externas(cena, paredes, tudo.bounds, z, afastamento)
    if modo in ("internas", "ambas"):
        cotas += _internas(tudo, z)
    return cotas


def _externas(cena, paredes, caixa, z, afastamento):
    saida = []
    for eixo in (0, 1):                      # 0: cadeias ao longo de x (embaixo e em cima); 1: ao longo de y
        outro = 1 - eixo
        for lado, sinal in ((caixa[outro], -1), (caixa[outro + 2], 1)):
            pontos = [caixa[eixo], caixa[eixo + 2]]
            for _g, d, i, a, b in paredes:
                meia = d["espessura"] / 2
                if abs(a[outro] - b[outro]) < 0.01 and abs(a[outro] - lado) <= meia + 0.05:      # parede da fachada
                    for _v, p, q in _vaos(cena, d, i, a, b):
                        pontos += [p[eixo], q[eixo]]
                elif abs(a[eixo] - b[eixo]) < 0.01 and min(abs(a[outro] - lado), abs(b[outro] - lado)) <= meia + 0.05:
                    pontos += [a[eixo] - meia, a[eixo] + meia]                     # parede que chega à fachada
            pontos = _unicos(pontos)

            def no_mundo(v, outro=outro, lado=lado):
                return V(v, lado, z) if outro == 1 else V(lado, v, z)

            desvio = V(0, sinal, 0) if outro == 1 else V(sinal, 0, 0)
            nome = "xy"[eixo]
            if len(pontos) > 2:
                saida += [(no_mundo(p), no_mundo(q), desvio * afastamento, nome) for p, q in zip(pontos, pontos[1:])]
            saida.append((no_mundo(caixa[eixo]), no_mundo(caixa[eixo + 2]),
                          desvio * (afastamento + (_PASSO if len(pontos) > 2 else 0)), nome))
    return saida


def _internas(tudo, z):
    """Largura e profundidade livres de cada recinto fechado pelas paredes."""
    saida = []
    for corpo in getattr(tudo, "geoms", [tudo]):
        for anel in corpo.interiors:
            sala = Polygon(anel)
            if sala.area < 0.3:
                continue
            x0, y0, x1, y1 = sala.bounds
            base = sala.representative_point()
            for eixo, linha in ((0, LineString([(x0 - 1, base.y), (x1 + 1, base.y)])),
                                (1, LineString([(base.x, y0 - 1), (base.x, y1 + 1)]))):
                corte = sala.intersection(linha)
                trechos = [t for t in getattr(corte, "geoms", [corte]) if t.length > 0.05]
                if not trechos:
                    continue
                t = min(trechos, key=lambda t: t.distance(Point(base.x, base.y)))
                a, b = sorted((t.coords[0], t.coords[-1]), key=lambda p: p[eixo])
                # um terço para o lado, para as duas cotas do recinto não se cruzarem no mesmo texto
                folga = V(0, -(y1 - y0) / 6, 0) if eixo == 0 else V(-(x1 - x0) / 6, 0, 0)
                saida.append((V(a[0], a[1], z), V(b[0], b[1], z), folga, "xy"[eixo]))
    return saida


def vertical(cena, direita, frente, modo, afastamento=0.8, plano=None):
    """Cotas em Z de uma elevação (ou de um corte, com ``plano`` = ponto dele), vista na direção ``frente``."""
    direita, frente = V(direita.x(), direita.y(), 0).normalized(), V(frente.x(), frente.y(), 0).normalized()
    grupos = [(g, d, _limites(g)) for g, d in E.todos(cena) if not g.hidden]
    if not grupos:
        raise ValueError("não há elementos para cotar")
    quinas = [V(x, y, 0) for _g, _d, (lo, hi) in grupos for x in (lo[0], hi[0]) for y in (lo[1], hi[1])]
    esquerda = min(V.dotProduct(q, direita) for q in quinas)
    prof = V.dotProduct(plano, frente) - 0.02 if plano is not None else min(V.dotProduct(q, frente) for q in quinas) - 0.05

    def ponto(u, z):
        return direita * u + frente * prof + V(0, 0, z)

    def cadeia(u, cotas_z, desvio):
        return [(ponto(u, a), ponto(u, b), direita * desvio, "z") for a, b in zip(cotas_z, cotas_z[1:])]

    pavimentos = E.projeto(cena)["pavimentos"]
    saida = []
    if modo in ("externas", "ambas"):
        niveis = [p["cota"] for p in pavimentos]
        niveis += [hi[2] for _g, d, (_lo, hi) in grupos if d["tipo"] in ("parede", "laje", "telhado")]
        niveis += [lo[2] for _g, d, (lo, _hi) in grupos if d["tipo"] == "laje"]
        niveis = _unicos(niveis, 0.05)                 # parede que entra 2 cm na laje não é um nível
        if len(niveis) > 1:
            saida += cadeia(esquerda, niveis, -afastamento)
            if len(niveis) > 2:
                saida += cadeia(esquerda, [niveis[0], niveis[-1]], -afastamento - _PASSO)
    if modo in ("internas", "ambas"):
        feitos = []                                  # (u, base, peitoril, verga): vão repetido não cota de novo
        for g, d, i, a, b in _trechos(cena):
            if abs(V.dotProduct(V(b[0] - a[0], b[1] - a[1], 0).normalized(), direita)) < 0.9:
                continue                             # só as paredes de frente para quem olha
            if plano is not None and V.dotProduct(V(*a, 0), frente) < V.dotProduct(plano, frente):
                continue                             # o corte esconde o que está antes dele
            lo, hi = _limites(g)
            for v, p, q in _vaos(cena, d, i, a, b):
                u = max(V.dotProduct(V(*p, 0), direita), V.dotProduct(V(*q, 0), direita))
                zs = _unicos([lo[2], lo[2] + v["peitoril"], lo[2] + v["peitoril"] + v["altura"], hi[2]])
                if any(abs(u - f[0]) < 0.3 and f[1] == zs for f in feitos):
                    continue
                feitos.append((u, zs))
                saida += cadeia(u, zs, 0.25)
        if plano is not None:                        # pé-direito: do piso à laje de cima (ou ao fim das paredes)
            meio = sum(V.dotProduct(q, direita) for q in quinas) / len(quinas)
            for p in pavimentos:
                piso = p["cota"]
                tetos = [lo[2] for _g, d, (lo, _hi) in grupos if d["tipo"] == "laje" and piso + 1 < lo[2] <= piso + p["altura"] + 0.5]
                tetos += [hi[2] for _g, d, (lo, hi) in grupos if d["tipo"] == "parede" and abs(lo[2] - piso) < 0.3]
                if tetos:
                    saida += cadeia(meio, [piso, min(tetos)], 0.0)
    if not saida:
        raise ValueError("não há alturas para cotar com essa opção")
    return saida
