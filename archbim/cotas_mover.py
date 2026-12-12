# SPDX-License-Identifier: GPL-3.0-or-later
"""Cotas temporárias do comando Mover: a distância livre até o que está mais perto, em cada direção da vista."""
import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPen, QVector3D

from core.group import iter_placements
from tools.move import MoveTool

from . import ambiente as AM
from . import elementos as E
from . import elevacoes as EL

#: encostado: abaixo disto não há o que cotar
FOLGA = 1e-3
#: shortcut: malha maior que isto conta pela caixa envolvente; trocar por malha simplificada se a folga fizer diferença
MAX_FACES = 3000
CORES = ("#c62828", "#2e7d32", "#1565c0")
_LADOS = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))


def eixos_da_vista(camera):
    """Planta: X e Y; elevação e corte: X ou Y, e Z; 3D: os três."""
    if camera.perspective:
        return (0, 1, 2)
    frente = (camera.target - camera.eye()).normalized().toTuple()
    if abs(frente[2]) > 0.999:
        return (0, 1)
    if abs(frente[2]) < 0.02:
        return (0 if abs(frente[0]) <= abs(frente[1]) else 1, 2)
    return (0, 1, 2)


def _pontos(g):
    """Os pontos do objeto no mundo; porta e janela valem pelo vão, sem a folha aberta."""
    d = E.dados(g) or {}
    if d.get("tipo") in E.VAOS:
        m = E._matriz(g)
        return [m.map(QVector3D(x, y, z)).toTuple() for x in (0, d["largura"]) for y in (0, d["altura"])
                for z in (-d["espessura_parede"], 0)]
    return [(m.map(v.position) if m is not None else v.position).toTuple()
            for p, m in iter_placements(g) for v in p.mesh.vertices]


def _caixa(pontos):
    p = np.array(pontos, dtype=float)
    return np.array([p.min(0), p.max(0)])


def _triangulos(faces, m=None):
    return [[(m.map(p) if m is not None else p).toTuple() for p in t] for f in faces for t in f.triangulate()]


def _da_caixa(c):
    q = [(x, y, z) for x in c[:, 0] for y in c[:, 1] for z in c[:, 2]]
    return [t for a, b, e, d in _LADOS for t in ((q[a], q[b], q[e]), (q[a], q[e], q[d]))]


def obstaculos(cena, movidos, vertices, caixa, copia=False):
    """(triângulos no mundo, quais são de parede ou pilar), sem o que está sendo movido (na cópia, o original fica)."""
    fora = set() if copia else {id(g) for g in movidos}
    dados = [E.dados(g) or {} for g in movidos]
    ids = set() if copia else {d.get("id") for d in dados} - {None}
    hospedeiras = {d.get("parede") for d in dados if d.get("tipo") in E.VAOS}
    visivel = {c.name: c.visible for c in cena.layers}
    tris, apoio = [], []
    for g in cena.groups:
        d = E.dados(g) or {}
        if (id(g) in fora or g.hidden or not visivel.get(g.layer, True) or d.get("tipo") == "anotacao"
                or (d.get("tipo") in E.VAOS and d.get("parede") in ids)):
            continue
        partes = list(iter_placements(g))
        if sum(len(p.mesh.faces) for p, _m in partes) > MAX_FACES:
            novos = _da_caixa(_caixa(_pontos(g)))
        else:
            novos = [t for p, m in partes for t in _triangulos(p.mesh.faces, m)]
        if d.get("id") in hospedeiras:              # o vão de onde a porta ou janela saiu não é obstáculo
            lo, hi = caixa[0] - 0.02, caixa[1] + 0.02
            fino = int(np.argmin((caixa[1] - caixa[0])[:2]))
            lo[fino], hi[fino] = -np.inf, np.inf     # nem as duas faces da própria parede
            novos = [t for t in novos if np.ptp(np.array(t)[:, fino]) > FOLGA
                     and not ((np.array(t) >= lo) & (np.array(t) <= hi)).all()]
        tris += novos
        apoio += [d.get("tipo") in ("parede", "pilar", "cortina")] * len(novos)
    movidos_v = {id(v) for v in vertices}
    soltas = _triangulos(f for f in cena.mesh.faces if not any(id(v) in movidos_v for v in f.loop))
    tris += soltas
    apoio += [False] * len(soltas)
    return np.array(tris, dtype=float).reshape(-1, 3, 3), np.array(apoio, dtype=bool)


def _recortar(poligono, eixo, limite, sinal):
    """A parte do polígono em que sinal * (coordenada - limite) >= 0."""
    saida = []
    for a, b in zip(poligono, poligono[1:] + poligono[:1]):
        da, db = sinal * (a[eixo] - limite), sinal * (b[eixo] - limite)
        if da >= 0:
            saida.append(a)
        if (da >= 0) != (db >= 0):
            saida.append(a + (b - a) * (da / (da - db)))
    return saida


def mais_proximo(tris, caixa, eixo, sinal):
    """(distância, ponto no objeto, ponto no obstáculo) à frente da face da caixa, ou None."""
    if not len(tris):
        return None
    outros = [i for i in range(3) if i != eixo]
    lo, hi = caixa[0].copy(), caixa[1].copy()
    for i in outros:                                # quem só encosta de lado não está na frente
        aperto = min(FOLGA, (hi[i] - lo[i]) / 2 - FOLGA / 2)
        lo[i], hi[i] = lo[i] + aperto, hi[i] - aperto
    face = sinal * (hi if sinal > 0 else lo)[eixo]
    mn, mx = tris.min(1), tris.max(1)
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    perto = np.minimum(sinal * mn[:, eixo], sinal * mx[:, eixo])
    longe = np.maximum(sinal * mn[:, eixo], sinal * mx[:, eixo])
    serve = (np.abs(normal[:, eixo]) > 0.02 * np.linalg.norm(normal, axis=1)) & (longe > face - FOLGA)
    for i in outros:
        serve &= (mx[:, i] > lo[i]) & (mn[:, i] < hi[i])
    achado = None
    quais = np.flatnonzero(serve)
    for k in quais[np.argsort(perto[quais])]:
        if achado is not None and perto[k] - face >= achado[0]:
            break
        pol = list(tris[k])
        for i in outros:
            pol = _recortar(_recortar(pol, i, lo[i], 1), i, hi[i], -1) if pol else pol
        if not pol:
            continue
        pol = np.array(pol)
        alcance = sinal * pol[:, eixo]
        d = alcance.min() - face
        if d < -FOLGA or (achado is not None and d >= achado[0]):      # atravessa o objeto: não está na frente
            continue
        ali = pol[alcance < alcance.min() + FOLGA]
        q = np.clip((lo + hi) / 2, ali.min(0), ali.max(0))
        p = q.copy()
        p[eixo], q[eixo] = sinal * face, sinal * alcance.min()
        achado = (d, p, q)
    return achado


def distancias(cena, tris, apoio, caixa, eixos):
    """[(eixo, distância, ponto no objeto, ponto no obstáculo)] nas duas direções de cada eixo."""
    pav = E.pavimento(cena)
    saida = []
    for eixo in eixos:
        for sinal in (-1, 1):
            r = mais_proximo(tris, caixa, eixo, sinal)
            if r is None and eixos == (0, 1):       # na planta, a parede vale mesmo acima ou abaixo do objeto
                alta = caixa.copy()
                alta[:, 2] = pav["cota"], pav["cota"] + pav["altura"]
                r = mais_proximo(tris[apoio], alta, eixo, sinal)
            if r is None and eixo == 2:             # sem nada na vertical, o nível mais próximo
                z = caixa[0 if sinal < 0 else 1][2]
                cotas = [c for _n, c in EL.niveis(cena) if sinal * (c - z) > -FOLGA]
                if cotas:
                    c = min(cotas, key=lambda c: abs(c - z))
                    p = caixa.mean(0)
                    q = p.copy()
                    p[2], q[2] = z, c
                    r = (abs(c - z), p, q)
            if r is not None and r[0] > FOLGA:
                saida.append((eixo, *r))
    return saida


def em_curso(vp):
    """As distâncias do que o Mover está levando agora; None quando ele não está levando nada."""
    f = vp.active_tool
    if not isinstance(f, MoveTool) or f.grab is None or f.hover_point is None or not (f._groups or f._verts):
        return None
    guardado = getattr(f, "_archbim_folgas", None)
    if guardado is None or guardado[0] is not f.grab or guardado[-1] != f._copy:
        pontos = [p for g in f._groups for p in _pontos(g)] + [v.position.toTuple() for v in f._verts]
        if not pontos:
            return None
        caixa = _caixa(pontos)
        if not f._vp_preview:                       # sem a prévia da vista, a geometria já andou
            caixa = caixa - np.array(f._preview_delta.toTuple())
        guardado = f._archbim_folgas = (f.grab, caixa, *obstaculos(vp.scene, f._groups, f._verts, caixa, f._copy), f._copy)
    _, caixa, tris, apoio, _copia = guardado
    passo = np.array((f.hover_point - f.grab).toTuple())
    return distancias(vp.scene, tris, apoio, caixa + passo, eixos_da_vista(vp.camera))


def desenhar(painter, vp):
    """Desenha as cotas; devolve se o Mover está levando alguma coisa."""
    cotas = em_curso(vp)
    if cotas is None:
        return False
    prefs = AM.ler(vp.scene)
    painter.save()
    for eixo, d, p, q in cotas:
        a, b = (vp._world_to_pixel(QVector3D(*map(float, x))) for x in (p, q))
        if a is None or b is None:
            continue
        a, b = QPointF(a[0], a[1]), QPointF(b[0], b[1])
        painter.setPen(QPen(QColor(CORES[eixo]), 1.4))
        painter.drawLine(a, b)
        for x in (a, b):
            painter.drawLine(x + QPointF(-4, 4), x + QPointF(4, -4))
        rotulo = AM.comprimento(prefs, d)
        largura = painter.fontMetrics().horizontalAdvance(rotulo)
        meio = (a + b) / 2
        x = min(max(meio.x() - largura / 2, 4), vp.width() - largura - 10)
        y = min(max(meio.y() + 8, 22 + getattr(vp, "_archbim_margem", 0)), vp.height() - 4)
        EL._rotulo(painter, x, y, rotulo, CORES[eixo])
    painter.restore()
    return True
