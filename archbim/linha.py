# SPDX-License-Identifier: GPL-3.0-or-later
"""Editar uma linha desenhada: inserir nó, curvar, tangente, arrastar, girar, espelhar e multiplicar.

Aqui fica só a geometria e o que entra no histórico; o menu e a ferramenta estão em ``janela_linha``.
"""
from __future__ import annotations

import math
import random

from PySide6.QtGui import QMatrix4x4, QQuaternion, QVector3D as V

from core.edits import build_add_edges, touching_segments
from core.group import transformed_attrs
from core.history import (AddFaceCommand, CommandRejected, FlipVerticesCommand, MoveVerticesCommand, RotateVerticesCommand,
                          SnapshotMutation, defect_names, rotation_matrix)
from core.mesh import Mesh, edge_flags, stamp_edge_flags
from core.topology import defects_near, new_defects
from tools.arc import _arc_3pts_2d, _circumcenter2
from tools.move import _copied_edges

from . import elementos as E

#: facetas do arco que substitui um segmento
FACETAS = 24
#: cópias de uma vez só
MAXIMO = 500
_CURVA = 1                                                 # posição de ``curve`` em ``edge_flags``
_POLIGONO = 5                                              # e a de ``polygon``


# ---- A linha escolhida --------------------------------------------------------
def cadeia(malha, e):
    """Os vértices do trecho de ``e``, de ponta a ponta (o arco inteiro, se for um), ou None se a curva é fechada."""
    if e.curve is None or e.polygon:
        return [e.v0, e.v1]
    arestas = set(malha.curve_edges(e))
    usos = {}
    for x in arestas:
        for v in (x.v0, x.v1):
            usos.setdefault(v, []).append(x)
    pontas = [v for v, xs in usos.items() if len(xs) == 1]
    if len(pontas) != 2:
        return None
    vs, usada = [pontas[0]], None
    while len(vs) <= len(arestas):
        usada = next((x for x in usos[vs[-1]] if x is not usada), None)
        if usada is None:
            return None
        vs.append(usada.other(vs[-1]))
    return vs


def _arestas(malha, vs):
    return [malha.find_edge(a, b) for a, b in zip(vs, vs[1:])]


def _no_segmento(p, a, b):
    ab = b - a
    t = V.dotProduct(p - a, ab) / (ab.lengthSquared() or 1.0)
    return a + ab * max(0.0, min(1.0, t))


def no_raio(a, b, origem, d):
    """O ponto do segmento mais perto do raio do cursor (``edge_point_under_cursor`` reparte na tela e erra na perspectiva)."""
    u, d = b - a, d.normalized()
    w = u - d * V.dotProduct(u, d)                         # o segmento visto de frente pelo raio
    t = V.dotProduct(origem - a, w) / (w.lengthSquared() or 1.0)
    return a + u * max(0.0, min(1.0, t))


def normal_do_plano(malha, e, visada=None):
    """A normal do plano em que se gira, espelha e curva: o da face, o da curva, ou o plano do desenho que contém a linha."""
    if e.faces:
        return e.faces[0].normal()
    vs = cadeia(malha, e)
    if vs and len(vs) > 2:
        n = V.crossProduct(vs[len(vs) // 2].position - vs[0].position, vs[-1].position - vs[0].position)
        if n.length() > 1e-9:
            n.normalize()
            return n if n.z() >= -1e-6 else -n
    d, z = (e.b - e.a).normalized(), V(0, 0, 1)
    visada = visada.normalized() if visada is not None else -z
    livres = [n for n in (z, V(1, 0, 0), V(0, 1, 0)) if abs(V.dotProduct(n, d)) < 1e-3]
    if livres and livres[0] == z and abs(visada.z()) > 0.2:
        return z
    if livres:
        return max(livres, key=lambda n: abs(V.dotProduct(n, visada)))
    n = visada - d * V.dotProduct(visada, d)
    if n.length() < 1e-6:
        n = V.crossProduct(d, V(1, 0, 0) if abs(d.x()) < 0.9 else V(0, 1, 0))
    return n.normalized()


# ---- Formas novas do trecho ---------------------------------------------------
def _arco(a, b, para, altura):
    """O arco de ``a`` a ``b`` com a flecha ``altura`` para o lado do ponto ``para``."""
    u, c = (b - a).normalized(), (b - a).length()
    w = para - a
    w = w - u * V.dotProduct(w, u)
    if w.length() < 1e-5 * max(1.0, c) or not altura > 1e-5 * c:
        raise ValueError("afaste o cursor da linha para formar a curva")
    w.normalize()
    pts = [a + u * x + w * y for x, y in _arc_3pts_2d((0.0, 0.0), (c / 2, altura), (c, 0.0), FACETAS)]
    return [V(a), *pts[1:-1], V(b)]


def curvar(a, b, p, raio=None):
    """(pontos, raio) do arco de ``a`` a ``b`` que passa por ``p``, ou do ``raio`` dado, para o lado de ``p``."""
    u, meia = (b - a).normalized(), (b - a).length() / 2
    x = V.dotProduct(p - a, u)
    y = (p - a - u * x).length()
    if raio is None:
        if y < 1e-5 * max(1.0, meia):
            raise ValueError("afaste o cursor da linha para formar a curva")
        yc = ((x - meia) ** 2 + y * y - meia * meia) / (2 * y)          # centro sobre a mediatriz
        raio = math.hypot(meia, yc)
        altura = yc + raio
    else:
        if raio < meia - 1e-6:
            raise ValueError(f"o raio mínimo para esta linha é {meia:.3f} m".replace(".", ","))
        seta = math.sqrt(max(0.0, raio * raio - meia * meia))
        altura = raio - seta if y <= meia else raio + seta
    return _arco(a, b, p, altura), raio


def tangente(a, b, p, graus=None):
    """(pontos, graus) do arco de ``a`` a ``b`` que sai de ``a`` na direção de ``p``; ``graus`` = ângulo com a linha."""
    u = (b - a).normalized()
    x = V.dotProduct(p - a, u)
    y = (p - a - u * x).length()
    if graus is None:
        graus = math.degrees(math.atan2(y, x))
    if not 0.05 < graus < 179:
        raise ValueError("a tangente está alinhada com a linha: mova o cursor para o lado")
    return _arco(a, b, p, (b - a).length() / 2 * math.tan(math.radians(graus) / 2)), graus


def _semelhante(pts, fim):
    """``pts`` com o último ponto levado a ``fim`` e o primeiro parado, sem mudar a forma."""
    a = pts[0]
    de, para = pts[-1] - a, fim - a
    if para.length() < 1e-4:
        raise ValueError("o nó novo cai em cima de uma ponta da linha")
    q, k = QQuaternion.rotationTo(de.normalized(), para.normalized()), para.length() / de.length()
    return [V(a), *(a + q.rotatedVector(p - a) * k for p in pts[1:-1]), V(fim)]


def inserir_no(pts, pega, p):
    """[(pontos, é curva)] dos dois trechos do novo nó ``p``; num arco, cada metade continua arco."""
    if len(pts) == 2:
        return [(_semelhante([pts[0], pts[1]], p), False), (_semelhante([pts[1], pts[0]], p)[::-1], False)]
    k = min(range(1, len(pts) - 1), key=lambda i: (pts[i] - pega).length())
    return [(_semelhante(pts[:k + 1], p), k > 1), (_semelhante(pts[k:][::-1], p)[::-1], len(pts) - k > 2)]


# ---- Trocar o trecho na malha -------------------------------------------------
def _no_anel(anel, vs):
    """Onde ``vs`` aparece em sequência no ``anel``: (posição, no mesmo sentido), ou None."""
    n = len(anel)
    for sentido, lista in ((True, vs), (False, vs[::-1])):
        for i in range(n):
            if all(anel[(i + j) % n] is v for j, v in enumerate(lista)):
                return i, sentido
    return None


def conferir_faces(malha, vs, pts=()):
    """As faces que acompanham o trecho; ValueError quando ele não pode mudar de forma sem estragá-las."""
    arestas = _arestas(malha, vs)
    faces = list(arestas[0].faces)
    if any(set(map(id, x.faces)) != set(map(id, faces)) for x in arestas):
        raise ValueError("as faces mudam no meio deste trecho: edite um pedaço por vez")
    if faces and any(len(v.edges) != 2 for v in vs[1:-1]):
        raise ValueError("outra linha chega no meio desta curva")
    for f in faces:
        n, o = f.normal(), f.vertices[0]
        if abs(V.dotProduct(n, faces[0].normal())) < 0.9999:
            raise ValueError("esta aresta é a quina de um sólido: nela servem arrastar, girar, espelhar e multiplicar")
        if any(abs(V.dotProduct(p - o, n)) > 1e-3 for p in pts):
            raise ValueError("a linha nova sairia do plano da face")
    return faces


def _trocar_com_faces(malha, vs, faces, pts):
    antes = defects_near({v for f in faces for v in f.loop})

    def anel(vertices):
        onde = _no_anel(vertices, vs)
        if onde is None:
            return [V(v.position) for v in vertices]
        i, sentido = onde
        resto = [vertices[(i + len(vs) + j) % len(vertices)] for j in range(len(vertices) - len(vs))]
        return [V(p) for p in (pts if sentido else pts[::-1])] + [V(v.position) for v in resto]

    refeitas = [(anel(f.loop), [anel(h) for h in f.hole_loops], dict(f.attrs), f.interior) for f in faces]
    velhas = _arestas(malha, vs)
    for f in faces:
        malha.remove_face(f)
    for x in velhas:
        malha.remove_edge(x)
    novas = []
    for loop, furos, attrs, interior in refeitas:
        f = malha.add_face(loop, furos)
        f.attrs, f.interior = attrs, interior
        novas.append(f)
    ruins = new_defects(antes, defects_near({v for f in novas for v in f.loop}))
    if ruins:
        raise CommandRejected(f"a linha nova deixaria {defect_names()[ruins[0]]}")


def _executar(cena, historia, mutar):
    """Um passo só de desfazer; ``mutar(cena)`` devolve os segmentos que ficam selecionados."""
    novos = []
    E._executar(historia, SnapshotMutation(lambda c: novos.extend(mutar(c))))
    cena.select([x for x in _copied_edges(cena.mesh, novos)])


def trocar(cena, historia, vs, trechos):
    """Põe ``trechos`` ([(pontos, é curva)]) no lugar do trecho de vértices ``vs``."""
    malha = cena.mesh
    pts = [p for i, (t, _c) in enumerate(trechos) for p in t[1 if i else 0:]]
    faces = conferir_faces(malha, vs, pts)
    marcas = list(edge_flags(_arestas(malha, vs)[0]))
    marcas[_CURVA], marcas[_POLIGONO] = None, False

    def mutar(c):
        if faces:
            _trocar_com_faces(malha, vs, faces, pts)
        else:
            for x in _arestas(malha, vs):
                malha.remove_edge(x)
            build_add_edges(c, list(zip(pts, pts[1:])), preserve_faces=True, plane_rebuild=True).do(c)
        malha.drop_orphan_vertices(vs)
        for t, curva in trechos:
            marcas[_CURVA] = Mesh.next_curve_id() if curva else None
            for x in _copied_edges(malha, list(zip(t, t[1:]))):
                stamp_edge_flags(x, marcas)
        return list(zip(pts, pts[1:]))

    _executar(cena, historia, mutar)


# ---- Mover e copiar -----------------------------------------------------------
def translacao(d):
    m = QMatrix4x4()
    m.translate(d)
    return m


def espelhamento(a, b, normal):
    """(matriz, normal do espelho) pela reta ``a``-``b``, no plano de ``normal``."""
    from core.history import mirror_matrix
    n = V.crossProduct(normal, b - a)
    if n.length() < 1e-6:
        raise ValueError("os dois pontos do eixo são iguais")
    n.normalize()
    return mirror_matrix(a, n), n


def _carimbar(cena, arestas, faces, matrizes):
    """Desenha ``arestas`` ([(a, b, marcas)]) e ``faces`` em cada lugar; devolve os segmentos."""
    malha, todos = cena.mesh, []
    for m in matrizes:
        curvas = {}
        for loop, furos, attrs, interior in faces:
            espelha = m.determinant() < 0
            aneis = [[m.map(p) for p in anel][::-1 if espelha else 1] for anel in (loop, *furos)]
            AddFaceCommand(aneis[0], holes=aneis[1:] or None, auto=False, attrs=transformed_attrs(attrs, m),
                           interior=interior).do(cena)
        segs = [(m.map(a), m.map(b), marcas) for a, b, marcas in arestas]
        tocam = touching_segments([(a, b) for a, b, k in segs if k[_CURVA] is None and not k[0]],
                                  list(malha.edges), list(malha.faces)) if not faces else []
        if tocam:                                          # cruza o que já existe: divide como a linha desenhada
            build_add_edges(cena, tocam, preserve_faces=True, plane_rebuild=True).do(cena)
        ja = {(a.toTuple(), b.toTuple()) for a, b in tocam}
        for a, b, marcas in segs:
            marcas = list(marcas)
            if marcas[_CURVA] is not None:
                if marcas[_CURVA] not in curvas:
                    curvas[marcas[_CURVA]] = Mesh.next_curve_id()
                marcas[_CURVA] = curvas[marcas[_CURVA]]
            if (a.toTuple(), b.toTuple()) not in ja:
                malha.add_edge(a, b)
            for x in _copied_edges(malha, [(a, b)]):
                stamp_edge_flags(x, marcas)
        todos += [(a, b) for a, b, _k in segs]
    return todos


def copiar(cena, historia, original, matrizes):
    """Uma cópia do ``original`` (o ``retrato``) em cada matriz."""
    if not matrizes:
        raise ValueError("nenhuma cópia cabe nesta distância")
    if len(matrizes) > MAXIMO:
        raise ValueError(f"o máximo é de {MAXIMO} cópias por vez")
    _executar(cena, historia, lambda c: _carimbar(c, *original, matrizes))


def retrato(arestas, faces):
    """As linhas e faces em coordenadas, para copiar mesmo que a malha mude depois."""
    return ([(V(e.a), V(e.b), edge_flags(e)) for e in arestas],
            [([V(p) for p in f.vertices], [[V(p) for p in h] for h in f.holes], dict(f.attrs), f.interior) for f in faces])


def _pontos(arestas, faces):
    pts = [p for e in arestas for p in (e.a, e.b)] + [p for f in faces for anel in (f.vertices, *f.holes) for p in anel]
    return list({p.toTuple(): V(p) for p in pts}.values())


def mover(cena, historia, arestas, faces, matriz, comando):
    """Leva a própria linha. Solta das vizinhas, como no ArchiCAD; se é borda de face, a face acompanha (``comando``)."""
    if faces or any(e.faces for e in arestas):
        pts = _pontos(arestas, faces)
        E._executar(historia, comando(pts))
        cena.selection.clear()
        return
    dados, _f = retrato(arestas, ())

    def mutar(c):
        pontas = {v for e in arestas for v in (e.v0, e.v1)}
        for e in arestas:
            c.mesh.remove_edge(e)
        c.mesh.drop_orphan_vertices(pontas)
        return _carimbar(c, dados, (), [matriz])

    _executar(cena, historia, mutar)


def arrastar(cena, historia, arestas, faces, d):
    mover(cena, historia, arestas, faces, translacao(d), lambda pts: MoveVerticesCommand(pts, d, carry_textures=True))


def girar(cena, historia, arestas, faces, centro, normal, graus):
    mover(cena, historia, arestas, faces, rotation_matrix(centro, normal, graus),
          lambda pts: RotateVerticesCommand(pts, centro, normal, graus, carry_textures=True))


def espelhar(cena, historia, arestas, faces, a, b, normal):
    m, n = espelhamento(a, b, normal)
    mover(cena, historia, arestas, faces, m, lambda pts: FlipVerticesCommand(pts, a, n, faces=faces))


# ---- Multiplicar --------------------------------------------------------------
TIPOS = {"arrastar": "Arrastar", "girar": "Girar", "elevar": "Elevar", "matriz": "Matriz"}
METODOS = {"inc_ext": "Incremento\ne extensão", "inc": "Incremento", "ext": "Extensão", "dist": "Distribuir"}
GIROS = {"nenhum": "Nenhuma", "caminho": "Girar com o caminho", "aleatorio": "Aleatória"}
MULTIPLICAR = {"tipo": "arrastar", "metodo": "inc_ext", "copias": 1, "copias2": 1, "espaco": 1.0, "espaco2": 1.0,
               "graus": 30.0, "dz": 0.0, "dz2": 0.0, "menos1": False, "caminho": False, "giro": "nenhum"}


def passos(metodo, copias, espaco, menos1, medidas):
    """As distâncias (ou ângulos) das cópias; ``medidas`` = o que foi marcado no desenho."""
    if metodo == "inc":
        passo, n = medidas[0], copias
    elif metodo == "dist":
        passo, n = medidas[0] / copias, copias - (1 if menos1 else 0)
    else:
        total = medidas[-1]
        passo = medidas[0] if metodo == "inc_ext" else math.copysign(espaco, total)
        if abs(passo) < 1e-6:
            raise ValueError("o espaçamento é zero")
        n = int(total / passo + 1e-4)
    if n > MAXIMO:
        raise ValueError(f"o máximo é de {MAXIMO} cópias por vez")
    if abs(passo) < 1e-6:
        raise ValueError("o espaçamento é zero")
    return [passo * k for k in range(1, n + 1)]


def cliques(p):
    """Quantas medidas o método pede em cada direção."""
    return 2 if p["metodo"] == "inc_ext" else 1


def elevacoes(p):
    """As matrizes da multiplicação em altura, que não precisa de cliques."""
    alturas = passos(p["metodo"], p["copias"], p["espaco"], p["menos1"], [p["dz"]])
    return [translacao(V(0, 0, h)) for h in alturas]


def _torcer(m, p, pega, normal, k):
    """A cópia ``k`` com o giro aleatório em volta do ponto de pega, sempre o mesmo para a prévia não tremer."""
    if p["giro"] != "aleatorio":
        return m
    return rotation_matrix(m.map(pega), normal, random.Random(k * 7919).uniform(0, 360)) * m


def em_linha(p, pega, normal, direcao, medidas):
    saida = []
    for k, s in enumerate(passos(p["metodo"], p["copias"], p["espaco"], p["menos1"], medidas), 1):
        saida.append(_torcer(translacao(direcao * s + V(0, 0, p["dz"] * k)), p, pega, normal, k))
    return saida


def em_volta(p, pega, normal, centro, medidas):
    saida = []
    for k, g in enumerate(passos(p["metodo"], p["copias"], p["graus"], p["menos1"], medidas), 1):
        m = rotation_matrix(centro, normal, g)
        if p["giro"] != "caminho":
            m = translacao(m.map(pega) - pega)
        saida.append(_torcer(translacao(V(0, 0, p["dz"] * k)) * m, p, pega, normal, k))
    return saida


def em_grade(p, dir1, medidas1, dir2, medidas2):
    um = passos(p["metodo"], p["copias"], p["espaco"], p["menos1"], medidas1)
    dois = passos(p["metodo"], p["copias2"], p["espaco2"], p["menos1"], medidas2) if dir2 is not None else []
    if (len(um) + 1) * (len(dois) + 1) - 1 > MAXIMO:
        raise ValueError(f"o máximo é de {MAXIMO} cópias por vez")
    return [translacao(dir1 * s + (dir2 * t if dir2 is not None else V()) + V(0, 0, p["dz"] * i + p["dz2"] * j))
            for i, s in enumerate([0.0, *um]) for j, t in enumerate([0.0, *dois]) if i or j]


def comprimento(caminho):
    return sum((b - a).length() for a, b in zip(caminho, caminho[1:]))


def ao_longo(caminho, p):
    """A distância, pelo caminho, do começo até o ponto dele mais perto de ``p``."""
    melhor, andado = (math.inf, 0.0), 0.0
    for a, b in zip(caminho, caminho[1:]):
        q = _no_segmento(p, a, b)
        melhor = min(melhor, ((p - q).length(), andado + (q - a).length()))
        andado += (b - a).length()
    return melhor[1]


def _lugar(caminho, s):
    for i, (a, b) in enumerate(zip(caminho, caminho[1:])):
        trecho = (b - a).length()
        if s <= trecho + 1e-4 or i == len(caminho) - 2:
            return a + (b - a) * (s / trecho), (b - a).normalized()
        s -= trecho


def no_caminho(p, pega, normal, caminho, medidas):
    total, inicio, saida = comprimento(caminho), caminho[0], []
    rumo0 = _lugar(caminho, 0.0)[1]
    for k, s in enumerate(passos(p["metodo"], p["copias"], p["espaco"], p["menos1"], medidas), 1):
        if s > total + 1e-4:
            break
        ponto, rumo = _lugar(caminho, s)
        m = translacao(ponto - inicio + V(0, 0, p["dz"] * k))
        if p["giro"] == "caminho":
            m = m * rotation_matrix(inicio, normal, angulo(rumo0, rumo, normal))
        saida.append(_torcer(m, p, pega, normal, k))
    return saida


def angulo(u, w, normal):
    """Graus de ``u`` a ``w`` em volta de ``normal``, de -180 a 180."""
    return math.degrees(math.atan2(V.dotProduct(V.crossProduct(u, w), normal), V.dotProduct(u, w)))


def centro_do_arco(pts):
    a, m, b = pts[0], pts[len(pts) // 2], pts[-1] if (pts[-1] - pts[0]).length() > 1e-4 else pts[len(pts) // 4]
    u = (m - a).normalized()
    w = b - a
    w = (w - u * V.dotProduct(w, u)).normalized()
    c = _circumcenter2(*((V.dotProduct(q - a, u), V.dotProduct(q - a, w)) for q in (a, m, b)))
    if c is None:
        raise ValueError("clique num arco ou num círculo")
    return a + u * c[0] + w * c[1]
