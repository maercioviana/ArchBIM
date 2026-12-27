# SPDX-License-Identifier: GPL-3.0-or-later
"""Escadas paramétricas: reta, com patamar, em L e em U (com patamar ou em leque) e caracol.

Coordenadas locais: origem no pé da escada, x na direção da subida, y para a esquerda.
Com n degraus de altura e, o último piso fica na altura total (o piso de chegada).
"""
from __future__ import annotations

import math

from . import geometria as G
from . import guarda as GD
from . import molduras as M

FORMAS = ("reta", "com patamar", "em L", "em U", "em L com leque", "em U com leque", "caracol")
MATERIAIS = ("concreto armado", "madeira", "aço", "pedra")
CORES = {"concreto armado": (0.74, 0.73, 0.70), "madeira": (0.60, 0.42, 0.24), "aço": (0.46, 0.48, 0.52),
         "pedra": (0.70, 0.66, 0.60)}
#: o que escolher o material traz, para não sair uma escada de aço maciço
PRESETS = {
    "concreto armado": {"degraus": "laje inclinada", "espessura_degrau": 0.05, "apoio": "nenhum",
                        "longarina_largura": 0.06, "longarina_altura": 0.20},
    "madeira": {"degraus": "vazados", "espessura_degrau": 0.04, "apoio": "longarinas laterais",
                "longarina_largura": 0.06, "longarina_altura": 0.20},
    "aço": {"degraus": "vazados", "espessura_degrau": 0.006, "apoio": "longarinas laterais",
            "longarina_largura": 0.008, "longarina_altura": 0.20},
    "pedra": {"degraus": "maciços", "espessura_degrau": 0.05, "apoio": "nenhum",
              "longarina_largura": 0.06, "longarina_altura": 0.20},
}
DENSIDADE_ACO = 7850.0                      # kg/m³
DEGRAUS = ("maciços", "vazados", "laje inclinada", "cascata")
APOIOS = ("nenhum", "longarinas laterais", "viga central")
LADOS_GUARDA = {"nenhum": (), "esquerdo": (1,), "direito": (-1,), "ambos": (1, -1)}


def passos(p):
    """(quantidade de degraus, altura de cada um)."""
    alt = p["altura"]
    maximo = p.get("espelho_max", 0.18)
    G._positivo(altura=alt, espelho_max=maximo)
    n = int(p.get("numero_degraus") or 0) or max(1, math.ceil(alt / maximo - 1e-6))
    if not 1 <= n <= 200:
        raise ValueError("a escada precisa ter de 1 a 200 degraus")
    return n, alt / n


def resumo(p):
    """Texto curto com as medidas que resultam dos parâmetros."""
    n, e = passos(p)
    texto = f"{n} degraus · espelho {e * 100:.1f} cm"
    if p.get("tipo_escada") != "caracol":
        texto += f" · 2e+p = {(2 * e + p['piso']) * 100:.0f} cm"
    else:
        meio = p.get("raio_interno", 0.10) + p["largura"] / 2
        texto += f" · piso no meio {math.radians(p.get('angulo_total', 360.0)) / n * meio * 100:.0f} cm"
    curva = leque(p)
    if curva:
        meio = curva["angulo"] / curva["m"] * (curva["r"] + p["largura"] / 2)
        texto += f" · leque: {curva['m']} degraus, piso no meio {meio * 100:.0f} cm"
    return texto.replace(".", ",")


def _divisao(p):
    """(degraus antes da curva, degraus da curva, degraus depois). O patamar conta como um degrau."""
    tipo = p.get("tipo_escada", "reta")
    n, _e = passos(p)
    if tipo.endswith("leque"):
        m = int(p.get("degraus_leque") or 0) or (3 if tipo.startswith("em L") else 6)
        if not 2 <= m <= 20:
            raise ValueError("o leque precisa ter de 2 a 20 degraus")
    else:
        m = 1
    if n < m + 2:
        raise ValueError(f"essa escada precisa de pelo menos {m + 2} degraus")
    n1 = int(p.get("patamar_apos") or 0) or (n - m + 1) // 2 if m > 1 else int(p.get("patamar_apos") or 0) or n // 2
    n1 = min(max(n1, 1), n - m - 1)
    return n1, m, n - m - n1


def leque(p):
    """Os dados da curva em leque, ou None. Os degraus abrem a partir de ``centro``, de 0 a ``angulo``;
    ``r`` é o raio do vão por dentro e ``fundo``/``meia`` o retângulo por fora."""
    tipo = p.get("tipo_escada", "reta")
    if not tipo.endswith("leque"):
        return None
    n1, m, _n2 = _divisao(p)
    _n, e = passos(p)
    larg, x = p["largura"], n1 * p["piso"]
    s = -1 if p.get("lado_curva") == "direita" else 1
    if tipo.startswith("em L"):                      # shortcut: o piso zera no canto; afastar o centro se pedirem
        centro, r, fundo, meia, angulo = (x, s * larg / 2), 0.0, larg, larg, math.pi / 2
        cantos = [math.pi / 4]
    else:
        poco = p.get("vao_central", 0.10)
        if poco < 0:
            raise ValueError("o vão central não pode ser negativo")
        fundo = p.get("patamar") or larg
        centro, r, meia, angulo = (x, s * (larg + poco) / 2), poco / 2, larg + poco / 2, math.pi
        cantos = [math.atan2(fundo, meia), math.pi - math.atan2(fundo, meia)]
    return {"centro": centro, "r": r, "fundo": fundo, "meia": meia, "angulo": angulo, "cantos": cantos,
            "s": s, "m": m, "n1": n1, "e": e}


def _no_leque(c, ang, raio=None):
    """Ponto no ângulo ``ang``: na borda de fora (sem ``raio``) ou à distância ``raio`` do centro."""
    dx, dy = math.sin(ang), -c["s"] * math.cos(ang)
    if raio is None:
        raio = min(c["fundo"] / dx if dx > 1e-9 else math.inf,
                   c["meia"] / abs(dy) if abs(dy) > 1e-9 else math.inf)
    return (c["centro"][0] + dx * raio, c["centro"][1] + dy * raio)


def _contorno_do_degrau(c, i):
    """Planta do degrau ``i`` do leque."""
    de, ate = c["angulo"] * i / c["m"], c["angulo"] * (i + 1) / c["m"]
    pts = [_no_leque(c, de, c["r"]), _no_leque(c, de)]
    pts += [_no_leque(c, a) for a in c["cantos"] if de + 1e-6 < a < ate - 1e-6]
    pts += [_no_leque(c, ate), _no_leque(c, ate, c["r"])]
    return [q for i, q in enumerate(pts) if math.dist(q, pts[i - 1]) > 1e-4]


def _borda(c, caixa, de, ate):
    """[(ângulo, ponto)] de uma borda do leque: o vão (``caixa`` None) ou o retângulo (fundo, meia)."""
    if caixa is None:
        return [(de, _no_leque(c, de, c["r"])), (ate, _no_leque(c, ate, c["r"]))]
    q = {**c, "fundo": caixa[0], "meia": caixa[1]}
    quina = math.atan2(caixa[0], caixa[1])
    quinas = [quina] if c["angulo"] < 2.0 else [quina, math.pi - quina]
    return [(a, _no_leque(q, a)) for a in (de, *(a for a in quinas if de + 1e-6 < a < ate - 1e-6), ate)]


def _setor(c, i, dentro, fora, topo, espessura):
    """Fatia do degrau ``i``: plana em cima e, por baixo, subindo um espelho junto com o giro."""
    de, ate = c["angulo"] * i / c["m"], c["angulo"] * (i + 1) / c["m"]
    a, b = _borda(c, fora, de, ate), _borda(c, dentro, de, ate)

    def baixo(q):
        return (*q[1], max(topo - espessura - c["e"] * (ate - q[0]) / (ate - de), 0.0))

    def giro(pts):
        return sum(u[0] * v[1] - v[0] * u[1] for u, v in zip(pts, pts[1:] + pts[:1]))

    contorno = a + b[::-1]
    virado = giro([q for _, q in contorno]) < 0
    if virado:
        contorno = contorno[::-1]
    cima = [(*q, topo) for n, (_, q) in enumerate(contorno) if math.dist(q, contorno[n - 1][1]) > 1e-4]
    faces = [cima]
    for u, v in zip(contorno, contorno[1:] + contorno[:1]):
        if math.dist(u[1], v[1]) > 1e-4:
            faces.append([baixo(u), baixo(v), (*v[1], topo), (*u[1], topo)])
    # o fundo é torcido: vai em triângulos; na largura toda, em volta do meio, para as bordas
    # de um degrau coincidirem com as do vizinho mesmo onde o leque se fecha
    if dentro is None:
        meio = (sum(q[0] for _, q in contorno) / len(contorno), sum(q[1] for _, q in contorno) / len(contorno),
                max(topo - espessura - c["e"] / 2, 0.0))
        return faces + [[baixo(v), baixo(u), meio] for u, v in zip(contorno, contorno[1:] + contorno[:1])]
    m, n = 0, 0
    while m < len(a) - 1 or n < len(b) - 1:
        if n == len(b) - 1 or (m < len(a) - 1 and a[m + 1][0] <= b[n + 1][0]):
            tri, m = [a[m], a[m + 1], b[n]], m + 1
        else:
            tri, n = [a[m], b[n + 1], b[n]], n + 1
        pts = [baixo(q) for q in tri]
        faces.append(pts if virado else pts[::-1])
    return faces


def _apoios_do_leque(p, c, i, topo, t):
    """As longarinas ou a viga central continuam por dentro da curva."""
    apoio = p.get("apoio", "nenhum")
    if apoio == "nenhum":
        return []
    lw, lh = p.get("longarina_largura", 0.06), p.get("longarina_altura", 0.20)
    fundo, meia, r, meio = c["fundo"], c["meia"], c["r"], p["largura"] / 2
    if apoio == "longarinas laterais":
        pares = (((fundo - lw, meia - lw), (fundo, meia)), (None if r else (0.0, 0.0), (r + lw, r + lw)))
    else:
        pares = (((fundo - meio - lw / 2, meia - meio - lw / 2), (fundo - meio + lw / 2, meia - meio + lw / 2)),)
    return [f for dentro, fora in pares for f in _setor(c, i, dentro, fora, topo - t, lh)]


def _degraus_do_leque(p, c):
    modo, e = p.get("degraus", "maciços"), c["e"]
    t = p.get("espessura_degrau", 0.05)
    faces = []
    for i in range(c["m"]):
        topo = (c["n1"] + 1 + i) * e
        if modo == "laje inclinada":
            faces += _setor(c, i, None, (c["fundo"], c["meia"]), topo, p.get("espessura_laje", 0.12))
            continue
        base = 0.0 if modo == "maciços" else topo - t
        faces += G.extrusao([(x, y, base) for x, y in _contorno_do_degrau(c, i)], (0.0, 0.0, topo - base))
        if modo == "vazados":
            faces += _apoios_do_leque(p, c, i, topo, t)
        if modo == "cascata":                        # o espelho, na aresta de chegada do degrau
            ang = c["angulo"] * i / c["m"]
            (ax, ay), (bx, by) = _no_leque(c, ang, c["r"]), _no_leque(c, ang)
            ux, uy, _ = G._direcao((ax, ay), (bx, by))
            nx, ny = (-uy * t, ux * t) if c["s"] > 0 else (uy * t, -ux * t)
            z = topo - e - t
            faces += G.extrusao([(ax, ay, z), (bx, by, z), (bx + nx, by + ny, z), (ax + nx, ay + ny, z)],
                                (0.0, 0.0, e))
    return faces


def planta(p):
    """(lances, patamares): lance = (origem, direção, cota de partida, degraus);
    patamar = (x0, y0, x1, y1, cota do piso)."""
    tipo = p.get("tipo_escada", "reta")
    n, e = passos(p)
    larg, piso = p["largura"], p["piso"]
    G._positivo(largura=larg, piso=piso)
    if tipo == "reta":
        return [((0.0, 0.0), (1.0, 0.0), 0.0, n)], []
    n1, m, n2 = _divisao(p)
    h, x = (n1 + m) * e, n1 * piso                 # cota de onde parte o segundo lance
    s = -1 if p.get("lado_curva") == "direita" else 1
    fundo = p.get("patamar") or larg
    G._positivo(patamar=fundo)
    primeiro = ((0.0, 0.0), (1.0, 0.0), 0.0, n1)
    if tipo == "com patamar":
        return ([primeiro, ((x + fundo, 0.0), (1.0, 0.0), h, n2)],
                [(x, -larg / 2, x + fundo, larg / 2, h)])
    if tipo.startswith("em L"):
        return ([primeiro, ((x + larg / 2, s * larg / 2), (0.0, float(s)), h, n2)],
                [] if m > 1 else [(x, -larg / 2, x + larg, larg / 2, h)])
    poco = p.get("vao_central", 0.10)
    if poco < 0:
        raise ValueError("o vão central não pode ser negativo")
    y0, y1 = sorted((-s * larg / 2, s * (larg * 1.5 + poco)))
    return ([primeiro, ((x, s * (larg + poco)), (-1.0, 0.0), h, n2)],
            [] if m > 1 else [(x, y0, x + fundo, y1, h)])


def _serra(h0, k, e, piso, desce, espessura, sai=False, chega=None):
    """Perfil (ao longo, altura) dentado por cima e inclinado por baixo: laje da escada ou longarina recortada.

    ``sai``: o lance parte de um patamar ou leque, e o fundo desce até encontrar o dele.
    ``chega``: espessura do patamar de chegada; o perfil entra um piso por baixo dele.
    """
    d = desce + espessura
    pts = [(0.0, h0 - d if sai else h0)]
    for i in range(k):
        pts += [(i * piso, h0 + (i + 1) * e - desce), ((i + 1) * piso, h0 + (i + 1) * e - desce)]
    fim = k
    if chega is not None:
        fim = k + 1
        pts += [(k * piso, h0 + fim * e - chega), (fim * piso, h0 + fim * e - chega)]
    if sai or d < fim * e - 1e-6:
        pts.append((fim * piso, h0 + fim * e - d))
        if not sai:
            pts.append((d * piso / e, h0))
    else:
        pts.append((fim * piso, h0))
    return [q for n, q in enumerate(pts) if math.dist(q, pts[n - 1]) > 1e-6]


def _lance(p, lance, e, sai=False, chega=None):
    """Faces de um lance, em coordenadas locais. ``sai`` e ``chega`` como em ``_serra``."""
    (ox, oy), (ux, uy), h0, k = lance
    larg, piso, modo = p["largura"], p["piso"], p.get("degraus", "maciços")
    t, bocel = p.get("espessura_degrau", 0.05), p.get("bocel", 0.0)
    G._positivo(espessura_degrau=t)
    if not 0 <= bocel < piso:
        raise ValueError("o bocel precisa ficar entre zero e a medida do piso")

    def prisma(perfil, de=-larg / 2, ate=larg / 2):
        face = [(ox + ux * s - uy * de, oy + uy * s + ux * de, h) for s, h in perfil]
        return G.extrusao(face, (-uy * (ate - de), ux * (ate - de), 0.0))

    def bloco(s0, s1, h_de, h_ate):
        return prisma([(s0, h_de), (s1, h_de), (s1, h_ate), (s0, h_ate)])

    faces = []
    if modo in ("vazados", "cascata"):
        if modo == "cascata" and t >= e - 1e-6:
            raise ValueError("a chapa da cascata precisa ser mais fina que o espelho")
        for i in range(k):
            topo = h0 + (i + 1) * e
            alem = t if modo == "cascata" and i < k - 1 else 0.0
            faces += bloco(i * piso - bocel, (i + 1) * piso + alem, topo - t, topo)
            if modo == "cascata":
                faces += bloco(i * piso, i * piso + t, h0 + i * e - (t if sai and not i else 0.0), topo - t)
        if modo == "cascata" and chega is not None:        # o espelho que sobe para o patamar
            faces += bloco(k * piso, k * piso + t, h0 + k * e - t, h0 + (k + 1) * e - chega)
        apoio = p.get("apoio", "nenhum")
        if apoio != "nenhum" and modo == "vazados":
            lw, lh = p.get("longarina_largura", 0.06), p.get("longarina_altura", 0.20)
            G._positivo(longarina_largura=lw, longarina_altura=lh)
            perfil = _serra(h0, k, e, piso, min(t, e - 0.01), lh, sai, chega)
            for de, ate in (((-larg / 2, -larg / 2 + lw), (larg / 2 - lw, larg / 2))
                            if apoio == "longarinas laterais" else ((-lw / 2, lw / 2),)):
                faces += prisma(perfil, de, ate)
        return faces
    if modo == "laje inclinada":
        laje = p.get("espessura_laje", 0.12)
        G._positivo(espessura_laje=laje)
        faces += prisma(_serra(h0, k, e, piso, 0.0, laje, sai, chega))
    else:                                            # maciços: cheio até o piso de baixo
        perfil = [(0.0, 0.0), (k * piso, 0.0)]
        for i in range(k, 0, -1):
            perfil += [(i * piso, h0 + i * e), ((i - 1) * piso, h0 + i * e)]
        faces += prisma(perfil)
    if bocel:
        for i in range(k):
            topo = h0 + (i + 1) * e
            faces += bloco(i * piso - bocel, i * piso, topo - min(t, e), topo)
    return faces


def _espessura_do_patamar(p):
    if p.get("degraus") == "laje inclinada":
        return p.get("espessura_laje", 0.12)
    return p.get("espessura_degrau", 0.05)


def _apoios_do_patamar(p, patamar):
    """Sob o patamar: quadro ligando as longarinas, ou a viga central fazendo a volta."""
    apoio = p.get("apoio", "nenhum")
    if p.get("degraus") != "vazados" or apoio == "nenhum":
        return []
    x0, y0, x1, y1, h = patamar
    lw, lh, larg = p.get("longarina_largura", 0.06), p.get("longarina_altura", 0.20), p["largura"]
    z1 = h - _espessura_do_patamar(p)
    z0 = z1 - lh
    entra = min(p["piso"], x1 - x0)                   # até onde o 1º lance entra por baixo

    def viga(ax, ay, bx, by):
        (ax, bx), (ay, by) = sorted((ax, bx)), sorted((ay, by))
        return G.caixa(ax, ay, z0, bx, by, z1) if bx - ax > 1e-4 and by - ay > 1e-4 else []

    if apoio == "viga central":
        tipo = p.get("tipo_escada")
        if tipo == "com patamar":
            return viga(x0 + entra, -lw / 2, x1, lw / 2)
        s = -1 if p.get("lado_curva") == "direita" else 1
        cx = x0 + (x1 - x0) / 2
        faces = viga(x0 + entra, -lw / 2, cx + lw / 2, lw / 2)
        if tipo == "em L":
            return faces + viga(cx - lw / 2, s * lw / 2, cx + lw / 2, s * larg / 2)
        y2 = s * (larg + p.get("vao_central", 0.10))
        return (faces + viga(cx - lw / 2, s * lw / 2, cx + lw / 2, y2 - s * lw / 2)
                + viga(x0, y2 - s * lw / 2, cx + lw / 2, y2 + s * lw / 2))
    ocupado = [(-larg / 2, -larg / 2 + lw), (larg / 2 - lw, larg / 2)]    # as longarinas que chegam
    faces, y = [], y0
    for a, b in ocupado:                              # a viga da frente passa entre elas
        faces += viga(x0, y, x0 + lw, a)
        y = max(y, b)
    faces += viga(x0, y, x0 + lw, y1)
    for a, b in ((y0, y0 + lw), (y1 - lw, y1)):
        chega = any(abs(a - u) < 1e-6 for u, _ in ocupado)
        faces += viga(x0 + (entra if chega else lw), a, x1, b)
    return faces + viga(x1 - lw, y0 + lw, x1, y1 - lw)


def _patamar(p, patamar, e):
    x0, y0, x1, y1, h = patamar
    modo = p.get("degraus", "maciços")
    if modo == "maciços":
        return G.caixa(x0, y0, 0.0, x1, y1, h)
    return G.caixa(x0, y0, h - _espessura_do_patamar(p), x1, y1, h) + _apoios_do_patamar(p, patamar)


def _raios(p):
    r = p.get("raio_interno", 0.10)
    G._positivo(raio_interno=r, largura=p["largura"], angulo_total=p.get("angulo_total", 360.0))
    s = -1 if p.get("lado_curva") == "direita" else 1
    n, e = passos(p)
    return r, r + p["largura"], s * math.radians(p.get("angulo_total", 360.0)) / n, n, e


def _caracol(p):
    r, fora, passo, n, e = _raios(p)
    if abs(passo) > math.radians(60):
        raise ValueError("poucos degraus para esse giro")
    t = e if p.get("degraus", "maciços") == "maciços" else p.get("espessura_degrau", 0.05)

    def em(raio, ang, z):
        return (raio * math.cos(ang), raio * math.sin(ang), z)

    faces = []
    for i in range(n):
        a, b = i * passo, (i + 1) * passo
        z = (i + 1) * e - t
        contorno = [em(r, a, z), em(fora, a, z), em(fora, (a + b) / 2, z), em(fora, b, z), em(r, b, z)]
        faces += G.extrusao(contorno, (0.0, 0.0, t))
    pilar = [em(r, 2 * math.pi * i / 16, 0.0) for i in range(16)]
    return faces + G.extrusao(pilar, (0.0, 0.0, p["altura"]))


def _degrau_em(h0, k, e, piso, de, ate):
    """Função fração -> cota do degrau sob o ponto, para o trecho de ``de`` a ``ate`` de um lance."""
    def cota(f):
        s = de + (ate - de) * f
        return h0 + min(int(s / piso + 1e-6) + 1, k) * e

    return cota


def _no_degrau_do_leque(c, a, b):
    """Função fração -> cota do degrau do leque sob o ponto entre ``a`` e ``b``."""
    def cota(f):
        x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
        ang = math.atan2(x - c["centro"][0], -c["s"] * (y - c["centro"][1]))
        i = min(max(int(ang / (c["angulo"] / c["m"]) + 1e-6), 0), c["m"])
        return (c["n1"] + 1 + i) * c["e"]

    return cota


def _por_dentro(lances, no, piso, e, recuo, leque_):
    """Um traçado só pelo lado de dentro da curva: (pontos, pisos).

    No patamar a subida se espalha de um piso antes a um piso depois. No leque o desnível é grande
    demais para isso: sobe em pé no canto, como no pilar de uma escada de verdade.
    """
    primeiro, segundo = lances
    (_o, _u, h0, k), (_o2, _u2, h1, k2) = primeiro, segundo

    def na_linha(lance, s):
        return no(lance, s, lance[2] + e + s * e / piso)

    canto1 = no(primeiro, k * piso + recuo, 0.0)[:2]
    canto2 = no(segundo, -recuo, 0.0)[:2]
    cantos = [canto1] + ([canto2] if math.dist(canto1, canto2) > 0.01 else [])
    fim = na_linha(segundo, k2 * piso)
    if leque_:
        de = k * piso + recuo
        baixo, cima = na_linha(primeiro, de)[2], na_linha(segundo, -recuo)[2]
        pts = [na_linha(primeiro, 0.0), (*canto1, baixo), *((*c, cima) for c in cantos), fim]
        pisos = [_degrau_em(h0, k, e, piso, 0.0, de), lambda f: h0 + k * e,
                 *([lambda f: h1] if len(cantos) > 1 else []),
                 _degrau_em(h1, k2, e, piso, -recuo, k2 * piso)]
        return pts, pisos
    de, ate = k * piso + recuo - piso, piso - recuo
    a, b = na_linha(primeiro, de), na_linha(segundo, ate)
    volta = [a[:2], *cantos, b[:2]]
    total = sum(math.dist(u, v) for u, v in zip(volta, volta[1:]))
    meio, feito = [], 0.0
    for u, v in zip(volta, volta[1:-1]):
        feito += math.dist(u, v)
        meio.append((*v, a[2] + (b[2] - a[2]) * feito / total))
    pisos = [_degrau_em(h0, k, e, piso, 0.0, de), lambda f: h0 + k * e if f < 0.5 else h1,
             *[lambda f: h1] * (len(cantos) - 1), lambda f: h1 if f < 0.5 else h1 + e,
             _degrau_em(h1, k2, e, piso, ate, k2 * piso)]
    return [na_linha(primeiro, 0.0), a, *meio, b, fim], pisos


def caminhos(p, recuo):
    """Linhas do guarda-corpo, uma por lado pedido: [(pontos locais, pisos por trecho, lado)].

    ``recuo``: distância da borda da escada até o eixo da peça.
    """
    lados = LADOS_GUARDA.get(p.get("guarda_corpo", "nenhum"), ())
    if not lados:
        return []
    n, e = passos(p)
    if p.get("tipo_escada") == "caracol":
        _r, fora, passo, n, e = _raios(p)
        raio = fora - recuo
        pts = [(raio * math.cos(i * passo), raio * math.sin(i * passo), (i + 1) * e) for i in range(n + 1)]
        pisos = [lambda f, i=i: min(i + 1 + (f > 0.999), n) * e for i in range(n)]
        return [(pts, pisos, -1 if passo > 0 else 1)]        # só por fora; o pilar central fica no meio
    lances, patamares = planta(p)
    piso, meia = p["piso"], p["largura"] / 2 - recuo
    tipo = p.get("tipo_escada", "reta")
    giro = -1 if p.get("lado_curva") == "direita" else 1
    saida = []
    for lado in lados:
        def no(lance, s, z, lado=lado):
            (ox, oy), (ux, uy), _h0, _k = lance
            return (ox + ux * s - uy * lado * meia, oy + uy * s + ux * lado * meia, z)

        primeiro = lances[0]
        _o, _u, h0, k = primeiro
        pts = [no(primeiro, 0.0, h0 + e), no(primeiro, k * piso, h0 + (k + 1) * e)]
        pisos = [_degrau_em(h0, k, e, piso, 0.0, k * piso)]
        curva = leque(p)
        if lado == giro and (curva or tipo in ("em L", "em U")):
            saida.append((*_por_dentro(lances, no, piso, e, recuo, bool(curva)), lado))
            continue
        if curva:
            segundo = lances[1]
            _o, _u, h1, k2 = segundo
            chegada = [no(segundo, 0.0, h1 + e), no(segundo, k2 * piso, h1 + (k2 + 1) * e)]
            subida = _degrau_em(h1, k2, e, piso, 0.0, k2 * piso)
            fora = {**curva, "fundo": curva["fundo"] - recuo, "meia": curva["meia"] - recuo}
            quinas = [_no_leque(fora, a) for a in (
                [math.pi / 4] if tipo.startswith("em L") else
                [math.atan2(fora["fundo"], fora["meia"]), math.pi - math.atan2(fora["fundo"], fora["meia"])])]
            volta = [pts[-1][:2], *quinas, chegada[0][:2]]
            partes = [math.dist(u, v) for u, v in zip(volta, volta[1:])]
            baixo, cima, feito = pts[-1][2], chegada[0][2], 0.0
            for a, b, parte in zip(volta, volta[1:], partes):
                feito += parte
                pts.append((b[0], b[1], baixo + (cima - baixo) * feito / sum(partes)))
                pisos.append(_no_degrau_do_leque(curva, a, b))
            pts.append(chegada[1])
            pisos.append(subida)
        elif len(lances) > 1:
            segundo = lances[1]
            _o, _u, h1, k2 = segundo
            x0, y0, x1, _y1, h = patamares[0]
            meio = []
            if tipo == "em L":
                canto_x = lances[1][0][0] - giro * lado * meia
                meio = [(canto_x, lado * meia, h)]
                inicio = no(segundo, 0.0, h1 + e)
            elif tipo == "em U":
                recuo_x = x1 - x0 - recuo
                y2 = no(segundo, 0.0, h)[1]
                meio = [(x0 + recuo_x, lado * meia, h), (x0 + recuo_x, y2, h)]
                inicio = no(segundo, 0.0, h1 + e)
            else:                                       # reto: a subida começa um piso antes, no patamar
                inicio = no(segundo, -min(piso, x1 - x0 - 0.01), h)
            for q in (*meio, inicio):
                if math.dist(q[:2], pts[-1][:2]) > 0.01:
                    pts.append(q)
                    pisos.append(lambda f, h=h: h)
            s0 = 0.0 if tipo != "com patamar" else -min(piso, x1 - x0 - 0.01)
            pts.append(no(segundo, k2 * piso, h1 + (k2 + 1) * e))
            pisos.append(_degrau_em(h1, k2, e, piso, s0, k2 * piso))
        saida.append((pts, pisos, lado))
    return saida


def _no_mundo(p):
    a, b = p["pontos"]
    ux, uy, _ = G._direcao(a, b)

    def mundo(q):
        return (a[0] + ux * q[0] - uy * q[1], a[1] + uy * q[0] + ux * q[1], p["z"] + p.get("elevacao", 0.0) + q[2])

    return mundo


def _modelo_da_guarda(p):
    modelo = dict(p.get("guarda_dados") or GD.PRONTOS[GD.PADRAO])
    modelo["altura_guarda"] = p.get("altura_guarda", 0.90)
    return GD.validar(modelo)


def guardas_no_mundo(p):
    """[(pontos, pisos, lado)] do guarda-corpo da escada, em coordenadas do projeto, e o modelo."""
    if not LADOS_GUARDA.get(p.get("guarda_corpo", "nenhum"), ()):
        return [], None
    modelo, mundo = _modelo_da_guarda(p), _no_mundo(p)
    recuo = modelo["afastamento"] if modelo["uso"] == "corrimão" else modelo["montante"] / 2
    return ([(
        [mundo(q) for q in pts], [None if c is None else (lambda f, c=c: p["z"] + p.get("elevacao", 0.0) + c(f)) for c in pisos], lado)
        for pts, pisos, lado in caminhos(p, recuo)], modelo)


def _estrutura(p):
    """Faces da escada sem o guarda-corpo, em coordenadas locais."""
    if p.get("tipo_escada") == "caracol":
        return _caracol(p)
    _n, e = passos(p)
    lances, patamares = planta(p)
    chega = _espessura_do_patamar(p) if patamares else None
    faces = [f for i, lance in enumerate(lances)
             for f in _lance(p, lance, e, sai=i > 0, chega=None if i else chega)]
    faces += [f for patamar in patamares for f in _patamar(p, patamar, e)]
    curva = leque(p)
    return faces + (_degraus_do_leque(p, curva) if curva else [])


MOSTRAR = ("completa", "só a estrutura", "só o acabamento")


def _separada(p):
    """(faces da estrutura, faces do acabamento dos pisos): o acabamento ocupa a espessura dele no alto de cada piso."""
    faces, t = _estrutura(p), p.get("acabamento_piso", 0.0)
    if not t:
        return faces, []
    _n, e = passos(p)
    if not 0 < t < e:
        raise ValueError("o acabamento do piso precisa ser mais fino que o espelho")
    pilar = p.get("raio_interno", 0.10) + 1e-6 if p.get("tipo_escada") == "caracol" else 0.0
    placas = []
    for f in faces:
        z = f[0][2]
        plana = z > t and all(abs(q[2] - z) < 1e-6 for q in f)
        if not plana or M._area([q[:2] for q in f]) <= 1e-6 or pilar and all(math.hypot(*q[:2]) <= pilar for q in f):
            continue                                        # só o que se pisa: virado para cima, fora o topo do pilar
        baixo = [(q[0], q[1], z - t) for q in f]
        placas += [list(f), baixo[::-1]] + [[baixo[i - 1], baixo[i], f[i], f[i - 1]] for i in range(len(f))]
    # a estrutura desce a espessura do acabamento sem entrar no chão
    return [[(q[0], q[1], max(q[2] - t, min(q[2], 0.0))) for q in f] for f in faces], placas


def quantitativo(p):
    """(degraus, volume do material em m³, área de pisos e patamares em m²)."""
    n, _e = passos(p)
    volume = M._volume(_separada(p)[0])
    if p.get("tipo_escada") == "caracol":
        r, fora, passo, n, _e = _raios(p)
        area = n * abs(passo) / 2 * (fora ** 2 - r ** 2)
        if p.get("material") == "aço" and r > 0.008:
            # shortcut: o pilar de aço conta como tubo de 8 mm; virar parâmetro se precisar de outra parede
            volume -= 8 * math.sin(math.pi / 8) * (r - 0.008) ** 2 * p["altura"]
        return n, volume, area
    lances, patamares = planta(p)
    area = sum(k * p["largura"] * p["piso"] for _o, _u, _h, k in lances)
    area += sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1, _h in patamares)
    curva = leque(p)
    if curva:
        area += sum(abs(M._area(_contorno_do_degrau(curva, i))) for i in range(curva["m"]))
    return n, volume, area


def pecas(p):
    """[(faces, cor)] da escada e do guarda-corpo dela."""
    mundo = _no_mundo(p)
    faces, placas = _separada(p)
    ver = p.get("mostrar_escada", "completa")
    if ver == "só o acabamento" and not placas:
        raise ValueError("esta escada não tem acabamento; informe a espessura do acabamento do piso")
    saida = [([[mundo(q) for q in f] for f in faces], None)] if ver != "só o acabamento" else []
    if placas and ver != "só a estrutura":
        saida.append(([[mundo(q) for q in f] for f in placas], (0.86, 0.84, 0.80, 1.0)))
    if ver != "completa":
        return saida
    trechos, modelo = guardas_no_mundo(p)
    for pts, pisos, lado in trechos:
        saida += GD.pecas(pts, False, modelo, pisos, lado)
    return saida
