# SPDX-License-Identifier: GPL-3.0-or-later
"""Telhado montado: tesouras, terças, cumeeira, caibros, ripas e telhas.

Cada água é um polígono em (u, s): u ao longo do beiral, s a distância em planta a partir dele.
As camadas se empilham pela espessura real, medida na perpendicular da água (n), com n = 0 na
face de baixo dos caibros. Os cortes das pontas são a prumo.

Todo telhado é a união de «partes» convexas, cada lado delas com beiral ou empena: um retângulo (em
qualquer ângulo) é uma parte; uma planta irregular se divide nas maiores partes convexas que contém;
vários telhados somam as partes de todos. Fica só o que está por cima (envoltória superior).
Onde a superfície dobra para cima nasce o rincão; para baixo, a cumeeira ou o espigão.
"""
from __future__ import annotations

import math

from . import geometria as G

TESOURAS = ("nenhuma", "Howe", "Pratt", "Fink", "simples")
DESENHOS = ("fiadas", "peça a peça", "sem telhas")
#: nome -> (espessura, largura útil, galga, cor). Valores de referência: conferir com o fabricante.
TELHAS = {
    "cerâmica romana": (0.030, 0.22, 0.34, (0.70, 0.34, 0.24, 1.0)),
    "cerâmica colonial": (0.050, 0.18, 0.38, (0.66, 0.30, 0.20, 1.0)),
    "cerâmica francesa": (0.025, 0.23, 0.34, (0.72, 0.38, 0.26, 1.0)),
    "concreto": (0.025, 0.30, 0.32, (0.45, 0.45, 0.47, 1.0)),
    "fibrocimento": (0.006, 1.05, 1.53, (0.62, 0.63, 0.62, 1.0)),
    "metálica": (0.005, 1.00, 2.00, (0.55, 0.60, 0.66, 1.0)),
    "shingle": (0.006, 0.90, 0.14, (0.30, 0.22, 0.20, 1.0)),
}
_RIPA = (0.84, 0.66, 0.42, 1.0)
_CAIBRO = (0.72, 0.52, 0.30, 1.0)
_TERCA = (0.60, 0.42, 0.24, 1.0)
_TESOURA = (0.50, 0.34, 0.20, 1.0)
_CAPA = (0.55, 0.24, 0.17, 1.0)
MADEIRAS = (_RIPA, _CAIBRO, _TERCA, _TESOURA)
CAPA_UTIL = 0.33         # comprimento útil de uma capa de cumeeira (referência)
_FOLGA = 0.0005          # entre camadas, para as faces não coincidirem
_MINIMO = 0.05           # espaçamento menor que isto geraria milhares de peças


def _recortar(poligono, a, b, c):
    """A parte do polígono convexo com a*u + b*s <= c."""
    saida = []
    for p, q in zip(poligono, poligono[1:] + poligono[:1]):
        dp, dq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if dp <= 1e-9:
            saida.append(p)
        if (dp < -1e-9 and dq > 1e-9) or (dp > 1e-9 and dq < -1e-9):
            k = dp / (dp - dq)
            saida.append((p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k))
    limpa = [p for i, p in enumerate(saida) if math.dist(p, saida[i - 1]) > 1e-6]
    if len(limpa) < 3:
        return []
    area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(limpa, limpa[1:] + limpa[:1]))
    return limpa if abs(area) > 2e-5 else []


def _faixa(poligono, eixo, de, ate):
    """Recorte entre duas retas de u (eixo 0) ou de s (eixo 1)."""
    a, b = (1, 0) if eixo == 0 else (0, 1)
    parte = _recortar(poligono, a, b, ate)
    return _recortar(parte, -a, -b, -de) if parte else []


def _area(poligono):
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poligono, poligono[1:] + poligono[:1]))) / 2


# ---- Planta: de parâmetros para partes convexas --------------------------------
def _area_sinal(pts):
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1])) / 2


def _limpar(pts):
    """Sem pontos repetidos nem em linha reta."""
    pts = [p for i, p in enumerate(pts) if math.dist(p, pts[i - 1]) > 1e-6]
    saida = []
    for i, p in enumerate(pts):
        a, b = pts[i - 1], pts[(i + 1) % len(pts)]
        if abs((p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])) > 1e-9:
            saida.append(p)
    return saida


def _cruza(a, b, c, d):
    """Os segmentos a-b e c-d se atravessam?"""
    def lado(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return lado(a, b, c) * lado(a, b, d) < -1e-12 and lado(c, d, a) * lado(c, d, b) < -1e-12


def _cortar_no_reentrante(pts, r, vizinho):
    """Prolonga o lado vizinho->r até a outra borda e divide o polígono (anti-horário) em dois."""
    n = len(pts)
    v = pts[r]
    dx, dy = v[0] - pts[vizinho][0], v[1] - pts[vizinho][1]
    melhor = None
    for i in range(n):
        j = (i + 1) % n
        if r in (i, j):
            continue
        a, b = pts[i], pts[j]
        ex, ey = b[0] - a[0], b[1] - a[1]
        det = ex * dy - ey * dx
        if abs(det) < 1e-12:
            continue
        k = (ex * (a[1] - v[1]) - ey * (a[0] - v[0])) / det          # ao longo do raio
        m = (dx * (a[1] - v[1]) - dy * (a[0] - v[0])) / det          # ao longo da aresta
        if k > 1e-9 and -1e-9 <= m <= 1 + 1e-9 and (melhor is None or k < melhor[0]):
            melhor = (k, i, (v[0] + dx * k, v[1] + dy * k))
    if melhor is None:
        return []
    _k, i, q = melhor
    um, outro = [v, q], [q, v]
    k = (i + 1) % n
    while k != r:                      # de q até voltar a r
        um.append(pts[k])
        k = (k + 1) % n
    k = (r + 1) % n
    while k != (i + 1) % n:            # de r até a aresta cortada
        outro.append(pts[k])
        k = (k + 1) % n
    return [_limpar(um), _limpar(outro)]


def _dentro(ponto, convexo, folga=1e-6):
    for a, b in zip(convexo, convexo[1:] + convexo[:1]):
        c = math.dist(a, b)
        if (b[0] - a[0]) * (ponto[1] - a[1]) - (b[1] - a[1]) * (ponto[0] - a[0]) < -folga * c:
            return False
    return True


def partes_convexas(pts):
    """As maiores partes convexas de um polígono anti-horário (elas podem se sobrepor)."""
    pilha, prontas, vistas = [pts], [], set()
    while pilha:
        q = pilha.pop()
        chave = frozenset((round(x, 4), round(y, 4)) for x, y in q)
        if len(q) < 3 or chave in vistas:
            continue
        vistas.add(chave)
        if len(vistas) > 2000:
            raise ValueError("planta recortada demais: desenhe em dois ou mais telhados")
        n = len(q)
        r = next((i for i in range(n)
                  if (q[i][0] - q[i - 1][0]) * (q[(i + 1) % n][1] - q[i][1])
                  - (q[i][1] - q[i - 1][1]) * (q[(i + 1) % n][0] - q[i][0]) < -1e-9), None)
        if r is None:
            prontas.append(q)
            continue
        for vizinho in ((r - 1) % n, (r + 1) % n):
            pilha += _cortar_no_reentrante(q, r, vizinho)
    prontas.sort(key=lambda p: -_area_sinal(p))
    maiores = []
    for p in prontas:
        if not any(all(_dentro(v, m, 1e-4) for v in p) for m in maiores):
            maiores.append(p)
    return sorted(maiores, key=lambda p: (min(p), p))


def _lados_em_empena(texto, n):
    try:
        lados = {int(s) for s in str(texto or "").replace(";", ",").split(",") if s.strip()}
    except ValueError:
        raise ValueError("lados em empena: escreva os números separados por vírgula, como 2,4") from None
    if any(not 1 <= i <= n for i in lados):
        raise ValueError(f"lados em empena: use números de 1 a {n}")
    return {i - 1 for i in lados}


def _empenas(p, pontos):
    """Lados em empena: os escritos, ou, num retângulo clicado como polígono, os que a «forma» pede.

    shortcut: só retângulos (qualquer giro); outras plantas seguem em quatro águas, salvo empenas escritas.
    """
    n = len(pontos)
    escritos = _lados_em_empena(p.get("empenas"), n)
    if escritos or n != 4 or p.get("forma") not in ("uma água", "duas águas"):
        return escritos
    v = [(pontos[(i + 1) % 4][0] - pontos[i][0], pontos[(i + 1) % 4][1] - pontos[i][1]) for i in range(4)]
    comp = [math.hypot(*u) for u in v]
    if min(comp) < 1e-9 or any(abs(v[i][0] * v[(i + 1) % 4][0] + v[i][1] * v[(i + 1) % 4][1]) > 1e-6 * comp[i] * comp[(i + 1) % 4]
                               for i in range(4)):
        return escritos
    longos = (0, 2) if comp[0] >= comp[1] else (1, 3)
    if p["forma"] == "uma água":
        return {0, 1, 2, 3} - {longos[0]}
    return {0, 1, 2, 3} - set(longos)


def _sobre_o_lado(a, b, lado):
    """O trecho a-b corre sobre o lado (c, d)?"""
    c, d = lado
    comp = math.dist(c, d)
    ux, uy = (d[0] - c[0]) / comp, (d[1] - c[1]) / comp
    if any(abs(-uy * (p[0] - c[0]) + ux * (p[1] - c[1])) > 1e-4 for p in (a, b)):
        return False
    s = sorted((p[0] - c[0]) * ux + (p[1] - c[1]) * uy for p in (a, b))
    return min(s[1], comp) - max(s[0], 0.0) > 1e-3


def inclinacoes_por_lado(texto, n):
    """«1=30; 3=22,5» -> {0: 30.0, 2: 22.5}."""
    saida = {}
    for item in str(texto or "").split(";"):
        if not item.strip():
            continue
        try:
            lado, graus = item.split("=")
            lado, graus = int(lado), float(graus.strip().replace(",", "."))
        except ValueError:
            raise ValueError("inclinações por lado: escreva como 1=30; 3=45") from None
        if not 1 <= lado <= n:
            raise ValueError(f"inclinações por lado: use lados de 1 a {n}")
        if not 0 < graus < 85:
            raise ValueError("inclinação entre 0 e 85 graus")
        saida[lado - 1] = graus
    return saida


def lados(p):
    """[(a, b, tem beiral?)] de cada lado, na numeração usada nas empenas e inclinações, sem o beiral."""
    if len(p["pontos"]) == 2:
        contorno, beirais, _i = planta({**p, "beiral": 0.0})[0]
        return [(contorno[i], contorno[(i + 1) % 4], i in beirais) for i in range(4)]
    pontos = [(float(x), float(y)) for x, y in p["pontos"]]
    n = len(pontos)
    empenas = _empenas(p, pontos)
    return [(pontos[i], pontos[(i + 1) % n], i not in empenas) for i in range(n)]


def planta(p):
    """[(contorno anti-horário, {lados com beiral}, {lado: graus})] já com o beiral."""
    pontos = [(float(x), float(y)) for x, y in p["pontos"]]
    o = p["beiral"]
    if o < 0:
        raise ValueError("o beiral não pode ser negativo")
    if len(pontos) == 2:
        x0, y0, _z, ao_longo_x, comp, vao = G.planta_do_telhado(p)
        x1, y1 = (x0 + comp, y0 + vao) if ao_longo_x else (x0 + vao, y0 + comp)
        contorno = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        forma = p["forma"]
        if forma == "uma água":
            beirais = {0} if ao_longo_x else {3}
        elif forma == "duas águas":
            beirais = {0, 2} if ao_longo_x else {1, 3}
        else:
            beirais = {0, 1, 2, 3}
        angulo = math.radians(p.get("angulo") or 0.0)
        if angulo:
            c, s = math.cos(angulo), math.sin(angulo)
            px, py = pontos[0]
            contorno = [(px + (x - px) * c - (y - py) * s, py + (x - px) * s + (y - py) * c) for x, y in contorno]
        proprias = inclinacoes_por_lado(p.get("inclinacoes"), 4)
        return [(contorno, beirais, {i: proprias.get(i, p["inclinacao"]) for i in range(4)})]
    n = len(pontos)
    if n < 3:
        raise ValueError("o telhado precisa de largura e comprimento")
    if p["forma"] != "plana" and not 0 < p["inclinacao"] < 85:
        raise ValueError("inclinação entre 0 e 85 graus")
    empenas = _empenas(p, pontos)
    if len(_limpar(pontos)) != n:
        raise ValueError("a planta tem pontos repetidos ou três pontos em linha reta")
    if any(_cruza(pontos[i], pontos[(i + 1) % n], pontos[j], pontos[(j + 1) % n])
           for i in range(n) for j in range(i + 2, n)):
        raise ValueError("a planta do telhado não pode se cruzar")
    proprias = inclinacoes_por_lado(p.get("inclinacoes"), n)
    if _area_sinal(pontos) < 0:
        pontos = pontos[::-1]
        empenas = {(n - 2 - i) % n for i in empenas}
        proprias = {(n - 2 - i) % n: v for i, v in proprias.items()}
    if o:
        desvios = G._meias_esquadrias(pontos, True, -o)
        pontos = [(x + dx, y + dy) for (x, y), (dx, dy) in zip(pontos, desvios)]
    bordas = [(pontos[i], pontos[(i + 1) % n]) for i in range(n)]
    saida = []
    for parte in partes_convexas(pontos):
        beirais, graus = set(), {}
        for k, (a, b) in enumerate(zip(parte, parte[1:] + parte[:1])):
            sobre = [i for i in range(n) if _sobre_o_lado(a, b, bordas[i])]
            if not any(i in empenas for i in sobre):
                beirais.add(k)
            graus[k] = next((proprias[i] for i in sobre if i in proprias), p["inclinacao"])
        if not beirais:
            raise ValueError("cada parte do telhado precisa de ao menos um lado com beiral")
        saida.append((parte, beirais, graus))
    return saida


class Parte:
    """Um telhado convexo: contorno, águas e planos, nas coordenadas do elemento."""

    def __init__(self, p, indice, contorno, beirais, graus):
        self.p, self.contorno, self.beirais = p, contorno, beirais
        self.chave = (str(p.get("id", "")), indice)
        self.z = p["z"] + p["base"]
        self.t = {i: math.tan(math.radians(g)) for i, g in graus.items()}      # lado -> tangente
        n = len(contorno)
        retas = {}                        # lado -> (início, ao longo, para dentro)
        for i in sorted(beirais):
            a, b = contorno[i], contorno[(i + 1) % n]
            c = math.dist(a, b)
            u = ((b[0] - a[0]) / c, (b[1] - a[1]) / c)
            retas[i] = (a, u, (-u[1], u[0]))
        self.limites = []                 # semiplanos (a, b, c): a*x + b*y <= c
        for a, b in zip(contorno, contorno[1:] + contorno[:1]):
            c = math.dist(a, b)
            na, nb = (b[1] - a[1]) / c, -(b[0] - a[0]) / c
            self.limites.append((na, nb, na * a[0] + nb * a[1]))
        self.aguas = []                   # (polígono em (u, s), origem, U, S, plano, contorno em x, y)
        for i, (o, u, s) in retas.items():
            poligono = list(contorno)
            ti = self.t[i]
            for j, (o2, _u2, s2) in retas.items():
                if i != j and poligono:   # fica onde esta água é a mais baixa
                    tj = self.t[j]
                    poligono = _recortar(poligono, ti * s[0] - tj * s2[0], ti * s[1] - tj * s2[1],
                                         ti * (s[0] * o[0] + s[1] * o[1]) - tj * (s2[0] * o2[0] + s2[1] * o2[1]))
            if not poligono:
                continue
            uv = [((x - o[0]) * u[0] + (y - o[1]) * u[1], (x - o[0]) * s[0] + (y - o[1]) * s[1]) for x, y in poligono]
            plano = (ti * s[0], ti * s[1], self.z - ti * (o[0] * s[0] + o[1] * s[1]))
            self.aguas.append((uv, o, u, s, plano, poligono))

    def altura(self, x, y):
        """Altura da face de baixo dos caibros em (x, y), ou None fora da parte."""
        if any(a * x + b * y > c + 1e-7 for a, b, c in self.limites):
            return None
        return min(a * x + b * y + c for _uv, _o, _u, _s, (a, b, c), _xy in self.aguas)


def partes(p):
    return [Parte(p, i, *dados) for i, dados in enumerate(planta(p))]


def volume(p):
    """O telhado sem o madeiramento: um sólido (retângulo) ou as águas em placas (planta irregular)."""
    if len(p["pontos"]) == 2 and (p["forma"] == "plana" or not p.get("inclinacoes")):
        faces = G.telhado(p)
        angulo = math.radians(p.get("angulo") or 0.0)
        if angulo:
            c, s = math.cos(angulo), math.sin(angulo)
            px, py = p["pontos"][0]
            faces = [[(px + (x - px) * c - (y - py) * s, py + (x - px) * s + (y - py) * c, z) for x, y, z in f]
                     for f in faces]
        return faces
    G._positivo(espessura=p["espessura"])
    if p["forma"] == "plana":
        pontos = [(float(x), float(y)) for x, y in p["pontos"]]
        z = p["z"] + p["base"]
        return G.extrusao([(x, y, z) for x, y in pontos], (0.0, 0.0, p["espessura"]))
    todas = partes(p)
    faces = []
    for parte in todas:
        for _uv, _o, _u, _s, plano, xy in parte.aguas:
            coberturas = [_coberto_por(plano, q, 1e-4 if parte.chave < q.chave else -1e-4)
                          for q in todas if q is not parte]
            for pedaco in _visivel(xy, coberturas):
                a, b, c = plano
                faces += G.extrusao([(x, y, a * x + b * y + c) for x, y in pedaco], (0.0, 0.0, p["espessura"]))
    return faces


def _coberto_por(plano, outra, eps):
    """Semiplanos (em x, y) onde a ``outra`` parte passa por cima do ``plano``."""
    a, b, c = plano
    return outra.limites + [(a - aj, b - bj, cj - c - eps) for _uv, _o, _u, _s, (aj, bj, cj), _xy in outra.aguas]


# ---- Recortes ------------------------------------------------------------------
def _visivel(poligono, coberturas):
    """O polígono menos as regiões cobertas (cada uma, uma interseção de semiplanos)."""
    pecas = [poligono] if poligono else []
    for cobertura in coberturas:
        novas = []
        for parte in pecas:
            comum = parte
            for a, b, c in cobertura:
                comum = _recortar(comum, a, b, c) if comum else []
            if not comum:
                novas.append(parte)
                continue
            resto = parte
            for a, b, c in cobertura:
                fora = _recortar(resto, -a, -b, -c - 0.0005 * math.hypot(a, b))
                if fora:
                    novas.append(fora)
                resto = _recortar(resto, a, b, c)
                if not resto:
                    break
        pecas = _juntar(novas)
    return pecas


def _juntar(pecas, folga=0.004):
    """Une pedaços que dividem uma aresta inteira: o recorte não deve inventar emendas."""
    pecas = list(pecas)
    i = 0
    while i < len(pecas):
        for j in range(len(pecas)):
            if i == j:
                continue
            p, q = pecas[i], pecas[j]
            achou = next(((a, c) for a in range(len(p)) for c in range(len(q))
                          if math.dist(p[a], q[(c + 1) % len(q)]) < folga
                          and math.dist(p[(a + 1) % len(p)], q[c]) < folga), None)
            if achou is None:
                continue
            a, c = achou
            # p inteiro, de b até a, e depois o resto de q entre d (= a) e c (= b)
            resto = [q[(c + 1 + k) % len(q)] for k in range(1, len(q) - 1)]
            pecas[i] = [p[(a + 1 + k) % len(p)] for k in range(len(p))] + resto
            del pecas[j]
            i = -1
            break
        i += 1
    return pecas


def _rincoes(proprio, outra):
    """Segmentos 3D onde uma água de uma parte cruza uma água da outra."""
    saida = []
    for _uv, _o, _u, _s, (a, b, c), contorno in proprio.aguas:
        for _uv2, _o2, _u2, _s2, (aj, bj, cj), contorno2 in outra.aguas:
            na, nb, nc = a - aj, b - bj, cj - c               # na*x + nb*y = nc
            n2 = na * na + nb * nb
            if n2 < 1e-9:
                continue
            px, py = na * nc / n2, nb * nc / n2
            dx, dy = -nb / math.sqrt(n2), na / math.sqrt(n2)
            de, ate = -1e6, 1e6
            for pol in (contorno, contorno2):
                sinal = 1 if _area_sinal(pol) > 0 else -1
                for m, n in zip(pol, pol[1:] + pol[:1]):
                    ea, eb = (n[1] - m[1]) * sinal, -(n[0] - m[0]) * sinal      # normal para fora
                    base, taxa = ea * (px - m[0]) + eb * (py - m[1]), ea * dx + eb * dy
                    if abs(taxa) < 1e-12:
                        if base > 1e-9:
                            ate = -1e6
                    elif taxa > 0:
                        ate = min(ate, -base / taxa)
                    else:
                        de = max(de, -base / taxa)
            if ate - de > 0.10:
                pontas = [(px + dx * k, py + dy * k) for k in (de, ate)]
                saida.append(tuple((x, y, a * x + b * y + c) for x, y in pontas))
    return saida


def _classe(q, direcao, todas):
    """(«cumeeira», «espigão», «rincão» ou None, parte dona) no ponto ``q`` de uma aresta."""
    x, y, z = q
    horizontal = math.hypot(direcao[0], direcao[1])
    if horizontal < 1e-9:
        return None, None
    nx, ny = -direcao[1] / horizontal, direcao[0] / horizontal
    delta = 0.002
    alturas, donas = [], []
    for k in (0.0, delta, -delta):
        achadas = [(h, parte) for parte in todas for h in (parte.altura(x + nx * k, y + ny * k),) if h is not None]
        if not achadas:
            return None, None
        topo = max(h for h, _p in achadas)
        alturas.append(topo)
        if k:
            donas.append(min((parte for h, parte in achadas if h > topo - 1e-5), key=lambda v: v.chave))
    if abs(alturas[0] - z) > 0.002:
        return None, None                                       # a aresta está escondida
    curva = alturas[1] + alturas[2] - 2 * alturas[0]
    if abs(curva) < delta * 0.05:
        return None, None
    nome = "rincão" if curva > 0 else "cumeeira" if abs(direcao[2]) < 1e-6 else "espigão"
    return nome, min(donas, key=lambda v: v.chave)


def arestas(todas):
    """[(nome, a, b, parte dona)] das cumeeiras, espigões e rincões da superfície final."""
    candidatas = []
    for parte in todas:
        for uv, _o, _u, _s, (pa, pb, pc), xy in parte.aguas:
            for i, (a, b) in enumerate(zip(xy, xy[1:] + xy[:1])):
                if uv[i][1] < 1e-6 and uv[(i + 1) % len(uv)][1] < 1e-6:
                    continue                                    # beiral
                candidatas.append(tuple((x, y, pa * x + pb * y + pc) for x, y in (a, b)))
    for i, parte in enumerate(todas):
        for outra in todas[i + 1:]:
            candidatas += _rincoes(parte, outra)
    # candidatas na mesma reta viram um intervalo só
    retas = []                                                  # [origem, direção, [(de, até)]]
    for a, b in candidatas:
        c = math.dist(a, b)
        if c < 1e-3:
            continue
        d = tuple((j - i) / c for i, j in zip(a, b))
        for reta in retas:
            o, u, intervalos = reta
            projetadas = [sum((q[k] - o[k]) * u[k] for k in range(3)) for q in (a, b)]
            if all(math.dist(q, tuple(o[k] + u[k] * s for k in range(3))) < 0.002
                   for q, s in zip((a, b), projetadas)):
                intervalos.append(tuple(sorted(projetadas)))
                break
        else:
            retas.append([a, d, [(0.0, c)]])
    saida = []
    for o, u, intervalos in retas:
        unidos = []
        for de, ate in sorted(intervalos):
            if unidos and de <= unidos[-1][1] + 0.002:
                unidos[-1][1] = max(unidos[-1][1], ate)
            else:
                unidos.append([de, ate])

        def em(s, o=o, u=u):
            return tuple(o[k] + u[k] * s for k in range(3))

        def no(s, em=em, u=u):
            nome, dona = _classe(em(s), u, todas)
            return (nome, dona) if nome else (None, None)

        for de, ate in unidos:
            n = max(1, math.ceil((ate - de) / 0.10))
            passo = (ate - de) / n
            amostras = [no(de + passo * (i + 0.5)) for i in range(n)]
            inicio = 0
            for i in range(1, n + 1):
                if i < n and amostras[i] == amostras[inicio]:
                    continue
                nome, dona = amostras[inicio]
                if nome:
                    pontas = []
                    for dentro, fora in ((de + passo * (inicio + 0.5), de + passo * inicio - passo / 2),
                                         (de + passo * (i - 0.5), de + passo * i + passo / 2)):
                        fora = min(max(fora, de), ate)
                        if no(fora) == (nome, dona):
                            dentro = fora
                        for _ in range(16):                     # onde exatamente a aresta começa ou acaba
                            meio_ = (dentro + fora) / 2
                            dentro, fora = (meio_, fora) if no(meio_) == (nome, dona) else (dentro, meio_)
                        pontas.append(dentro)
                    if pontas[1] - pontas[0] > 0.10:
                        saida.append((nome, em(pontas[0]), em(pontas[1]), dona))
                inicio = i
    return saida


def se_encontram(p, q):
    """As águas dos dois se cruzam? Telhados em alturas diferentes, sem se tocar, não se recortam."""
    outras = partes(q)
    return any(_rincoes(a, b) for a in partes(p) for b in outras)


def _posicoes(de, ate, maximo):
    """Pontos igualmente espaçados de ``de`` a ``ate``, nunca a mais de ``maximo``."""
    if ate - de < 1e-6:
        return [(de + ate) / 2]
    n = max(1, math.ceil((ate - de) / maximo - 1e-6))
    return [de + (ate - de) * i / n for i in range(n + 1)]


def _valor(p, chave, padrao):
    v = p.get(chave)
    return padrao if v is None else v


def _medidas(p, *chaves):
    valores = [p[c] for c in chaves]
    G._positivo(**dict(zip(chaves, valores)))
    return valores


def _passo(**valores):
    for nome, v in valores.items():
        if not v >= _MINIMO:
            raise ValueError(f"{nome} precisa ser de {_MINIMO:.2f} m ou mais")


def pecas_telhado(p, vizinhos=(), lista=None):
    """[(faces, cor)] do telhado montado. ``forma`` plana não passa por aqui.

    ``vizinhos``: parâmetros dos telhados que se unem a este, nas mesmas coordenadas.
    ``lista``: se dada, recebe ("madeira", peça, b, h, comprimento), ("área", m²),
    ("capa", m) e ("rincão", m) para o levantamento.
    """
    lista = [] if lista is None else lista
    o = p["beiral"]
    minhas = partes(p)
    todas = minhas + [parte for v in vizinhos for parte in partes(v)]
    z = p["z"] + p["base"]
    pecas = []

    # águas deste telhado, cada uma com o que as outras partes cobrem, em coordenadas (u, s)
    aguas = []
    for parte in minhas:
        for uv, origem, u, s, plano, xy in parte.aguas:
            coberturas = []
            for q in todas:
                if q is parte:
                    continue
                # empate (águas no mesmo plano): fica com a parte de chave menor
                semiplanos = _coberto_por(plano, q, 1e-4 if parte.chave < q.chave else -1e-4)
                coberturas.append([(a * u[0] + b * u[1], a * s[0] + b * s[1], c - a * origem[0] - b * origem[1])
                                   for a, b, c in semiplanos])
            t = math.hypot(plano[0], plano[1])             # cada água com a sua inclinação
            aguas.append((uv, origem, u, s, coberturas, parte, xy, t, 1 / math.hypot(1.0, t)))

    def laje(poligono, agua, n0, n1, cor, peca=None, secao=None):
        """Sólido sobre uma água entre as distâncias n0 e n1 (perpendiculares a ela)."""
        _uv, origem, u, s, coberturas, _parte, _xy, t, cos = agua
        for pedaco in _visivel(poligono, coberturas):
            if peca:
                us, ss = [q[0] for q in pedaco], [q[1] for q in pedaco]
                comprimento = (max(ss) - min(ss)) / cos if peca == "caibro" else max(us) - min(us)
                if comprimento < 0.10:                      # sobra de recorte, não é peça
                    continue
                lista.append(("madeira", peca, *secao, comprimento))
            base = [(origem[0] + u[0] * a + s[0] * b, origem[1] + u[1] * a + s[1] * b, z + b * t + n0 / cos)
                    for a, b in pedaco]
            pecas.append((G.extrusao(base, (0.0, 0.0, (n1 - n0) / cos)), cor))

    def terca(poligono, agua, h, secao):
        """Terça: o topo acompanha a água, a face de baixo é reta (em nível), para assentar na tesoura."""
        _uv, origem, u, s, coberturas, _parte, _xy, t, cos = agua
        if not poligono:
            return
        baixo = z + min(q[1] for q in poligono) * t - (h + _FOLGA) / cos
        for pedaco in _visivel(poligono, coberturas):
            us = [q[0] for q in pedaco]
            if max(us) - min(us) < 0.10:                            # sobra de recorte, não é peça
                continue
            lista.append(("madeira", "terça", *secao, max(us) - min(us)))
            if _area_sinal(pedaco) < 0:
                pedaco = pedaco[::-1]
            topo = [(origem[0] + u[0] * a + s[0] * b, origem[1] + u[1] * a + s[1] * b, z + b * t - _FOLGA / cos)
                    for a, b in pedaco]
            # (u, s) é destro como (x, y): o contorno anti-horário continua anti-horário
            chao = [(x, y, baixo) for x, y, _z in topo]
            faces = [chao[::-1], topo]
            for i in range(len(topo)):
                j = (i + 1) % len(topo)
                faces.append([chao[i], chao[j], topo[j], topo[i]])
            pecas.append((faces, _TERCA))

    # ---- caibros, ripas, telhas ---------------------------------------------
    espessura, largura_telha, galga_telha, cor_telha = TELHAS.get(p.get("telha")) or TELHAS["cerâmica romana"]
    espessura = p.get("telha_espessura") or espessura
    largura_telha = p.get("telha_largura") or largura_telha
    galga = p.get("galga") or galga_telha
    _passo(galga=galga, largura_da_telha=largura_telha)
    G._positivo(espessura_da_telha=espessura)
    nivel = 0.0                               # topo da última camada colocada

    def limites(poligono):
        us, ss = [q[0] for q in poligono], [q[1] for q in poligono]
        return min(us), max(us), max(ss)

    if _valor(p, "caibros", True):
        b, h = _medidas(p, "caibro_largura", "caibro_altura")
        _passo(caibro_espacamento=p["caibro_espacamento"])
        for agua in aguas:
            de, ate, _alto = limites(agua[0])
            for u in _posicoes(de + b / 2, ate - b / 2, p["caibro_espacamento"]):
                laje(_faixa(agua[0], 0, u - b / 2, u + b / 2), agua, 0.0, h, _CAIBRO, "caibro", (b, h))
        nivel = h + _FOLGA

    if _valor(p, "ripas", True):
        b, h = _medidas(p, "ripa_largura", "ripa_altura")
        for agua in aguas:
            cos = agua[8]
            largura = b * cos
            alto = limites(agua[0])[2]
            if alto < largura:
                continue
            inicio = [i * galga * cos for i in range(int((alto - largura) / (galga * cos)) + 1)]
            if alto - largura - inicio[-1] > largura:
                inicio.append(alto - largura)             # última ripa junto à cumeeira
            for s in inicio:
                laje(_faixa(agua[0], 1, s, s + largura), agua, nivel, nivel + h, _RIPA, "ripa", (b, h))
        nivel += h + _FOLGA

    for agua in aguas:
        lista.append(("área", sum(_area(q) for q in _visivel(agua[0], agua[4])) / agua[8]))

    linhas_3d = arestas(todas)
    minha_chave = str(p.get("id", ""))
    for nome, a, b, dona in linhas_3d:
        if dona.chave[0] == minha_chave:
            lista.append(("rincão" if nome == "rincão" else "capa", math.dist(a, b)))

    desenho = p.get("telhas", "fiadas")
    if desenho != "sem telhas":
        for agua in aguas:
            passo = galga * agua[8]
            de, ate, alto = limites(agua[0])
            for i in range(math.ceil(alto / passo - 1e-6)):
                fiada = _faixa(agua[0], 1, i * passo, (i + 1) * passo - 0.004)
                if not fiada:
                    continue
                if desenho == "fiadas":
                    laje(fiada, agua, nivel, nivel + espessura, cor_telha)
                    continue
                for k in range(math.ceil((ate - de) / largura_telha - 1e-6)):
                    laje(_faixa(fiada, 0, de + k * largura_telha, de + (k + 1) * largura_telha - 0.003), agua,
                         nivel, nivel + espessura, cor_telha)
        # capas de cumeeira e espigão: uma faixa de cada água que encosta na aresta
        for nome, a, b, _dona in linhas_3d:
            if nome == "rincão":
                continue
            for agua in aguas:
                faixa = _capa(agua, a, b, z)
                if faixa:
                    laje(faixa, agua, nivel + espessura + _FOLGA, nivel + 2 * espessura + _FOLGA, _CAPA)

    # ---- terças, cumeeira, espigões e rincões --------------------------------
    altura_terca = 0.0
    if _valor(p, "tercas", True):
        b, h = _medidas(p, "terca_largura", "terca_altura")
        _passo(terca_espacamento=p["terca_espacamento"])
        for agua in aguas:
            cos = agua[8]
            largura = b * cos
            alto = limites(agua[0])[2]
            apoio = min(o, alto / 2)
            uma = len(agua[5].aguas) == 1
            posicoes = _posicoes(apoio, alto - apoio if uma else alto, p["terca_espacamento"] * cos)
            if not uma:
                posicoes = posicoes[:-1]                       # no alto vai a cumeeira
            for s in posicoes:
                s = min(max(s, largura / 2), alto - largura / 2)
                terca(_faixa(agua[0], 1, s - largura / 2, s + largura / 2), agua, h, (b, h))
            altura_terca = max(altura_terca, h + b * cos * cos * agua[7])    # o fundo reto desce mais no alto
        bc, hc = _medidas(p, "cumeeira_largura", "cumeeira_altura")
        for nome, a, c, dona in linhas_3d:
            if dona.chave[0] != minha_chave:
                continue
            larg, alt = (bc, hc) if nome == "cumeeira" else (b, h)
            # o topo desce pela água mais íngreme que encosta na aresta
            t = max((math.hypot(pa, pb) for parte in todas for _uv, _o, _u, _s, (pa, pb, pc), _xy in parte.aguas
                     if all(abs(pa * x + pb * y + pc - h_) < 0.003 for x, y, h_ in (a, c))), default=0.0)
            pecas.append((_viga(a, c, larg, alt, larg / 2 * t + _FOLGA), _TERCA))
            lista.append(("madeira", nome, larg, alt, math.dist(a, c)))

    # ---- tesouras -------------------------------------------------------------
    if p.get("tesoura", "nenhuma") != "nenhuma":
        for parte in minhas:
            outras = [q for q in todas if q is not parte]
            pecas += _tesouras(p, parte, outras, altura_terca, lista)
    return pecas


def _viga(a, c, b, h, desce):
    """Viga de seção a prumo cujo topo corre ``desce`` abaixo da aresta a-c."""
    dx, dy = c[0] - a[0], c[1] - a[1]
    d = math.hypot(dx, dy)
    nx, ny = -dy / d * b / 2, dx / d * b / 2
    base = [(a[0] - nx, a[1] - ny, a[2] - desce - h), (c[0] - nx, c[1] - ny, c[2] - desce - h),
            (c[0] + nx, c[1] + ny, c[2] - desce - h), (a[0] + nx, a[1] + ny, a[2] - desce - h)]
    return G.extrusao(base, (0.0, 0.0, h))


def _capa(agua, a, b, z, largura=0.12):
    """A faixa desta água junto à aresta 3D a-b, em (u, s); vazia se a aresta não é dela."""
    uv, origem, u, s, _coberturas, _parte, _xy, t, _cos = agua
    local = []
    for x, y, h in (a, b):
        du, ds = (x - origem[0]) * u[0] + (y - origem[1]) * u[1], (x - origem[0]) * s[0] + (y - origem[1]) * s[1]
        if abs(z + ds * t - h) > 0.003:
            return []
        local.append((du, ds))
    (u1, s1), (u2, s2) = local
    c = math.dist(*local)
    du, ds = (u2 - u1) / c, (s2 - s1) / c
    nu, ns = -ds, du
    centro = (sum(q[0] for q in uv) / len(uv), sum(q[1] for q in uv) / len(uv))
    if nu * (centro[0] - u1) + ns * (centro[1] - s1) < 0:
        nu, ns = -nu, -ns                               # normal para dentro da água
    faixa = _recortar(uv, nu, ns, nu * u1 + ns * s1 + largura)
    faixa = _recortar(faixa, -du, -ds, -(du * u1 + ds * s1)) if faixa else []
    return _recortar(faixa, du, ds, du * u2 + ds * s2) if faixa else []


def barras_da_tesoura(modelo, apoio_a, apoio_b, banzo, uma_agua=False, centro=None):
    """Linhas de eixo [(a, b)] em (transversal, altura). ``banzo(x)`` é a altura do banzo superior."""
    z0 = banzo(apoio_a) if uma_agua else min(banzo(apoio_a), banzo(apoio_b))
    vao = apoio_b - apoio_a
    if centro is None or uma_agua:
        centro = apoio_b if uma_agua else (apoio_a + apoio_b) / 2
    meia, outra = centro - apoio_a, apoio_b - centro             # diferentes quando as inclinações são

    def baixo(x):
        return (x, z0)

    def alto(x):
        return (x, banzo(x))

    barras = [(baixo(apoio_a), baixo(apoio_b)), (alto(apoio_a), alto(centro))]
    if not uma_agua:
        barras.append((alto(centro), alto(apoio_b)))
        barras += [(baixo(x), alto(x)) for x in (apoio_a, apoio_b)   # pontalete no apoio mais alto
                   if banzo(x) - z0 > 0.01]
    if modelo == "Fink" and not uma_agua:
        for lado, ponta, comprimento in ((1, apoio_a, meia), (-1, apoio_b, outra)):
            no = baixo(ponta + lado * vao / 3)
            barras += [(no, alto(ponta + lado * comprimento / 2)), (no, alto(centro))]
        return barras
    if modelo == "simples" and not uma_agua:
        barras.append((baixo(centro), alto(centro)))
        barras += [(baixo(centro), alto(apoio_a + meia / 2)), (baixo(centro), alto(apoio_b - outra / 2))]
        return barras
    pontas = ((1, apoio_a, meia),) if uma_agua else ((1, apoio_a, meia), (-1, apoio_b, outra))
    for lado, ponta, comprimento in pontas:
        n = max(2, math.ceil(comprimento / 1.5 - 1e-6))   # a folga evita um painel a mais por arredondamento
        x = [ponta + lado * comprimento * k / n for k in range(n + 1)]
        for k in range(1, n):
            barras.append((baixo(x[k]), alto(x[k])))
            # Howe: diagonal desce do apoio para o centro; Pratt: ao contrário
            barras.append((alto(x[k]), baixo(x[k + 1])) if modelo != "Pratt" else (baixo(x[k]), alto(x[k + 1])))
    barras.append((baixo(centro), alto(centro)))               # pendural
    return barras


def _quadro(parte):
    """(origem, ao longo, para dentro, comprimento, vão, uma água?, tangentes das duas águas, tangentes
    das pontas em espigão) de uma parte retangular; None se ela não tem beirais paralelos."""
    c = parte.contorno
    if len(c) != 4:
        return None
    lados = [(c[(i + 1) % 4][0] - c[i][0], c[(i + 1) % 4][1] - c[i][1]) for i in range(4)]
    if any(abs(a[0] * b[0] + a[1] * b[1]) > 1e-6 for a, b in zip(lados, lados[1:])):
        return None
    comps = [math.hypot(*v) for v in lados]
    beirais = parte.beirais
    pares = [i for i in (0, 1) if i in beirais and i + 2 in beirais]
    if pares:
        i = max(pares, key=lambda k: comps[k])          # em quatro águas, a cumeeira no lado maior
    elif len(beirais) == 1:
        i = next(iter(beirais))
    else:
        return None
    u = (lados[i][0] / comps[i], lados[i][1] / comps[i])
    pontas = tuple(parte.t[k] if k in beirais else None for k in ((i - 1) % 4, (i + 1) % 4))
    uma = len(beirais) == 1
    return (c[i], u, (-u[1], u[0]), comps[i], comps[(i + 1) % 4], uma,
            (parte.t[i], None if uma else parte.t[(i + 2) % 4]), pontas)


def _tesouras(p, parte, outras, altura_terca, lista):
    quadro = _quadro(parte)
    if quadro is None:
        return []
    origem, u, n, comp, vao, uma, (t1, t2), (ponta_inicio, ponta_fim) = quadro
    b, h = _medidas(p, "tesoura_largura", "tesoura_altura")
    _passo(tesoura_espacamento=p["tesoura_espacamento"])
    o = p["beiral"]
    apoio_a, apoio_b = o, vao - o
    if apoio_b - apoio_a < 1.0:
        raise ValueError("vão pequeno demais para tesoura")
    def desce(t):
        return (altura_terca + h / 2) * math.hypot(1.0, t) + 2 * _FOLGA

    # onde fica a cumeeira (fora do meio quando as duas águas têm inclinações diferentes)
    cume = vao / 2 if uma else t2 * vao / (t1 + t2)
    altura_cume = (vao / 2 if uma else cume) * t1
    centro = None if uma else (t2 * vao - desce(t2) + desce(t1)) / (t1 + t2)
    if centro is not None and not apoio_a + 0.3 <= centro <= apoio_b - 0.3:
        raise ValueError("inclinações diferentes demais para lançar tesoura")

    def mundo(l, tr, altura):
        return (origem[0] + u[0] * l + n[0] * tr, origem[1] + u[1] * l + n[1] * tr, parte.z + altura)

    def banzo(x):
        if uma:
            return x * t1 - desce(t1)
        return min(x * t1 - desce(t1), (vao - x) * t2 - desce(t2))

    # numa ponta em espigão a tesoura começa onde a água da ponta alcança a cumeeira
    de = altura_cume / ponta_inicio if ponta_inicio else o + b / 2
    ate = comp - (altura_cume / ponta_fim if ponta_fim else o + b / 2)
    if ate < de:
        de = ate = comp / 2
    pecas = []
    for l in _posicoes(de, ate, p["tesoura_espacamento"]):
        x, y, topo = mundo(l, cume, altura_cume)
        if any((q.altura(x, y) or -1e9) > topo + 1e-4 for q in outras):
            continue                                    # sob um telhado mais alto a tesoura não existe
        for (x1, z1), (x2, z2) in barras_da_tesoura(p["tesoura"], apoio_a, apoio_b, banzo, uma, centro):
            c = math.hypot(x2 - x1, z2 - z1)
            if c < 1e-3:
                continue
            nx, nz = -(z2 - z1) / c * h / 2, (x2 - x1) / c * h / 2
            face = [mundo(l - b / 2, x1 + nx, z1 + nz), mundo(l - b / 2, x2 + nx, z2 + nz),
                    mundo(l - b / 2, x2 - nx, z2 - nz), mundo(l - b / 2, x1 - nx, z1 - nz)]
            pecas.append((G.extrusao(face, (u[0] * b, u[1] * b, 0.0)), _TESOURA))
            lista.append(("madeira", "tesoura", b, h, c))
    return pecas


def levantamento(telhados, perda=10.0):
    """Lista de materiais de [(parâmetros, vizinhos)].

    Devolve (cortes, totais, telhas): cortes = [(peça, b, h, comprimento, quantidade)],
    totais = [(peça, b, h, metros com perda, m³ com perda)],
    telhas = [(telha, área m², telhas, capas de cumeeira, m de rincão)].
    """
    if not 0 <= perda <= 100:
        raise ValueError("perda entre 0 e 100%")
    fator = 1 + perda / 100
    cortes, por_telha = {}, {}
    for p, vizinhos in telhados:
        lista = []
        pecas_telhado(p, vizinhos, lista)
        nome = p.get("telha") if p.get("telha") in TELHAS else "cerâmica romana"
        chave = (nome, p.get("telha_largura") or TELHAS[nome][1], p.get("galga") or TELHAS[nome][2])
        soma = por_telha.setdefault(chave, [0.0, 0.0, 0.0])
        for item in lista:
            if item[0] == "madeira":
                corte = (item[1], round(item[2], 4), round(item[3], 4), round(item[4], 2))
                cortes[corte] = cortes.get(corte, 0) + 1
            else:
                soma[("área", "capa", "rincão").index(item[0])] += item[1]
    totais = {}
    for (peca, b, h, c), n in cortes.items():
        totais[(peca, b, h)] = totais.get((peca, b, h), 0.0) + c * n
    return ([(*k, n) for k, n in sorted(cortes.items())],
            [(*k, m * fator, m * fator * k[1] * k[2]) for k, m in sorted(totais.items())],
            [(nome, area, math.ceil(area / (largura * galga) * fator - 1e-9),
              math.ceil(capa / CAPA_UTIL * fator - 1e-9), rincao)
             for (nome, largura, galga), (area, capa, rincao) in sorted(por_telha.items())])
