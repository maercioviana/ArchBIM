# SPDX-License-Identifier: GPL-3.0-or-later
"""Método geométrico das paredes: as contas da parede curva (traçado em arco, dividido em facetas).

A parede curva guarda só os pontos do traçado, como as outras (``forma_planta`` = "curva"): o arco sai deles.
"""
from __future__ import annotations

import math

VOLTA = 2 * math.pi
#: maior giro de uma faceta e maior afastamento entre a faceta e o arco (m)
PASSO, FLECHA = math.radians(10), 0.01
RETA, CURVA, POLIGONAL = "reta", "curva", "poligonal"


def forma(d):
    """"reta" (um ou mais trechos retos), "curva" ou "poligonal" (o traçado é o contorno em planta)."""
    return d.get("forma_planta") or RETA


def _passo(raio):
    return min(PASSO, 2 * math.acos(max(0.0, 1 - FLECHA / max(raio, 2 * FLECHA))))


def por_centro(centro, inicio, giro):
    """(cx, cy, raio, ângulo do início, giro com sinal) do arco que começa em ``inicio``."""
    raio = math.dist(centro, inicio)
    if raio < 0.05:
        raise ValueError("o raio precisa ter ao menos 5 cm")
    if abs(giro) < 1e-3:
        raise ValueError("o arco precisa de um ângulo")
    return (centro[0], centro[1], raio, math.atan2(inicio[1] - centro[1], inicio[0] - centro[0]),
            max(-VOLTA, min(VOLTA, giro)))


def por_tres_pontos(a, meio, b):
    """O arco de ``a`` até ``b`` passando por ``meio``."""
    bx, by, cx, cy = meio[0] - a[0], meio[1] - a[1], b[0] - a[0], b[1] - a[1]
    d = 2 * (bx * cy - by * cx)
    if abs(d) < 1e-4 * max(math.hypot(cx, cy), 1e-6) ** 2:
        raise ValueError("os três pontos estão na mesma reta")
    b2, c2 = bx * bx + by * by, cx * cx + cy * cy
    centro = (a[0] + (cy * b2 - by * c2) / d, a[1] + (bx * c2 - cx * b2) / d)
    a0, am, a1 = (math.atan2(p[1] - centro[1], p[0] - centro[0]) for p in (a, meio, b))
    giro = (a1 - a0) % VOLTA
    if (am - a0) % VOLTA > giro:
        giro -= VOLTA
    return por_centro(centro, a, giro)


def por_tangente(a, direcao, b):
    """O arco de ``a`` até ``b`` que sai de ``a`` na direção do ponto ``direcao``."""
    tx, ty = direcao[0] - a[0], direcao[1] - a[1]
    comp = math.hypot(tx, ty)
    if comp < 1e-3:
        raise ValueError("a direção da tangente precisa de um segundo ponto")
    nx, ny = -ty / comp, tx / comp
    vx, vy = b[0] - a[0], b[1] - a[1]
    lado = vx * nx + vy * ny
    if abs(lado) < 1e-3 * max(math.hypot(vx, vy), 1e-6):
        raise ValueError("o fim está na reta da tangente: não há curva")
    r = (vx * vx + vy * vy) / (2 * lado)                    # negativo: o centro fica à direita
    centro = (a[0] + nx * r, a[1] + ny * r)
    a0, a1 = (math.atan2(p[1] - centro[1], p[0] - centro[0]) for p in (a, b))
    return por_centro(centro, a, (a1 - a0) % VOLTA if r > 0 else -((a0 - a1) % VOLTA))


def do_tracado(pontos, fechada=False):
    """O arco de um traçado que já foi dividido em facetas."""
    pts = [p[:2] for p in pontos]
    if len(pts) < 3:
        raise ValueError("a parede curva precisa de três pontos")
    if not fechada:
        return por_tres_pontos(pts[0], pts[len(pts) // 2], pts[-1])
    cx, cy, raio, a0, giro = por_tres_pontos(pts[0], pts[len(pts) // 3], pts[2 * len(pts) // 3])
    return cx, cy, raio, a0, math.copysign(VOLTA, giro)


def facetar(arco, livres=()):
    """(pontos, fechada) do arco; cada (de, até) de ``livres``, em radianos desde o início, fica numa faceta só."""
    cx, cy, raio, a0, giro = arco
    total, sinal = abs(giro), math.copysign(1.0, giro)
    fechada = total > VOLTA - 1e-6
    livres = sorted(livres)
    juntos = []
    for de, ate in livres:                                  # janela em cima de porta: a mesma faceta serve às duas
        if juntos and de < juntos[-1][1] + 1e-6:
            juntos[-1] = (juntos[-1][0], max(ate, juntos[-1][1]))
        else:
            juntos.append((de, ate))
    comeco = juntos[0][0] if fechada and juntos else 0.0
    quebras, onde = [comeco], comeco
    for de, ate in [*juntos, (comeco + total, None)]:
        n = max(1, math.ceil((de - onde) / _passo(raio) - 1e-9)) if de - onde > 1e-4 else 0
        quebras += [onde + (de - onde) * (i + 1) / n for i in range(n)]
        if ate is not None:
            quebras.append(ate)
            onde = ate
    if len(quebras) < 3:                                    # arco muito curto: ainda é uma curva
        quebras = [quebras[0], (quebras[0] + quebras[-1]) / 2, quebras[-1]]
    if fechada:
        quebras.pop()
    return [[cx + raio * math.cos(a0 + sinal * q), cy + raio * math.sin(a0 + sinal * q)] for q in quebras], fechada


def tracado(arco):
    """Os dados do traçado de uma parede curva, prontos para o elemento."""
    pontos, fechada = facetar(arco)
    return {"pontos": pontos, "fechada": fechada, "forma_planta": CURVA}


def mudar_arco(d, raio=None, arco_graus=None):
    """Outro raio (o centro não sai do lugar) ou outro ângulo (o início não sai do lugar)."""
    cx, cy, r, a0, giro = do_tracado(d["pontos"], d.get("fechada"))
    if raio is not None:
        if raio < 0.05:
            raise ValueError("o raio precisa ter ao menos 5 cm")
        r = raio
    if arco_graus is not None:
        if not 1 <= arco_graus <= 360:
            raise ValueError("o ângulo do arco fica entre 1 e 360 graus")
        giro = math.copysign(math.radians(arco_graus), giro)
    d["pontos"], d["fechada"] = facetar((cx, cy, r, a0, giro))


def abrir_espaco(d, eixo, vaos, antes=None):
    """Refaz as facetas da parede curva ``d`` para cada porta ou janela de ``vaos`` caber numa faceta plana.

    ``eixo(d)`` dá os pontos do eixo da parede; ``segmento`` e ``posicao`` dos vãos, lidos no traçado de ``antes``
    (ou no de ``d``), passam a valer no traçado novo.
    """
    arco = cx, cy, raio, a0, giro = do_tracado(d["pontos"], d.get("fechada"))
    total, sinal = abs(giro), math.copysign(1.0, giro)
    antes = antes or d
    pts = eixo(antes)
    ax, ay, _r, a_ini, _g = do_tracado(antes["pontos"], antes.get("fechada"))
    # raio do eixo: a linha de referência pode estar numa das faces
    r = max(math.dist((cx, cy), p[:2]) for p in eixo(d))
    lugares, livres = [], []
    for v in vaos:
        a, b = pts[v["segmento"] % len(pts)], pts[(v["segmento"] + 1) % len(pts)]
        k = v["posicao"] / math.dist(a[:2], b[:2])
        x, y = a[0] + (b[0] - a[0]) * k - ax, a[1] + (b[1] - a[1]) * k - ay
        onde = (sinal * (math.atan2(y, x) - a_ini)) % VOLTA
        if total < VOLTA - 1e-6 and onde > total:           # um pouco antes do início ou depois do fim
            onde = 0.0 if VOLTA - onde < onde - total else total
        folga = 0.02 + d["espessura"] / 2 * math.tan((v["largura"] / 2 / r + PASSO) / 2)
        meia = (v["largura"] / 2 + folga) / r
        if meia > 0.95 or 2 * math.asin(meia) > total - 0.02:
            raise ValueError(f"{v['tipo']} de {v['largura']:.2f} m não cabe nesta curva")
        meia = math.asin(meia)
        if total < VOLTA - 1e-6:
            onde = min(max(onde, meia), total - meia)
        lugares.append(onde)
        livres.append((onde - meia, onde + meia))
    d["pontos"], d["fechada"] = facetar(arco, livres)
    novo = eixo(d)
    n = len(novo) - (0 if d["fechada"] else 1)
    for v, onde in zip(vaos, lugares):
        ang = a0 + sinal * onde
        ux, uy = math.cos(ang), math.sin(ang)
        for i in range(n):                                  # a faceta que o raio do vão atravessa
            a, b = novo[i], novo[(i + 1) % len(novo)]
            sa, sb = (ux * (p[1] - cy) - uy * (p[0] - cx) for p in (a, b))
            if sa * sb <= 0 and sa != sb and ux * (a[0] + b[0] - 2 * cx) + uy * (a[1] + b[1] - 2 * cy) > 0:
                v["segmento"], v["posicao"] = i, math.dist(a[:2], b[:2]) * sa / (sa - sb)
                break
