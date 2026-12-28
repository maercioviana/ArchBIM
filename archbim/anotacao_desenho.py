# SPDX-License-Identifier: GPL-3.0-or-later
"""O desenho de cada espécie de anotação, em milímetros de papel (origem na 1ª âncora, y para cima)."""
from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtGui import QVector3D as V
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import substring

from . import geometria as G

LINHAS = ("contínua", "tracejada", "traço e ponto", "pontilhada")
_TRACOS = {"tracejada": (3.0, 1.5), "traço e ponto": (8.0, 1.5, 0.6, 1.5), "pontilhada": (0.5, 1.2)}
MOLDURAS = ("nenhuma", "retângulo", "círculo", "sublinhado", "oval", "hexágono", "hexágono girado", "pontas de 90°",
            "pontas de 120°", "losango")
SETAS = ("seta", "ponto", "traço", "nenhuma")
_FONTE = "Arial"
#: hachuras oferecidas, no nome de obra; a chave é a da base
HACHURAS = {"diagonal": "diagonal", "diagonal dupla": "double_diagonal", "xadrez": "crosshatch", "quadriculado": "grid",
            "pontos": "dots", "tijolo": "brick", "preenchimento": "solid", "vazia": ""}

#: espécie -> (rótulo, ícone, cliques [0 = até Enter], dica, pede texto?)
ESPECIES = {
    "texto": ("Texto", "texto", 1, "clique o lugar do texto", True),
    "chamada": ("Texto com linha de chamada", "chamada", 2, "clique o ponto apontado e depois o lugar do texto", True),
    "etiqueta": ("Etiqueta do elemento", "etiqueta", 2, "clique o elemento e depois o lugar da etiqueta", False),
    "etiqueta_material": ("Etiqueta de material (camadas)", "etiqueta_material", 2, "clique o elemento e depois o lugar do texto", False),
    "legenda": ("Legenda das cores dos ambientes", "legenda", 1, "clique o canto de cima, à esquerda, da legenda", False),
    "cota_curva": ("Cotas das curvas de nível", "cota_curva", 2, "clique dois pontos: cada curva cruzada recebe a cota dela", False),
    "nivel": ("Cota de nível", "nivel", 1, "clique o ponto", False),
    "coordenada": ("Coordenada do ponto", "coordenada", 2, "clique o ponto e depois o lugar do texto", False),
    "inclinacao": ("Inclinação", "inclinacao", 2, "clique o ponto alto e depois o ponto baixo, no sentido da descida", False),
    "seta": ("Seta com texto (sobe, desce, acesso)", "seta_texto", 2, "clique o começo e a ponta da seta", True),
    "angular": ("Cota angular", "angulo", 4, "clique o vértice, um ponto em cada lado e o lugar do arco", False),
    "raio": ("Cota de raio", "raio", 2, "clique o centro e um ponto da curva", False),
    "diametro": ("Cota de diâmetro", "diametro", 2, "clique o centro e um ponto da curva", False),
    "arco": ("Cota do comprimento de arco", "comprimento_arco", 3,
             "clique o centro, o começo e o fim do arco (sentido anti-horário)", False),
    "linha": ("Linha de detalhe", "linha", 0, "clique os pontos; Enter termina", False),
    "regiao": ("Região com hachura", "hachura", 0, "clique o contorno; Enter fecha", False),
    "mascara": ("Região de máscara (esconde o que está atrás)", "mascara", 0, "clique o contorno; Enter fecha", False),
    "nuvem": ("Nuvem de revisão", "nuvem", 2, "clique dois cantos opostos", False),
    "isolamento": ("Isolamento (manta)", "isolamento", 2, "clique o começo e o fim da manta", False),
    "quebra": ("Linha de quebra", "quebra", 2, "clique o começo e o fim da linha", False),
    "quebra_canto": ("Quebra de canto", "quebra_canto", 3, "clique uma ponta, o canto e a outra ponta", False),
    "prego": ("Prego ou parafuso", "prego", 2, "clique a cabeça e depois a ponta", False),
    "eixo": ("Eixo com bolinha", "eixo", 2, "clique o lado da bolinha e o outro extremo", False),
    "detalhe": ("Chamada de detalhe", "detalhe", 2, "clique dois cantos da área ampliada", False),
    "titulo": ("Título da vista com escala", "titulo_vista", 1, "clique o lugar do título", False),
    "norte": ("Norte", "norte", 1, "clique o lugar do símbolo", False),
    "grafica": ("Escala gráfica", "escala_grafica", 1, "clique o lugar da escala", False),
    "luminaria": ("Símbolos das luminárias", "luminaria", 1, "", False),
}
TIPO = ("Anotação", "IfcAnnotation", (0.10, 0.10, 0.10), {
    "texto": "", "altura_texto": 2.5, "moldura_texto": "nenhuma", "ponta": "seta", "espessura_linha": 0.25,
    "tipo_linha": "contínua", "hachura": "diagonal", "medida": 0.05})
ESCOLHAS = {"moldura_texto": MOLDURAS, "tipo_linha": LINHAS, "hachura": tuple(HACHURAS), "ponta": SETAS}
#: o que só algumas espécies usam; o resto vale para todas
_SO_DE = {"moldura_texto": ("texto", "chamada", "etiqueta", "etiqueta_material", "coordenada"),
          "ponta": ("chamada", "etiqueta", "etiqueta_material", "coordenada"),
          "tipo_linha": ("linha", "regiao"), "hachura": ("regiao",), "medida": ("isolamento",)}
#: padrões próprios da espécie
PADROES = {"etiqueta": {"moldura_texto": "retângulo", "ponta": "nenhuma"}, "etiqueta_material": {"ponta": "ponto"},
           "nuvem": {"cor": "#c62828", "espessura_linha": 0.35}, "titulo": {"altura_texto": 3.5},
           "eixo": {"altura_texto": 3.5}, "detalhe": {"altura_texto": 3.5}}


def campos(especie):
    """Os parâmetros que valem para a espécie."""
    return [k for k in TIPO[3] if especie in _SO_DE.get(k, (especie,))]


def numero(v, casas=2):
    return f"{v:.{casas}f}".replace(".", ",")


def planas(d):
    """As âncoras em metros, no plano da vista, a partir da primeira."""
    o = V(*d["ancoras"][0])
    dr, ci = V(*d["direita"]), V(*d["cima"])
    return [(V.dotProduct(V(*p) - o, dr), V.dotProduct(V(*p) - o, ci)) for p in d["ancoras"]]


@lru_cache(maxsize=512)
def _letras(texto):
    """(polígonos, largura) de uma linha de texto com letras maiúsculas de altura 1."""
    from core.text3d import _group_rings, _rings
    aneis, _h = _rings(texto, _FONTE, False, False)
    maiuscula, _h = _rings("H", _FONTE, False, False)
    k = 1.0 / max(y for a in maiuscula for _x, y in a)
    polis = [Polygon([(x * k, y * k) for x, y in fora], [[(x * k, y * k) for x, y in f] for f in furos]).buffer(0).simplify(0.01)
             for fora, furos in _group_rings(aneis)]
    return polis, max((x * k for a in aneis for x, _y in a), default=0.0)


def _linhas(texto):
    """«|» quebra a linha."""
    return [t.strip() for t in str(texto).replace("\n", "|").split("|")]


class Desenho:
    """Traços e letras que viram uma só região; ``fundos`` são regiões de outra cor, atrás dela."""

    def __init__(self, d):
        self.h, self.esp = d["altura_texto"], d["espessura_linha"]
        self.polis, self.fundos = [], []

    def linha(self, pts, tipo="contínua", esp=None):
        traco = LineString(pts)
        if traco.length < 1e-6:
            return
        esp, partes, passo = esp or self.esp, [traco], _TRACOS.get(tipo)
        if passo:
            if traco.length > 20000:
                raise ValueError("linha comprida demais para tracejar nesta escala")
            partes, s, i = [], 0.0, 0
            while s < traco.length:
                if i % 2 == 0:
                    partes.append(substring(traco, s, min(s + passo[i % len(passo)], traco.length)))
                s += passo[i % len(passo)]
                i += 1
        self.polis += [p.buffer(esp / 2, cap_style="flat", join_style="mitre", mitre_limit=2)
                       for p in partes if p.length > 1e-6]

    def arco(self, x, y, r, de=0.0, ate=360.0):
        n = max(int(abs(ate - de) / 6), 4)
        self.linha([(x + r * math.cos(math.radians(de + (ate - de) * i / n)),
                     y + r * math.sin(math.radians(de + (ate - de) * i / n))) for i in range(n + 1)])

    def area(self, pts):
        self.polis.append(Polygon(pts).buffer(0))

    def largura(self, texto, h=None):
        return max(_letras(t)[1] for t in _linhas(texto)) * (h or self.h)

    def texto(self, texto, x, y, alinhar="esquerda", angulo=0.0, h=None):
        """Linhas de texto; (x, y) é a base da primeira. O ângulo é em radianos."""
        h = h or self.h
        c, s = math.cos(angulo), math.sin(angulo)
        for i, linha in enumerate(_linhas(texto)):
            polis, largura = _letras(linha)
            dx = {"esquerda": 0.0, "centro": -largura / 2, "direita": -largura}[alinhar] * h
            dy = -i * 1.6 * h
            m = [h * c, -h * s, h * s, h * c, x + dx * c - dy * s, y + dx * s + dy * c]
            self.polis += [affine_transform(p, m) for p in polis]

    def texto_na_linha(self, texto, x, y, angulo):
        """Texto centrado sobre uma linha que passa por (x, y) com esse ângulo."""
        a, f = _em_pe(angulo), self.h * 0.6
        self.texto(texto, x - math.sin(a) * f, y + math.cos(a) * f, "centro", a)

    def ponta(self, de, ate, tipo="seta"):
        """A ponta da linha que vem de ``de`` e chega em ``ate``."""
        comp = math.dist(de, ate)
        if comp < 1e-6 or tipo == "nenhuma":
            return
        ux, uy = (ate[0] - de[0]) / comp, (ate[1] - de[1]) / comp
        if tipo == "ponto":
            self.polis.append(Point(ate).buffer(0.6))
        elif tipo == "traço":
            self.linha([(ate[0] - ux - uy, ate[1] - uy + ux), (ate[0] + ux + uy, ate[1] + uy - ux)], esp=self.esp * 1.6)
        else:
            self.area([ate, (ate[0] - 2.5 * ux - 0.6 * uy, ate[1] - 2.5 * uy + 0.6 * ux),
                       (ate[0] - 2.5 * ux + 0.6 * uy, ate[1] - 2.5 * uy - 0.6 * ux)])


def _em_pe(angulo):
    """O ângulo de leitura: texto nunca de cabeça para baixo."""
    while angulo > math.pi / 2 + 1e-6:
        angulo -= math.pi
    while angulo <= -math.pi / 2 + 1e-6:
        angulo += math.pi
    return angulo


def _contorno(moldura, a, b):
    """(meia largura, pontos) da moldura centrada na origem que envolve o retângulo de meias medidas ``a`` x ``b``."""
    r3 = math.sqrt(3)
    if moldura == "oval":
        w, h = a * math.sqrt(2), b * math.sqrt(2)
        return w, [(w * math.cos(math.radians(g)), h * math.sin(math.radians(g))) for g in range(0, 360, 6)]
    if moldura == "hexágono":
        r = max(2 * b / r3, a + b / r3)
        return r, [(r * math.cos(math.radians(g)), r * math.sin(math.radians(g))) for g in range(0, 360, 60)]
    if moldura == "hexágono girado":
        r = max(2 * a / r3, b + a / r3)
        return r * r3 / 2, [(r * math.cos(math.radians(g)), r * math.sin(math.radians(g))) for g in range(30, 390, 60)]
    if moldura == "losango":
        return 2 * a, [(2 * a, 0), (0, 2 * b), (-2 * a, 0), (0, -2 * b)]
    w = a + (b if moldura == "pontas de 90°" else b / r3)
    return w, [(w, 0), (a, b), (-a, b), (-w, 0), (-a, -b), (a, -b)]


def _bloco(t, moldura, texto, x, y, para_a_direita=True):
    """O texto com a moldura escolhida, encostado em (x, y) e centrado na altura."""
    h, m = t.h, t.h * 0.6
    larg, alto = t.largura(texto), h + (len(_linhas(texto)) - 1) * 1.6 * h
    folga = 0.0 if moldura == "nenhuma" else m
    x0 = x if para_a_direita else x - larg - 2 * folga
    base, y0, y1 = y + alto / 2 - h, y - alto / 2 - m, y + alto / 2 + m
    if moldura == "círculo":
        r = math.hypot(larg, alto) / 2 + m / 2
        cx = x + r if para_a_direita else x - r
        t.arco(cx, y, r)
        t.texto(texto, cx, base, "centro")
        return
    if moldura in MOLDURAS[4:]:
        meia, pts = _contorno(moldura, larg / 2 + m, alto / 2 + m)
        cx = x + meia if para_a_direita else x - meia
        t.linha([(cx + u, y + v) for u, v in (*pts, pts[0])])
        t.texto(texto, cx, base, "centro")
        return
    t.texto(texto, x0 + folga + larg / 2, base, "centro") if moldura == "retângulo" else t.texto(texto, x0 + folga, base)
    if moldura != "nenhuma":
        x1 = x0 + larg + 2 * m
        t.linha([(x0, y0), (x1, y0)] if moldura == "sublinhado" else [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])


def _cota_em_arco(t, r, a1, abertura, texto):
    """Arco com setas nas pontas e o texto por fora, no meio."""
    t.arco(0, 0, r, math.degrees(a1), math.degrees(a1 + abertura))
    for ang, vira in ((a1, 1), (a1 + abertura, -1)):
        passo = ang + vira * min(2.5 / r, abertura / 3)
        t.ponta((r * math.cos(passo), r * math.sin(passo)), (r * math.cos(ang), r * math.sin(ang)))
    meio = a1 + abertura / 2
    giro = _em_pe(meio - math.pi / 2)
    fora = r + t.h * (0.5 if math.cos(giro - meio + math.pi / 2) > 0 else 1.5)       # de cabeça para cima, dos dois lados
    t.texto(texto, fora * math.cos(meio), fora * math.sin(meio), "centro", giro)


# ---- espécies: função(t, d, a, texto) com ``a`` = âncoras em mm --------------
def _texto(t, d, _a, texto):
    _bloco(t, d["moldura_texto"], texto or "Texto", 0.0, 0.0)


def _chamada(t, d, a, texto):
    """Linha do alvo ao texto, com um trecho horizontal antes dele; perto do alvo, só o texto, centrado nele."""
    alvo, lugar = a[:2]
    moldura = d["moldura_texto"]
    if math.dist(alvo, lugar) < 3.0:
        _bloco(t, moldura, texto or "?", lugar[0] - t.largura(texto or "?") / 2, lugar[1])
        return
    s = 1 if lugar[0] >= alvo[0] else -1
    joelho = (lugar[0] - 2.0 * s, lugar[1])
    t.linha([alvo, joelho, lugar])
    t.ponta(joelho, alvo, d["ponta"])
    _bloco(t, moldura, texto or "?", lugar[0] + (0.8 * s if moldura == "nenhuma" else 0.0), lugar[1], s > 0)


def _nivel(t, d, _a, texto):
    if abs(d["frente"][2]) > 0.5:                                  # na planta: o círculo com quadrantes
        t.arco(0, 0, 2.0)
        t.linha([(-3, 0), (3, 0)])
        t.linha([(0, -3), (0, 3)])
        for q in (0, 180):
            t.area([(0, 0)] + [(2 * math.cos(math.radians(q + i * 10)), 2 * math.sin(math.radians(q + i * 10))) for i in range(10)])
        t.texto(texto, 3.5, 0.8)
        return
    t.linha([(0, 0), (-1.8, 2.6), (1.8, 2.6), (0, 0)])              # no corte e na elevação: o triângulo
    t.linha([(-1.8, 2.6), (3.0 + t.largura(texto), 2.6)])
    t.texto(texto, 2.6, 3.3)


def _seta(t, _d, a, texto):
    t.linha(a[:2])
    t.ponta(*a[:2])
    t.texto_na_linha(texto or "?", (a[0][0] + a[1][0]) / 2, (a[0][1] + a[1][1]) / 2, math.atan2(a[1][1], a[1][0]))


def _angular(t, d, a, _texto):
    a1, a2 = (math.atan2(p[1], p[0]) for p in a[1:3])
    p1, p2, lugar, r = a[1], a[2], math.atan2(a[3][1], a[3][0]), max(math.hypot(*a[3]), 3.0)
    if (lugar - a1) % (2 * math.pi) > (a2 - a1) % (2 * math.pi):    # o arco passa pelo lado clicado
        a1, a2, p1, p2 = a2, a1, p2, p1
    abertura = (a2 - a1) % (2 * math.pi)
    for ang, p in ((a1, p1), (a2, p2)):                            # linha de extensão até o arco
        if math.hypot(*p) < r:
            t.linha([p, ((r + 1.5) * math.cos(ang), (r + 1.5) * math.sin(ang))])
    _cota_em_arco(t, r, a1, abertura, d["texto"] or f"{numero(math.degrees(abertura), 1)}°")


def _radial(t, d, a, _texto):
    p, r, metros = a[1], math.hypot(*a[1]), math.hypot(*planas(d)[1])
    ang, raio = math.atan2(p[1], p[0]), d["especie"] == "raio"
    t.linha([(0, 0) if raio else (-p[0], -p[1]), p])
    t.ponta((0, 0), p)
    if raio:
        t.linha([(-1, 0), (1, 0)])
        t.linha([(0, -1), (0, 1)])
    else:
        t.ponta((0, 0), (-p[0], -p[1]))
    k = 0.5 * r if raio else r / 3
    t.texto_na_linha(d["texto"] or (f"R {numero(metros)}" if raio else f"Ø {numero(2 * metros)}"),
                     k * math.cos(ang), k * math.sin(ang), ang)


def _arco(t, d, a, _texto):
    r, a1 = math.hypot(*a[1]), math.atan2(a[1][1], a[1][0])
    abertura = (math.atan2(a[2][1], a[2][0]) - a1) % (2 * math.pi)
    if abertura < 1e-6:
        raise ValueError("o começo e o fim do arco são iguais")
    for ang in (a1, a1 + abertura):
        c, s = math.cos(ang), math.sin(ang)
        t.linha([((r + 1) * c, (r + 1) * s), ((r + 9.5) * c, (r + 9.5) * s)])
    _cota_em_arco(t, r + 8.0, a1, abertura, d["texto"] or numero(math.hypot(*planas(d)[1]) * abertura))


def _linha(t, d, a, _texto):
    t.linha(a, d["tipo_linha"])


def _regiao(t, d, a, _texto):
    contorno = Polygon(a).buffer(0)
    if contorno.is_empty or contorno.area < 1e-3:
        raise ValueError("o contorno da região não tem área")
    if d["especie"] == "mascara":
        t.fundos.append((contorno, (1.0, 1.0, 1.0, 1.0)))
        return
    chave = HACHURAS[d["hachura"]]
    if chave == "solid":
        t.fundos.append((contorno, (0.62, 0.62, 0.62, 1.0)))
    elif chave:
        from core.hatches import hatch_lines
        x0, y0, _x1, _y1 = contorno.bounds
        if contorno.area > 1e6:
            raise ValueError("região grande demais para hachurar nesta escala")
        for p in hatch_lines(chave, [[(x - x0, y - y0) for x, y in a]]):
            fio = LineString([(p[0] + x0, p[1] + y0), (p[2] + x0, p[3] + y0)])
            if fio.length > 1e-3:
                t.polis.append(fio.buffer(0.065, cap_style="flat"))
    t.linha([*a, a[0]], d["tipo_linha"])


def _cantos(a):
    (x0, x1), (y0, y1) = sorted((0.0, a[1][0])), sorted((0.0, a[1][1]))
    return x0, y0, x1, y1


def _nuvem(t, _d, a, texto):
    x0, y0, x1, y1 = _cantos(a)
    cantos = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    for p, q in zip(cantos, cantos[1:]):
        comp, ang = math.dist(p, q), math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
        k = min(max(round(comp / 5.0), 1), 1000)
        for i in range(k):
            f = (i + 0.5) / k
            t.arco(p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, comp / k / 2, ang - 180, ang)
    if texto:                                                      # o triângulo com a letra da revisão
        t.linha([(x1 + 3, y1 + 2), (x1 + 11, y1 + 2), (x1 + 7, y1 + 9), (x1 + 3, y1 + 2)])
        t.texto(texto, x1 + 7, y1 + 3, "centro", h=min(t.h, 2.5))


def _isolamento(t, d, a, _texto):
    comp, e = math.hypot(*a[1]), d["medida"] * 1000 / d["escala"]
    G._positivo(espessura=e)
    k = max(round(comp / (e * 0.6)), 1)
    if k > 2000:
        raise ValueError("isolamento fino demais para esse comprimento")
    ux, uy = a[1][0] / comp, a[1][1] / comp
    pts = []
    for i in range(k * 8 + 1):                                     # a manta em S, de uma face à outra
        s, v = comp * i / (k * 8), e / 2 * (1 - math.cos(math.pi * i / 8))
        pts.append((ux * s - uy * v, uy * s + ux * v))
    t.linha(pts)
    for v in (0.0, e):
        t.linha([(-uy * v, ux * v), (a[1][0] - uy * v, a[1][1] + ux * v)])


def _quebra(t, _d, a, _texto):
    comp = math.hypot(*a[1])
    ux, uy = a[1][0] / comp, a[1][1] / comp
    m, z = comp / 2, min(2.0, comp / 6)
    t.linha([(ux * s - uy * v, uy * s + ux * v) for s, v in
             ((-2, 0), (m - z, 0), (m - z / 2, 2.5 * z), (m + z / 2, -2.5 * z), (m + z, 0), (comp + 2, 0))])


def _quebra_canto(t, d, a, texto):
    """Uma linha de quebra em cada lado do canto, com o zigue-zague no meio do lado."""
    (cx, cy), pts = a[1], []
    for (x, y), volta in ((a[0], False), (a[2], True)):
        comp = math.hypot(cx - x, cy - y)
        if comp < 1e-6:
            raise ValueError("os pontos da quebra de canto precisam ser diferentes")
        ux, uy = (cx - x) / comp, (cy - y) / comp
        s = -1 if volta else 1                              # os dois ziguezagues viram para o mesmo lado do canto
        m, z = comp / 2, min(2.0, comp / 6)
        lado = [(x + ux * p - uy * v * s, y + uy * p + ux * v * s) for p, v in
                ((-2, 0), (m - z, 0), (m - z / 2, 2.5 * z), (m + z / 2, -2.5 * z), (m + z, 0), (comp, 0))]
        pts += lado[::-1] if volta else lado
    t.linha(pts)


def _prego(t, _d, a, _texto):
    comp = math.hypot(*a[1])
    ux, uy = a[1][0] / comp, a[1][1] / comp
    r = min(0.6, comp / 12)                                 # meia grossura do corpo, em mm no papel

    def p(s, v):
        return ux * s - uy * v, uy * s + ux * v
    t.linha([p(0, -2.5 * r), p(0, 2.5 * r)], esp=max(t.esp * 2, r * 0.6))
    t.linha([p(0, r), p(comp - 3 * r, r), p(comp, 0), p(comp - 3 * r, -r), p(0, -r)])


def _eixo(t, _d, a, texto):
    comp, r = math.hypot(*a[1]), max(t.h * 1.4, t.largura(texto) / 2 + t.h * 0.5)
    t.linha([(0, 0), a[1]], "traço e ponto")
    cx, cy = -a[1][0] / comp * r, -a[1][1] / comp * r
    t.arco(cx, cy, r)
    t.texto(texto, cx, cy - t.h / 2, "centro")


def _detalhe(t, _d, a, texto):
    x0, y0, x1, y1 = _cantos(a)
    r, canto = max(t.h * 1.6, t.largura(texto) / 2 + t.h * 0.5), min(3.0, (x1 - x0) / 3, (y1 - y0) / 3)
    t.linha(list(box(x0, y0, x1, y1).buffer(-canto).buffer(canto).exterior.coords), "tracejada")
    t.linha([(x1 - canto * 0.29, y1 - canto * 0.29), (x1 + 4, y1 + 4)])
    cx, cy = x1 + 4 + r * 0.7071, y1 + 4 + r * 0.7071
    t.arco(cx, cy, r)
    t.texto(texto, cx, cy - t.h / 2, "centro")


def _titulo(t, d, _a, texto):
    escala = f"ESCALA 1:{d['escala']:g}".replace(".", ",")
    t.texto(texto, 0, t.h * 0.6)
    t.linha([(0, 0), (max(t.largura(texto), t.largura(escala, t.h * 0.7)) + 4, 0)], esp=max(t.esp, 0.5))
    t.texto(escala, 0, -t.h * 1.3, h=t.h * 0.7)


def _norte(t, d, _a, _texto):
    ang, r = math.radians(90.0 - float(d.get("norte") or 0.0)), 7.0
    c, s = math.cos(ang), math.sin(ang)
    ponta, meio = (r * c, r * s), (-r * 0.35 * c, -r * 0.35 * s)
    t.arco(0, 0, r)
    t.area([ponta, (-r * 0.7 * c - 2.6 * s, -r * 0.7 * s + 2.6 * c), meio])
    t.linha([ponta, (-r * 0.7 * c + 2.6 * s, -r * 0.7 * s - 2.6 * c), meio, ponta])
    t.texto(d["texto"] or "N", (r + t.h) * c, (r + t.h) * s - t.h / 2, "centro")


def _grafica(t, d, _a, _texto):
    n = d["escala"]
    passo = next((p for p in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200) if p * 1000 / n >= 9), 500)
    w = passo * 1000 / n
    for i in range(4):
        caixa = [(i * w, 0), ((i + 1) * w, 0), ((i + 1) * w, 1.5), (i * w, 1.5)]
        t.area(caixa) if i % 2 == 0 else t.linha([*caixa, caixa[0]], esp=0.18)
    for i in range(5):
        t.texto(f"{passo * i:g}".replace(".", ",") + (" m" if i == 4 else ""), i * w, 2.5, "centro", h=min(t.h, 2.0))


def _luminaria(t, d, _a, _texto):
    for linha in d.get("simbolos") or ():
        t.linha([(u * 1000 / d["escala"], v * 1000 / d["escala"]) for u, v in linha])


def _legenda(t, d, _a, texto):
    passo = t.h * 2.0
    t.texto(texto, 0, -t.h)
    for i, (cor, nome) in enumerate(d.get("itens") or (), 1):
        y = -t.h - i * passo
        caixa = [(0, y - t.h * 0.2), (t.h * 2.4, y - t.h * 0.2), (t.h * 2.4, y + t.h * 1.2), (0, y + t.h * 1.2)]
        t.fundos.append((Polygon(caixa), tuple(cor)))
        t.linha([*caixa, caixa[0]], esp=0.13)
        t.texto(nome, t.h * 3.2, y)


def _cota_curva(t, d, a, _texto):
    k = 1000 / d["escala"]
    if not d.get("cruzamentos"):                            # ainda sem terreno sob ela: a linha mostra onde está
        t.linha(a[:2], "tracejada")
    for u, v, giro, cota in d.get("cruzamentos") or ():
        g, meia, alto = _em_pe(giro), t.largura(cota) / 2 + t.h * 0.3, t.h * 0.75
        c, s, x, y = math.cos(g), math.sin(g), u * k, v * k
        t.fundos.append((Polygon([(x + p * c - q * s, y + p * s + q * c) for p, q in
                                  ((-meia, -alto), (meia, -alto), (meia, alto), (-meia, alto))]), (1.0, 1.0, 1.0, 1.0)))
        t.texto(cota, x + s * t.h / 2, y - c * t.h / 2, "centro", g)


_DESENHAR = {"texto": _texto, "chamada": _chamada, "etiqueta": _chamada, "etiqueta_material": _chamada, "legenda": _legenda, "cota_curva": _cota_curva, "coordenada": _chamada, "nivel": _nivel,
             "inclinacao": _seta, "seta": _seta, "angular": _angular, "raio": _radial, "diametro": _radial, "arco": _arco,
             "linha": _linha, "regiao": _regiao, "mascara": _regiao, "nuvem": _nuvem, "isolamento": _isolamento,
             "quebra": _quebra, "quebra_canto": _quebra_canto, "prego": _prego, "eixo": _eixo, "detalhe": _detalhe, "titulo": _titulo, "norte": _norte, "grafica": _grafica,
             "luminaria": _luminaria}


def tracar(d):
    """O ``Desenho`` da anotação."""
    t = Desenho(d)
    a = [(u * 1000 / d["escala"], v * 1000 / d["escala"]) for u, v in planas(d)]
    _DESENHAR[d["especie"]](t, d, a, d["texto"] or d.get("texto_calculado") or "")
    return t
