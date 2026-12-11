# SPDX-License-Identifier: GPL-3.0-or-later
"""Matriz: copia elementos em linha, em volta de um centro (polar), em raios (radial) ou seguindo um traçado.

Cada cópia é um elemento comum. Os parâmetros ficam guardados nela, para refazer a matriz com outros valores.
"""
from __future__ import annotations

import math
import uuid

from PySide6.QtGui import QMatrix4x4, QVector3D as V

from core.group import copy_group
from core.history import CompoundCommand, DeleteGroupCommand, InsertGroupCommand

from . import elementos as E

MODOS = ("linear", "polar", "radial", "traçado")
PADRAO = {"modo": "polar", "copias": 5, "distancia": 0.0, "angulo": 0.0, "girar": True, "giro": 0.0,
          "dx": 0.0, "dy": 0.0, "dz": 0.0, "raios": 4, "relativo": False}
MAXIMO = 500


def caminho_das_linhas(arestas):
    """Os pontos do traçado formado pelas linhas selecionadas, encadeadas ponta com ponta."""
    chave = lambda p: tuple(round(c, 3) for c in p.toTuple())  # noqa: E731
    sobram = [(a.v0.position, a.v1.position) for a in arestas]
    if not sobram:
        raise ValueError("selecione também a linha (ou as linhas) do traçado")
    usos = {}
    for a, b in sobram:
        usos[chave(a)] = usos.get(chave(a), 0) + 1
        usos[chave(b)] = usos.get(chave(b), 0) + 1
    # começa numa ponta solta (num traçado fechado, na primeira linha)
    a, b = sobram.pop(next((i for i, (a, b) in enumerate(sobram) if 1 in (usos[chave(a)], usos[chave(b)])), 0))
    if usos[chave(b)] == 1:
        a, b = b, a
    pontos = [V(a), V(b)]
    while sobram:
        fim = chave(pontos[-1])
        i = next((i for i, par in enumerate(sobram) if fim in (chave(par[0]), chave(par[1]))), None)
        if i is None:
            raise ValueError("o traçado precisa ser uma linha contínua, sem pedaços soltos")
        a, b = sobram.pop(i)
        pontos.append(V(b if chave(a) == fim else a))
    return pontos


def _no_caminho(pontos, s):
    """(ponto, rumo em graus) a ``s`` metros do início do traçado."""
    for i, (a, b) in enumerate(zip(pontos, pontos[1:])):
        trecho = (b - a).length()
        if s <= trecho + 1e-6 or i == len(pontos) - 2:
            return a + (b - a) * (s / trecho), math.degrees(math.atan2(b.y() - a.y(), b.x() - a.x()))
        s -= trecho


def _lugares(p, ref, centro, caminho):
    """(posição do ponto de referência, giro em graus, número da cópia) de cada cópia."""
    n, d, modo = int(p["copias"]), float(p["distancia"]), p["modo"]
    if modo == "traçado":
        total = sum((b - a).length() for a, b in zip(caminho, caminho[1:]))
        fechado = (caminho[0] - caminho[-1]).length() < 1e-3
        passo = d or total / (n + 1 if fechado else n)
        inicio, rumo0 = _no_caminho(caminho, 0.0)
        # as cópias caem sobre a linha; se o original não está no começo dela, a primeira vai para lá.
        # Vãos copiados sozinhos ficam na própria parede, só andando o que a linha anda.
        no_comeco = p["relativo"] or (V(ref.x(), ref.y(), 0) - V(inicio.x(), inicio.y(), 0)).length() < 0.05
        for k, casa in enumerate(range(1 if no_comeco else 0, n + (1 if no_comeco else 0)), 1):
            if casa * passo > total + 1e-6:
                return
            ponto, rumo = _no_caminho(caminho, casa * passo)
            gira = rumo - rumo0 if p["girar"] else 0.0
            lugar = ref + ponto - inicio if p["relativo"] else V(ponto.x(), ponto.y(), ref.z() + ponto.z() - inicio.z())
            yield lugar, gira, k
        return
    if modo == "linear":
        if d and not any(float(p[k]) for k in ("dx", "dy", "dz")):      # só a distância: em X
            for k in range(1, n + 1):
                yield ref + V(d * k, 0, 0), 0.0, k
            return
        if not any(float(p[k]) for k in ("dx", "dy", "dz")):
            raise ValueError("na matriz linear informe o deslocamento em X, Y ou Z (ou a distância)")
        for k in range(1, n + 1):                                       # o deslocamento é somado por quem chama
            yield V(ref), 0.0, k
        return
    braco = V(ref.x() - centro.x(), ref.y() - centro.y(), 0)
    raio = braco.length()
    base = math.atan2(braco.y(), braco.x()) if raio > 1e-6 else 0.0

    def no_circulo(graus, r):
        a = base + math.radians(graus)
        return V(centro.x() + r * math.cos(a), centro.y() + r * math.sin(a), ref.z())

    if modo == "polar":
        if raio < 1e-6:
            raise ValueError("o centro está em cima do elemento; escolha outro centro")
        passo = float(p["angulo"]) or (math.degrees(d / raio) if d else 360.0 / (n + 1))
        for k in range(1, n + 1):
            yield no_circulo(k * passo, raio), k * passo if p["girar"] else 0.0, k
        return
    if not d:
        raise ValueError("na matriz radial informe a distância entre as cópias")
    raios = max(1, int(p["raios"]))
    passo = float(p["angulo"]) or 360.0 / raios
    for j in range(raios):
        for k in range(1 if j == 0 else 0, n + 1):
            yield no_circulo(j * passo, raio + k * d), j * passo if p["girar"] else 0.0, k


def matrizes(p, ref, centro=None, caminho=None):
    """As matrizes que levam o original a cada cópia."""
    p = {**PADRAO, **p}
    if p["modo"] not in MODOS:
        raise ValueError(f"matriz desconhecida: {p['modo']}")
    if p["modo"] == "traçado" and not caminho:
        raise ValueError("selecione também a linha do traçado")
    if p["modo"] in ("polar", "radial") and centro is None:
        raise ValueError("falta o centro da matriz")
    n = int(p["copias"])
    if not 1 <= n * (max(1, int(p["raios"])) if p["modo"] == "radial" else 1) <= MAXIMO:
        raise ValueError(f"o número de cópias vai de 1 a {MAXIMO}")
    saida = []
    for posicao, graus, k in _lugares(p, ref, centro, caminho):
        m = QMatrix4x4()
        m.translate(posicao + V(p["dx"], p["dy"], p["dz"]) * k)
        m.rotate(graus + p["giro"] * k, V(0, 0, 1))
        m.translate(-ref)
        saida.append(m)
    return saida


def referencia(grupos):
    """O centro, em planta, do conjunto a copiar (na altura da base dele)."""
    pts = []
    for g in grupos:
        m = g.xform if g.xform is not None else QMatrix4x4()
        pts += [m.map(v.position).toTuple() for v in g.mesh.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return V((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2])


def _vao_na_mesma_parede(cena, vao, m):
    """A cópia de um vão sem a parede: fica na mesma parede, na posição mais perto do lugar pedido."""
    d = dict(E.dados(vao))
    parede = E.por_id(cena, d["parede"])
    if parede is None:
        raise ValueError("a parede do vão não existe mais")
    pd = E.dados(parede)
    pts = pd["pontos"]
    a, b = pts[d["segmento"]], pts[(d["segmento"] + 1) % len(pts)]
    pm = parede.xform if parede.xform is not None else QMatrix4x4()
    a, b = pm.map(V(*a, 0)), pm.map(V(*b, 0))
    eixo = (b - a).normalized()
    centro = a + eixo * d["posicao"]
    centro.setZ(referencia([vao]).z())
    novo = m.map(centro)
    pedida = V.dotProduct(novo - a, eixo)
    if not -0.01 <= pedida <= (b - a).length() + 0.01:
        raise ValueError("a cópia do vão cai fora do trecho da parede")
    d["peitoril"] = d.get("peitoril", 0.0) + novo.z() - centro.z()
    d.update(id=uuid.uuid4().hex[:12], posicao=pedida)
    g = E._vao(parede, d)
    if abs(E.dados(g)["posicao"] - pedida) > 0.01:
        raise ValueError("a cópia do vão não cabe na parede")
    return g


def criar(cena, historia, grupos, p, centro=None, caminho=None, apagar=()):
    """Faz a matriz num passo de desfazer; devolve as cópias. ``apagar``: cópias da matriz que está sendo refeita."""
    p = {**PADRAO, **p}
    grupos = [g for g in grupos if E.dados(g)]
    if not grupos:
        raise ValueError("selecione os elementos a copiar")
    ids = {E.dados(g)["id"] for g in grupos}
    paredes = [g for g in grupos if E.dados(g)["tipo"] not in E.VAOS]
    sozinhos = [g for g in grupos if E.dados(g)["tipo"] in E.VAOS and E.dados(g).get("parede") not in ids]
    # a parede leva os seus vãos
    vaos = {g: E.vaos_de(cena, g) for g in paredes if E.dados(g)["tipo"] == "parede"}
    ref = referencia(grupos)
    p["relativo"] = not paredes
    receita = {"id": uuid.uuid4().hex[:12], "parametros": p, "origem": sorted(ids),
               "centro": [centro.x(), centro.y()] if centro is not None else None,
               "caminho": [list(q.toTuple()) for q in caminho] if caminho else None}
    novos = []
    for m in matrizes(p, ref, centro, caminho):
        for g in paredes:
            copia = copy_group(g)
            if copia.xform is None:
                copia.xform = QMatrix4x4()
            copia.xform = m * copia.xform
            d = E.dados(copia)
            d["matriz"] = receita
            if d["tipo"] == "parede":                      # o recorte do telhado é o do lugar novo
                copia = E._sob_telhados(cena, E._solido(d, copia.layer, copia.xform))
            novos.append(copia)
            for v in vaos.get(g, ()):
                vao = copy_group(v)
                vao.xform = m * vao.xform
                E.dados(vao)["matriz"] = receita
                novos.append(vao)
        for g in sozinhos:
            vao = _vao_na_mesma_parede(cena, g, m)
            E.dados(vao)["matriz"] = receita
            novos.append(vao)
    if not novos:
        raise ValueError("nenhuma cópia cabe no traçado com essa distância")
    E._sem_sobreposicao([g for g in novos + sozinhos if E.dados(g)["tipo"] in E.VAOS])
    E._executar(historia, CompoundCommand([DeleteGroupCommand(g) for g in apagar]
                                          + [InsertGroupCommand(g) for g in novos]))
    return novos


def da_selecao(cena, grupos):
    """(receita, originais, cópias) da matriz a que a seleção pertence, ou None."""
    ids = {E.dados(g)["id"] for g in grupos if E.dados(g)}
    receitas = [E.dados(g)["matriz"] for g in grupos if (E.dados(g) or {}).get("matriz")]
    if not receitas:
        receitas = [d["matriz"] for _g, d in E.todos(cena) if d.get("matriz") and ids & set(d["matriz"]["origem"])]
    if not receitas:
        return None
    receita = receitas[-1]
    originais = [g for g, d in E.todos(cena) if d["id"] in receita["origem"]]
    copias = [g for g, d in E.todos(cena) if (d.get("matriz") or {}).get("id") == receita["id"]]
    return receita, originais, copias
