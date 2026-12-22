# SPDX-License-Identifier: GPL-3.0-or-later
"""Chanfrar (reto) e bolear (curvo) arestas de sólidos e cantos de segmentos desenhados.

O corte de aresta é o de ``core.fillet``. Aqui ficam as medidas pedidas ao usuário, o canto entre dois segmentos,
o canto de duas paredes unidas e a memória: num elemento do ArchBIM o chanfro fica nos dados (``chanfros``) e é
refeito cada vez que o elemento é reconstruído (``Seguidor``).
"""
from __future__ import annotations

import copy
import math

from PySide6.QtGui import QVector3D as V

from core import history, solids
from core.fillet import _inward, _section_offsets, apply_fillet, plan_fillet
from core.group import Group, _copy_mesh
from core.mesh import Mesh, edge_flags, stamp_edge_flags

from . import elementos as E
from . import juntas

#: menor raio do boleado e menor medida do chanfro (m)
MINIMO = 0.0005
#: o desenho solda pontos a menos de 0,1 mm: nenhuma faceta do arco fica menor que isto
_FACETA = 0.0002
#: folga ao procurar, no elemento refeito, a aresta que foi chanfrada
_PERTO = 2e-4
#: marca, no ``ext`` do grupo, de que a malha atual já tem os chanfros dos dados
FEITO = juntas.CHANFRADA
#: chamada com o texto do aviso quando um elemento refeito perde a aresta de um chanfro
AO_PERDER = None

RETO, CURVO = "reto", "curvo"
#: como se mede o chanfro reto: chave -> rótulo
RETOS = {"reta": "Tamanho da reta do chanfro", "distancia": "Distância igual nos dois lados",
         "duas": "Duas distâncias", "angulo": "Distância e ângulo"}
PADRAO = {"forma": RETO, "medida": "reta", "valor": 0.02, "valor2": 0.02, "graus": 45.0, "raio": 0.02,
          "segmentos": 8, "inverter": False}


def validar(m):
    """As medidas conferidas; ValueError diz o que está errado."""
    m = {**PADRAO, **m}
    usados = [("raio", "o raio do boleado")] if m["forma"] == CURVO else [("valor", "a medida do chanfro")]
    if m["forma"] == RETO and m["medida"] == "duas":
        usados.append(("valor2", "a segunda distância"))
    for chave, nome in usados:
        if not m[chave] >= MINIMO - 1e-9:
            raise ValueError(f"{nome} precisa ser de 0,5 mm ou mais")
    if m["forma"] == RETO and m["medida"] == "angulo" and not 0 < m["graus"] < 180:
        raise ValueError("o ângulo fica entre 0 e 180°")
    return m


def recuos(m, alfa):
    """Quanto o corte anda em cada lado de um canto de ângulo ``alfa`` (radianos)."""
    if m["forma"] == CURVO:
        r = m["raio"] / math.tan(alfa / 2)
        return r, r
    v, medida = m["valor"], m["medida"]
    if medida == "reta":
        v = v / (2 * math.sin(alfa / 2))
    elif medida == "duas":
        return (m["valor2"], v) if m["inverter"] else (v, m["valor2"])
    elif medida == "angulo":
        b = math.radians(m["graus"])
        if b + alfa >= math.pi - 1e-3:
            raise ValueError("com este ângulo o chanfro não alcança o outro lado")
        outro = v * math.sin(b) / math.sin(alfa + b)
        return (outro, v) if m["inverter"] else (v, outro)
    return v, v


def _partes(m, alfa):
    return max(1, min(int(m["segmentos"]), int(m["raio"] * (math.pi - alfa) / _FACETA)))


def _secao(m, w1, w2):
    """Os pontos do corte, relativos ao canto, do lado ``w1`` ao lado ``w2``."""
    alfa = math.acos(max(-1.0, min(1.0, V.dotProduct(w1, w2))))
    if not math.radians(2) < alfa < math.radians(178):
        raise ValueError("os dois lados estão quase alinhados: não há canto para cortar")
    if m["forma"] == CURVO:
        return _section_offsets(w1, w2, m["raio"], _partes(m, alfa))[2]
    a, b = recuos(m, alfa)
    return [w1 * a, w2 * b]


# ---- Escolha ----------------------------------------------------------------
def _direcao(e):
    return (e.b - e.a).normalized()


def e_solida(e):
    """A aresta é a quina de um sólido (duas faces em ângulo), e não um segmento desenhado."""
    return len(e.faces) == 2 and abs(V.dotProduct(e.faces[0].normal(), e.faces[1].normal())) < 0.9999


def _lados(e):
    return sorted(tuple(round(c, 3) + 0.0 for c in f.normal().toTuple()) for f in e.faces)


def aresta_inteira(malha, e):
    """``e`` com os pedaços na mesma reta e entre os mesmos planos, ou a curva inteira de que faz parte."""
    if e.curve is not None:
        return list(malha.curve_edges(e))
    saida, d, lados = [e], _direcao(e), _lados(e)
    for v in (e.v0, e.v1):
        atual = e
        while True:
            seguinte = next((x for x in v.edges if x is not atual and x not in saida
                             and abs(V.dotProduct(_direcao(x), d)) > 0.999999 and _lados(x) == lados), None)
            if seguinte is None:
                break
            saida.append(seguinte)
            atual, v = seguinte, seguinte.other(v)
    return saida


def sequencia(malha, e, face=None):
    """As arestas ligadas a ``e`` em sequência: o contorno da face, ou a linha desenhada até onde ela se divide."""
    if e.faces:
        face = face if face in e.faces else max(e.faces, key=lambda f: f.normal().z())
        aneis = [face.loop, *face.hole_loops]
        anel = next(a for a in aneis if e.v0 in a and e.v1 in a)
        lista = [malha.find_edge(a, b) for a, b in zip(anel, [*anel[1:], anel[0]])]
        return [x for x in lista if x is not None and (e_solida(x) or not e_solida(e))]
    saida = [e]
    for v, no_fim in ((e.v1, True), (e.v0, False)):
        atual = e
        while len(v.edges) == 2:
            atual = next(x for x in v.edges if x is not atual)
            if atual in saida:
                return saida
            saida.insert(len(saida) if no_fim else 0, atual)
            v = atual.other(v)
    return saida


# ---- Plano ------------------------------------------------------------------
class Plano:
    """O que vai mudar numa malha: o corte das quinas e os cantos de segmentos, já conferidos."""

    def __init__(self):
        self.quinas, self.cantos = None, []

    @property
    def faces(self):
        return self.quinas.new_faces if self.quinas else []

    @property
    def linhas(self):
        """O contorno do corte: os lados de faceta que uma faceta só usa, e os cantos dos segmentos."""
        lados = {}
        for f in self.faces:
            for a, b in zip(f, [*f[1:], f[0]]):
                chave = frozenset(tuple(round(c, 5) for c in p.toTuple()) for p in (a, b))
                lados[chave] = None if chave in lados else (a, b)
        return [x for x in lados.values() if x] + [(a, b) for *_x, pts in self.cantos for a, b in zip(pts, pts[1:])]

    def aplicar(self, malha):
        if self.quinas:
            apply_fillet(malha, self.quinas)
        if self.cantos:
            _cortar_cantos(malha, self.cantos)
        malha.prune_orphan_vertices()                     # os cantos cortados não contam mais na caixa do elemento


def planejar(malha, arestas, m):
    """O ``Plano`` do corte de ``arestas``; ValueError diz por que não dá."""
    m = validar(m)
    arestas = list(dict.fromkeys(arestas))
    if not arestas:
        raise ValueError("escolha ao menos uma aresta")
    p = Plano()
    quinas = [e for e in arestas if e_solida(e)]
    segmentos = [e for e in arestas if not e_solida(e)]
    if any(len(e.faces) > 2 for e in segmentos):
        raise ValueError("mais de duas faces se encontram numa das arestas")
    if quinas and segmentos:
        pontas = {id(v) for e in quinas for v in (e.v0, e.v1)}
        if any(id(v) in pontas for e in segmentos for v in (e.v0, e.v1)):
            raise ValueError("faça as arestas do sólido e os segmentos ligados a elas em duas vezes")
    if quinas:
        p.quinas = _planejar_quinas(malha, quinas, m)
    if segmentos:
        p.cantos = _planejar_cantos(segmentos, m)
    return p


def _primeira_face(e, contagem):
    """A face onde se mede a distância 1: a que mais arestas escolhidas dividem, depois a mais deitada."""
    return max(e.faces, key=lambda f: (contagem[id(f)], round(abs(f.normal().z()), 4),
                                       *(round(c, 4) for c in f.normal().toTuple())))


def _planejar_quinas(malha, arestas, m):
    lados, partes = None, 1
    if m["forma"] == CURVO:
        medida, valor = "radius", m["raio"]
        partes = min(_partes(m, math.acos(max(-1.0, min(1.0, V.dotProduct(
            _inward(e.faces[0], e.v0, e.v1), _inward(e.faces[1], e.v0, e.v1)))))) for e in arestas)
    else:
        medida, valor = ("width" if m["medida"] == "reta" else "offset"), m["valor"]
        if m["medida"] in ("duas", "angulo"):
            contagem, lados = {}, {}
            for e in arestas:
                for f in e.faces:
                    contagem[id(f)] = contagem.get(id(f), 0) + 1
            for e in arestas:
                w1, w2 = (_inward(f, e.v0, e.v1) for f in e.faces)
                a, b = recuos(m, math.acos(max(-1.0, min(1.0, V.dotProduct(w1, w2)))))
                lados[id(e)] = (a, b) if _primeira_face(e, contagem) is e.faces[0] else (b, a)
    plano = plan_fillet(malha, arestas, valor, partes, measure=medida, sides=lados)
    if isinstance(plano, str):
        raise ValueError(plano if m["forma"] == CURVO else plano.replace("O raio é muito grande", "O chanfro é muito grande"))
    if m["forma"] == RETO:
        plano.soft = []                                   # face plana: as linhas dela ficam à vista
    return plano


# ---- Cantos de segmentos ----------------------------------------------------
def _cruzamento(a, b):
    """Onde se encontram as retas de dois segmentos soltos no mesmo plano."""
    u, w = _direcao(a), _direcao(b)
    n = V.crossProduct(u, w)
    if n.length() < 1e-4:
        raise ValueError("os dois segmentos são paralelos: não há canto")
    r = b.a - a.a
    if abs(V.dotProduct(r, n.normalized())) > 1e-3:
        raise ValueError("os dois segmentos não estão no mesmo plano")
    return a.a + u * (V.dotProduct(V.crossProduct(r, w), n) / n.lengthSquared())


def _planejar_cantos(segmentos, m):
    """[(aresta 1, vértice, aresta 2, vértice, pontos do corte)], um por encontro de dois segmentos escolhidos."""
    encontros = {}
    for i, e in enumerate(segmentos):
        for v in (e.v0, e.v1):
            encontros.setdefault(id(v), (v, []))[1].append((i, e))
    pares, n = [], len(segmentos)
    for v, juntos in encontros.values():
        if len(juntos) > 2:
            raise ValueError("três ou mais segmentos escolhidos se encontram no mesmo ponto")
        if len(juntos) == 2:
            (i, a), (j, b) = juntos
            if abs(V.dotProduct(_direcao(a), _direcao(b))) > 0.99999:
                continue                                  # em linha reta: não é canto
            pares.append((b, v, a, v, v.position) if n > 2 and i == 0 and j == n - 1 else (a, v, b, v, v.position))
    if not pares:
        if n != 2 or any(e.faces for e in segmentos):
            raise ValueError("escolha dois segmentos que formem um canto")
        a, b = segmentos                                  # não se tocam: vão até o cruzamento das duas retas
        canto = _cruzamento(a, b)
        va, vb = (min((e.v0, e.v1), key=lambda v: (v.position - canto).length()) for e in (a, b))
        pares = [(a, va, b, vb, canto)]
    cantos, sobra = [], {id(e): [e, e.a, e.b] for e in segmentos}
    for a, va, b, vb, p in pares:
        for f in {*va.faces(), *vb.faces()}:
            if f not in a.faces or f not in b.faces:
                raise ValueError("outra face usa este canto: o corte abriria um buraco nela")
        w1, w2 = ((e.other(v).position - p).normalized() for e, v in ((a, va), (b, vb)))
        pts = [p + o for o in _secao(m, w1, w2)]
        for e, v, q in ((a, va, pts[0]), (b, vb, pts[-1])):
            sobra[id(e)][1 if v is e.v0 else 2] = q
        cantos.append((a, va, b, vb, pts))
    for e, p, q in sobra.values():
        if V.dotProduct(q - p, _direcao(e)) < -1e-6:
            raise ValueError("a medida é maior que um dos segmentos")
    return cantos


def _cortar_cantos(malha, cantos):
    novo, pontas, faces, arestas = {}, {}, {}, {}
    for a, va, b, vb, pts in cantos:
        for e, v, q in ((a, va, pts[0]), (b, vb, pts[-1])):
            pontas[id(e), id(v)] = q
            arestas[id(e)] = e
            for f in e.faces:
                if v in f.loop or any(v in h for h in f.hole_loops):
                    faces[id(f)] = f
        novo[id(va)] = (a.other(va), pts)

    def anel(vs):
        saida = []
        for i, v in enumerate(vs):
            if id(v) not in novo:
                saida.append(V(v.position))
                continue
            antes, pts = novo[id(v)]
            saida += pts if vs[i - 1] is antes else pts[::-1]
        return saida

    refeitas = [(anel(f.loop), [anel(h) for h in f.hole_loops], dict(f.attrs), f.interior) for f in faces.values()]
    retas = [(pontas.get((id(e), id(e.v0)), e.a), pontas.get((id(e), id(e.v1)), e.b), edge_flags(e))
             for e in arestas.values()]
    for f in faces.values():
        malha.remove_face(f)
    for e in arestas.values():
        malha.remove_edge(e)
    for loop, furos, attrs, interior in refeitas:
        f = malha.add_face(loop, furos)
        f.attrs, f.interior = attrs, interior
    for p, q, marcas in retas:
        if (q - p).length() > 1e-4:
            stamp_edge_flags(malha.add_edge(p, q), marcas)
    for *_x, pts in cantos:
        for p, q in zip(pts, pts[1:]):
            malha.add_edge(p, q)
        if len(pts) > 2:
            malha.tag_curve(pts, closed=False)


# ---- Canto de duas paredes unidas -------------------------------------------
def na_junta(e):
    """O id da parede vizinha, se a aresta é o canto entre duas paredes unidas."""
    return next((f.attrs["junta"] for f in e.faces if f.attrs.get("junta")), None) if len(e.faces) == 2 else None


def par_da_junta(cena, g, e):
    """[(parede, arestas)] do outro lado do canto."""
    outra = E.por_id(cena, na_junta(e))
    if outra is None:
        return []
    volta = E._matriz(outra).inverted()[0] * E._matriz(g)
    a, b = volta.map(e.a), volta.map(e.b)
    return [(outra, [x for x in outra.mesh.edges if na_junta(x) and _no_segmento(x.a, a, b) and _no_segmento(x.b, a, b)])]


def _lamina(cena, g, e, m):
    """(pontos do corte em ``e.a``, sólido a tirar da parede ``g``) para o canto dela com a vizinha."""
    minha = next((f for f in e.faces if not f.attrs.get("junta")), None)
    outra = E.por_id(cena, na_junta(e))
    if minha is None or outra is None:
        raise ValueError("esta linha fica dentro da união das paredes")
    d = _direcao(e)
    w1, n1 = _inward(minha, e.v0, e.v1), minha.normal().normalized()
    volta = E._matriz(g).inverted()[0] * E._matriz(outra)
    w2 = None
    for f in outra.mesh.faces:
        if f.attrs.get("junta"):
            continue
        n = volta.mapVector(f.normal()).normalized()
        q = volta.map(f.vertices[0])
        if (abs(V.dotProduct(n, d)) < 1e-3 and abs(V.dotProduct(n, n1)) < 0.9999
                and abs(V.dotProduct(q - e.a, n)) < 1e-3):
            w2 = V.crossProduct(n, d).normalized()
            if V.dotProduct(volta.map(f.centroid()) - e.a, w2) < 0:
                w2 = -w2
            break
    if w2 is None:
        raise ValueError("neste encontro as paredes não formam um canto")
    if V.dotProduct(n1, w2) > -1e-3:
        raise ValueError("o canto de dentro de duas paredes unidas não pode ser cortado")
    if E.dados(g)["id"] < E.dados(outra)["id"]:           # os dois lados do canto medem a distância 1 na mesma parede
        corte = _secao(m, w1, w2)
    else:
        corte = _secao(m, w2, w1)[::-1]
    maior = max(p.length() for p in corte)
    if maior > max(V.dotProduct(v - e.a, w1) for v in minha.vertices):
        raise ValueError("a medida é maior que a face da parede")
    sobra = maior * 4                                     # onde a parede acaba, a lâmina passa do topo e da base
    ao_longo = [V.dotProduct(v.position - e.a, d) for v in g.mesh.vertices
                if V.crossProduct(v.position - e.a, d).length() < 1e-3]
    comp = e.length()
    ini = -sobra if min(ao_longo) > -1e-3 else 0.0
    fim = comp + (sobra if max(ao_longo) < comp + 1e-3 else 0.0)
    fora = (w1 + w2).normalized() * -maior
    base = [e.a + p for p in (*corte, corte[-1] + fora, corte[0] + fora)]
    if V.dotProduct(V.crossProduct(base[1] - base[0], base[-1] - base[0]), d) < 0:
        base.reverse()
    n = len(base)
    malha = Mesh()
    pe, topo = [p + d * ini for p in base], [p + d * fim for p in base]
    faces = [pe[::-1], topo] + [[pe[i], pe[(i + 1) % n], topo[(i + 1) % n], topo[i]] for i in range(n)]
    for pts in faces:
        malha.add_face(pts).attrs.update({k: v for k, v in minha.attrs.items() if k in ("color", "mat", "texture", "opacity")})
    if len(corte) > 2:
        for x in malha.edges:
            f = x.faces
            x.soft = V.dotProduct(f[0].normal(), f[1].normal()) > 0.7
    return [e.a + p for p in corte], malha


def _subtrair(malha, laminas, lisa):
    fontes = solids._Sources()
    try:
        corpo = solids._to_manifold(Group(malha, name="parede"), fontes, 0)
        antes = corpo.volume()
        for i, x in enumerate(laminas, 1):
            corpo = corpo - solids._to_manifold(Group(x, name="corte"), fontes, i)
    except solids.SolidError as erro:
        raise ValueError(str(erro)) from erro
    if corpo.is_empty() or corpo.volume() >= antes:
        raise ValueError("o corte não alcança a parede")
    nova = solids._group_from_loops(solids._loops_from(corpo, fontes), fontes, "parede", None).mesh
    planos = [(f.normal().normalized(), f.vertices[0]) for x in laminas for f in x.faces]
    for e in nova.edges:                                  # a emenda do corte com a vizinha não é linha à vista
        if len(e.faces) == 2 and na_junta(e):
            f = next((x for x in e.faces if not x.attrs.get("junta")), None)
            if f is not None and any(abs(V.dotProduct(n, f.normal().normalized())) > 0.9999
                                     and abs(V.dotProduct(e.a - q, n)) < 1e-4 for n, q in planos):
                e.hidden = True
        elif len(e.faces) == 2 and lisa and abs(e.a.z() - e.b.z()) > 1e-3:
            de_corte = [any(abs(V.dotProduct(n, f.normal().normalized())) > 0.9999
                            and abs(V.dotProduct(e.a - q, n)) < 1e-4 for n, q in planos) for f in e.faces]
            if any(de_corte) and V.dotProduct(e.faces[0].normal(), e.faces[1].normal()) > 0.7:
                e.soft = True                             # onde a curva encosta na face da parede não há linha
    return nova


# ---- Elementos do ArchBIM ---------------------------------------------------
def cortar(cena, g, malha, arestas, m):
    """A malha do elemento ``g`` com o corte (``malha`` é alterada)."""
    m = validar(m)
    laminas = [_lamina(cena, g, e, m)[1] for e in arestas if na_junta(e)]
    resto = [e for e in arestas if not na_junta(e)]
    if any(not e_solida(e) for e in resto):
        raise ValueError("num elemento do ArchBIM, escolha arestas entre duas faces em ângulo")
    if resto:
        planejar(malha, resto, m).aplicar(malha)
    return _subtrair(malha, laminas, m["forma"] == CURVO) if laminas else malha


def _giro(d):
    """O ângulo (graus) do elemento nas suas próprias coordenadas: o chanfro gira com ele."""
    pts = d.get("pontos")
    if pts and len(pts) == 2:
        return math.degrees(math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0]))
    return float(d.get("angulo") or 0.0)


def _girado(p, graus):
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    return p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2]


def _caixa(malha, giro):
    pts = [_girado(v.position.toTuple(), -giro) for v in malha.vertices]
    return [[min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]]


def _no_segmento(p, a, b, folga=_PERTO):
    d = b - a
    t = max(0.0, min(1.0, V.dotProduct(p - a, d) / (d.lengthSquared() or 1.0)))
    return (a + d * t - p).length() < folga


def _levado(p, op, giro, caixa, proporcional):
    """Onde foi parar um ponto do elemento de antes no elemento refeito com outras medidas."""
    if op.get("caixa") is None:
        return V(*p)
    saida = []
    for c, lo, hi, lo2, hi2 in zip(_girado(p, -op["giro"]), *op["caixa"], *caixa):
        k = (c - lo) / (hi - lo) if hi - lo > 1e-6 else 0.0
        if proporcional or abs(k - 0.5) < 1e-3:
            saida.append(lo2 + k * (hi2 - lo2))
        else:                                             # a mesma distância até o lado mais próximo
            saida.append(lo2 + c - lo if k < 0.5 else hi2 - (hi - c))
    return V(*_girado(saida, giro))


def achar(malha, op, giro):
    """(arestas do chanfro ``op`` nesta malha, quantas não existem mais)."""
    caixa = _caixa(malha, giro)
    melhor = ([], len(op["arestas"]))
    for proporcional in (False, True):
        achadas, faltam = [], 0
        for a, b in op["arestas"]:
            a, b = (_levado(p, op, giro, caixa, proporcional) for p in (a, b))
            novas = [e for e in malha.edges if _no_segmento(e.a, a, b) and _no_segmento(e.b, a, b)]
            achadas += novas
            faltam += not novas
        if faltam < melhor[1]:
            melhor = (achadas, faltam)
    return melhor


def refazer(cena, g):
    """(malha, dados, quantos chanfros se perderam): os chanfros dos dados sobre a malha nova do elemento."""
    d = copy.deepcopy(E.dados(g))
    malha, giro, perdidos, mudou = _copy_mesh(g.mesh), _giro(d), 0, False
    for op in d["chanfros"]:
        arestas, faltam = achar(malha, op, giro)
        if arestas:
            caixa = _caixa(malha, giro)
            soltas = [[list(e.a.toTuple()), list(e.b.toTuple())] for e in arestas]
            try:
                malha = cortar(cena, g, malha, arestas, op)
                mudou = True
                if not faltam:
                    op.update(caixa=caixa, giro=giro, arestas=soltas)
            except ValueError:
                faltam = len(op["arestas"])
        perdidos += bool(faltam)
    return (malha if mudou else g.mesh), d, perdidos


class Seguidor:
    """Depois de cada comando: elemento reconstruído recebe de novo os seus chanfros, no mesmo passo de desfazer."""

    @staticmethod
    def antes(_cena):
        return None

    @staticmethod
    def depois(cena, _antes):
        if getattr(cena, "edit_group", None) is not None:
            return None
        trocas, exts, perdidos = [], [], 0
        for g, d in E.todos(cena):
            if not d.get("chanfros") or g.ext.get(FEITO):
                continue
            malha, novo, n = refazer(cena, g)
            perdidos += n
            trocas.append((g, g.mesh, malha))
            exts.append((g, copy.deepcopy(g.ext), {**copy.deepcopy(g.ext), E.CHAVE: novo, FEITO: True}))
        if not trocas:
            return None
        comando = juntas.RefazerParedes(trocas, exts)
        comando.do(cena)
        if perdidos and AO_PERDER is not None:
            AO_PERDER(f"{perdidos} chanfro(s) não couberam no elemento com a forma nova: confira as arestas")
        return comando


history.SEGUIDORES.append(Seguidor)


def _escala(g):
    x = E._matriz(g)
    ks = [x.column(i).toVector3D().length() for i in range(3)]
    if max(ks) - min(ks) > 1e-4 * max(ks):
        raise ValueError("o grupo foi esticado num sentido só: entre nele (dois cliques) para chanfrar")
    return ks[0]


def _na_escala(m, g):
    k = _escala(g) if g is not None else 1.0
    return m if abs(k - 1) < 1e-6 else {**m, **{c: m[c] / k for c in ("valor", "valor2", "raio")}}


def previa(cena, g, malha, arestas, m):
    """(faces, linhas) do resultado, nas coordenadas da malha; ValueError se não der."""
    m = _na_escala(validar(m), g)
    bim = g is not None and E.dados(g)
    cantos = [e for e in arestas if bim and na_junta(e)]
    resto = [e for e in arestas if not (bim and na_junta(e))]
    if bim and any(not e_solida(e) for e in resto):
        raise ValueError("num elemento do ArchBIM, escolha arestas entre duas faces em ângulo")
    faces, linhas = [], []
    if resto:
        p = planejar(malha, resto, m)
        faces, linhas = list(p.faces), list(p.linhas)
    for e in cantos:
        pts, _x = _lamina(cena, g, e, m)
        ao = e.b - e.a
        faces += [[p, q, q + ao, p + ao] for p, q in zip(pts, pts[1:])]
        linhas += [(p, p + ao) for p in (pts[0], pts[-1])]
    return faces, linhas


def aplicar(cena, historia, escolhas, m):
    """Corta ``escolhas`` ([(grupo ou None, malha, arestas)]) num passo só de desfazer."""
    m = validar(m)
    comandos, trocas, exts = [], [], []
    for g, malha, arestas in escolhas:
        medidas = _na_escala(m, g)
        if g is None or not E.dados(g):
            plano = planejar(malha, arestas, medidas)
            comandos.append(history.SnapshotMutation(lambda _c, p=plano, x=malha: p.aplicar(x), mesh=malha))
            continue
        nova = _copy_mesh(malha)
        chaves = {(e.a.toTuple(), e.b.toTuple()) for e in arestas}
        copia = [e for e in nova.edges if (e.a.toTuple(), e.b.toTuple()) in chaves
                 or (e.b.toTuple(), e.a.toTuple()) in chaves]
        d = copy.deepcopy(E.dados(g))
        op = {**medidas, "arestas": [[list(e.a.toTuple()), list(e.b.toTuple())] for e in arestas],
              "giro": _giro(d), "caixa": _caixa(malha, _giro(d))}
        trocas.append((g, malha, cortar(cena, g, nova, copia, medidas)))
        d["chanfros"] = [*(d.get("chanfros") or []), op]
        exts.append((g, copy.deepcopy(g.ext), {**copy.deepcopy(g.ext), E.CHAVE: d, FEITO: True}))
    if trocas:
        comandos.append(juntas.RefazerParedes(trocas, exts))
    if not comandos:
        raise ValueError("escolha ao menos uma aresta")
    E._executar(historia, comandos[0] if len(comandos) == 1 else history.CompoundCommand(comandos))


def remover(cena, historia, grupos):
    """Tira todos os chanfros dos elementos; devolve os grupos refeitos."""
    com = [g for g in grupos if (E.dados(g) or {}).get("chanfros")]
    if not com:
        raise ValueError("selecione um elemento do ArchBIM com chanfro (em linhas e grupos comuns, use Desfazer)")
    return [E.editar(cena, historia, g, chanfros=[]) for g in com]


def soltos(d, leva=None):
    """Os chanfros de ``d`` para um elemento derivado: valem na posição em que estão, passada por ``leva``."""
    leva = leva or (lambda p: p)
    return [{**copy.deepcopy(op), "caixa": None, "arestas": [[list(leva(p)) for p in par] for par in op["arestas"]]}
            for op in d.get("chanfros") or []]
