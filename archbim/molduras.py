# SPDX-License-Identifier: GPL-3.0-or-later
"""Rodapés e rodatetos: modelos de perfil, varredura pelo traçado, ambientes e vãos.

Perfil: contorno em milímetros, x para fora da parede (0 = face da parede) e y para cima.
"""
from __future__ import annotations

import json
import math

from core.paths import user_log_dir

from . import geometria as G

ONDE = ("rodapé", "rodateto")


def _arco(cx, cy, r, de, ate, n=6):
    return [[round(cx + r * math.cos(math.radians(de + (ate - de) * i / n)), 1),
             round(cy + r * math.sin(math.radians(de + (ate - de) * i / n)), 1)] for i in range(n + 1)]


PRONTOS = {
    "reto 7 cm": ("rodapé", [[0, 0], [15, 0], [15, 70], [0, 70]]),
    "chanfrado 10 cm": ("rodapé", [[0, 0], [18, 0], [18, 85], [6, 100], [0, 100]]),
    "boleado 7 cm": ("rodapé", [[0, 0], [15, 0], [15, 55], *_arco(0, 55, 15, 15, 90, 5)]),
    "clássico 15 cm": ("rodapé", [[0, 0], [20, 0], [20, 100], [14, 106], [14, 118], [18, 124], [18, 132],
                                  [9, 140], [6, 150], [0, 150]]),
    "gola reta 7 cm": ("rodateto", [[0, 0], [10, 0], [70, 60], [70, 70], [0, 70]]),
    "meia-cana 8 cm": ("rodateto", [[0, 0], [8, 0], *_arco(80, 0, 72, 180, 90, 8)[1:], [80, 80], [0, 80]]),
    "escalonado 9 cm": ("rodateto", [[0, 0], [20, 0], [20, 30], [45, 30], [45, 60], [90, 60], [90, 90], [0, 90]]),
    "tabica 3 cm": ("rodateto", [[0, 0], [30, 0], [30, 30], [20, 30], [20, 10], [0, 10]]),
}


# ---- modelos do usuário ---------------------------------------------------
def _arquivo():
    return user_log_dir() / "molduras.json"


def meus_modelos() -> dict:
    try:
        lidos = json.loads(_arquivo().read_text(encoding="utf-8"))
        return {str(n): (o, validar(p)) for n, (o, p) in lidos.items() if o in ONDE}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def modelos() -> dict:
    """{nome: (onde, perfil em mm)}: os prontos e os do usuário."""
    return {**{n: (o, [list(p) for p in c]) for n, (o, c) in PRONTOS.items()}, **meus_modelos()}


def _gravar(todos):
    destino = _arquivo()
    novo = destino.with_suffix(".tmp")
    novo.write_text(json.dumps(todos, ensure_ascii=False, indent=1), encoding="utf-8")
    novo.replace(destino)


def salvar_modelo(nome, onde, perfil):
    nome = nome.strip()
    if not nome:
        raise ValueError("dê um nome ao modelo")
    if nome in PRONTOS:
        raise ValueError("esse nome é de um modelo que vem com o programa; escolha outro")
    _gravar({**meus_modelos(), nome: (onde, validar(perfil))})


def excluir_modelo(nome):
    _gravar({n: v for n, v in meus_modelos().items() if n != nome})


# ---- perfil ----------------------------------------------------------------
def _area(p):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


def _cruzam(a, b, c, d):
    def lado(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return lado(a, b, c) * lado(a, b, d) < -1e-9 and lado(c, d, a) * lado(c, d, b) < -1e-9


def validar(perfil, limite=2000):
    """O contorno encostado em x = 0 e y = 0, sem pontos repetidos; erro se não fecha uma figura."""
    try:
        pts = [[float(x), float(y)] for x, y in perfil]
    except (TypeError, ValueError):
        raise ValueError("o perfil tem um ponto inválido") from None
    if not all(math.isfinite(v) and abs(v) < limite for p in pts for v in p):
        raise ValueError(f"o perfil passa de {limite / 1000:g} metros ou tem um valor inválido")
    pts = [p for i, p in enumerate(pts) if math.dist(p, pts[i - 1]) > 0.05]
    n = len(pts)
    for i in range(n):
        for j in range(i + 2, n - (i == 0)):
            if _cruzam(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]):
                raise ValueError("as linhas do perfil se cruzam")
    if n < 3 or abs(_area(pts)) < 1.0:
        raise ValueError("o perfil precisa de pelo menos 3 pontos que formem uma área")
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    return [[round(x - x0, 2), round(y - y0, 2)] for x, y in pts]


def medidas(perfil):
    """(saliência, altura) em mm."""
    return (max(p[0] for p in perfil) - min(p[0] for p in perfil),
            max(p[1] for p in perfil) - min(p[1] for p in perfil))


def em_metros(perfil, altura, saliencia):
    """O perfil esticado para a altura e a saliência pedidas (m), no sentido anti-horário."""
    G._positivo(altura_do_perfil=altura, saliencia=saliencia)
    pts = validar(perfil)
    w, h = medidas(pts)
    pts = [(x / w * saliencia, y / h * altura) for x, y in pts]
    return pts if _area(pts) > 0 else pts[::-1]


# ---- varredura ------------------------------------------------------------
def trechos_livres(pontos, fechada, cortes):
    """Pedaços do traçado que sobram: [(pontos, fechado)]. ``cortes``: [(trecho, de, até)] em metros."""
    n = len(pontos)
    total = n if fechada else n - 1
    pedacos, atual = [], []
    houve = False
    for i in range(total):
        a, b = pontos[i], pontos[(i + 1) % n]
        ux, uy, comp = G._direcao(a, b)
        livres, s = [], 0.0
        for de, ate in sorted((max(d, 0.0), min(f, comp)) for k, d, f in cortes if k == i):
            if ate - de <= 1e-6:
                continue
            houve = True
            if de > s + 1e-6:
                livres.append((s, de))
            s = max(s, ate)
        if comp > s + 1e-6:
            livres.append((s, comp))

        def no(t):
            return (a[0] + ux * t, a[1] + uy * t)

        if not livres or livres[0][0] > 1e-6:
            if atual:
                pedacos.append(atual)
                atual = []
        for j, (de, ate) in enumerate(livres):
            if not atual:
                atual = [no(de)]
            atual.append(no(ate))
            if j < len(livres) - 1 or ate < comp - 1e-6:
                pedacos.append(atual)
                atual = []
    if atual:
        pedacos.append(atual)
    if not houve:
        return [(list(map(tuple, pontos)), fechada)]
    # num contorno fechado, o último pedaço continua no primeiro quando o canto inicial está livre
    if fechada and len(pedacos) > 1 and math.dist(pedacos[-1][-1], pedacos[0][0]) < 1e-6:
        pedacos[0] = pedacos.pop() + pedacos[0][1:]
    return [(p, False) for p in pedacos if sum(math.dist(u, v) for u, v in zip(p, p[1:])) > 0.01]


def _volume(faces):
    total = 0.0
    for f in faces:
        a = f[0]
        for b, c in zip(f[1:], f[2:]):
            total += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2])
                      + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return total / 6


def varrer(pontos, fechado, perfil, lado, z):
    """Faces do perfil (m, anti-horário) varrido pelo traçado, do lado ``lado`` (+1 esquerda, -1 direita)."""
    n = len(pontos)
    desvios = [G._meias_esquadrias(pontos, fechado, lado * x) for x, _y in perfil]
    cota = [pt[2] if len(pt) > 2 else 0.0 for pt in pontos]
    sobe = max(cota) - min(cota) > 1e-6
    aneis = [[(pontos[i][0] + desvios[k][i][0], pontos[i][1] + desvios[k][i][1], z + cota[i] + perfil[k][1])
              for k in range(len(perfil))] for i in range(n)]
    faces = []
    for i in range(n if fechado else n - 1):
        a, b = aneis[i], aneis[(i + 1) % n]
        for k in range(len(perfil)):
            q = (k + 1) % len(perfil)
            if sobe:                       # na meia-esquadria inclinada o quadro deixa de ser plano
                faces += [[a[k], b[k], b[q]], [a[k], b[q], a[q]]]
            else:
                faces.append([a[k], b[k], b[q], a[q]])
    if not fechado:
        faces += [aneis[0], aneis[-1][::-1]]
    return faces if _volume(faces) >= 0 else [f[::-1] for f in faces]


def pecas(p):
    """[(faces, None)] do rodapé ou rodateto ``p``."""
    pontos, fechada = p["pontos"], bool(p.get("fechada"))
    if len(pontos) < (3 if fechada else 2):
        raise ValueError("pontos insuficientes para o traçado")
    perfil = em_metros(p["perfil_pontos"], p["altura_perfil"], p["saliencia"])
    lado = -1 if p.get("face") == "direita" else 1
    z = base_z(p)
    cortes = p.get("cortes", ()) if p.get("interromper", True) else ()
    faces = [f for trecho, fechado in trechos_livres(pontos, fechada, cortes)
             for f in varrer(trecho, fechado, perfil, lado, z)]
    if not faces:
        raise ValueError("os vãos ocupam o traçado inteiro")
    return [(faces, None)]


def base_z(p):
    """Cota de baixo da peça: o piso, ou o teto menos a altura do perfil."""
    if p.get("onde") == "rodateto":
        return p["z"] + p["teto"] - p["altura_perfil"] + p.get("elevacao", 0.0)
    return p["z"] + p.get("elevacao", 0.0)


def comprimento(p):
    """Metros de peça, já descontados os vãos."""
    cortes = p.get("cortes", ()) if p.get("interromper", True) else ()
    total = 0.0
    for pts, fechado in trechos_livres(p["pontos"], bool(p.get("fechada")), cortes):
        volta = pts + pts[:1] if fechado else pts
        total += sum(math.dist(a, b) for a, b in zip(volta, volta[1:]))
    return total


# ---- vãos que interrompem ----------------------------------------------------
def cortes_do_tracado(p, vaos):
    """[[trecho, de, até]] do traçado ocupados por ``vaos``.

    ``vaos``: (centro no eixo da parede, direção da parede, meia largura, espessura, z de baixo, z de cima).
    """
    z0 = base_z(p)
    z1 = z0 + p["altura_perfil"]
    pts, n = p["pontos"], len(p["pontos"])
    saida = []
    for i in range(n if p.get("fechada") else n - 1):
        a = pts[i]
        ux, uy, comp = G._direcao(a, pts[(i + 1) % n])
        for (cx, cy), (dx, dy), meia, espessura, vz0, vz1 in vaos:
            if abs(ux * dy - uy * dx) > 0.02 or min(z1, vz1) - max(z0, vz0) < 0.005:
                continue
            rx, ry = cx - a[0], cy - a[1]
            if abs(rx * uy - ry * ux) > espessura / 2 + 0.03:
                continue
            s = rx * ux + ry * uy
            if s + meia > 1e-3 and s - meia < comp - 1e-3:
                saida.append([i, round(max(s - meia, 0.0), 4), round(min(s + meia, comp), 4)])
    return sorted(saida)


# ---- ambientes ----------------------------------------------------------------
def _nos_e_arestas(paredes, folga=0.02):
    """Grafo plano dos eixos: divide os trechos onde se cruzam ou onde outro encosta."""
    cortes = [[0.0, 1.0] for _ in paredes]
    for i, (a, b, ea) in enumerate(paredes):
        rx, ry = b[0] - a[0], b[1] - a[1]
        for j, (c, d, ec) in enumerate(paredes):
            if i == j:
                continue
            sx, sy = d[0] - c[0], d[1] - c[1]
            det = rx * sy - ry * sx
            if abs(det) < 1e-9:
                continue
            t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / det
            u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / det
            # uma parede que encosta na face da outra para a meia espessura do eixo
            ft = (ec / 2 + folga) / math.hypot(rx, ry)
            fu = (ea / 2 + folga) / math.hypot(sx, sy)
            if -ft <= t <= 1 + ft and -fu <= u <= 1 + fu:
                cortes[i].append(min(max(t, 0.0), 1.0) if 0 <= t <= 1 else t)
    nos, arestas = [], {}

    def no(p):
        for k, q in enumerate(nos):
            if math.dist(p, q) < folga:
                return k
        nos.append(p)
        return len(nos) - 1

    for (a, b, e), ts in zip(paredes, cortes):
        comp = math.dist(a, b)
        # as pontas que passam ou faltam vão até o cruzamento
        ts = sorted(ts)
        if ts[0] < 0 or (len(ts) > 2 and 0 < ts[1] * comp < e):
            ts = [t for t in ts if t != 0.0]
        if ts[-1] > 1 or (len(ts) > 2 and 0 < (1 - ts[-2]) * comp < e):
            ts = [t for t in ts if t != 1.0]
        ks = []
        for t in ts:
            k = no((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            if not ks or ks[-1] != k:
                ks.append(k)
        for u, v in zip(ks, ks[1:]):
            arestas[frozenset((u, v))] = e
    return nos, arestas


def _faces(nos, arestas):
    """Os contornos fechados (anti-horários) do grafo, cada um como lista de índices de nós."""
    viz = {}
    for par in arestas:
        u, v = tuple(par)
        viz.setdefault(u, set()).add(v)
        viz.setdefault(v, set()).add(u)
    # shortcut: parede solta dentro do ambiente não recebe moldura; trace-a em cadeia
    soltos = [k for k, s in viz.items() if len(s) < 2]
    while soltos:
        k = soltos.pop()
        for v in viz.pop(k, ()):
            if v in viz:
                viz[v].discard(k)
                if len(viz[v]) < 2:
                    soltos.append(v)
    ordem = {k: sorted(s, key=lambda v: math.atan2(nos[v][1] - nos[k][1], nos[v][0] - nos[k][0]))
             for k, s in viz.items()}
    vistos, faces = set(), []
    for k, s in ordem.items():
        for v in s:
            if (k, v) in vistos:
                continue
            face, a, b = [], k, v
            while (a, b) not in vistos:
                vistos.add((a, b))
                face.append(a)
                lista = ordem[b]
                a, b = b, lista[(lista.index(a) - 1) % len(lista)]
            if _area([nos[i] for i in face]) > 0.2:
                faces.append(face)
    return faces


def _por_dentro(pts, meias):
    """O contorno recuado de meia espessura em cada lado (``pts`` anti-horário)."""
    n = len(pts)
    linhas = []
    for i in range(n):
        ux, uy, _ = G._direcao(pts[i], pts[(i + 1) % n])
        linhas.append(((pts[i][0] - uy * meias[i], pts[i][1] + ux * meias[i]), (ux, uy)))
    saida = []
    for i in range(n):
        (p, u), (q, v) = linhas[i - 1], linhas[i]
        det = u[0] * v[1] - u[1] * v[0]
        if abs(det) < 1e-6:                # trechos alinhados: o degrau entre espessuras diferentes
            a = (pts[i][0] - u[1] * meias[i - 1], pts[i][1] + u[0] * meias[i - 1])
            if math.dist(a, q) > 1e-4:
                saida += [a, q]
            continue
        t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / det
        saida.append((p[0] + u[0] * t, p[1] + u[1] * t))
    return [[round(x, 4), round(y, 4)] for x, y in saida]


def ambientes(paredes):
    """Contornos internos (anti-horários) dos ambientes fechados por ``paredes``: (a, b, espessura)."""
    nos, arestas = _nos_e_arestas([p for p in paredes if math.dist(p[0], p[1]) > 0.05])
    saida = []
    for face in _faces(nos, arestas):
        meias = [arestas[frozenset((face[i], face[(i + 1) % len(face)]))] / 2 for i in range(len(face))]
        contorno = _por_dentro([nos[i] for i in face], meias)
        if len(contorno) >= 3 and _area(contorno) > 0.2:
            saida.append(contorno)
    return saida


def contem(contorno, p):
    dentro = False
    for a, b in zip(contorno, contorno[1:] + contorno[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) / (b[1] - a[1]) * (b[0] - a[0]):
            dentro = not dentro
    return dentro


def ambiente_em(paredes, ponto):
    achados = [c for c in ambientes(paredes) if contem(c, ponto)]
    return min(achados, key=lambda c: abs(_area(c))) if achados else None
