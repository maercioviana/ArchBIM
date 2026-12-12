# SPDX-License-Identifier: GPL-3.0-or-later
"""Terreno: platôs com talude, volumes de corte e aterro, curvas de nível e leitura de pontos.

O terreno guarda os pontos do levantamento e, à parte, a lista de platôs. A superfície final sai dos dois,
então mudar ou tirar um platô devolve o terreno natural.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from PySide6.QtGui import QMatrix4x4, QVector3D

MAXIMO_DE_PONTOS = 1200
MAXIMO_DE_CURVAS = 6000
#: afastamento do pé de um corte a prumo (talude 0): a malha precisa de pontos distintos
PRUMO = 0.02


def triangulos(rel):
    """(n, 3, 3) com os triângulos do relevo ({pontos, alturas})."""
    from .novos import _triangulos_do_relevo
    return np.array(_triangulos_do_relevo(rel), dtype=float).reshape(-1, 3, 3)


def alturas(tris, x, y):
    """Altura da superfície em cada ponto; nan fora dela."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    z = np.full(x.shape, np.nan)
    for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in tris:
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        perto = np.isnan(z) & (x >= min(ax, bx, cx) - 1e-9) & (x <= max(ax, bx, cx) + 1e-9) \
            & (y >= min(ay, by, cy) - 1e-9) & (y <= max(ay, by, cy) + 1e-9)
        if not perto.any():
            continue
        u = ((by - cy) * (x[perto] - cx) + (cx - bx) * (y[perto] - cy)) / den
        v = ((cy - ay) * (x[perto] - cx) + (ax - cx) * (y[perto] - cy)) / den
        w = 1 - u - v
        z[perto] = np.where(np.minimum(np.minimum(u, v), w) >= -1e-9, u * az + v * bz + w * cz, np.nan)
    return z


# ---- platô -------------------------------------------------------------------------------------
def _raios(poli, passo):
    """[(x, y, nx, ny)]: pontos do contorno com a normal para fora (nos cantos salientes, um leque), e os cantos."""
    pts = list(poli.exterior.coords)[:-1]
    normais = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        comp = math.dist((ax, ay), (bx, by))
        normais.append(((by - ay) / comp, -(bx - ax) / comp))
    saida = []
    for i, (a, b) in enumerate(zip(pts, pts[1:] + pts[:1])):
        (ux, uy), (vx, vy) = normais[i - 1], normais[i]
        abre = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        if abre > 1e-6:
            k = max(1, math.ceil(abre / math.radians(30)))
            a0 = math.atan2(uy, ux)
            saida += [(*a, math.cos(a0 + abre * j / k), math.sin(a0 + abre * j / k)) for j in range(k + 1)]
        m = max(2, math.ceil(math.dist(a, b) / passo))
        saida += [(a[0] + (b[0] - a[0]) * j / m, a[1] + (b[1] - a[1]) * j / m, vx, vy) for j in range(1, m)]
    return saida, pts


def moldar(rel, plato):
    """O relevo com o platô: plano na ``cota`` e talude (horizontal : 1) até encontrar o terreno natural."""
    from shapely.geometry import MultiPoint, Point, Polygon
    from shapely.geometry.polygon import orient
    cota, talude = float(plato["cota"]), float(plato["talude"])
    if not 0 <= talude <= 20:
        raise ValueError("o talude fica entre 0 (corte a prumo) e 20")
    poli = Polygon(plato["pontos"])
    if not poli.is_valid or poli.area < 0.01:
        raise ValueError("o contorno do platô se cruza ou é pequeno demais")
    poli = orient(poli)
    if not MultiPoint(rel["pontos"]).convex_hull.buffer(1e-6).covers(poli):
        raise ValueError("o platô passa dos limites do terreno")
    tris = triangulos(rel)
    raios, cantos = _raios(poli, min(max(poli.length / 60, 0.5), 5.0))
    r = np.array(raios)
    alcance = max(abs(a - cota) for a in rel["alturas"]) * talude + 1.0
    dist = np.linspace(0.0, alcance, 41)
    natural = alturas(tris, r[:, :1] + r[:, 2:3] * dist, r[:, 1:2] + r[:, 3:4] * dist)
    novos = [(x, y, cota) for x, y in dict.fromkeys([*cantos, *((x, y) for x, y, _a, _b in raios)])]
    for (x, y, nx, ny), z in zip(raios, natural):
        falta = np.abs(z - cota) * talude - dist            # > 0: ainda dentro do talude
        fora = np.flatnonzero(~(falta > 0))                 # nan conta: passou da borda do terreno
        if not len(fora) or np.isnan(z[0]):
            continue
        k = int(fora[0])
        if k and not np.isnan(falta[k]):
            pe = dist[k - 1] + (dist[k] - dist[k - 1]) * falta[k - 1] / max(falta[k - 1] - falta[k], 1e-12)
        else:
            pe = dist[k - 1] if k else 0.0
        pe = max(pe, PRUMO)
        px, py = x + nx * pe, y + ny * pe
        if abs(poli.distance(Point(px, py)) - pe) > 0.02 * pe + 1e-6:       # canto reentrante: outro lado chega antes
            continue
        h = float(alturas(tris, [px], [py])[0])
        if not math.isnan(h):
            novos.append((px, py, min(max(h, cota - pe / talude), cota + pe / talude) if talude > 0 else h))
    for (x, y), h in zip(rel["pontos"], rel["alturas"]):     # o levantamento continua valendo; dentro do talude, aparado
        d = poli.distance(Point(x, y))
        if d < 1e-9:
            h = cota
        elif talude > 0:
            h = min(max(h, cota - d / talude), cota + d / talude)
        novos.append((x, y, h))
    unicos = {}
    for x, y, h in novos:
        unicos.setdefault((round(x, 3), round(y, 3)), (float(x), float(y), float(h)))
    return {"pontos": [[x, y] for x, y, _h in unicos.values()], "alturas": [h for _x, _y, h in unicos.values()]}


def com_platos(rel, platos):
    for p in platos or ():
        rel = moldar(rel, p)
    return rel


def volumes(antes, depois):
    """(corte, aterro) em m³, por amostragem em 160 x 160 pontos da parte que mudou."""
    def chave(x, y, z):
        return round(float(x), 3), round(float(y), 3), round(float(z), 4)
    a, b = triangulos(antes), triangulos(depois)
    originais = {chave(*p, h) for p, h in zip(antes["pontos"], antes["alturas"])}
    tocados = [t for t in b if any(chave(*v) not in originais for v in t)]
    if not tocados:
        return 0.0, 0.0
    pts = np.array(tocados).reshape(-1, 3)
    (x0, y0), (x1, y1) = pts[:, :2].min(0), pts[:, :2].max(0)
    n = 160
    dx, dy = (x1 - x0) / n, (y1 - y0) / n
    x, y = np.meshgrid(x0 + dx * (np.arange(n) + 0.5), y0 + dy * (np.arange(n) + 0.5))
    dif = np.nan_to_num(alturas(a, x, y) - alturas(b, x, y))
    return float(dif[dif > 0].sum() * dx * dy), float(-dif[dif < 0].sum() * dx * dy)


def area(rel):
    """Área em planta."""
    t = triangulos(rel)
    u, v = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    return float(np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]).sum() / 2)


# ---- curvas de nível -------------------------------------------------------------------------------
def curvas(rel, passo):
    """[(cota, (x, y), (x, y))]: os trechos das curvas, um por triângulo cortado."""
    if not passo > 0:
        raise ValueError("a distância entre curvas precisa ser maior que zero")
    saida = []
    for t in triangulos(rel):
        zs = t[:, 2]
        for k in range(math.ceil(zs.min() / passo - 1e-9), math.floor(zs.max() / passo + 1e-9) + 1):
            z = k * passo
            acima = zs >= z - 1e-9              # vértice bem na cota conta como acima: a curva não some nem duplica
            if acima.all() or not acima.any():
                continue
            pts = []
            for i in range(3):
                j = (i + 1) % 3
                if acima[i] != acima[j]:
                    f = min(max((z - zs[i]) / (zs[j] - zs[i]), 0.0), 1.0)
                    pts.append(tuple(float(v) for v in t[i, :2] + (t[j, :2] - t[i, :2]) * f))
            if len(pts) == 2 and math.dist(*pts) > 2e-3:
                saida.append((z, *pts))
            if len(saida) > MAXIMO_DE_CURVAS:
                raise ValueError("curvas demais: aumente a distância entre elas")
    return saida


# ---- pontos de fora -----------------------------------------------------------------------------------
def reduzir(pontos, maximo=MAXIMO_DE_PONTOS):
    """Um ponto por quadrado, no menor quadrado que deixa no máximo ``maximo``."""
    pts = list({(round(x, 3), round(y, 3)): (x, y, z) for x, y, z in pontos}.values())
    if len(pts) <= maximo:
        return pts
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    lado = math.sqrt(max((max(xs) - min(xs)) * (max(ys) - min(ys)), 1e-6) / maximo)
    while True:
        malha = {}
        for p in pts:
            malha.setdefault((math.floor(p[0] / lado), math.floor(p[1] / lado)), p)
        if len(malha) <= maximo:
            return list(malha.values())
        lado *= 1.15


def _numeros(partes, decimal_virgula):
    """Os números do começo da linha; o número do ponto pode ter letras (vira None)."""
    saida = []
    for i, p in enumerate(partes):
        try:
            saida.append(float(p.replace(",", ".") if decimal_virgula else p))
        except ValueError:
            if i:
                break
            saida.append(None)
    return saida


def ler_pontos(caminho):
    """[(x, y, z)] de um CSV/TXT/XYZ: «x y z» ou «número x y z descrição», com ponto ou vírgula decimal."""
    texto = Path(caminho).read_text(encoding="utf-8-sig", errors="replace")
    linhas = [ln.strip() for ln in texto.splitlines() if ln.strip()]
    sep = ";" if any(";" in ln for ln in linhas[:5]) else "\t" if any("\t" in ln for ln in linhas[:5]) else \
        "," if any(ln.count(",") >= 2 for ln in linhas[:5]) else None
    numeros = []
    for ln in linhas:
        valores = _numeros([p.strip() for p in (ln.split(sep) if sep else re.split(r"\s+", ln))], sep != ",")
        if len(valores) >= 4 and valores[0] is None or len(valores) >= 3 and valores[0] is not None:
            numeros.append(valores)
    if len(numeros) < 3:
        raise ValueError("o arquivo precisa de três pontos ou mais, com X, Y e cota em cada linha")
    # quatro números, o primeiro inteiro e diferente em cada linha: é o número do ponto
    um = [v[0] for v in numeros]
    com_numero = all(len(v) >= 4 for v in numeros) and len(set(um)) == len(um) and all(v is None or v == int(v) for v in um)
    return [tuple(v[1:4]) if com_numero or v[0] is None else tuple(v[:3]) for v in numeros]


def pontos_da_selecao(cena):
    """Os vértices (no mundo) das linhas e grupos selecionados que não são elementos do ArchBIM."""
    from core.group import iter_placements

    from . import elementos as E
    pts = []
    for s in cena.selection:
        if hasattr(s, "v0") and hasattr(s, "v1"):
            pts += [s.v0.position, s.v1.position]
        elif hasattr(s, "mesh") and not E.dados(s):
            pts += [(m or QMatrix4x4()).map(v.position) for g, m in iter_placements(s) for v in g.mesh.vertices]
    return [(p.x(), p.y(), p.z()) for p in pts]


def dados_da_malha(pontos, zero=0.0):
    """({pontos, cotas, z}, deslocamento) para criar o terreno; ``zero`` é a altitude que vira 0,00 no projeto."""
    from formats.recenter import survey_offset
    pts = reduzir(pontos)
    if len(pts) < 3 or max(p[2] for p in pts) - min(p[2] for p in pts) < 1e-6:
        raise ValueError("são precisos três pontos ou mais, com alturas diferentes")
    lo, hi = ([f(p[i] for p in pts) for i in (0, 1)] for f in (min, max))
    desloca = survey_offset((*lo, 0.0), (*hi, 0.0)) or (0.0, 0.0, 0.0)      # UTM vem para perto da origem
    z0 = pts[0][2] - zero
    return {"pontos": [[round(x - desloca[0], 4), round(y - desloca[1], 4)] for x, y, _z in pts],
            "cotas": [round(z - zero - z0, 4) for _x, _y, z in pts], "z": z0}, desloca[:2]


# ---- na cena -------------------------------------------------------------------------------------------
def _local(matriz, pontos):
    inversa, _ok = matriz.inverted()
    return [[q.x(), q.y()] for q in (inversa.map(QVector3D(p[0], p[1], 0.0)) for p in pontos)]


def terrenos(cena):
    from . import elementos as E
    return [(g, d) for g, d in E.todos(cena) if d["tipo"] == "malha"]


def sob(cena, ponto):
    """O terreno que passa sob o ponto (x, y) do mundo; None se nenhum."""
    from . import elementos as E
    from .novos import relevo_de
    for g, d in terrenos(cena):
        (p,) = _local(E._matriz(g), [ponto])
        if not np.isnan(alturas(triangulos(relevo_de(d)), [p[0]], [p[1]])[0]):
            return g
    return None


def criar_plato(cena, historia, contorno, cota, talude=1.5, terreno=None):
    """Platô no terreno sob o contorno (no mundo); ``cota`` é a altura no projeto."""
    from . import elementos as E
    if len(contorno) < 3:
        raise ValueError("o platô precisa de 3 pontos ou mais")
    centro = [sum(p[i] for p in contorno) / len(contorno) for i in (0, 1)]
    g = terreno or sob(cena, centro) or sob(cena, contorno[0])
    if g is None:
        raise ValueError("desenhe o platô sobre um terreno do ArchBIM")
    m = E._matriz(g)
    plato = {"pontos": [[round(v, 4) for v in p] for p in _local(m, contorno)],
             "cota": round(cota - m.column(3).z(), 4), "talude": float(talude)}
    return E.editar(cena, historia, g, platos=[*(E.dados(g).get("platos") or []), plato])


def contornos_da_selecao(cena, folga=0.0):
    """Contornos no mundo do que está selecionado (laje, massa, ambiente, divisa ou paredes), unidos e com folga."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    from . import elementos as E
    from . import laje_paredes as LP
    polis, paredes = [], []
    for g in cena.selection:
        d = E.dados(g)
        if not d:
            continue
        if d["tipo"] == "parede":
            paredes.append((g, d))
        elif d["tipo"] in ("laje", "massa", "ambiente", "divisa", "morph") and len(d["pontos"]) >= 3:
            m = E._matriz(g)
            polis.append(Polygon([(q.x(), q.y()) for q in (m.map(QVector3D(p[0], p[1], 0.0)) for p in d["pontos"])]).buffer(0))
    if paredes:
        polis.append(Polygon([tuple(p) for p in LP.contorno(paredes)]).buffer(0))
    if not polis:
        raise ValueError("selecione uma laje, massa, ambiente, divisa ou as paredes que ficam sobre o platô")
    uniao = unary_union(polis).buffer(folga, join_style=2)
    return [[list(p) for p in x.exterior.coords][:-1] for x in getattr(uniao, "geoms", [uniao])]
