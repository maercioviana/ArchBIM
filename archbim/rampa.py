# SPDX-License-Identifier: GPL-3.0-or-later
"""Rampa: lances com a inclinação pedida, patamares automáticos e guarda-corpo.

Coordenadas locais: x sobe, y à esquerda, z a partir do pé. O desnível de cada lance segue a tabela da
NBR 9050 (item 6.6): até 5 % → 1,50 m; até 6,25 % → 1,00 m; até 8,33 % → 0,80 m.
"""
from __future__ import annotations

import math

from shapely.geometry import Polygon, box

from . import escadas as ES
from . import geometria as G
from . import guarda as GD

FORMAS = ("reta", "em L", "em U")
CORPOS = ("laje", "maciça")
#: (inclinação máxima em %, desnível máximo por lance em m, máximo de lances ou None)
NBR_9050 = ((5.0, 1.50, None), (6.25, 1.00, None), (8.33, 0.80, 15))
LARGURA_MINIMA = PATAMAR_MINIMO = 1.20

TIPO = ("Rampa", "IfcRamp", (0.74, 0.73, 0.70), {
    "tipo_rampa": "reta", "largura": 1.50, "altura": None, "inclinacao_pct": 8.33, "desnivel_lance": 0.0,
    "patamar_rampa": 1.50, "lado_curva": "esquerda", "guarda_corpo": "ambos", "corpo_rampa": "laje",
    "espessura": 0.12, "vao_central": 0.10, "modelo_guarda": GD.PADRAO, "altura_guarda": 0.92, "elevacao": 0.0})
ESCOLHAS = {"tipo_rampa": FORMAS, "corpo_rampa": CORPOS}


def limite(inclinacao):
    """(desnível máximo do lance, máximo de lances) da NBR 9050, ou None acima de 8,33 %."""
    return next(((h, n) for i, h, n in NBR_9050 if inclinacao <= i + 1e-6), None)


def lances(p):
    """(quantos, desnível de cada um, comprimento em planta de cada um)."""
    G._positivo(altura=p["altura"], largura=p["largura"], inclinação=p["inclinacao_pct"], patamar=p["patamar_rampa"],
                espessura=p["espessura"])
    if p["inclinacao_pct"] > 100 or p["vao_central"] < 0 or p["desnivel_lance"] < 0:
        raise ValueError("rampa: inclinação até 100 %, vão central e desnível do lance sem sinal negativo")
    achado = limite(p["inclinacao_pct"])
    maximo = p["desnivel_lance"] or (achado[0] if achado else NBR_9050[-1][1])
    n = max(math.ceil(p["altura"] / maximo - 1e-6), 1 if p["tipo_rampa"] == "reta" else 2)
    if n > 200:
        raise ValueError("rampa: lances demais; aumente o desnível de cada lance")
    sobe = p["altura"] / n
    return n, sobe, sobe / (p["inclinacao_pct"] / 100)


def avisos(p):
    """O que a rampa não atende da NBR 9050, em frases."""
    saida, (n, sobe, _c) = [], lances(p)
    achado = limite(p["inclinacao_pct"])
    if achado is None:
        saida.append(f"inclinação de {p['inclinacao_pct']:g} % passa dos 8,33 % da NBR 9050")
    else:
        if sobe > achado[0] + 1e-6:
            saida.append(f"cada lance vence {sobe:.2f} m; o máximo para essa inclinação é {achado[0]:.2f} m")
        if achado[1] and n > achado[1]:
            saida.append(f"{n} lances; o máximo para essa inclinação é {achado[1]}")
    if p["largura"] < LARGURA_MINIMA - 1e-6:
        saida.append("largura menor que 1,20 m")
    if n > 1 and p["patamar_rampa"] < PATAMAR_MINIMO - 1e-6:
        saida.append("patamar menor que 1,20 m")
    return [s.replace(".", ",") for s in saida]


def percurso(p):
    """(lances, patamares). Lance: (origem, direção, cota inicial); patamar: (origem, direção, cota, curva)
    com ``curva`` = None, "L" ou "U"."""
    n, sobe, comp = lances(p)
    w, giro = p["largura"], -1 if p["lado_curva"] == "direita" else 1
    virada = math.ceil(n / 2) - 1 if p["tipo_rampa"] != "reta" else None      # o patamar depois deste lance vira
    feitos, patamares = [], []
    o, u = (0.0, 0.0), (1.0, 0.0)
    for i in range(n):
        feitos.append((o, u, i * sobe))
        o = (o[0] + u[0] * comp, o[1] + u[1] * comp)
        if i == n - 1:
            break
        curva = None if i != virada else "L" if p["tipo_rampa"] == "em L" else "U"
        patamares.append((o, u, (i + 1) * sobe, curva))
        fundo = _fundo(p, curva)
        lado = (-u[1] * giro, u[0] * giro)
        if curva is None:
            o = (o[0] + u[0] * fundo, o[1] + u[1] * fundo)
        elif curva == "L":
            s = fundo - w / 2
            o, u = (o[0] + u[0] * s + lado[0] * w / 2, o[1] + u[1] * s + lado[1] * w / 2), lado
        else:
            t = w + p["vao_central"]
            o, u = (o[0] + lado[0] * t, o[1] + lado[1] * t), (-u[0], -u[1])
    return feitos, patamares


def _fundo(p, curva):
    return max(p["largura"], p["patamar_rampa"]) if curva else p["patamar_rampa"]


def _prisma(perfil, o, u, y0, y1):
    """Perfil (s, z) extrudado de ``y0`` a ``y1`` à esquerda da direção ``u``; acima do chão do pé."""
    acima = perfil.intersection(box(-1e4, 0.0, 1e4, 1e4))
    if acima.is_empty or acima.geom_type != "Polygon" or acima.area < 1e-9:
        return []
    anel = [(o[0] + u[0] * s - u[1] * y0, o[1] + u[1] * s + u[0] * y0, z) for s, z in list(acima.exterior.coords)[:-1]]
    return G.extrusao(anel, (-u[1] * (y1 - y0), u[0] * (y1 - y0), 0.0))


def corpo(p):
    """Faces da rampa sem o guarda-corpo, em coordenadas locais."""
    _n, sobe, comp = lances(p)
    w, giro = p["largura"], -1 if p["lado_curva"] == "direita" else 1
    macica = p["corpo_rampa"] == "maciça"
    vertical = p["espessura"] * math.hypot(sobe, comp) / comp          # a espessura é perpendicular ao piso
    feitos, patamares = percurso(p)
    faces = []
    for o, u, h in feitos:
        baixo = [(comp, 0.0), (0.0, 0.0)] if macica else [(comp, h + sobe - vertical), (0.0, h - vertical)]
        topo = [(0.0, h), (comp, h + sobe)]
        faces += _prisma(Polygon(topo + baixo).buffer(0), o, u, -w / 2, w / 2)
    for o, u, h, curva in patamares:
        fundo = _fundo(p, curva)
        y0, y1 = -w / 2, w / 2
        if curva == "U":
            y0, y1 = sorted((-giro * w / 2, giro * (1.5 * w + p["vao_central"])))
        faces += _prisma(box(0.0, 0.0 if macica else h - p["espessura"], fundo, h), o, u, y0, y1)
    return faces


def caminhos(p, recuo):
    """[(pontos locais, lado)] das linhas do guarda-corpo; ``recuo`` = da borda ao eixo da peça."""
    _n, sobe, comp = lances(p)
    w, giro = p["largura"], -1 if p["lado_curva"] == "direita" else 1
    meia = w / 2 - recuo
    feitos, patamares = percurso(p)
    saida = []
    for lado in ES.LADOS_GUARDA.get(p["guarda_corpo"], ()):
        def no(o, u, s, t, z):
            return (o[0] + u[0] * s - u[1] * t, o[1] + u[1] * s + u[0] * t, z)

        pts = []
        for i, (o, u, h) in enumerate(feitos):
            pts += [no(o, u, 0.0, lado * meia, h), no(o, u, comp, lado * meia, h + sobe)]
            if i < len(patamares) and patamares[i][3] and lado != giro:       # por fora, acompanha a quina
                po, pu, ph, curva = patamares[i]
                fim = _fundo(p, curva) - recuo
                pts.append(no(po, pu, fim, lado * meia, ph))
                if curva == "U":
                    pts.append(no(po, pu, fim, giro * (1.5 * w + p["vao_central"] - recuo), ph))
        limpos = pts[:1]
        for q in pts[1:]:
            if math.dist(q, limpos[-1]) > 1e-4:
                limpos.append(q)
        saida.append((limpos, lado))
    return saida


def guardas_no_mundo(p):
    """[(pontos, pisos, lado)] e o modelo, como em ``escadas.guardas_no_mundo``."""
    if not ES.LADOS_GUARDA.get(p.get("guarda_corpo", "nenhum"), ()):
        return [], None
    modelo, mundo = ES._modelo_da_guarda(p), ES._no_mundo(p)
    recuo = modelo["afastamento"] if modelo["uso"] == "corrimão" else modelo["montante"] / 2
    return [([mundo(q) for q in pts], None, lado) for pts, lado in caminhos(p, recuo)], modelo


def pecas(p):
    mundo = ES._no_mundo(p)
    saida = [([[mundo(q) for q in f] for f in corpo(p)], None)]
    trechos, modelo = guardas_no_mundo(p)
    for pts, pisos, lado in trechos:
        saida += GD.pecas(pts, False, modelo, pisos, lado)
    return saida


def resumo(p):
    n, sobe, comp = lances(p)
    extensao = n * comp + sum(_fundo(p, c) for _o, _u, _h, c in percurso(p)[1])
    return (f"{n} lance(s) de {sobe:.2f} m em {comp:.2f} m; {extensao:.2f} m de percurso").replace(".", ",")
