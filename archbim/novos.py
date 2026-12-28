# SPDX-License-Identifier: GPL-3.0-or-later
"""Parede cortina, membrana, malha (terreno) e morph: elementos de forma livre.

Cada função ``pecas_*`` devolve [(faces, cor)] em coordenadas do projeto, como as de ``geometria``.
"""
from __future__ import annotations

import math

from core.triangulate import earcut

from . import acabamentos as AC
from . import geometria as G
from . import luminaria as LU
from . import anotacao_desenho as AD
from . import rampa as RP
from . import revolver as RV
from . import terreno as TE
from . import trelica as TR

TIPOS = {
    "cortina": ("Parede cortina", "IfcCurtainWall", (0.55, 0.75, 0.88), {
        "altura": None, "elevacao": 0.0, "painel_largura": 1.50, "travessa_espacamento": 1.20,
        "montante_largura": 0.05, "montante_profundidade": 0.10, "travessa_altura": 0.05,
        "vidro_espessura": 0.012, "fechada": False}),
    # cria duas janelas, uma em cada parede do canto; os parâmetros são os da janela
    "janela_canto": ("Janela de canto", "IfcWindow", (0.92, 0.92, 0.92), {
        "largura": 1.20, "largura_b": 1.20, "altura": 1.00, "peitoril": 1.10, "folhas": 2,
        "esquadria": "de correr", "sentido": "esquerda", "graus": 0.0, "batente": 0.04, "travessas": 0,
        "guarnicao": 0.0, "pingadeira": 0.0}),
    "membrana": ("Membrana", "IfcBuildingElementProxy", (0.80, 0.86, 0.90), {
        "curvatura": "plana", "espessura": 0.03, "inclinacao": 0.0, "direcao": 0.0, "flecha": 1.0,
        "elevacao": 0.0}),
    "malha": ("Malha (terreno)", "IfcGeographicElement", (0.55, 0.62, 0.40), {
        "modo": "sólido", "fundo": 1.0, "camadas": "", "cota_ponto": 0.0, "cotas_texto": "", "elevacao": 0.0,
        "curvas": 0.0, "platos": [], "area_m2": 0.0, "corte_m3": 0.0, "aterro_m3": 0.0}),
    "morph": ("Morph", "IfcBuildingElementProxy", (0.80, 0.78, 0.72), {
        "altura": 1.0, "escala_topo": 1.0, "giro_topo": 0.0, "elevacao": 0.0}),
}
TIPOS.update({
    "massa": ("Massa", "IfcBuildingElementProxy", (0.62, 0.78, 0.90), {
        "altura": 9.0, "andares": 3, "escala_topo": 1.0, "giro_topo": 0.0, "elevacao": 0.0, "area_m2": 0.0}),
    # componente do terreno: faixa de outro material que acompanha o relevo da malha sob ela
    "subregiao": ("Subregião do terreno", "IfcGeographicElement", (0.34, 0.52, 0.24), {
        "camada": "grama", "espessura": 0.03, "passo": 1.0, "elevacao": 0.0}),
    "divisa": ("Linha de divisa", "IfcAnnotation", (0.85, 0.10, 0.10), {
        "largura": 0.15, "recuo": 0.0, "fechada": True, "elevacao": 0.0, "area_m2": 0.0, "perimetro_m": 0.0}),
})
TIPOS["estacionamento"] = ("Linhas de estacionamento", "IfcAnnotation", (0.95, 0.95, 0.95), {
    "largura_vaga": 2.5, "comprimento_vaga": 5.0, "angulo_vaga": 90.0, "quantidade": 0, "pcd": 0,
    "largura_pcd": 3.6, "largura_linha": 0.10, "elevacao": 0.0})
TIPOS["trelica"] = TR.TIPO
TIPOS["rampa"] = RP.TIPO
TIPOS["revolucao"] = RV.TIPO
TIPOS["luminaria"] = LU.TIPO
TIPOS["anotacao"] = AD.TIPO
# zona/room: o volume do recinto, com número, nome e acabamentos para as listas
TIPOS["ambiente"] = ("Ambiente", "IfcSpace", (0.55, 0.80, 0.55), {
    "nome": "Ambiente", "numero": "", "altura": None, "piso": "", "acab_parede": "", "forro": "", "elevacao": 0.0,
    "area_m2": 0.0, "perimetro_m": 0.0})
ESCOLHAS = {"curvatura": ("plana", "abóbada", "cúpula"), "modo": ("sólido", "superfície"), **TR.ESCOLHAS, **RP.ESCOLHAS, **LU.ESCOLHAS, **AD.ESCOLHAS, **RV.ESCOLHAS}
#: cor de cada camada do terreno, pela primeira palavra do nome
CORES_CAMADA = {"asfalto": (0.22, 0.22, 0.24, 1.0), "concreto": (0.68, 0.68, 0.66, 1.0),
                "água": (0.30, 0.52, 0.72, 1.0), "solo": (0.36, 0.26, 0.17, 1.0), "terra": (0.36, 0.26, 0.17, 1.0), "aterro": (0.62, 0.50, 0.34, 1.0),
                "areia": (0.82, 0.74, 0.52, 1.0), "argila": (0.64, 0.42, 0.30, 1.0), "rocha": (0.50, 0.50, 0.52, 1.0),
                "grama": (0.34, 0.52, 0.24, 1.0), "brita": (0.66, 0.65, 0.62, 1.0)}
COR_PADRAO = (0.55, 0.45, 0.32, 1.0)
LIMITE_PECAS = 4000


# ---- auxiliares --------------------------------------------------------------
def _area(pts):
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1])) / 2


def _ccw(pts):
    pts = [tuple(p[:2]) for p in pts]
    return pts if _area(pts) >= 0 else pts[::-1]


def _caixa(a, ux, uy, s0, s1, v0, v1, z0, z1):
    """Bloco ao longo do trecho que parte de ``a`` na direção (ux, uy): de s0 a s1 e de v0 a v1 (esquerda +)."""
    nx, ny = -uy, ux
    base = [(a[0] + ux * s + nx * v, a[1] + uy * s + ny * v, z0) for s, v in ((s0, v0), (s1, v0), (s1, v1), (s0, v1))]
    return G.extrusao(base, (0.0, 0.0, z1 - z0))


def _triangulos(pts):
    """Triângulos (anti-horários) do polígono."""
    pts = _ccw(pts)
    saida = []
    for i, j, k in earcut(pts):
        t = [pts[i], pts[j], pts[k]]
        saida.append(tuple(t if _area(t) >= 0 else t[::-1]))
    if not saida:
        raise ValueError("o contorno não forma uma superfície")
    return saida


def _quatro(a, b, c):
    def meio(p, q):
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    ab, bc, ca = meio(a, b), meio(b, c), meio(c, a)
    return [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]


def _refinar(tris, passo):
    """Divide todos os triângulos em quatro até as arestas caberem em ``passo`` (a malha continua sem frestas)."""
    maior = max(math.dist(p, q) for t in tris for p, q in zip(t, t[1:] + t[:1]))
    for _ in range(6):
        if maior <= passo:
            break
        tris = [n for t in tris for n in _quatro(*t)]
        maior /= 2
    if len(tris) > LIMITE_PECAS * 4:
        raise ValueError("a superfície ficou detalhada demais")
    return tris


def _chave(p):
    return (round(p[0], 6), round(p[1], 6))


def _laminado(tris, topo, base):
    """Sólido entre duas superfícies sobre os triângulos (anti-horários): tampa, fundo e as laterais da borda."""
    faces, borda = [], {}
    for a, b, c in tris:
        faces.append([(*p, topo(*p)) for p in (a, b, c)])
        faces.append([(*p, base(*p)) for p in (c, b, a)])
        for p, q in ((a, b), (b, c), (c, a)):
            if (_chave(q), _chave(p)) in borda:
                del borda[(_chave(q), _chave(p))]
            else:
                borda[(_chave(p), _chave(q))] = (p, q)
    for p, q in borda.values():
        faces.append([(*p, base(*p)), (*q, base(*q)), (*q, topo(*q)), (*p, topo(*p))])
    return faces


def _pontos(d, minimo):
    pts = [tuple(float(v) for v in p[:2]) for p in d["pontos"]]
    if len(pts) < minimo:
        raise ValueError(f"são precisos pelo menos {minimo} pontos")
    return pts


# ---- parede cortina -----------------------------------------------------------
def pecas_cortina(d):
    pts = _pontos(d, 3 if d.get("fechada") else 2)
    h, z0 = d["altura"], d["z"] + d.get("elevacao", 0.0)
    painel, esp = d["painel_largura"], d["travessa_espacamento"]
    mw, md, tw, vt = d["montante_largura"], d["montante_profundidade"], d["travessa_altura"], d["vidro_espessura"]
    G._positivo(altura=h, painel_largura=painel, montante_largura=mw, montante_profundidade=md,
                travessa_altura=tw, vidro_espessura=vt)
    if esp < 0:
        raise ValueError("o espaçamento das travessas não pode ser negativo")
    linhas = max(1, math.ceil(h / esp - 1e-6)) if esp else 1
    zs = [z0 + h * k / linhas for k in range(linhas + 1)]
    fechada, n = bool(d.get("fechada")), len(pts)
    quadro, vidro = [], []
    for i in range(n if fechada else n - 1):
        a, b = pts[i], pts[(i + 1) % n]
        ux, uy, comp = G._direcao(a, b)
        m = max(1, math.ceil(comp / painel - 1e-6))
        if m > 500 or len(quadro) > LIMITE_PECAS:
            raise ValueError("divisões demais: aumente a largura do painel")
        for j in range(m + 1 if (not fechada and i == n - 2) else m):    # o montante do canto é um só
            s = comp * j / m
            quadro.append(_caixa(a, ux, uy, s - mw / 2, s + mw / 2, -md / 2, md / 2, z0, z0 + h))
        for j in range(m):
            s0, s1 = comp * j / m + mw / 2, comp * (j + 1) / m - mw / 2
            if s1 - s0 < 0.01:
                continue
            for z in zs:
                quadro.append(_caixa(a, ux, uy, s0, s1, -md / 2, md / 2, max(z - tw / 2, z0), min(z + tw / 2, z0 + h)))
            for za, zb in zip(zs, zs[1:]):
                if zb - za > tw + 0.01:
                    vidro.append(_caixa(a, ux, uy, s0, s1, -vt / 2, vt / 2, za + tw / 2, zb - tw / 2))
    return [([f for c in quadro for f in c], "ferragem"), ([f for c in vidro for f in c], "vidro")]


# ---- membrana ---------------------------------------------------------------
def pecas_membrana(d):
    pts = _pontos(d, 3)
    esp, forma = d["espessura"], d.get("curvatura", "plana")
    G._positivo(espessura=esp)
    z0 = d["z"] + d.get("elevacao", 0.0)
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    phi = math.radians(d.get("direcao", 0.0))
    ca, sa = math.cos(phi), math.sin(phi)
    if forma == "plana":
        inclina = math.tan(math.radians(d.get("inclinacao", 0.0)))
        if abs(inclina) > 50:
            raise ValueError("inclinação demais")
        tris, topo = _triangulos(pts), lambda x, y: z0 + inclina * ((x - pts[0][0]) * ca + (y - pts[0][1]) * sa)
    else:
        flecha = d.get("flecha", 1.0)
        G._positivo(flecha=flecha)
        dist = (lambda x, y: -(x - cx) * sa + (y - cy) * ca) if forma == "abóbada" \
            else (lambda x, y: math.hypot(x - cx, y - cy))
        raio = max(abs(dist(*p)) for p in pts)
        if raio < 1e-3:
            raise ValueError("o contorno é estreito demais para curvar")
        rho = (raio ** 2 + flecha ** 2) / (2 * flecha)
        tris = _refinar(_triangulos(pts), raio / 8)
        topo = lambda x, y: z0 + math.sqrt(max(rho ** 2 - dist(x, y) ** 2, 0.0)) - (rho - flecha)   # noqa: E731
    return [(_laminado(tris, topo, lambda x, y: topo(x, y) - esp), None)]


# ---- malha / terreno ----------------------------------------------------------
def camadas_do_terreno(texto):
    """[(nome, espessura)] de «solo 0.3; aterro 1.2; rocha»; sem número (ou 0), a camada vai até o fundo."""
    saida = []
    for parte in (texto or "").split(";"):
        parte = parte.strip()
        if not parte:
            continue
        nome, _, numero = parte.rpartition(" ")
        try:
            esp = float(numero.replace(",", "."))
        except ValueError:
            nome, esp = parte, 0.0
        if esp < 0 or not math.isfinite(esp):
            raise ValueError(f"espessura inválida na camada «{parte}»")
        saida.append((nome.strip() or "terreno", esp))
    if any(e == 0 for _n, e in saida[:-1]):
        raise ValueError("só a última camada pode ficar sem espessura (ela vai até o fundo)")
    return saida


def preparar_malha(d, pedidos=()):
    """«cotas_texto» edita a altura de cada ponto; o texto sempre reflete as cotas gravadas."""
    if "cotas_texto" in pedidos:
        try:
            d["cotas"] = [float(v.replace(",", ".")) for v in d["cotas_texto"].split(";") if v.strip()]
        except ValueError:
            raise ValueError("as cotas são números separados por ponto e vírgula") from None
    d["cotas_texto"] = "; ".join(f"{c:g}" for c in G.cotas(d))
    natural = _relevo_natural(d)
    d["area_m2"] = round(TE.area(natural), 2)
    d["corte_m3"], d["aterro_m3"] = (round(v, 2) for v in (TE.volumes(natural, relevo_de(d)) if d.get("platos") else (0.0, 0.0)))


def pecas_malha(d):
    from shapely.geometry import MultiPoint
    from shapely.ops import triangulate
    pts = _pontos(d, 3)
    if len({_chave(p) for p in pts}) != len(pts):
        raise ValueError("há pontos repetidos")
    rel = relevo_de(d)
    pts = [tuple(p) for p in rel["pontos"]]
    altura = {_chave(p): a for p, a in zip(pts, rel["alturas"])}
    tris = []
    for t in triangulate(MultiPoint(pts)):
        v = [tuple(c) for c in list(t.exterior.coords)[:3]]
        tris.append(tuple(v if _area(v) >= 0 else v[::-1]))
    if not tris:
        raise ValueError("os pontos estão em linha reta")

    def topo(x, y):
        return altura[_chave((x, y))]

    if d.get("modo") == "superfície":
        return [(_laminado(tris, topo, lambda x, y: topo(x, y) - 0.01), COR_PADRAO)]
    fundo = d["fundo"]
    G._positivo(fundo=fundo)
    plano = min(altura.values()) - fundo
    camadas = camadas_do_terreno(d.get("camadas")) or [("terreno", 0.0)]
    if sum(e for _n, e in camadas) >= fundo:
        raise ValueError("as camadas passam do fundo: aumente o fundo")
    saida, acima = [], 0.0
    for nome, esp in camadas:
        abaixo = acima + esp
        cima = (lambda x, y, k=acima: topo(x, y) - k)
        baixo = (lambda x, y, k=abaixo: topo(x, y) - k) if esp else (lambda x, y: plano)
        cor = CORES_CAMADA.get(nome.split()[0].lower(), COR_PADRAO) if nome.split() else COR_PADRAO
        saida.append((_laminado(tris, cima, baixo), cor))
        acima = abaixo
    return saida


# ---- morph -----------------------------------------------------------------------
def pecas_morph(d):
    pts = _ccw(_pontos(d, 3))
    h, escala = d["altura"], d.get("escala_topo", 1.0)
    G._positivo(altura=h)
    if not (isinstance(escala, (int, float)) and 0 <= escala <= 20):
        raise ValueError("a escala do topo fica entre 0 (pirâmide) e 20")
    z0 = d["z"] + d.get("elevacao", 0.0)
    z1 = z0 + h
    giro = math.radians(d.get("giro_topo", 0.0))
    return [(_tronco(pts, _girado(pts, escala, giro), z0, z1, escala, giro), None)]


def _girado(pts, escala, giro):
    """O contorno ampliado e girado em torno do centro dele."""
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    ca, sa = math.cos(giro), math.sin(giro)
    return [(cx + escala * ((x - cx) * ca - (y - cy) * sa), cy + escala * ((x - cx) * sa + (y - cy) * ca)) for x, y in pts]


def _tronco(pts, topo, z0, z1, escala, giro):
    """Faces do sólido entre dois contornos; ``escala`` 0 = termina em ponta, ``giro`` ≠ 0 = lados em triângulos."""
    cx, cy = topo[0]
    faces = [[(*p, z0) for p in t[::-1]] for t in _triangulos(pts)]
    if escala > 0:
        faces += [[(*p, z1) for p in t] for t in _triangulos(topo)]
    for i, (a, b) in enumerate(zip(pts, pts[1:] + pts[:1])):
        a1, b1 = topo[i], topo[(i + 1) % len(pts)]
        if escala == 0:
            faces.append([(*a, z0), (*b, z0), (cx, cy, z1)])
        elif abs(giro) < 1e-9:
            faces.append([(*a, z0), (*b, z0), (*b1, z1), (*a1, z1)])
        else:
            faces += [[(*a, z0), (*b, z0), (*b1, z1)], [(*a, z0), (*b1, z1), (*a1, z1)]]
    return faces


# ---- massa ---------------------------------------------------------------------
def perfil_da_massa(d, f):
    """O contorno na fração ``f`` (0 a 1) da altura."""
    pts = _ccw(_pontos(d, 3))
    return _girado(pts, 1 + (d.get("escala_topo", 1.0) - 1) * f, math.radians(d.get("giro_topo", 0.0)) * f)


def preparar_massa(_cena, d, _pedidos=()):
    """Área construída: a soma do piso de todos os andares."""
    n = d.get("andares", 1)
    if isinstance(n, int) and 1 <= n <= 200:
        d["area_m2"] = round(sum(abs(_area(perfil_da_massa(d, k / n))) for k in range(n)), 2)


def pecas_massa(d):
    pts = _ccw(_pontos(d, 3))
    h, n = d["altura"], d.get("andares", 1)
    G._positivo(altura=h)
    if not (isinstance(n, int) and 1 <= n <= 200):
        raise ValueError("os andares da massa são um número inteiro entre 1 e 200")
    z0 = d["z"] + d.get("elevacao", 0.0)
    passo = h / n
    tons = ((0.62, 0.78, 0.90, 0.55), (0.52, 0.70, 0.86, 0.55))
    escala, giro = d.get("escala_topo", 1.0), math.radians(d.get("giro_topo", 0.0))
    if not (isinstance(escala, (int, float)) and 0 <= escala <= 20):
        raise ValueError("a escala do topo fica entre 0 (ponta) e 20")
    if escala == 1 and not giro:
        return [(G.extrusao([(x, y, z0 + passo * k) for x, y in pts], (0.0, 0.0, passo)), tons[k % 2]) for k in range(n)]
    perfis = [perfil_da_massa(d, k / n) for k in range(n + 1)]
    return [(_tronco(perfis[k], perfis[k + 1], z0 + passo * k, z0 + passo * (k + 1), escala if k == n - 1 else 1.0, giro), tons[k % 2])
            for k in range(n)]


# ---- subregião do terreno ---------------------------------------------------------
def _terreno_sob(malhas, ponto):
    """Relevo ({pontos, alturas}) da primeira malha cujos triângulos cobrem o ponto; None se nenhuma."""
    for dm in malhas:
        rel = relevo_de(dm)
        if _altura_em(rel, *ponto) is not None:
            return rel
    return None


def relevo_de(dm):
    """A superfície como está agora: o levantamento com os platôs."""
    return TE.com_platos(_relevo_natural(dm), dm.get("platos"))


def _relevo_natural(dm):
    z0 = dm["z"] + dm.get("elevacao", 0.0)
    return {"pontos": [list(p[:2]) for p in dm["pontos"]], "alturas": [z0 + c for c in G.cotas(dm)]}


def _triangulos_do_relevo(rel):
    from shapely.geometry import MultiPoint
    from shapely.ops import triangulate
    pts = [tuple(p) for p in rel["pontos"]]
    alt = {_chave(p): a for p, a in zip(pts, rel["alturas"])}
    saida = []
    for t in triangulate(MultiPoint(pts)):
        v = [tuple(c) for c in list(t.exterior.coords)[:3]]
        saida.append([(*p, alt[_chave(p)]) for p in v])
    return saida


def _altura_em(rel, x, y):
    """Altura do relevo no ponto (interpolação nos triângulos); None fora dele."""
    for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in _triangulos_do_relevo(rel):
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        u = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / den
        v = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / den
        if min(u, v, 1 - u - v) >= -1e-9:
            return u * az + v * bz + (1 - u - v) * cz
    return None


def fixar_relevo(d, malhas):
    """Guarda no elemento uma cópia do relevo sob o 1º ponto (None = sem malha: fica plana)."""
    pts = _pontos(d, 3)
    d["relevo"] = _terreno_sob(malhas, pts[0])


def sobre(dm, subregiao):
    """A subregião está sobre este terreno?"""
    return _terreno_sob([dm], _pontos(subregiao, 3)[0]) is not None


def pecas_subregiao(d):
    pts = _pontos(d, 3)
    esp, passo = d["espessura"], d["passo"]
    G._positivo(espessura=esp, passo=passo)
    rel, plano = d.get("relevo"), d["z"] + d.get("elevacao", 0.0)
    tris = _refinar(_triangulos(pts), passo)
    if rel:
        nos = list({_chave(p): p for t in tris for p in t}.values())        # todos de uma vez: ponto a ponto levava minutos
        zs = TE.alturas(TE.triangulos(rel), [p[0] for p in nos], [p[1] for p in nos])
        if any(z != z for z in zs):
            raise ValueError("a subregião passa dos limites do terreno")
        altura = {_chave(p): float(z) + esp for p, z in zip(nos, zs)}

        def topo(x, y):
            return altura[_chave((x, y))]
    else:
        def topo(x, y):
            return plano + esp
    nome = (d.get("camada") or "").split()
    cor = CORES_CAMADA.get(nome[0].lower() if nome else "", COR_PADRAO)
    return [(_laminado(tris, topo, lambda x, y: topo(x, y) - esp), cor)]


# ---- linha de divisa --------------------------------------------------------------
def preparar_divisa(d):
    """Área e perímetro saem do traçado (valem só quando fechada)."""
    pts = _pontos(d, 2)
    fechada = bool(d.get("fechada")) and len(pts) >= 3
    ciclo = pts + pts[:1] if fechada else pts
    d["perimetro_m"] = round(sum(math.dist(a, b) for a, b in zip(ciclo, ciclo[1:])), 3)
    d["area_m2"] = round(abs(_area(pts)), 3) if fechada else 0.0


def _faixas(pts, fechada, largura, z0):
    faces = []
    n = len(pts)
    for i in range(n if fechada else n - 1):
        a, b = pts[i], pts[(i + 1) % n]
        ux, uy, comp = G._direcao(a, b)
        faces += _caixa(a, ux, uy, -largura / 2, comp + largura / 2, -largura / 2, largura / 2, z0, z0 + 0.03)
    return faces


def pecas_divisa(d):
    from shapely.geometry import Polygon
    pts = _pontos(d, 2)
    larg, recuo = d["largura"], d.get("recuo", 0.0)
    G._positivo(largura=larg)
    fechada = bool(d.get("fechada")) and len(pts) >= 3
    if recuo < 0:
        raise ValueError("o recuo não pode ser negativo")
    z0 = d["z"] + d.get("elevacao", 0.0)
    saida = [(_faixas(pts, fechada, larg, z0), (0.85, 0.10, 0.10, 1.0))]
    if recuo > 0:
        if not fechada:
            raise ValueError("o recuo precisa de uma divisa fechada")
        miolo = Polygon(pts).buffer(-recuo, join_style=2)
        if miolo.is_empty or miolo.geom_type != "Polygon":
            raise ValueError("o recuo é maior que o lote")
        interno = _ccw(list(miolo.exterior.coords)[:-1])
        saida.append((_faixas(interno, True, larg * 0.6, z0), (0.95, 0.55, 0.10, 1.0)))
    return saida


# ---- linhas de estacionamento -------------------------------------------------------
def _fita(a, b, largura, z0):
    ux, uy, comp = G._direcao(a, b)
    return _caixa(a, ux, uy, -largura / 2, comp + largura / 2, -largura / 2, largura / 2, z0, z0 + 0.02)


def vagas(d):
    """[(inicio, largura)] de cada vaga ao longo do eixo (distância desde o 1º ponto)."""
    larg, comp, ang = d["largura_vaga"], d["comprimento_vaga"], d["angulo_vaga"]
    G._positivo(largura_vaga=larg, comprimento_vaga=comp, largura_linha=d["largura_linha"])
    if not (0 <= ang <= 90):
        raise ValueError("o ângulo da vaga fica entre 0° (paralela) e 90° (perpendicular)")
    n, pcd = d["quantidade"], d["pcd"]
    if not (isinstance(n, int) and isinstance(pcd, int) and 0 <= n <= 500 and 0 <= pcd <= 500):
        raise ValueError("quantidade e vagas PCD são números inteiros (0 = cabem no traçado)")
    pts = _pontos(d, 2)
    total = math.dist(pts[0], pts[-1])

    def passo(i):                                    # PCD primeiro; a perpendicular ocupa a própria largura
        base = d["largura_pcd"] if i < pcd else larg
        if ang < 0.5:
            return comp
        return base / math.sin(math.radians(ang))

    saida, s = [], 0.0
    while (len(saida) < n) if n else (s + passo(len(saida)) <= total + 1e-9):
        saida.append((s, passo(len(saida))))
        s += saida[-1][1]
        if len(saida) > 500:
            raise ValueError("vagas demais")
    if not saida:
        raise ValueError("o traçado é curto demais para uma vaga")
    return saida


def pecas_estacionamento(d):
    pts = _pontos(d, 2)
    a, b = pts[0], pts[-1]
    ux, uy, _ = G._direcao(a, b)
    nx, ny = -uy, ux
    lista = vagas(d)
    ang, comp, lw = math.radians(d["angulo_vaga"]), d["comprimento_vaga"], d["largura_linha"]
    z0 = d["z"] + d.get("elevacao", 0.0)
    paralela = d["angulo_vaga"] < 0.5

    def no(s, t):                                    # s ao longo do eixo, t para a esquerda
        return (a[0] + ux * s + nx * t, a[1] + uy * s + ny * t)

    brancas, azuis = [], []
    marcas = [s for s, _w in lista] + [lista[-1][0] + lista[-1][1]]
    for s in marcas:
        if paralela:
            brancas += _fita(no(s, 0), no(s, d["largura_vaga"]), lw, z0)
        else:
            brancas += _fita(no(s, 0), no(s + comp * math.cos(ang), comp * math.sin(ang)), lw, z0)
    fundo = comp * math.sin(ang) if not paralela else d["largura_vaga"]
    brancas += _fita(no(marcas[0] + (0 if paralela else comp * math.cos(ang)), fundo),
                     no(marcas[-1] + (0 if paralela else comp * math.cos(ang)), fundo), lw, z0)
    for s, w in lista[:d["pcd"]]:                    # quadrado azul no meio de cada vaga PCD
        t = comp * math.sin(ang) / 2 if not paralela else d["largura_vaga"] / 2
        sc = s + w / 2 + (comp * math.cos(ang) / 2 if not paralela else 0.0)
        lado = min(1.0, w * 0.5)
        azuis += G.extrusao([(*no(sc + dx, t + dy), z0) for dx, dy in
                             ((-lado / 2, -lado / 2), (lado / 2, -lado / 2), (lado / 2, lado / 2), (-lado / 2, lado / 2))],
                            (0.0, 0.0, 0.025))
    pecas = [(brancas, (0.95, 0.95, 0.95, 1.0))]
    if azuis:
        pecas.append((azuis, (0.15, 0.35, 0.85, 1.0)))
    return pecas


def preparar_ambiente(d):
    """Área e perímetro saem do contorno."""
    pts = _pontos(d, 3)
    d["area_m2"] = round(abs(_area(pts)), 3)
    d["perimetro_m"] = round(sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1])), 3)


def pecas_ambiente(d):
    pts = _ccw(_pontos(d, 3))
    h = d["altura"]
    G._positivo(altura=h)
    z0 = d["z"] + d.get("elevacao", 0.0)
    cor = (*AC.rgba(d.get("cor") or "#8ccc8c")[:3], 0.35)
    # com cor escolhida, um tapete de 5 mm virado para cima: é o que a planta, cortada, mostra do ambiente
    # shortcut: o tapete soma 5 mm de altura ao volume do «Resumo por tipo»; a lista de ambientes usa área x altura
    alturas = (h, 0.005) if d.get("cor") else (h,)
    return [(G.extrusao([(x, y, z0) for x, y in pts], (0.0, 0.0, a)), cor) for a in alturas]


PECAS = {"rampa": RP.pecas, "revolucao": RV.pecas, "luminaria": LU.pecas, "ambiente": pecas_ambiente, "trelica": TR.pecas, "estacionamento": pecas_estacionamento, "massa": pecas_massa, "subregiao": pecas_subregiao, "divisa": pecas_divisa, "cortina": pecas_cortina, "membrana": pecas_membrana, "malha": pecas_malha, "morph": pecas_morph}
