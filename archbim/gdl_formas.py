# SPDX-License-Identifier: GPL-3.0-or-later
"""As formas do GDL: cada comando 3D vira um ``Corpo`` de faces planas; cortes e grupos usam o manifold3d."""
from __future__ import annotations

import math

import numpy as np

from core.triangulate import earcut

LONGE = 500.0                      # metros: o «infinito» dos cortes


class FormaErro(ValueError):
    pass


class Grupo(list):
    """Os corpos entre GROUP e ENDGROUP."""
    nome = None


class Corpo:
    """``faces``: [(contornos, material)], o primeiro contorno por fora e os outros são furos."""

    def __init__(self, faces=()):
        self.faces = [f for f in faces if len(f[0][0]) >= 3]

    def levar(self, m):
        pontos = [p for loops, _ in self.faces for c in loops for p in c]
        if not pontos:
            return self
        q = (np.asarray(pontos, float) @ m[:3, :3].T + m[:3, 3]).tolist()
        vira, i, faces = np.linalg.det(m[:3, :3]) < 0, 0, []
        for loops, mat in self.faces:
            novos = []
            for c in loops:
                trecho = [tuple(p) for p in q[i:i + len(c)]]
                novos.append(trecho[::-1] if vira else trecho)
                i += len(c)
            faces.append((novos, mat))
        return Corpo(faces)

    def triangulos(self):
        for loops, mat in self.faces:
            for t in triangular(loops):
                yield t, mat


def normal(pts):
    """Normal de Newell, com o tamanho igual ao dobro da área."""
    p = np.asarray(pts, float)
    q = np.roll(p, -1, axis=0)
    return np.array([np.sum((p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2])),
                     np.sum((p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0])),
                     np.sum((p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1]))])


def triangular(loops):
    fora = loops[0]
    if len(loops) == 1 and len(fora) == 3:
        return [tuple(fora)]
    n = normal(fora)
    eixo = int(np.argmax(np.abs(n)))
    u, v = [(1, 2), (2, 0), (0, 1)][eixo]
    pts = [p for c in loops for p in c]
    inicio, furos = len(fora), []
    for c in loops[1:]:
        furos.append(inicio)
        inicio += len(c)
    saida = []
    for a, b, c in earcut([(p[u], p[v]) for p in pts], furos or None):
        t = (pts[a], pts[b], pts[c])
        saida.append(t if np.dot(normal(t), n) >= 0 else t[::-1])
    return saida


def plana(loops, folga=2e-4) -> bool:
    p = np.asarray([q for c in loops for q in c], float)
    n = normal(loops[0])
    t = np.linalg.norm(n)
    return len(p) == 3 or t < 1e-12 or float(np.ptp(p @ (n / t))) < folga


# ---- Transformações ------------------------------------------------------------
def _rot(eixo, graus):
    x, y, z = np.asarray(eixo, float) / (np.linalg.norm(eixo) or 1.0)
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    m = np.eye(4)
    m[:3, :3] = [[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                 [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                 [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]]
    return m


def _mover(x, y, z):
    m = np.eye(4)
    m[:3, 3] = x, y, z
    return m


TRANSFORMACOES = {
    "add": lambda x, y, z: _mover(x, y, z), "addx": lambda d: _mover(d, 0, 0), "addy": lambda d: _mover(0, d, 0),
    "addz": lambda d: _mover(0, 0, d), "mul": lambda x, y, z: np.diag([x, y, z, 1.0]),
    "mulx": lambda k: np.diag([k, 1, 1, 1.0]), "muly": lambda k: np.diag([1, k, 1, 1.0]),
    "mulz": lambda k: np.diag([1, 1, k, 1.0]), "rotx": lambda a: _rot((1, 0, 0), a), "roty": lambda a: _rot((0, 1, 0), a),
    "rotz": lambda a: _rot((0, 0, 1), a), "rot": lambda x, y, z, a: _rot((x, y, z), a),
    "xform": lambda *v: np.vstack([np.reshape(v, (3, 4)), [0, 0, 0, 1.0]]),
}


def transformacao(nome, a):
    return TRANSFORMACOES[nome](*a)


# ---- Contornos -----------------------------------------------------------------
class Pincel:
    """O material e a resolução de arco em vigor."""

    def __init__(self, material, arco):
        self.material, self.arco = material, arco


def contornos(nos, arco, aberto=False):
    """[(x, y, s, extra)] com os códigos de arco -> [[(x, y, s, extra)]], sem repetir o ponto que fecha."""
    saida, atual, pronto = [], [], False
    x = y = 0.0
    dirx, diry, centro = 1.0, 0.0, (0.0, 0.0)

    def fechar():
        nonlocal atual, pronto
        if len(atual) > 1 and not aberto and _perto(atual[0], atual[-1]):
            atual.pop()
        if atual:
            saida.append(atual)
        atual, pronto = [], False

    def por(nx, ny, s, extra):
        nonlocal x, y, dirx, diry
        d = math.hypot(nx - x, ny - y)
        if atual and d > 1e-9:
            dirx, diry = (nx - x) / d, (ny - y) / d
        if not atual or d > 1e-6:
            atual.append((nx, ny, s, extra))
        x, y = nx, ny

    def girar(cx, cy, graus, s, extra):
        nonlocal dirx, diry
        r, a0 = math.hypot(x - cx, y - cy), math.atan2(y - cy, x - cx)
        n = arco(r, graus)
        for k in range(1, n + 1):
            a = a0 + math.radians(graus) * k / n
            por(cx + r * math.cos(a), cy + r * math.sin(a), s, extra)
        a, sinal = a0 + math.radians(graus), math.copysign(1, graus)
        dirx, diry = -math.sin(a) * sinal, math.cos(a) * sinal

    for px, py, cod, extra in nos:
        c = int(round(cod))
        if c < 0:
            if not pronto:
                por(px, py, c, extra)
            fechar()
            continue
        if pronto:                                      # depois de fechar com 700 ou círculo inteiro
            fechar()
        tipo, s = c // 100 * 100, c % 100
        if tipo == 0:
            por(px, py, s, extra)
        elif tipo == 100:
            por(x + px, y + py, s, extra)
        elif tipo == 200:
            por(x + px * math.cos(math.radians(py)), y + px * math.sin(math.radians(py)), s, extra)
        elif tipo == 300:
            por(x + px * dirx, y + px * diry, s, extra)
        elif tipo == 600:
            por(px, py, s, extra)
        elif tipo == 700:
            pronto = True
        elif tipo == 800:
            d = math.hypot(px, py) or 1.0
            dirx, diry = px / d, py / d
        elif tipo == 900:
            centro = (px, py)
        elif tipo == 1000:                              # arco tangente até o ponto
            dx, dy = px - x, py - y
            lado = dirx * dy - diry * dx
            if abs(lado) < 1e-9:
                por(px, py, s, extra)
            else:
                raio = (dx * dx + dy * dy) / (2 * lado)
                cx, cy = x - diry * raio, y + dirx * raio
                graus = math.degrees(math.atan2(py - cy, px - cx) - math.atan2(y - cy, x - cx)) % 360
                girar(cx, cy, graus if raio > 0 else graus - 360, s, extra)
        elif tipo == 2000:
            sinal = math.copysign(1, py)
            girar(x - diry * px * sinal, y + dirx * px * sinal, py, s, extra)
        elif tipo == 3000:
            cx, cy = centro
            graus = math.degrees(math.atan2(py - cy, px - cx) - math.atan2(y - cy, x - cx))
            girar(cx, cy, (graus + 180) % 360 - 180, s, extra)
        elif tipo == 4000:
            cx, cy = centro
            if abs(py) >= 360:
                if not atual or px:
                    fechar()
                    por(cx + px, cy, s, extra)
                girar(cx, cy, math.copysign(360, py), s, extra)
                pronto = True
            else:
                girar(cx, cy, py, s, extra)
        else:
            por(px, py, s, extra)                       # código que o manual não descreve: ponto comum
    fechar()
    return saida


def _perto(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-6


def nos(a, n, passo, extra=None):
    """Os ``n`` pontos do fim da lista: x, y, s e, se houver, o material."""
    n = int(n)
    if n < 1 or len(a) < n * passo:
        raise FormaErro(f"faltam pontos ({len(a)} valores para {n})")
    f = [a[i * passo:(i + 1) * passo] for i in range(n)]
    return [(p[0], p[1], p[2] if passo > 2 else 1, p[extra] if extra else None) for p in f]


def _area(c):
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(c, c[1:] + c[:1])) / 2


def _orientar(cs):
    """Por fora no sentido anti-horário, furos no horário; o dado de cada lado acompanha o ponto de saída."""
    saida = []
    for i, c in enumerate(c for c in cs if len(c) >= 3):
        if (_area(c) > 0) != (i == 0):
            c = [(*c[-1 - k][:2], *c[-2 - k if k + 1 < len(c) else -1][2:]) for k in range(len(c))]
        saida.append(c)
    if not saida:
        raise FormaErro("contorno sem área")
    return saida


def _recuar(c, d):
    """O contorno deslocado para dentro, cada lado com a sua distância (número ou lista)."""
    n = len(c)
    ds = d if isinstance(d, list) else [d] * n
    retas = []
    for i, (p, q) in enumerate(zip(c, c[1:] + c[:1])):
        t = math.hypot(q[0] - p[0], q[1] - p[1]) or 1.0
        nx, ny = -(q[1] - p[1]) / t, (q[0] - p[0]) / t
        retas.append((nx, ny, nx * p[0] + ny * p[1] + ds[i]))
    saida = []
    for i in range(n):
        (a, b, e), (c2, d2, f) = retas[i - 1], retas[i]
        det = a * d2 - b * c2
        if abs(det) < 1e-6:
            saida.append((c[i][0] + c2 * ds[i], c[i][1] + d2 * ds[i]))
        else:
            saida.append(((e * d2 - b * f) / det, (a * f - e * c2) / det))
    return saida


def _solido(aneis, tampas, lados):
    """Prisma por níveis. ``aneis``: [[contorno 3D]] por nível; ``lados(nivel, contorno, i)`` dá o material."""
    faces = []
    if tampas[0] is not None:
        faces.append(([c[::-1] for c in aneis[0]], tampas[0]))
    if tampas[1] is not None:
        faces.append((list(aneis[-1]), tampas[1]))
    for k, (baixo, cima) in enumerate(zip(aneis, aneis[1:])):
        for j, (b, c) in enumerate(zip(baixo, cima)):
            for i in range(len(b)):
                i2 = (i + 1) % len(b)
                quad = [b[i], b[i2], c[i2], c[i]]
                limpo = [p for q, p in enumerate(quad) if math.dist(p, quad[q - 1]) > 1e-7]
                if len(limpo) >= 3:
                    faces.append(([limpo], lados(k, j, i)))
    return Corpo(faces)


def _nivel(cs, z):
    return [[(p[0], p[1], z(p[0], p[1]) if callable(z) else z) for p in c] for c in cs]


def _prisma(pin, pts, z0, z1, topo=None, base=None, lado=None, graus=False):
    """Prisma entre duas alturas (números ou funções de x, y)."""
    m = pin.material
    topo, base, lado = (m if v is None else v for v in (topo, base, lado))
    cs = _orientar(contornos(pts, pin.arco))
    if not callable(z0) and not callable(z1) and z1 < z0:
        z0, z1 = z1, z0
    if not callable(z0) and not callable(z1) and z1 - z0 < 1e-9:
        return Corpo([(_nivel(cs, z0), topo)])
    baixo = cs
    if graus and any(p[3] and p[3][0] for c in cs for p in c):
        # o contorno é o da face de cima; o ângulo de cada lado abre ou fecha a de baixo
        baixo = [_recuar(c, [-(z1 - z0) * math.tan(math.radians(p[3][0])) if p[3] else 0.0 for p in c]) for c in cs]
    mats = [[(p[3][1] if isinstance(p[3], tuple) else p[3]) for p in c] for c in cs]
    return _solido([_nivel(baixo, z0), _nivel(cs, z1)], (base, topo),
                   lambda _k, j, i: lado if mats[j][i] is None else mats[j][i])


# ---- Formas simples ------------------------------------------------------------
def bloco(pin, a):
    x, y, z = a[:3]
    if x * y * z == 0:
        planos = [(x, y, lambda p, q: (p, q, 0.0)), (x, z, lambda p, q: (p, 0.0, q)), (y, z, lambda p, q: (0.0, p, q))]
        return Corpo([([[f(0, 0), f(u, 0), f(u, v), f(0, v)]], pin.material) for u, v, f in planos if u * v][:1])
    return _prisma(pin, [(0, 0, 1, None), (x, 0, 1, None), (x, y, 1, None), (0, y, 1, None)], 0.0, z)


def _circulo(pin, r):
    n = pin.arco(r)
    return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), 1, None) for i in range(n)]


def cilindro(pin, a):
    return _prisma(pin, _circulo(pin, a[1]), 0.0, a[0]) if a[1] > 0 else Corpo()


def cone(pin, a):
    h, r1, r2 = a[:3]
    t1, t2 = (0.0 if abs(v - 90) < 1e-6 or not 0 < v < 180 else 1 / math.tan(math.radians(v))
              for v in (a + [90, 90])[3:5])
    n = pin.arco(max(r1, r2))

    def anel(z, r, t):                                  # a ponta inclinada segue a parede do cone
        pts = []
        for i in range(n):
            c, s = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
            k = (r2 - r1) / h if h else 0.0
            rr = r / (1 - k * c * t) if abs(1 - k * c * t) > 1e-6 else r
            pts.append((rr * c, rr * s, z + rr * c * t))
        return [pts]
    if not h:
        return Corpo([([anel(0, max(r1, r2), 0)[0], *([anel(0, min(r1, r2), 0)[0][::-1]] if min(r1, r2) > 0 else [])],
                       pin.material)])
    return _solido([anel(0.0, r1, t1), anel(h, r2, t2)], (pin.material if r1 > 0 else None, pin.material if r2 > 0 else None),
                   lambda *_: pin.material)


def _girado(pin, perfil, n):
    """Superfície em volta de z a partir de [(raio, z)]."""
    aneis = [[[(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(n)]] for r, z in perfil]
    m = pin.material
    return _solido(aneis, (m if perfil[0][0] > 1e-9 else None, m if perfil[-1][0] > 1e-9 else None), lambda *_: m)


def esfera(pin, a):
    r, n = a[0], pin.arco(a[0])
    k = max(2, n // 2)
    return _girado(pin, [(r * math.sin(math.pi * i / k) if 0 < i < k else 0.0, -r * math.cos(math.pi * i / k))
                         for i in range(k + 1)], n)


def elipsoide(pin, a):
    h, r = a[:2]
    n = pin.arco(r)
    k = max(2, n // 4)
    return _girado(pin, [(r * math.cos(math.pi / 2 * i / k) if i < k else 0.0, h * math.sin(math.pi / 2 * i / k))
                         for i in range(k + 1)], n)


def cotovelo(pin, a):
    r1, ang, r2 = a[:3]
    n, k = pin.arco(r2), pin.arco(r1, ang)
    aneis = []
    for j in range(k + 1):
        t = math.radians(ang * j / k)
        anel = []
        for i in range(n):
            f = 2 * math.pi * i / n
            d = r1 - r2 * math.cos(f)                   # distância ao centro da curva, em (r1, 0, 0)
            anel.append((r1 - d * math.cos(t), r2 * math.sin(f), d * math.sin(t)))
        aneis.append([anel])
    return _solido(aneis, (pin.material, pin.material), lambda *_: pin.material)


def braco_cilindro(pin, a):
    r1, r2, comp, h, d, ang = a[:6]
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    perto, longe = [], []
    n = pin.arco(r2)
    for i in range(n):
        u, y = r2 * math.cos(2 * math.pi * i / n), d + r2 * math.sin(2 * math.pi * i / n)
        x0, z0 = -c * u, h + s * u                      # seção perpendicular ao braço, no eixo do tubo principal
        t = (math.sqrt(max(0.0, r1 * r1 - y * y)) - x0) / (s or 1.0)
        perto.append((x0 + s * t, y, z0 + c * t))
        longe.append((x0 + s * comp, y, z0 + c * comp))
    return _solido([[perto], [longe]], (pin.material, pin.material), lambda *_: pin.material)


def braco_elipsoide(pin, a):
    comp, r1, r2, h, d = a[:5]
    n = pin.arco(r2)
    p = [(r2 * math.cos(2 * math.pi * i / n), d + r2 * math.sin(2 * math.pi * i / n)) for i in range(n)]
    return _solido([[[(x, y, h * math.sqrt(max(0.0, 1 - (x * x + y * y) / (r1 * r1)))) for x, y in p]],
                    [[(x, y, comp) for x, y in p]]], (pin.material, pin.material), lambda *_: pin.material)


def malha(pin, a):
    lx, ly, m, n = a[0], a[1], int(a[2]), int(a[3])
    z = a[5:5 + m * n]
    if len(z) < m * n or m < 2 or n < 2:
        raise FormaErro("faltam alturas")
    P = [[(lx * i / (m - 1), ly * j / (n - 1), z[j * m + i]) for i in range(m)] for j in range(n)]
    mat, faces = pin.material, []
    for j in range(n - 1):
        for i in range(m - 1):
            faces.append(([[P[j][i], P[j][i + 1], P[j + 1][i + 1], P[j + 1][i]]], mat))
    borda = (P[0] + [l[-1] for l in P[1:]] + P[-1][-2::-1] + [l[0] for l in P[-2:0:-1]])
    chao = [(x, y, 0.0) for x, y, _ in borda]
    faces.append(([chao[::-1]], mat))
    for i in range(len(borda)):
        i2 = (i + 1) % len(borda)
        faces.append(([[chao[i], chao[i2], borda[i2], borda[i]]], mat))
    return Corpo(faces)


# ---- Prismas -------------------------------------------------------------------
def prisma(pin, a):
    return _prisma(pin, nos(a[2:], a[0], 2), 0.0, a[1])


def prisma_(pin, a):
    return _prisma(pin, nos(a[2:], a[0], 3), 0.0, a[1])


def cprisma_(pin, a):
    return _prisma(pin, nos(a[5:], a[3], 3), 0.0, a[4], a[0], a[1], a[2])


def _cprisma_n(com_mascara):
    def f(pin, a):
        k = 4 if com_mascara else 3
        crus = a[k + 2:]
        n = int(a[k])
        if len(crus) < n * 5:
            raise FormaErro("faltam pontos")
        pts = [(crus[i * 5], crus[i * 5 + 1], crus[i * 5 + 3], (crus[i * 5 + 2], crus[i * 5 + 4])) for i in range(n)]
        return _prisma(pin, pts, 0.0, a[k + 1], a[0], a[1], a[2], graus=True)
    return f


def bprisma_(pin, a):
    """O CPRISM_ enrolado num cilindro paralelo a y: a face de cima vai em faixas."""
    from shapely.geometry import Polygon, box
    topo, base, lado, n, h, raio = a[:6]
    cs = _orientar(contornos(nos(a[6:], n, 3), pin.arco))
    poli = Polygon([p[:2] for p in cs[0]], [[p[:2] for p in c] for c in cs[1:]]).buffer(0)
    x0, _, x1, _ = poli.bounds
    k = max(1, pin.arco(raio + max(h, 0), math.degrees((x1 - x0) / raio)))
    cortes = [x0 + (x1 - x0) * i / k for i in range(k + 1)]

    def curva(x, y, z):
        return ((raio + z) * math.sin(x / raio), y, (raio + z) * math.cos(x / raio) - raio)
    faces = []
    for xa, xb in zip(cortes, cortes[1:]):
        for g in getattr(peca := poli.intersection(box(xa, -LONGE * 9, xb, LONGE * 9)), "geoms", [peca]):
            if g.geom_type != "Polygon" or g.area < 1e-12:
                continue
            aneis = _orientar([[(*p, 1, None) for p in list(r.coords)[:-1]] for r in (g.exterior, *g.interiors)])
            for z, mat, vira in ((h, topo, False), (0.0, base, True)):
                loops = [[curva(p[0], p[1], z) for p in c] for c in aneis]
                faces.append(([c[::-1] for c in loops] if vira else loops, mat))
    for c in cs:
        for p, q in zip(c, c[1:] + c[:1]):
            ts = sorted({0.0, 1.0, *((x - p[0]) / (q[0] - p[0]) for x in cortes
                                     if abs(q[0] - p[0]) > 1e-9 and 1e-9 < (x - p[0]) / (q[0] - p[0]) < 1 - 1e-9)})
            e = [(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t) for t in ts]
            for u, v in zip(e, e[1:]):
                faces.append(([[curva(*u, 0.0), curva(*v, 0.0), curva(*v, h), curva(*u, h)]], lado))
    return Corpo(faces)


def _fprisma(status):
    def f(pin, a):
        topo, base, lado, morro, n, esp, ang, alto = a[:8]
        cs = _orientar(contornos(nos(a[9 if status else 8:], n, 3), pin.arco))
        sinal, esp = math.copysign(1.0, esp), abs(esp)
        if ang:
            degraus = [(alto / math.tan(math.radians(ang)), alto)]
        else:
            k = max(2, pin.arco(alto, 90))
            degraus = [(alto * (1 - math.cos(math.pi / 2 * i / k)), alto * math.sin(math.pi / 2 * i / k)) for i in range(1, k + 1)]
        aneis = [_nivel(cs, 0.0), _nivel(cs, sinal * (esp - alto))]
        for d, z in degraus if alto > 0 else ():
            aneis.append([[(x, y, sinal * (esp - alto + z)) for x, y in _recuar(c, d)] for c in cs])
        return _solido(aneis, (base, topo), lambda k, *_: lado if k == 0 else morro)
    return f


def _plano(xb, yb, xe, ye, h, ang):
    c = math.hypot(xe - xb, ye - yb)
    if c < 1e-9:
        raise FormaErro("a linha de referência tem tamanho zero")
    nx, ny, t = -(ye - yb) / c, (xe - xb) / c, math.tan(math.radians(ang))
    return (lambda x, y: h + t * ((x - xb) * nx + (y - yb) * ny)), nx, ny


def sprisma_(pin, a):
    z, *_ = _plano(*a[4:8], a[8], a[9])
    return _prisma(pin, nos(a[10:], a[3], 3), lambda x, y: 0.0, z, a[0], a[1], a[2])


def _sprisma_n(com_mascara):
    def f(pin, a):
        k = 5 if com_mascara else 4
        n = a[k - 1]
        cima, baixo = _plano(*a[k:k + 6])[0], _plano(*a[k + 6:k + 12])[0]
        return _prisma(pin, nos(a[k + 12:], n, 4, 3), baixo, cima, a[0], a[1], a[2])
    return f


def _laje(passo, cor):
    def f(pin, a):
        mats = a[:3] if cor else [None] * 3
        n, h, *r = a[3:] if cor else a
        n = int(n)
        if len(r) < n * passo:
            raise FormaErro("faltam pontos")
        cs, atual = [], []
        for i in range(n):
            p = r[i * passo:(i + 1) * passo]
            atual.append((p[0], p[1], 1, p[2]))
            if passo == 4 and p[3] < 0 or i == n - 1:
                if len(atual) > 1 and _perto(atual[0], atual[-1]):
                    atual.pop()
                cs.append(atual)
                atual = []
        alturas = {(round(p[0], 6), round(p[1], 6)): p[3] for c in cs for p in c}

        def z(x, y):
            return alturas[round(x, 6), round(y, 6)]
        cs = _orientar(cs)
        m = [pin.material if v is None else v for v in mats]
        baixo, cima = _nivel(cs, z), _nivel(cs, lambda x, y: z(x, y) + h)
        if h < 0:
            baixo, cima = cima, baixo
        return _solido([baixo, cima], (m[1], m[0]), lambda *_: m[2])
    return f


def telhado_(pin, a):
    topo, base, lado, n = a[:4]
    ang, esp = a[9], a[10]
    z, nx, ny = _plano(*a[4:9], ang)
    k = len(a[11:]) // int(n)
    crus = a[11:]
    pts = [(crus[i * k], crus[i * k + 1], crus[i * k + 3], crus[i * k + 4] if k > 4 else None) for i in range(int(n))]
    cs = _orientar(contornos(pts, pin.arco))
    s, c = math.sin(math.radians(ang)), math.cos(math.radians(ang))
    baixo = _nivel(cs, z)
    cima = [[(p[0] - nx * s * esp, p[1] - ny * s * esp, p[2] + c * esp) for p in q] for q in baixo]
    return _solido([baixo, cima], (base, topo), lambda _k, j, i: lado if cs[j][i][3] is None else cs[j][i][3])


# ---- Paredes, vigas --------------------------------------------------------------
def _caixa(p, q, mat):
    (x0, y0, z0), (x1, y1, z1) = p, q
    return _solido([[[(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]] for z in (z0, z1)], (mat, mat), lambda *_: mat)


def _parede(tem_y, viga=False, soleira=False):
    def f(pin, a):
        esq, dirt, *r = a
        if viga:
            vert, topo, base, h, *r = r
        elif tem_y:
            vert, topo, h, *r = r
            base = topo
        else:
            vert, h, *r = r
            topo = base = vert
        xs, r = r[:4], r[4:]
        ys = [0.0] * 4
        if tem_y or viga:
            ys, r = r[:4], r[4:]
        t, r = r[0], r[1:]
        if tem_y:
            r = r[3:]                                   # raio e toras: a parede sai reta e lisa
        elif _parede_curva in pin.__dict__:
            r = r[1:]
        r = r[4:]                                       # máscaras
        frente = [(xs[0], ys[0]), (xs[1], ys[1])]
        fundo = [(xs[2], ys[2] + (0 if any(ys) else t)), (xs[3], ys[3] + (0 if any(ys) else t))]
        planta = [*frente, *fundo]
        if _area(planta) < 0:
            planta = planta[::-1]
        corpo = _solido([[[(x, y, z) for x, y in planta]] for z in (0.0, h)], (base, topo),
                        lambda _k, _j, i: (esq, vert, dirt, vert)[i])
        if viga or not r:
            return corpo
        n, r = int(r[0]), r[1:]
        passo = 6 if soleira else 5
        lado = [p[1] for p in planta]
        furos = Grupo(_caixa((min(v[0], v[2]), min(lado) - 1, min(v[1], v[3])), (max(v[0], v[2]), max(lado) + 1, max(v[1], v[3])), vert)
                      for v in (r[i * passo:(i + 1) * passo] for i in range(n)))
        r = r[n * passo:]
        corpos = booleana("-", Grupo([corpo]), furos, set()) if furos else [corpo]
        m, r = (int(r[0]), r[1:]) if r else (0, r)
        for i in range(m):
            pa, pb, pc, pd = r[i * 4:i * 4 + 4]
            corpos = [q for c in corpos for q in _cortar_plano(c, np.array([-pa, -pb, -pc]), -pd, set())]
        return Corpo([fc for c in corpos for fc in c.faces])
    return f


_parede_curva = "curva"


def _parede_bw(pin, a):
    reto = Pincel(pin.material, pin.arco)
    reto.__dict__[_parede_curva] = True
    return _parede(False)(reto, a)


# ---- Formas de contorno ----------------------------------------------------------
def extrusao(pin, a):
    n, dx, dy, dz, mascara = a[:5]
    pts = nos(a[5:], n, 3)
    mascara, m = int(mascara), pin.material
    if not mascara & 3 and not _perto(pts[0], pts[-1]):    # contorno aberto: só a superfície
        c = [p for q in contornos(pts, pin.arco, aberto=True) for p in q]
        faces = [([[(p[0], p[1], 0.0), (q[0], q[1], 0.0), (q[0] + dx, q[1] + dy, dz), (p[0] + dx, p[1] + dy, dz)]], m)
                 for p, q in zip(c, c[1:] + (c[:1] if mascara & 4 else []))]
        return Corpo(faces)
    cs = _orientar(contornos(pts, pin.arco))
    topo = [[(p[0] + dx, p[1] + dy, dz) for p in c] for c in cs]
    return _solido([_nivel(cs, 0.0), topo], (m if mascara & 1 else None, m if mascara & 2 else None), lambda *_: m)


def piramide(pin, a):
    c = _orientar(contornos(nos(a[3:], a[0], 3), pin.arco))
    m = pin.material
    return _solido([_nivel(c, 0.0), [[(0.0, 0.0, a[1])] * len(q) for q in c]], (m if int(a[2]) & 1 else None, None), lambda *_: m)


def _revolver(pin, cs, inicio, ang, fechado, tampas, material, mat_tampa):
    """Contornos (x, y) girados em volta de x; y vai para z."""
    volta = abs(ang) >= 360 - 1e-6
    raio = max(abs(p[1]) for c in cs for p in c)
    k = max(3 if volta else 1, pin.arco(raio, min(360.0, abs(ang))))
    giros = [math.radians(inicio + math.copysign(min(360.0, abs(ang)), ang) * i / k) for i in range(k + 1)]

    def ponto(p, t):
        return (p[0], p[1] * math.cos(t), p[1] * math.sin(t))
    faces = []
    for c in cs:
        for i in range(len(c) if fechado else len(c) - 1):
            p, q = c[i], c[(i + 1) % len(c)]
            for t, u in zip(giros, giros[1:]):
                if volta and u == giros[-1]:
                    u = giros[0]
                quad = [ponto(p, u), ponto(q, u), ponto(q, t), ponto(p, t)]
                limpo = [v for j, v in enumerate(quad) if math.dist(v, quad[j - 1]) > 1e-7]
                if len(limpo) >= 3:
                    faces.append(([limpo], material if p[3] is None else p[3]))
    if not fechado:
        c = cs[0]
        for p, bit, vira in ((c[0], 1, True), (c[-1], 2, False)):
            if tampas & bit and abs(p[1]) > 1e-9:
                disco = [ponto(p, t) for t in (giros[:-1] if volta else giros)] + ([] if volta else [(p[0], 0.0, 0.0)])
                faces.append(([disco[::-1] if vira else disco], mat_tampa))
    if not volta:
        perfil = cs if fechado else [[*cs[0], *[(x, 0.0) for x in (cs[0][-1][0], cs[0][0][0])]]]
        for t, bit, vira in ((giros[0], 4, False), (giros[-1], 8, True)):
            if tampas & bit:
                loops = [[v for j, v in enumerate(l) if math.dist(v, l[j - 1]) > 1e-7] for l in ([ponto(p, t) for p in c] for c in perfil)]
                faces.append(([l[::-1] for l in loops] if vira else loops, mat_tampa))
    return Corpo(faces)


def revolver(pin, a):
    n, ang, mascara = a[:3]
    pts = nos(a[3:], n, 3)
    c = [p for q in contornos(pts, pin.arco, aberto=True) for p in q]
    if len(c) < 2:
        raise FormaErro("perfil com menos de dois pontos")
    fechado = len(c) > 3 and _perto(c[0], c[-1])
    return _revolver(pin, [c[:-1] if fechado else c], 0.0, ang, fechado, int(mascara), pin.material, pin.material)


def _revolver_n(com_beta):
    def f(pin, a):
        n, inicio, ang, *r = a
        if com_beta:
            r = r[2:]
        mascara, lado, *r = r
        cs = _orientar(contornos(nos(r, n, 4, 3), pin.arco))
        return _revolver(pin, cs, inicio, ang, True, int(mascara), pin.material, lado)
    return f


def regrada(pin, a):
    n, mascara = int(a[0]), int(a[1])
    base = [(a[2 + 3 * i], a[3 + 3 * i], 0.0) for i in range(n)]
    topo = [tuple(a[2 + 3 * n + 3 * i:5 + 3 * n + 3 * i]) for i in range(n)]
    if n < 2 or len(topo[-1]) < 3:
        raise FormaErro("faltam pontos")
    m, faces = pin.material, []
    fecha = math.dist(base[0], base[-1]) < 1e-6 and math.dist(topo[0], topo[-1]) < 1e-6
    pares = list(zip(range(n), range(1, n))) + ([(n - 1, 0)] if mascara & 4 and not fecha else [])
    for i, j in pares:
        quad = [base[i], base[j], topo[j], topo[i]]
        limpo = [p for k, p in enumerate(quad) if math.dist(p, quad[k - 1]) > 1e-7]
        if len(limpo) >= 3:
            faces.append(([limpo], m))
    for c, bit, vira in ((base, 1, True), (topo, 2, False)):
        c = [p for k, p in enumerate(c) if math.dist(p, c[k - 1]) > 1e-7]
        if mascara & bit and len(c) >= 3 and np.linalg.norm(normal(c)) > 1e-10:
            faces.append(([c[::-1] if vira else c], m))
    return Corpo(faces)


def _uni(v):
    t = np.linalg.norm(v)
    if t < 1e-9:
        raise FormaErro("trecho de caminho com tamanho zero")
    return v / t


def varredura(pin, a):
    n, m, ang, escala, mascara = int(a[0]), int(a[1]), a[2], a[3], int(a[4])
    sec = [p[:2] for p in contornos(nos(a[5:], n, 3), pin.arco, aberto=True)[0]]
    r = a[5 + 3 * n:]
    cam = np.array([r[3 * i:3 * i + 3] for i in range(m)], float)
    cam -= cam[0].copy()                                # o caminho sai de onde a seção está
    fecha = _perto(sec[0], sec[-1])
    if fecha:
        sec = sec[:-1]
    trechos = [_uni(q - p) for p, q in zip(cam, cam[1:])]
    u, v, w = np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])
    aneis = []
    for i in range(m):
        t = trechos[0] if i == 0 else trechos[-1] if i == m - 1 else _uni(trechos[i - 1] + trechos[i])
        eixo, c = np.cross(w, t), float(np.dot(w, t))
        if np.linalg.norm(eixo) > 1e-9:
            g = _rot(eixo, math.degrees(math.atan2(np.linalg.norm(eixo), c)))[:3, :3]
            u, v = g @ u, g @ v
        w = t
        c, s, k = math.cos(math.radians(ang * i)), math.sin(math.radians(ang * i)), escala ** i
        aneis.append([[tuple(cam[i] + k * ((x * c - y * s) * u + (x * s + y * c) * v)) for x, y in sec]])
    return _tubo_de(pin, aneis, fecha or mascara & 4, (mascara & 1, mascara & 2), [None] * len(sec))


def _tubo_de(pin, aneis, fecha, tampas, mats, topo=None, base=None):
    m = pin.material
    corpo = _solido(aneis, tuple(None if not t or not fecha else (m if x is None else x) for t, x in zip(tampas, (base, topo))),
                    lambda _k, j, i: "" if not fecha and i == len(aneis[0][j]) - 1 else m if mats[i % len(mats)] is None else mats[i % len(mats)])
    if not fecha:                                       # seção aberta: tira o lado que fecharia
        corpo.faces = [f for f in corpo.faces if f[1] != ""]
    return corpo


def _tubo(variante):
    def f(pin, a):
        topo = base = None
        if variante == 2:
            topo, base, _corte, *a = a
        n, m, mascara = int(a[0]), int(a[1]), int(a[2])
        k = 4 if variante == 2 else 3
        q = 3 if variante == "a" else 4
        crus = nos(a[3:], n, k, 3 if variante == 2 else None)
        cs = contornos(crus, pin.arco, aberto=True)
        r = a[3 + n * k:]
        if m < 4 or len(r) < m * q:
            raise FormaErro("o caminho precisa de quatro pontos")
        cam = np.array([r[q * i:q * i + 3] for i in range(m)], float)
        giros = [r[q * i + 3] if q == 4 else 0.0 for i in range(m)]
        uteis = [0, 1, *(i for i in range(2, m) if np.linalg.norm(cam[i] - cam[i - 1]) > 1e-7 or i == m - 1)]
        cam, giros, m = cam[uteis], [giros[i] for i in uteis], len(uteis)
        fecha = all(_perto(c[0], c[-1]) for c in cs)
        if fecha:
            cs = [c[:-1] for c in cs]
        if abs(sum(_area(c) for c in cs[:1])) > 1e-12 and _area(cs[0]) < 0:
            cs = [[(*c[-1 - i][:2], *c[-2 - i if i + 1 < len(c) else -1][2:]) for i in range(len(c))] for c in cs]
        w, aneis = np.array([0.0, 0, 1]), []
        w_antes = None
        for i in range(1, m - 2):
            v = _uni(cam[i + 1] - cam[i])
            if math.hypot(v[0], v[1]) > 1e-6:
                w = _uni(np.array([0.0, 0, 1]) - v * v[2])
            elif w_antes is not None:
                w = _uni(w_antes - v * np.dot(w_antes, v)) if abs(np.dot(w_antes, v)) < 1 - 1e-6 else np.array([-1.0, 0, 0])
            else:
                w = np.array([-1.0, 0, 0]) if v[2] > 0 else np.array([1.0, 0, 0])
            u, w_antes = np.cross(w, v), w
            for ponta in (i, i + 1):                    # cada ponta do trecho cai no plano bissetor
                antes, depois = cam[ponta] - cam[ponta - 1], cam[ponta + 1] - cam[ponta]
                pa, pd = np.linalg.norm(antes), np.linalg.norm(depois)
                b = (antes / pa if pa > 1e-9 else v) + (depois / pd if pd > 1e-9 else v)
                if np.linalg.norm(b) < 1e-6 or abs(np.dot(_uni(b), v)) < 1e-3:
                    b = v
                g = math.radians(giros[ponta])
                cg, sg = math.cos(g), math.sin(g)
                anel = []
                for c in cs:
                    pts = []
                    for p in c:
                        x = cam[ponta] + (p[0] * cg - p[1] * sg) * u + (p[0] * sg + p[1] * cg) * w
                        pts.append(tuple(x - v * (np.dot(x - cam[ponta], b) / np.dot(v, b))))
                    anel.append(pts)
                if ponta == i and aneis:
                    continue                            # a junta já veio do trecho anterior
                aneis.append(anel)
        if len(cs) > 1 and not fecha:
            raise FormaErro("seção com furo precisa ser fechada")
        return _tubo_de(pin, aneis, fecha, (mascara & 1, mascara & 2), [p[3] for p in cs[0]], topo, base)
    return f


def coons(pin, a):
    n, m = int(a[0]), int(a[1])
    p = np.array(a[3:3 + 6 * (n + m)], float).reshape(-1, 3)
    c1, c2, c3, c4 = p[:n], p[n:2 * n], p[2 * n:2 * n + m], p[2 * n + m:]
    G = np.empty((n, m, 3))
    for i in range(n):
        s = i / (n - 1)
        for j in range(m):
            t = j / (m - 1)
            G[i, j] = ((1 - t) * c1[i] + t * c2[i] + (1 - s) * c3[j] + s * c4[j]
                       - ((1 - s) * (1 - t) * c1[0] + s * (1 - t) * c1[-1] + (1 - s) * t * c2[0] + s * t * c2[-1]))
    faces = []
    for i in range(n - 1):
        for j in range(m - 1):
            quad = [tuple(G[k]) for k in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
            limpo = [q for k, q in enumerate(quad) if math.dist(q, quad[k - 1]) > 1e-7]
            if len(limpo) >= 3:
                faces.append(([limpo], pin.material))
    return Corpo(faces)


def terreno(pin, a):
    """MASS: o contorno e as linhas de dentro numa triangulação só."""
    from shapely.geometry import MultiPoint, Point, Polygon
    from shapely.ops import triangulate
    topo, base, lado, n, m, mascara, h = a[:7]
    n, m = int(n), int(m)
    p = [a[7 + 4 * i:11 + 4 * i] for i in range(n + m)]
    borda = [q[:3] for q in p[:n]]
    if _perto(borda[0], borda[-1]):
        borda = borda[:-1]
    z = {(q[0], q[1]): q[2] for q in p}
    poli = Polygon([q[:2] for q in borda]).buffer(0)
    faces = []
    for t in triangulate(MultiPoint(list(z))):
        if poli.contains(Point(t.representative_point())):
            c = [(x, y, z[x, y]) for x, y in list(t.exterior.coords)[:-1]]
            faces.append(([c if normal(c)[2] > 0 else c[::-1]], topo))
    baixo = [(x, y, h) for x, y, _ in borda]            # a saia vai do contorno ao plano z = h
    if int(mascara) & 4 and any(abs(q[2] - h) > 1e-9 for q in borda):
        faces += [([[baixo[i - 1], baixo[i], tuple(borda[i]), tuple(borda[i - 1])]], lado) for i in range(len(borda))]
    if int(mascara) & 1:
        faces.append(([baixo[::-1]], base))
    return Corpo(faces)


# ---- Superfícies -----------------------------------------------------------------
def retangulo(pin, a):
    return Corpo([([[(0.0, 0.0, 0.0), (a[0], 0.0, 0.0), (a[0], a[1], 0.0), (0.0, a[1], 0.0)]], pin.material)])


def _poligono(passo):
    def f(pin, a):
        return Corpo([(_nivel(_orientar(contornos(nos(a[1:], a[0], passo), pin.arco)), 0.0), pin.material)])
    return f


def _plano3d(passo):
    def f(pin, a):
        cs, c = [], []
        for i in range(int(a[0])):
            p = a[1 + i * passo:1 + (i + 1) * passo]
            c.append(tuple(p[:3]))
            if passo == 4 and p[3] < 0:
                cs.append(c)
                c = []
        cs = [[p for i, p in enumerate(q) if math.dist(p, q[i - 1]) > 1e-7] for q in [*cs, c] if len(q) > 2]
        return Corpo([(cs, pin.material)]) if cs else Corpo()
    return f


def circulo(pin, a):
    return Corpo([([[(p[0], p[1], 0.0) for p in _circulo(pin, a[0])]], pin.material)])


def setor(pin, a):
    r, i, f = a[:3]
    ang = (f - i) % 360 or 360
    n = pin.arco(r, ang)
    pts = [(r * math.cos(math.radians(i + ang * k / n)), r * math.sin(math.radians(i + ang * k / n)), 0.0) for k in range(n + 1)]
    return Corpo([([[*pts, (0.0, 0.0, 0.0)]], pin.material)])


FORMAS = {
    "block": bloco, "brick": bloco, "cylind": cilindro, "sphere": esfera, "ellips": elipsoide, "cone": cone,
    "elbow": cotovelo, "armc": braco_cilindro, "arme": braco_elipsoide, "mesh": malha,
    "prism": prisma, "prism_": prisma_, "cprism_": cprisma_, "cprism_{2}": _cprisma_n(False),
    "cprism_{3}": _cprisma_n(True), "cprism_{4}": _cprisma_n(True), "bprism_": bprisma_,
    "fprism_": _fprisma(False), "hprism_": _fprisma(True), "sprism_": sprisma_, "sprism_{2}": _sprisma_n(False),
    "sprism_{3}": _sprisma_n(True), "sprism_{4}": _sprisma_n(True),
    "slab": _laje(3, False), "slab_": _laje(4, False), "cslab_": _laje(4, True),
    "croof_": telhado_, "croof_{2}": telhado_,
    "cwall_": _parede(False), "bwall_": _parede_bw, "xwall_": _parede(True), "xwall_{2}": _parede(True, soleira=True),
    "beam": _parede(False, viga=True),
    "extrude": extrusao, "pyramid": piramide, "revolve": revolver, "revolve{2}": _revolver_n(False),
    "revolve{3}": _revolver_n(True), "revolve{4}": _revolver_n(True), "revolve{5}": _revolver_n(True),
    "ruled": regrada, "ruled{2}": regrada, "sweep": varredura, "tube": _tubo(1), "tube{2}": _tubo(2), "tubea": _tubo("a"),
    "coons": coons, "coons{2}": coons, "mass": terreno, "mass{2}": terreno,
    "rect": retangulo, "poly": _poligono(2), "poly_": _poligono(3), "plane": _plano3d(3), "plane_": _plano3d(4),
    "circle": circulo, "arc": setor, "picture": lambda pin, a: retangulo(pin, a[1:]),
}


# ---- VERT, EDGE, PGON --------------------------------------------------------------
class Primitivas:
    def __init__(self):
        self.v, self.e, self.faces = [], [], []

    @staticmethod
    def aceita(nome):
        return nome.split("{")[0] in ("vert", "teve", "vect", "edge", "pgon", "pipg")

    def comando(self, nome, a, m, material):
        nome = nome.split("{")[0]
        if nome in ("vert", "teve"):
            self.v.append(tuple((m[:3, :3] @ np.array(a[:3], float) + m[:3, 3]).tolist()))
        elif nome == "edge":
            self.e.append((int(a[0]), int(a[1])))
        elif nome in ("pgon", "pipg"):
            if nome == "pipg":
                a = a[4:]
            n, status = int(a[0]), int(a[2])
            lados = [int(x) for x in a[-n:]] if n else []
            if status > 0 and status & 1:
                return
            loops, atual = [], []
            for k in [*lados, 0]:
                if k:
                    p, q = self.e[abs(k) - 1]
                    atual.append(self.v[(p if k > 0 else q) - 1])
                elif atual:
                    loops.append(atual)
                    atual = []
            if loops and len(loops[0]) > 2:
                self.faces.append((loops, material))

    def fechar(self):
        corpo, self.faces = Corpo(self.faces), []
        return corpo if corpo.faces else None


# ---- Cortes e operações entre sólidos ------------------------------------------------
def _manifold(corpo, materiais):
    """O corpo fechado no manifold3d, ou None se ele não fecha volume."""
    import manifold3d as m3
    indice, tris, ids = {}, [], []
    pts = []
    for t, mat in corpo.triangulos():
        k = []
        for p in t:
            c = (round(p[0], 6), round(p[1], 6), round(p[2], 6))
            if c not in indice:
                indice[c] = len(pts)
                pts.append(c)
            k.append(indice[c])
        if len(set(k)) == 3:
            tris.append(k)
            materiais.append(mat)
            ids.append(len(materiais) - 1)
    if len(tris) < 4:
        return None
    v, t = np.array(pts, float), np.array(tris, np.uint64)
    if np.einsum("ij,ij->i", v[t[:, 0]], np.cross(v[t[:, 1]], v[t[:, 2]])).sum() < 0:
        t = t[:, ::-1].copy()
    m = m3.Manifold(m3.Mesh64(vert_properties=v, tri_verts=t, face_id=np.array(ids, np.uint64)))
    return m if m.status() == m3.Error.NoError and not m.is_empty() else None


def _de_manifold(m, materiais):
    malha_ = m.to_mesh64()
    v, ids = malha_.vert_properties[:, :3].tolist(), malha_.face_id
    return Corpo([([[tuple(v[i]) for i in t]], materiais[int(ids[k])] if len(ids) else None)
                  for k, t in enumerate(malha_.tri_verts.tolist())])


def _cortar_aberto(corpo, op, mb):
    """Superfície aberta: cada triângulo vira uma lâmina, é cortado e só a face original fica."""
    import manifold3d as m3
    lamina = [[0, 1, 2], [5, 4, 3], [0, 3, 1], [1, 3, 4], [1, 4, 2], [2, 4, 5], [2, 5, 0], [0, 5, 3]]
    faces = []
    for tri, mat in corpo.triangulos():
        t = np.array(tri, float)
        n = np.cross(t[1] - t[0], t[2] - t[0])
        tamanho = np.linalg.norm(n)
        if tamanho < 1e-12:
            continue
        n /= tamanho
        v = np.vstack([t, t - n * 1e-4])
        m = m3.Manifold(m3.Mesh64(vert_properties=v, tri_verts=np.array(lamina, np.uint64),
                                  face_id=np.array([0] + [1] * 7, np.uint64)))
        r = (m - mb if op == "-" else m ^ mb).to_mesh64()
        for k in r.tri_verts.tolist():
            q = r.vert_properties[k, :3]
            if np.abs((q - t[0]) @ n).max() < 1e-6:
                faces.append(([[tuple(p) for p in q.tolist()]], mat))
    return Corpo(faces)


def booleana(op, a, b, avisos):
    """``a`` com ``b``: "+" une, "-" tira, "^" fica com o comum."""
    materiais = []

    def soma(g):
        total = None
        for c in g:
            m = _manifold(c, materiais)
            if m is None:
                return None
            total = m if total is None else total + m
        return total
    if op == "+" and (not a or not b):
        return Grupo([*a, *b])
    if not a or not b:
        return Grupo(a if op == "-" else ())
    ma, mb = soma(a), soma(b)
    if ma is None and mb is not None and op != "+":     # cada peça por si: a aberta é cortada face a face
        r = [_cortar_aberto(c, op, mb) if _manifold(c, []) is None else booleana(op, Grupo([c]), b, avisos) for c in a]
        return Grupo(c for g in r for c in (g if isinstance(g, Grupo) else [g]) if c.faces)
    if ma is None or mb is None:
        avisos.add("operação entre sólidos: uma das peças não fecha volume e ficou sem o corte")
        return Grupo([*a, *b] if op == "+" else a)
    r = ma + mb if op == "+" else ma - mb if op == "-" else ma ^ mb
    return Grupo([] if r.is_empty() else [_de_manifold(r, materiais)])


def _cortar_plano(corpo, n, d, avisos):
    """Fica o lado em que n·p >= d."""
    n = np.asarray(n, float)
    t = float(np.linalg.norm(n))
    n, d = n / t, d / t
    pts = np.array([p for loops, _ in corpo.faces for c in loops for p in c], float) @ n
    if pts.min() >= d - 1e-7:
        return [corpo]
    if pts.max() <= d + 1e-7:
        return []
    materiais = []
    m = _manifold(corpo, materiais)
    if m is not None:
        # a tampa nova não tem triângulo de origem: leva o material da primeira face
        r = m.trim_by_plane(n.tolist(), d)
        return [] if r.is_empty() else [_com_tampa(r, materiais, n, d)]
    faces = []
    for tri, mat in corpo.triangulos():                 # superfície aberta: corta triângulo a triângulo
        h = [float(np.dot(p, n)) - d for p in tri]
        c = []
        for i in range(3):
            j = (i + 1) % 3
            if h[i] >= 0:
                c.append(tri[i])
            if h[i] * h[j] < 0:
                k = h[i] / (h[i] - h[j])
                c.append(tuple(tri[i][x] + (tri[j][x] - tri[i][x]) * k for x in range(3)))
        if len(c) >= 3:
            faces.append(([c], mat))
    return [Corpo(faces)] if faces else []


def _com_tampa(r, materiais, n, d):
    malha_ = r.to_mesh64()
    v, ids = malha_.vert_properties[:, :3], malha_.face_id
    no_plano = np.abs(v @ n - d) < 1e-7
    faces = []
    for k, t in enumerate(malha_.tri_verts.tolist()):
        i = int(ids[k]) if len(ids) else 0
        mat = materiais[0] if i >= len(materiais) or no_plano[t].all() else materiais[i]
        faces.append(([[tuple(v[j].tolist()) for j in t]], mat))
    return Corpo(faces)


def cortador(nome, a, m, arco):
    """O corte pronto para aplicar: ``f(corpo, avisos) -> [corpos]``."""
    if nome.startswith("cutplane"):
        n, d = _plano_de_corte(nome, a)
        inv = np.linalg.inv(m)
        p = np.append(n, -d) @ inv                      # plano levado para o mundo
        return lambda corpo, avisos: _cortar_plano(corpo, p[:3], -p[3], avisos)
    comum = False
    if nome == "cutpoly":
        k = int(a[0])
        pts, r = [(a[1 + 2 * i], a[2 + 2 * i], 1, None) for i in range(k)], a[1 + 2 * k:]
        ferramenta = _tubo_infinito(pts, arco, r, -LONGE, LONGE)
    elif nome == "cutpolya":
        k, _status, d = int(a[0]), a[1], a[2]
        pts, r = nos(a[3:], k, 3), a[3 + 3 * k:]
        ferramenta = _tubo_infinito(pts, arco, r, d if d else -LONGE, LONGE)
    elif nome == "cutshape":
        ferramenta = _caixa((0.0, -LONGE, 0.0), (a[0], LONGE, LONGE), None)
    elif nome.startswith("cutform"):
        ferramenta, comum = _cutform(a, arco)
    else:
        raise FormaErro("corte ainda não tratado")
    ferramenta = ferramenta.levar(m)

    def cortar(corpo, avisos):
        # as faces abertas pelo corte levam o material do corpo
        f = Corpo([(loops, corpo.faces[0][1]) for loops, _ in ferramenta.faces])
        return booleana("^" if comum else "-", Grupo([corpo]), Grupo([f]), avisos)
    return cortar


def _plano_de_corte(nome, a):
    """(n, d): fica n·p >= d."""
    if nome == "cutplane{2}" or len(a) == 1:
        g = math.radians(a[0])
        return np.array([0.0, math.sin(g), -math.cos(g)]), 0.0
    if not a:
        return np.array([0.0, 0.0, -1.0]), 0.0
    x, y, z = (list(a) + [0.0, 0.0])[:3]
    lado = a[3] if len(a) > 3 else 0.0
    if len(a) > 2 and [x, y, z].count(0) == 1:          # três pontos nos eixos, um na origem: é o plano dos outros dois
        x, y, z = (0.0 if v else 1.0 for v in (x, y, z))
        n, d = np.array([x, y, z]), 0.0
        return (n, d) if lado else (-n, -d)
    n = np.array([1 / v if v else 0.0 for v in (x, y, z)])
    if not n.any():
        n, d = np.array([0.0, 0.0, 1.0]), 0.0
    else:
        d = 1.0
        ref = n[2] or n[0] or n[1]                      # «acima» é o sentido positivo do eixo
        if ref < 0:
            n, d = -n, -d
    return (n, d) if lado else (-n, -d)


def _tubo_infinito(pts, arco, vetor, z0, z1):
    cs = _orientar(contornos(pts, arco))
    v = np.array(vetor[:3], float) if len(vetor) >= 3 and any(vetor[:3]) else np.array([0.0, 0.0, 1.0])
    v = _uni(v)
    aneis = [[[(p[0] + v[0] * z, p[1] + v[1] * z, v[2] * z) for p in c] for c in cs] for z in (z0, z1)]
    return _solido(aneis, (0, 0), lambda *_: 0)


def _cutform(a, arco):
    n, metodo, status = int(a[0]), int(a[1]), int(a[2])
    rx, ry, rz, d = a[3:7]
    passo = (len(a) - 7) // n
    cs = _orientar(contornos(nos(a[7:], n, 4 if passo >= 4 and status & 256 else 3), arco))
    comum = bool(status & 32)
    semi, infinito = status & 24 == 16, status & 24 == 24
    if metodo == 1:
        v = _uni(np.array([rx, ry, rz], float))
        t0, t1 = (-LONGE, LONGE) if infinito else (d - LONGE, d) if semi else (0.0, d)
        aneis = [[[(p[0] + v[0] * t, p[1] + v[1] * t, v[2] * t) for p in c] for c in cs] for t in (t0, t1)]
    else:
        def ponta(p):
            return (rx, ry, rz) if metodo == 2 else (rx, p[1], rz)
        aneis = [_nivel(cs, 0.0), [[ponta(p) for p in c] for c in cs]]
        return Corpo(_solido(aneis, (0, 0 if metodo == 3 else None), lambda *_: 0).faces), comum
    return _solido(aneis, (0, 0), lambda *_: 0), comum
