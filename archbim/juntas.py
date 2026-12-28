# SPDX-License-Identifier: GPL-3.0-or-later
"""União das paredes que se encontram: canto, encontro em T, cruzamento, topo a topo e sobreposição.

Cada parede continua um elemento, com os seus dados e os seus vãos; só o sólido dela muda. A ponta vai até
a reta do encontro, o que se sobrepõe fica com uma parede só, e as linhas que somem na união ficam ocultas.
Roda depois de cada comando (``core.history.SEGUIDORES``), no mesmo passo de desfazer.
"""
from __future__ import annotations

import copy
import hashlib
import math

import numpy as np
from PySide6.QtGui import QMatrix4x4, QVector3D
from shapely.geometry import LinearRing, LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from core import history, openings, solids
from core.group import Group
from core.mesh import PAINT_KEYS, Mesh

from . import elementos as E
from . import formas_parede as FP
from . import geometria as G
from . import recorte

#: marca, no ``ext`` do grupo, de com quem e como o sólido dele foi unido
CHAVE = "archbim_juntas"
#: marca, no ``ext``, de que a malha já tem os chanfros do elemento (``chanfro.py``); malha nova, sem a marca
CHANFRADA = "archbim_chanfrada"
#: folga de desenho: paredes a menos disto se encostam
FOLGA = 0.02
#: dois pontos a menos disto são o mesmo
_PERTO = 1e-3
#: dados novos que mudam o sólido: só contam na assinatura quando existem, para não refazer os projetos antigos
_SO_SE_HOUVER = ("espessura_fim", "forma_planta", "mat_corpo", "mat_externa", "mat_interna",
                 "camadas_def", "perfil_def", "saliencias")
#: chamada com (cena, paredes movidas, vizinhas novas) quando um movimento põe uma parede sobre outra
AO_ENCOSTAR = None


def _cruz(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _menos(a, b):
    return a[0] - b[0], a[1] - b[1]


def _anda(p, d, k):
    return p[0] + d[0] * k, p[1] + d[1] * k


def _cruzamento(p, u, q, v):
    """Onde a reta ``p``+``u`` encontra a reta ``q``+``v``."""
    return _anda(p, u, _cruz(_menos(q, p), v) / _cruz(u, v))


class Parede:
    """Uma parede no mundo: eixo, espessura e alturas."""

    def __init__(self, grupo, d):
        self.g, self.d, self.id = grupo, d, d["id"]
        m = E._matriz(grupo)
        self.m = np.array(m.copyDataTo(), dtype=float).reshape(4, 4)
        eixo = G.eixo(d)
        self.pts = [tuple(self.m[:2, :2] @ np.array(p[:2], dtype=float) + self.m[:2, 3]) for p in eixo]
        self.fechada = bool(d.get("fechada"))
        self.tracado = [tuple(self.m[:2, :2] @ np.array(p[:2], dtype=float) + self.m[:2, 3]) for p in d["pontos"]]
        self.t = d["espessura"]
        #: a seção em pé: só a parede de perfil complexo não é um retângulo
        self.perfil = d.get("perfil") if d.get("estrutura") == "perfil complexo" else None
        proprias = [d[c] for c in ("perfil_def", "saliencias") if d.get(c) and (c == "saliencias" or self.perfil)]
        if proprias:
            self.perfil = f"{self.perfil or ''} {proprias}"
        self.forma, self.t_fim = FP.forma(d), d.get("espessura_fim") or 0.0
        if self.t_fim:                                    # as faces não são paralelas: o canto nunca é meia-esquadria
            self.perfil, self.ts = f"trapezoidal {self.id}", (self.t, self.t_fim)
            self.t = max(self.ts)
        if self.forma == FP.POLIGONAL:                    # só recebe as outras, nas faces do contorno
            self.t, self.fechada = 0.0, True
        base = d["z"] + d.get("elevacao", 0.0) + self.m[2, 3]
        alto = max(d["altura"], (d.get("altura_pico") or 0.0) if d.get("forma_topo", "reto") != "reto" else 0.0)
        self.z0, self.z1 = base + min(G.cotas(d)), base + max(G.cotas(d)) + alto
        self.pontas = {}                                  # 0 (início) ou 1 (fim) -> reta do encontro
        n = len(self.pts)
        self.trechos = [(self.pts[i], self.pts[(i + 1) % n]) for i in range(n if self.fechada else n - 1)]
        self.comprimento = sum(math.dist(a, b) for a, b in self.trechos)
        if self.forma == FP.POLIGONAL:
            self.planta = Polygon(self.pts)
        elif self.t_fim:
            self.planta = Polygon([*self.face(1), *self.face(-1)[::-1]])
        elif self.fechada:
            self.planta = LinearRing(self.pts).buffer(self.t / 2, join_style="mitre")
        else:
            self.planta = LineString(self.pts).buffer(self.t / 2, cap_style="flat", join_style="mitre")

    def face(self, lado):
        """A reta da face da parede trapezoidal: 1 à esquerda do traçado, -1 à direita."""
        dx, dy, _ = G._direcao(*self.tracado)
        return tuple(_anda(p, (-dy, dx), lado * t / 2) for p, t in zip(self.pts, self.ts))

    def ponta(self, k):
        """(ponto, direção para fora) da ponta 0 ou 1."""
        p, dentro = (self.pts[0], self.pts[1]) if k == 0 else (self.pts[-1], self.pts[-2])
        ux, uy, _ = G._direcao(dentro, p)
        return p, (ux, uy)


def _serve(grupo, d):
    """Só parede em pé e sem escala entra na conta."""
    m = E._matriz(grupo)
    x, z = m.column(0), m.column(2)
    return (d["tipo"] == "parede" and abs(z.z() - 1) < 1e-5 and abs(math.hypot(x.x(), x.y()) - 1) < 1e-5
            and m.determinant() > 0 and len(d["pontos"]) >= 2 and d.get("altura"))


def paredes(cena):
    saida = {}
    for g, d in E.todos(cena):
        if d["tipo"] == "parede":
            try:
                if _serve(g, d):
                    saida[d["id"]] = Parede(g, d)
            except (ValueError, KeyError, TypeError):
                continue                                  # dados que nem viram sólido: fica fora da união
    return saida


def _encostadas(todas):
    """{id: ids das paredes que tocam nela}, querendo unir ou não."""
    lista = list(todas.values())
    viz = {p.id: set() for p in lista}
    if len(lista) < 2:
        return viz
    caixas = np.array([(*p.planta.bounds, p.z0, p.z1) for p in lista])
    for i, p in enumerate(lista):
        c, r = caixas[i], caixas[i + 1:]
        perto = ((r[:, 0] <= c[2] + FOLGA) & (r[:, 2] >= c[0] - FOLGA) & (r[:, 1] <= c[3] + FOLGA)
                 & (r[:, 3] >= c[1] - FOLGA) & (r[:, 4] < c[5] - 0.01) & (r[:, 5] > c[4] + 0.01))
        for j in np.flatnonzero(perto).tolist():
            q = lista[i + 1 + j]
            if p.planta.distance(q.planta) <= FOLGA:
                viz[p.id].add(q.id)
                viz[q.id].add(p.id)
    return viz


def _hospedada(d):
    """Presa a outra parede; a cópia colada tem outro id e já é independente."""
    return (d.get("hospedeira") or {}).get("eu") == d["id"]


def unem(a, b):
    """As duas aceitam união e são da mesma etapa da reforma."""
    if _hospedada(a) != _hospedada(b):      # a hospedada só se une às outras hospedadas
        return False
    return a.get("unir", True) and b.get("unir", True) and a.get("reforma") == b.get("reforma")


# ---- As pontas ---------------------------------------------------------------
def _face_de(b, trecho, u, longe=False):
    """A reta da face de ``b`` por onde chega quem vem na direção ``u`` (ou a face oposta)."""
    p, q = trecho
    dx, dy, _ = G._direcao(p, q)
    n = (-dy, dx)
    if b.t_fim:
        return b.face((-1 if u[0] * n[0] + u[1] * n[1] > 0 else 1) * (-1 if longe else 1))
    k = (-b.t if u[0] * n[0] + u[1] * n[1] > 0 else b.t) / 2 * (-1 if longe else 1)
    return _anda(p, n, k), _anda(q, n, k)


def _mesma_altura(a, b):
    return abs(a.z0 - b.z0) <= 0.01 and abs(a.z1 - b.z1) <= 0.01


def _retas_do_canto(a, ka, b, kb):
    """(reta da ponta de ``a``, reta da ponta de ``b``): meia-esquadria, ou a mais alta passando."""
    (p, u), (q, v) = a.ponta(ka), b.ponta(kb)
    ta, tb = a.trechos[0 if ka == 0 else -1], b.trechos[0 if kb == 0 else -1]
    # seções diferentes na meia-esquadria deixam dentes: a de perfil complexo passa e a outra morre dentro dela
    # shortcut: dois perfis complexos diferentes ainda mostram o ressalto de um no outro; resolver com esquadria em 3D
    secoes = a.perfil != b.perfil or (a.perfil and abs(a.t - b.t) > 1e-4)
    if secoes or not _mesma_altura(a, b):
        a_passa = (a.z1 - a.z0, bool(a.perfil), a.t, a.id) > (b.z1 - b.z0, bool(b.perfil), b.t, b.id)
        return _face_de(b, tb, u, longe=a_passa), _face_de(a, ta, v, longe=not a_passa)
    na, nb = (-u[1], u[0]), (v[1], -v[0])
    reta = tuple(_cruzamento(_anda(p, na, s * a.t / 2), u, _anda(q, nb, s * b.t / 2), v) for s in (1, -1))
    return reta, reta


def _cabe(p, k, reta):
    """A ponta cortada na reta deixa parede de pé e não foge do lugar."""
    a, u = p.ponta(k)
    trecho = p.trechos[0 if k == 0 else -1]
    v = _menos(reta[1], reta[0])
    if abs(_cruz(u, v)) < 0.05 * math.hypot(*v):
        return False
    n = (-u[1], u[0])
    anda = [_cruz(_menos(reta[0], _anda(a, n, s * p.t / 2)), v) / _cruz(u, v) for s in (-1, 0, 1)]
    sobra = math.dist(*trecho) / (2 if len(p.trechos) == 1 else 1)
    return min(anda) > -sobra + 0.005 and max(abs(x) for x in anda) < 8 * p.t


def _encontros(todas, viz):
    """([(tipo, a, ponta, b, ponta)] dos cantos, {(a, ponta): [(seno, b, trecho)]} dos tês)."""
    pares, tes = [], {}
    for a in todas.values():
        if a.fechada:
            continue
        for ka in (0, 1):
            p, u = a.ponta(ka)
            for ident in sorted(viz[a.id]):
                b = todas[ident]
                cantos = []
                for kb in (() if b.fechada else (0, 1)):
                    q, v = b.ponta(kb)
                    seno, junto = abs(_cruz(u, v)), u[0] * v[0] + u[1] * v[1]
                    if seno < 0.05:
                        ao_longo = _menos(q, p)[0] * u[0] + _menos(q, p)[1] * u[1]
                        if (junto < 0 and abs(_cruz(_menos(q, p), u)) < (a.t + b.t) / 2 - 1e-3
                                and -(a.t + b.t) / 2 <= ao_longo <= FOLGA):
                            cantos.append((0, a.id, ka, b.id, kb))
                    elif (seno > 0.2 or junto < 0) and (
                            math.dist(a.tracado[-ka], b.tracado[-kb]) <= FOLGA      # desenhadas do mesmo ponto
                            or (abs(_cruz(_menos(p, q), v)) <= b.t / 2 + FOLGA
                                and abs(_cruz(_menos(q, p), u)) <= a.t / 2 + FOLGA)):
                        cantos.append((1, a.id, ka, b.id, kb))
                pares += [c for c in cantos if a.id < b.id]
                if cantos:
                    continue
                for trecho in b.trechos:                  # a ponta chega no meio da outra
                    dx, dy, comp = G._direcao(*trecho)
                    w = _menos(p, trecho[0])
                    lateral = _cruz((dx, dy), w)
                    seno = abs(_cruz(u, (dx, dy)))
                    if (seno > 0.1 and abs(lateral) <= b.t / 2 + FOLGA
                            and -FOLGA <= w[0] * dx + w[1] * dy <= comp + FOLGA):
                        tes.setdefault((a.id, ka), []).append((seno, b.id, trecho))
    return pares, tes


def _definir_pontas(todas, viz):
    pares, tes = _encontros(todas, viz)
    retas = {}

    def em_te(a, ka, b, trecho):
        p, u = a.ponta(ka)
        reta = _face_de(b, trecho, u)
        dentro = a.z0 >= b.z0 - 0.01 and a.z1 <= b.z1 + 0.01
        n = _cruz(u, _menos(reta[1], reta[0]))
        falta = _cruz(_menos(reta[0], p), _menos(reta[1], reta[0])) / n
        # a parede mais alta que a outra só cresce até ela; o que passa por cima fica onde foi posto
        return (falta, reta) if dentro or falta > 0 else None

    def encostar(ident, k, achados):
        """Na face de quem recebe a ponta; com duas em linha, na mais funda, e a mais grossa desconta a sobra."""
        achados = sorted(achados, key=lambda t: (-round(t[0], 6), t[1]))
        w = G._direcao(*achados[0][2])[:2]
        em_linha = [t for t in achados if abs(_cruz(w, G._direcao(*t[2])[:2])) < 0.05]
        servem = [r for r in (em_te(todas[ident], k, todas[outra], trecho) for _s, outra, trecho in em_linha) if r]
        retas[ident, k] = max(servem, key=lambda r: r[0])[1] if servem else None

    for (ident, k), achados in tes.items():
        encostar(ident, k, achados)
    sobram = []
    for tipo, ia, ka, ib, kb in sorted(pares):
        a, b = todas[ia], todas[ib]
        if (ia, ka) in retas or (ib, kb) in retas:
            sobram.append((ia, ka, ib, kb))
            continue
        if tipo == 0:
            (p, u), (q, _v) = a.ponta(ka), b.ponta(kb)
            meio = _anda(p, u, (_menos(q, p)[0] * u[0] + _menos(q, p)[1] * u[1]) / 2)
            ra = rb = (meio, _anda(meio, (-u[1], u[0]), 1.0))
            # a faceta da curva sai quase na mesma reta: só a meia-esquadria faz as duas faces se encontrarem
            if FP.CURVA in (a.forma, b.forma) and abs(_cruz(u, b.ponta(kb)[1])) > 1e-5:
                meia = _retas_do_canto(a, ka, b, kb)
                if all(math.dist(q, p) < a.t + b.t for r in meia for q in r):
                    ra, rb = meia
        else:
            ra, rb = _retas_do_canto(a, ka, b, kb)
        if _cabe(a, ka, ra) and _cabe(b, kb, rb):
            retas[ia, ka], retas[ib, kb] = ra, rb
    soltas = {}
    for ia, ka, ib, kb in sobram:                         # três paredes no mesmo ponto: a que sobra encosta
        for (x, kx, y, ky) in ((ia, ka, ib, kb), (ib, kb, ia, ka)):
            trecho = todas[y].trechos[0 if ky == 0 else -1]
            seno = abs(_cruz(todas[x].ponta(kx)[1], G._direcao(*trecho)[:2]))
            if (x, kx) not in retas and seno > 0.1:
                soltas.setdefault((x, kx), []).append((seno, y, trecho))
    for (ident, k), achados in soltas.items():
        encostar(ident, k, achados)
    for (ident, k), reta in retas.items():
        if reta is not None and _cabe(todas[ident], k, reta):
            todas[ident].pontas[k] = tuple(tuple(map(float, q)) for q in reta)


# ---- O sólido de cada uma ----------------------------------------------------
class _Uniao:
    """As contas de um passo, com os sólidos já feitos guardados."""

    def __init__(self, cena, todas, viz):
        self.todas, self.viz = todas, viz
        self.telhados = [(d, m) for _g, d, m in E._telhados(cena)]
        self.vaos = _vaos_das_saliencias(cena)
        com_vaos = {d.get("parede") for _g, d in E.todos(cena) if d["tipo"] in E.VAOS}
        self.ordem = {}
        for p in todas.values():
            vaos = p.id in com_vaos
            # coberta por outra sem vãos: ela fica inteira e a maior é que se abre, para não sumir
            coberta = any(q.planta.buffer(2e-3).contains(p.planta) and p.z0 >= q.z0 - 1e-3 and p.z1 <= q.z1 + 1e-3
                          and (round(p.planta.area, 6), p.id) < (round(q.planta.area, 6), q.id)
                          and q.id not in com_vaos for q in (todas[i] for i in viz[p.id]))
            self.ordem[p.id] = (2 if coberta else int(vaos), round(p.comprimento, 3), p.id)
        self._inteiras, self._cortadas, self._partidas = {}, {}, {}

    def assinatura(self, ident):
        """O que define o sólido desta parede, nas coordenadas dela; vazia se está sozinha."""
        if not self.viz[ident] and not self.vaos.get(ident):
            return ""
        eu = self.todas[ident]
        volta = np.linalg.inv(eu.m)

        def local(p):
            return [round(float(v), 3) + 0.0 for v in volta[:2, :2] @ np.array(p) + volta[:2, 3]]

        roda = {ident} | self.viz[ident]
        for i in self.viz[ident]:
            roda |= self.viz[i]
        partes = []
        for i in sorted(roda):
            p = self.todas[i]
            partes.append((self.ordem[i], [local(q) for q in p.pts], p.fechada, round(p.t, 4),
                           round(p.z0 - eu.m[2, 3], 3), round(p.z1 - eu.m[2, 3], 3),
                           sorted((k, [local(q) for q in r]) for k, r in p.pontas.items()),
                           [p.d.get(c) for c in ("estrutura", "composicao", "perfil", "cor", "forma_topo",
                                                 "altura_pico", "cotas")]
                          + [(c, p.d[c]) for c in _SO_SE_HOUVER if p.d.get(c)]))
            if self.vaos.get(i):
                partes.append([[[round(float(v), 3) + 0.0 for v in volta[:3, :3] @ q + volta[:3, 3]] for q in cantos]
                               for cantos, *_ in self.vaos[i]])
        coberturas = [(d["id"], d["pontos"], d["z"], d.get("base"), d.get("inclinacao"), list(m.data()))
                      for d, m in self.telhados]
        return hashlib.sha1(repr((partes, coberturas)).encode()).hexdigest()

    def _grupo(self, p, pontas):
        volta = np.linalg.inv(p.m)
        d = dict(p.d)
        if pontas:
            d["pontas"] = {k: [tuple(volta[:2, :2] @ np.array(q) + volta[:2, 3]) for q in r] for k, r in pontas.items()}
        grupo = recorte.recortar(E._solido(d, p.g.layer, p.g.xform), self.telhados)
        if self.vaos.get(p.id):
            grupo = _descontar(grupo, [_levar(_faca_do_vao(p, *v), volta) for v in self.vaos[p.id]], com_cor=True) or grupo
        return grupo

    def inteira(self, ident):
        """O grupo com as pontas no lugar, ainda sem descontar as vizinhas."""
        if ident not in self._inteiras:
            p = self.todas[ident]
            self._inteiras[ident] = self._grupo(p, p.pontas)
        return self._inteiras[ident]

    def cortada(self, ident):
        """[(contorno, furos, atributos)] no mundo, sem o volume que é de uma vizinha."""
        if ident in self._cortadas:
            return self._cortadas[ident]
        grupo, m = self.inteira(ident), self.todas[ident].m
        maiores = [i for i in self.viz[ident] if self.ordem[i] > self.ordem[ident]]
        caixa = _caixa(_no_mundo(grupo.mesh, m))
        facas = []
        for i in sorted(maiores):
            faces = _no_mundo(self.inteira(i).mesh, self.todas[i].m)
            c = _caixa(faces)
            if np.all(c[0] < caixa[1] - _PERTO) and np.all(c[1] > caixa[0] + _PERTO):
                facas.append(_levar(faces, np.linalg.inv(m)))
        if facas:
            grupo = _descontar(grupo, facas) or grupo
        self._cortadas[ident] = _com_area(_no_mundo(grupo.mesh, m))
        return self._cortadas[ident]

    def partida(self, ident):
        """As faces, com a parte encostada em cada vizinha separada: [(contorno, furos, atributos, vizinha)]."""
        if ident in self._partidas:
            return self._partidas[ident]
        minhas = self.cortada(ident)
        outras = [(i, _Plano(f)) for i in sorted(self.viz[ident])
                  for f in _encaixadas(self.cortada(i), minhas)]
        saida = []
        for f in minhas:
            plano = _Plano(f)
            resto, contatos = plano.forma, []
            for i, outro in outras:
                if plano.normal @ outro.normal > -0.9999 or not plano.contem_o_plano(outro):
                    continue
                parte = _limpa(resto.intersection(plano.no_plano(outro.face)))
                if not parte.is_empty:
                    contatos.append((i, parte))
                    resto = _limpa(resto.difference(parte))
            if not contatos:
                saida.append((*f, None))
                continue
            for dono, forma in [(None, resto), *contatos]:
                for pol in getattr(forma, "geoms", [forma]):
                    if not pol.is_empty and pol.area > 1e-6:
                        pol = orient(pol)                 # anti-horário no plano = normal para fora, como a face
                        saida.append((plano.no_espaco(pol.exterior), [plano.no_espaco(h) for h in pol.interiors],
                                      f[2], dono))
        self._partidas[ident] = saida
        return saida

    def malha(self, ident):
        """A malha final, nas coordenadas do grupo, com as linhas da união ocultas."""
        p = self.todas[ident]
        if not self.viz[ident]:
            return self._grupo(p, {}).mesh
        faces = self.partida(ident)
        vizinhas = _encaixadas([f for i in sorted(self.viz[ident]) for f in self.partida(i) if f[3] is None], faces)
        faces = _conformes(faces, vizinhas)
        malha, volta = Mesh(), np.linalg.inv(p.m)
        feitas = []
        for f in faces:
            contorno, furos, attrs, dono = _levar([f], volta)[0]
            face = malha.add_face([QVector3D(*q) for q in contorno], [[QVector3D(*q) for q in h] for h in furos])
            face.attrs.update(copy.deepcopy(attrs))
            face.attrs.pop("junta", None)
            if dono is not None:
                face.attrs["junta"] = dono
            feitas.append(face)
        planos = {id(face): _Plano(f) for face, f in zip(feitas, faces) if f[3] is None}
        de_fora = [_Plano(f) for f in vizinhas]
        for aresta in malha.edges:
            meio = (aresta.v0.position + aresta.v1.position) / 2
            meio = p.m[:3, :3] @ np.array(meio.toTuple()) + p.m[:3, 3]
            minhas = [planos[id(f)] for f in aresta.faces if id(f) in planos]
            delas = [q for q in de_fora if q.na_borda(meio)]
            juntas = minhas + delas
            if len(juntas) > 1 or len(minhas) < len(aresta.faces):
                aresta.hidden = all(q.normal @ juntas[0].normal > 0.9999 and q.cor == juntas[0].cor for q in juntas)
        if p.forma == FP.CURVA:
            G.alisar_curva(malha)
        return malha


def _vaos_das_saliencias(cena):
    """{parede: [(contorno do vão, normal)]}: com saliências a face não é uma só, e o vão sai do sólido."""
    donas = {}                                            # {parede com o vão: [(parede a furar, folga além da face)]}
    for _g, d in E.todos(cena):
        if d["tipo"] == "parede" and d.get("saliencias"):
            donas.setdefault(d["id"], []).append((d["id"], 0.0))
        h = d.get("hospedeira")
        if h and h["eu"] == d["id"]:                      # os vãos da hospedeira atravessam a hospedada
            donas.setdefault(h["id"], []).append((d["id"], h["afastamento"] + d["espessura"]))
    saida = {}
    for g, d in E.todos(cena) if donas else ():
        if d["tipo"] in E.VAOS and d["parede"] in donas:
            cantos = np.array([p.toTuple() for p in openings.footprint(g)])
            n = np.cross(cantos[1] - cantos[0], cantos[2] - cantos[0])
            for parede, folga in donas[d["parede"]]:
                saida.setdefault(parede, []).append((cantos, n / np.linalg.norm(n), folga, d["espessura_parede"]))
    return saida


def _faca_do_vao(p, cantos, normal, folga, espessura):
    """O vão de um lado ao outro da parede ``p``, saliências incluídas, com a cor da face de fora."""
    folga += 0.01 + max((s["profundidade"] for s in p.d.get("saliencias") or ()), default=0.0)
    receita = E.AC.da_face(p.d, G.camadas("parede", p.d)[0][2] if p.d.get("estrutura") == "composta" else None, "externa")
    tinta = Mesh().add_face([QVector3D(0, 0, 0), QVector3D(1, 0, 0), QVector3D(0, 1, 0)])
    if receita:
        E.AC.pintar(tinta, receita)
    else:
        cor = p.d.get("cor") or p.g.mesh.faces[0].attrs.get("color")
        tinta.attrs["color"] = E._rgba(cor, None) if isinstance(cor, str) else cor
    frente, fundo = cantos + normal * folga, cantos - normal * (espessura + folga)
    faces = [frente, fundo[::-1]] + [np.array([fundo[i], fundo[(i + 1) % len(cantos)], frente[(i + 1) % len(cantos)], frente[i]])
                                     for i in range(len(cantos))]
    return [(f, [], tinta.attrs) for f in faces]


def _no_mundo(malha, m):
    return _levar([(np.array([v.toTuple() for v in f.vertices]), [np.array([v.toTuple() for v in h]) for h in f.holes],
                    f.attrs) for f in malha.faces], m)


def _levar(faces, m):
    def leva(pts):
        return np.asarray(pts, dtype=float) @ m[:3, :3].T + m[:3, 3]
    return [(leva(f[0]), [leva(h) for h in f[1]], *f[2:]) for f in faces]


def _caixa(faces):
    pts = np.concatenate([f[0] for f in faces])
    return pts.min(0), pts.max(0)


def _descontar(grupo, facas, com_cor=False):
    """O grupo sem o volume das ``facas`` (faces nas coordenadas dele); None se nada muda, some ou não é sólido."""
    fontes = solids._Sources()
    try:
        corpo = solids._to_manifold(Group(grupo.mesh, name=grupo.name), fontes, 0)
        antes = corpo.volume()
        for i, faces in enumerate(facas, 1):
            malha = Mesh()
            for contorno, furos, *attrs in faces:
                f = malha.add_face([QVector3D(*q) for q in contorno], [[QVector3D(*q) for q in h] for h in furos])
                f.attrs.update(copy.deepcopy(attrs[0]) if com_cor else {})
            corpo = corpo - solids._to_manifold(Group(malha, name="vizinha"), fontes, i)
    except solids.SolidError:
        return None
    if corpo.is_empty() or corpo.volume() < 1e-6 or math.isclose(corpo.volume(), antes, rel_tol=1e-6):
        return None
    return solids._group_from_loops(solids._loops_from(corpo, fontes), fontes, grupo.name, grupo.layer)


class _Plano:
    """Uma face com o seu plano: normal, base 2D e o polígono nela."""

    def __init__(self, face):
        self.face = face
        pts = face[0]
        n = np.cross(pts, np.roll(pts, -1, axis=0)).sum(0) if len(pts) < 3 else \
            np.cross(pts - pts[0], np.roll(pts, -1, axis=0) - pts[0]).sum(0)
        self.normal = n / (np.linalg.norm(n) or 1.0)
        self.origem = pts[0]
        apoio = np.array((0.0, 0.0, 1.0)) if abs(self.normal[2]) < 0.9 else np.array((1.0, 0.0, 0.0))
        self.u = np.cross(apoio, self.normal)
        self.u /= np.linalg.norm(self.u)
        self.v = np.cross(self.normal, self.u)
        self.forma = self.no_plano(face)
        self.lo, self.hi = pts.min(0) - _PERTO, pts.max(0) + _PERTO
        cor = face[2].get("color")
        self.cor = (*(round(c, 3) for c in cor), face[2].get("mat")) if cor is not None else None

    def _2d(self, pts):
        r = np.asarray(pts) - self.origem
        return np.stack([r @ self.u, r @ self.v], axis=1)

    def no_plano(self, face):
        forma = Polygon(self._2d(face[0]), [self._2d(h) for h in face[1]])
        return forma if forma.is_valid else forma.buffer(0)

    def no_espaco(self, anel):
        return np.array([self.origem + self.u * x + self.v * y for x, y in list(anel.coords)[:-1]])

    def contem_o_plano(self, outro):
        return (np.all(self.lo < outro.hi) and np.all(outro.lo < self.hi)
                and abs((outro.origem - self.origem) @ self.normal) < 1.5 * _PERTO)

    def na_borda(self, p):
        if np.any(p < self.lo) or np.any(p > self.hi) or abs((p - self.origem) @ self.normal) > _PERTO:
            return False
        return self.forma.boundary.distance(Point(*self._2d([p])[0])) < _PERTO


def _limpa(forma):
    """Só os polígonos, sem lascas mais finas que a tolerância."""
    partes = [p for p in getattr(forma, "geoms", [forma])
              if p.geom_type == "Polygon" and p.area > 1e-6 and not p.buffer(-_PERTO / 2).is_empty]
    return unary_union(partes) if partes else Polygon()


def _arestas(faces):
    pares = [(a, b) for f in faces for anel in (f[0], *f[1]) for a, b in zip(anel, np.roll(anel, -1, axis=0))]
    return np.array([a for a, _b in pares]), np.array([b for _a, b in pares])


def _encaixadas(faces, em):
    """``faces`` com os vértices que quase tocam os cantos e as arestas de ``em`` postos exatamente neles."""
    if not faces:
        return []
    ini, fim = _arestas(em)
    d = fim - ini
    q = (d * d).sum(1)
    q[q == 0] = 1.0

    def ajusta(p):
        perto = np.linalg.norm(ini - p, axis=1)
        i = int(perto.argmin())
        if perto[i] < _PERTO:
            return ini[i]
        k = np.clip(((p - ini) * d).sum(1) / q, 0, 1)
        pes = ini + d * k[:, None]
        perto = np.linalg.norm(pes - p, axis=1)
        i = int(perto.argmin())
        return pes[i] if perto[i] < _PERTO else p

    return _com_area([(np.array([ajusta(p) for p in f[0]]), [np.array([ajusta(p) for p in h]) for h in f[1]], *f[2:])
                      for f in faces])


def _conformes(faces, vizinhas):
    """As faces com cada vértice que cai no meio de uma aresta (delas ou das vizinhas) inserido nela."""
    unicos = []

    def unico(p):
        if unicos:
            dist = np.linalg.norm(np.array(unicos) - p, axis=1)
            i = int(dist.argmin())
            if dist[i] < _PERTO:
                return unicos[i]
        unicos.append(p)
        return p

    faces = [(np.array([unico(p) for p in f[0]]), [np.array([unico(p) for p in h]) for h in f[1]], *f[2:])
             for f in faces]
    for f in vizinhas:
        for anel in (f[0], *f[1]):
            for p in anel:
                unico(p)
    todos = np.array(unicos)

    def com_meios(anel):
        saida = []
        for a, b in zip(anel, np.roll(anel, -1, axis=0)):
            d = b - a
            comp = np.linalg.norm(d)
            if comp < 1e-9:
                continue
            saida.append(a)
            k = (todos - a) @ d / comp
            fora = np.linalg.norm(todos - a - np.outer(k, d / comp), axis=1)
            no_meio = np.flatnonzero((k > _PERTO) & (k < comp - _PERTO) & (fora < _PERTO))
            saida += [todos[i] for i in no_meio[np.argsort(k[no_meio])]]
        return np.array(saida)

    return _com_area([(com_meios(f[0]), [com_meios(h) for h in f[1]], *f[2:]) for f in faces])


def _com_area(faces):
    """Sem as lascas que fecharam numa linha (vértices juntados, sobra do corte)."""
    def vale(anel):
        return len(anel) > 2 and np.linalg.norm(
            np.cross(anel - anel[0], np.roll(anel, -1, axis=0) - anel[0]).sum(0)) > 1e-9

    return [(f[0], [h for h in f[1] if vale(h)], *f[2:]) for f in faces if vale(f[0])]


def _manter_pintura(velha, nova, longe=False):
    """O que foi pintado face a face na malha antiga continua na nova, no mesmo plano.

    ``longe``: o elemento mudou de medida, e vale a face de mesma direção no plano mais perto.
    """
    um = np.eye(4)
    antigas = [_Plano(f) for f in _no_mundo(velha, um) if not f[2].get("junta")]
    for face, dados in zip(nova.faces, _no_mundo(nova, um)):
        if face.attrs.get("junta"):
            continue
        plano = _Plano(dados)
        x, y = plano.forma.representative_point().coords[0]
        meio = plano.origem + plano.u * x + plano.v * y
        iguais = [q for q in antigas if q.normal @ plano.normal > 0.9999]
        afasta = [abs((plano.origem - q.origem) @ q.normal) for q in iguais]
        limite = 1.5 * _PERTO + (min(afasta, default=0.0) if longe else 0.0)
        iguais = [q for q, a in zip(iguais, afasta) if a < limite]
        if iguais:
            dona = min(iguais, key=lambda q: q.forma.distance(Point(*q._2d([meio])[0])))
            if longe:                                     # só a pintura: o resto é da face que ficou para trás
                for k in (*PAINT_KEYS, "cor_original"):
                    face.attrs.pop(k, None)
                face.attrs.update({k: copy.deepcopy(v) for k, v in dona.face[2].items() if k in PAINT_KEYS or k == "cor_original"})
            else:
                face.attrs.update(copy.deepcopy(dona.face[2]))


# ---- Depois de cada comando --------------------------------------------------
class RefazerParedes(history.Command):
    """Troca a malha das paredes cuja união mudou; o histórico o põe no passo que causou a mudança."""

    def __init__(self, trocas, exts):
        self.trocas, self.exts = trocas, exts

    def _por(self, cena, qual):
        for t in self.trocas:
            t[0].mesh = t[qual]
        for t in self.exts:
            t[0].ext = copy.deepcopy(t[qual])
        cena.version += 1
        history._dirty_group_chunks(cena)

    def do(self, cena):
        self._por(cena, 2)

    def undo(self, cena):
        self._por(cena, 1)


def _estado(cena):
    """(paredes, vizinhanças) da cena, guardado enquanto nenhuma parede muda."""
    vaos = {}
    for g, d in E.todos(cena):
        if d["tipo"] in E.VAOS:
            vaos.setdefault(d["parede"], []).append((g.uid, id(d), tuple(E._matriz(g).data())))
    chave = tuple((g.uid, id(g.mesh), id(d), tuple(E._matriz(g).data()), *(vaos.get(d["id"], ()) if d.get("saliencias") else ()),
                   *(vaos.get(d["hospedeira"]["id"], ()) if d.get("hospedeira") else ()))
                  for g, d in E.todos(cena) if d["tipo"] == "parede")
    guardado = getattr(cena, "_archbim_juntas", None)
    if guardado is None or guardado[0] != chave:
        todas = paredes(cena)
        guardado = cena._archbim_juntas = (chave, todas, _encostadas(todas))
    return guardado


class Seguidor:
    """O que o histórico chama antes e depois de cada comando."""

    @staticmethod
    def antes(cena):
        if getattr(cena, "edit_group", None) is not None:
            return None
        return *_estado(cena), _telhados(cena)

    @staticmethod
    def depois(cena, antes):
        if antes is None or getattr(cena, "edit_group", None) is not None:
            return None
        cena._archbim_juntas = None                       # os dados podem ter mudado no mesmo dicionário
        chave, todas, encostadas = _estado(cena)
        if not todas:
            return None
        pontas = _acompanhar(cena, antes, todas, encostadas)
        if pontas is not None:
            pontas.do(cena)
            cena._archbim_juntas = None
            chave, todas, encostadas = _estado(cena)
        velha, _paredes, eram_vizinhas, telhados = antes
        if telhados != _telhados(cena):
            perto = set(todas)
        else:                                             # só o que mudou e quem está (ou estava) em volta
            antigas = set(velha)
            perto = {p.id for p, c in zip(_na_ordem(cena, todas), chave) if p is not None and c not in antigas}
            perto |= set(eram_vizinhas) - set(todas)
            for _ in range(2):
                perto |= {j for i in perto for j in encostadas.get(i, set()) | eram_vizinhas.get(i, set())}
        if not perto:
            return pontas
        comando = _refazer(cena, todas, encostadas, perto)
        if comando is not None:
            comando.do(cena)
            cena._archbim_juntas = None
        _avisar(cena, antes, todas, encostadas)
        return history.CompoundCommand([pontas, comando]) if pontas is not None and comando is not None else pontas or comando


def _aceitas(todas, encostadas):
    return {i: {j for j in js if j in todas and unem(todas[i].d, todas[j].d)} for i, js in encostadas.items() if i in todas}


def _acompanhar(cena, antes, todas, encostadas):
    """A parede trocou de espessura ou de lado: quem estava unido a ela e ficou solto leva a ponta até o eixo novo."""
    _chave, velhas, eram, _t = antes
    mudadas = {i for i, p in todas.items() if i in velhas and p.d["pontos"] == velhas[i].d["pontos"]
               and (p.t, p.d.get("referencia")) != (velhas[i].t, velhas[i].d.get("referencia"))}
    if not mudadas:
        return None
    pares, tes = _encontros(velhas, _aceitas(velhas, eram))
    pares_novos, tes_novos = _encontros(todas, _aceitas(todas, encostadas))
    ligadas = {(a, ka, b) for _t, a, ka, b, _kb in pares_novos} | {(b, kb, a) for _t, a, _ka, b, kb in pares_novos}
    tocam = ligadas | {(a, ka, b) for (a, ka), achados in tes_novos.items() for _s, b, _trecho in achados}
    soltas = {}
    for tipo, a, ka, b, kb in pares:
        if tipo and {a, b} & mudadas and a in todas and b in todas and (a, ka, b) not in ligadas:
            soltas[a, ka], soltas[b, kb] = (b, 0 if kb == 0 else -1), (a, 0 if ka == 0 else -1)
    for (a, ka), achados in tes.items():
        for _s, b, trecho in achados:
            if b in mudadas and a in todas and (a, ka, b) not in tocam:
                soltas.setdefault((a, ka), (b, velhas[b].trechos.index(trecho)))
    novos, recuos = {}, {}
    for (a, ka), (b, n) in soltas.items():
        p, q = todas[a], todas[b]
        (x, u), trecho = p.ponta(ka), q.trechos[n]
        v = G._direcao(*trecho)[:2]
        if unem(p.d, q.d) and abs(_cruz(u, v)) > 0.1:
            k = _cruz(_menos(trecho[0], x), v) / _cruz(u, v)
            if -math.dist(*p.trechos[-ka]) / 2 < k < 2 * (p.t + q.t + velhas[b].t):
                d = novos.setdefault(a, copy.deepcopy(p.d))
                w = np.linalg.inv(p.m)[:2, :2] @ np.array(u) * k
                ponto = d["pontos"][-ka]
                d["pontos"][-ka] = [float(ponto[0] + w[0]), float(ponto[1] + w[1]), *ponto[2:]]
                if ka == 0:
                    recuos[a] = k                         # os vãos contam do início: ficam onde estão
    if not novos:
        return None
    exts = []
    for g, d in E.todos(cena):
        novo = novos.get(d["id"])
        if d.get("parede") in recuos and d.get("segmento") == 0:
            novo = {**copy.deepcopy(d), "posicao": d["posicao"] + recuos[d["parede"]]}
        if novo:
            exts.append((g, copy.deepcopy(g.ext), {**copy.deepcopy(g.ext), E.CHAVE: novo}))
    return RefazerParedes([], exts)


def _telhados(cena):
    return [(d["id"], repr(d), tuple(m.data())) for _g, d, m in E._telhados(cena)]


def _na_ordem(cena, todas):
    """As paredes na ordem da chave de ``_estado``; None para as que não entram na união."""
    return [todas.get(d["id"]) for _g, d in E.todos(cena) if d["tipo"] == "parede"]


def _refazer(cena, todas, encostadas, perto):
    viz = _aceitas(todas, encostadas)
    for p in todas.values():
        p.pontas = {}
    _definir_pontas(todas, viz)
    uniao = _Uniao(cena, todas, viz)
    trocas, exts = [], []
    for p in (p for p in todas.values() if p.id in perto):
        nova = uniao.assinatura(p.id)
        if nova == ((p.g.ext or {}).get(CHAVE) or ""):
            continue
        malha = uniao.malha(p.id)
        _manter_pintura(p.g.mesh, malha)
        ext = copy.deepcopy(p.g.ext)
        ext.pop(CHAVE, None)
        ext.pop(CHANFRADA, None)
        if nova:
            ext[CHAVE] = nova
        trocas.append((p.g, p.g.mesh, malha))
        exts.append((p.g, copy.deepcopy(p.g.ext), ext))
    if not trocas:
        return None
    refeitas = {t[0].uid for t in trocas}
    for g in openings._marked(cena):                      # os vãos destas paredes são cortados de novo
        feito = openings.made(g)
        if feito is not None and feito.get("host") in refeitas:
            ext = copy.deepcopy(g.ext)
            ext[openings.EXT_KEY].pop("made", None)
            exts.append((g, copy.deepcopy(g.ext), ext))
    return RefazerParedes(trocas, exts)


def _avisar(cena, antes, todas, encostadas):
    """Parede movida para cima de outra: quem cuida da janela pergunta se une."""
    if AO_ENCOSTAR is None:
        return
    _chave, velhas, viz, _t = antes
    movidas = {i for i, p in todas.items() if i in velhas and velhas[i].g is p.g
               and not np.allclose(velhas[i].m, p.m, atol=1e-6)}
    novas = {i: encostadas[i] - viz.get(i, set()) - movidas for i in movidas}
    novas = {i: js for i, js in novas.items() if js}
    if novas:
        AO_ENCOSTAR(cena, [todas[i].g for i in novas], [todas[j].g for j in set().union(*novas.values())])


history.SEGUIDORES.append(Seguidor)


def agrupar(cena, historia, grupos, juntar=True):
    """Põe os elementos num grupo novo (ou os tira do grupo); clicar num deles escolhe o grupo inteiro."""
    import uuid
    grupos = [g for g in grupos if E.dados(g)]
    if len(grupos) < (2 if juntar else 1):
        raise ValueError("selecione dois elementos ou mais" if juntar else "selecione os elementos do grupo")
    E._executar(historia, Marcar(grupos, "conjunto", uuid.uuid4().hex[:12] if juntar else ""))


def do_conjunto(cena, grupo):
    """Os elementos do mesmo grupo que ``grupo`` (ele incluído), ou só ele."""
    c = (E.dados(grupo) or {}).get("conjunto")
    return [g for g, d in E.todos(cena) if d.get("conjunto") == c] if c else [grupo]


def a_vista(cena):
    """Os ids das paredes visíveis: a face encostada numa delas não é cortada nem desenhada, a união é uma só."""
    return {d["id"] for g, d in E.todos(cena) if d["tipo"] == "parede" and (g.ext or {}).get(CHAVE)
            and cena.entity_visible(g)}


# ---- Comandos do usuário -----------------------------------------------------
def desalinho(a, b):
    """Quanto mover ``a`` (x, y) para o eixo dela cair no de ``b``: paralelas, de mesma espessura e quase alinhadas."""
    if abs(a.t - b.t) > 1e-4:
        return None
    for ta in a.trechos:
        ux, uy, _ = G._direcao(*ta)
        for tb in b.trechos:
            vx, vy, _ = G._direcao(*tb)
            if abs(_cruz((ux, uy), (vx, vy))) > 1e-3:
                continue
            lado = _cruz((vx, vy), _menos(ta[0], tb[0]))
            if 1e-4 < abs(lado) <= a.t / 2:
                return vy * lado, -vx * lado
    return None


def unir(cena, historia, grupos, ligar=True, alinhar=()):
    """Une as paredes às que tocam nelas, ou as separa; ``alinhar``: as que podem andar até o eixo da vizinha.

    False se elas já estavam assim.
    """
    grupos = [g for g in grupos if (E.dados(g) or {}).get("tipo") == "parede"]
    if not grupos:
        raise ValueError("selecione as paredes")
    comandos = []
    if ligar:
        todas = paredes(cena)
        viz = _encostadas(todas)
        for g in alinhar:
            p = todas.get(E.dados(g)["id"])
            passo = next((s for s in (desalinho(p, todas[j]) for j in sorted(viz[p.id])) if s), None) if p else None
            if passo:
                comandos += [history.MoveGroupCommand(x, QVector3D(*passo, 0.0)) for x in [g, *E.vaos_de(cena, g)]]
    mudam = [g for g in grupos if E.dados(g).get("unir", True) != ligar]
    if mudam:
        comandos.append(Marcar(mudam, "unir", ligar))
    if comandos:
        E._executar(historia, history.CompoundCommand(comandos))
    return bool(comandos)


class Marcar(history.Command):
    """Muda um dado (``unir``, ``conjunto``) sem refazer o elemento; se for preciso, o ``Seguidor`` refaz o sólido."""

    def __init__(self, grupos, chave, valor):
        self.grupos, self.chave, self.valor, self.antes = list(grupos), chave, valor, None

    def do(self, cena):
        self.antes = [g.ext for g in self.grupos]
        for g in self.grupos:
            g.ext = {**g.ext, E.CHAVE: {**g.ext[E.CHAVE], self.chave: self.valor}}
        cena.version += 1

    def undo(self, cena):
        for g, ext in zip(self.grupos, self.antes):
            g.ext = ext
        cena.version += 1
