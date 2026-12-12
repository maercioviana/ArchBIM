# SPDX-License-Identifier: GPL-3.0-or-later
"""Do estudo de massa ao prédio: pavimentos, lajes, paredes, fachada e cobertura; e os índices do lote."""
from __future__ import annotations

from PySide6.QtGui import QVector3D

from core.history import CompoundCommand, InsertGroupCommand, SetPluginDataCommand

from . import elementos as E
from . import novos as N

PARTES = ("lajes", "paredes", "fachada", "cobertura")


def massas(cena, so_selecao=False):
    fonte = [(g, E.dados(g)) for g in cena.selection] if so_selecao else E.todos(cena)
    return [(g, d) for g, d in fonte if d and d["tipo"] == "massa"]


def andares(g, d):
    """[(cota, altura, contorno)] de cada andar e, no fim, (cota, 0, contorno) do topo, no mundo."""
    m = E._matriz(g)

    def no_mundo(pts):
        return [[round(q.x(), 4), round(q.y(), 4)] for q in (m.map(QVector3D(p[0], p[1], 0.0)) for p in pts)]
    n, passo = d["andares"], d["altura"] / d["andares"]
    z0 = d["z"] + d.get("elevacao", 0.0) + m.column(3).z()
    return [(round(z0 + passo * k, 4), passo if k < n else 0.0, no_mundo(N.perfil_da_massa(d, k / n))) for k in range(n + 1)]


def construir(cena, historia, alvo, partes):
    """Cria ``partes`` em cada andar das massas, com os pavimentos que faltarem, num passo só de desfazer.

    Devolve (elementos, quantos pavimentos novos).
    """
    if not alvo:
        raise ValueError("selecione uma ou mais massas")
    if not partes or set(partes) - set(PARTES):
        raise ValueError("escolha o que criar a partir da massa")
    proj = E.projeto(cena)
    antes = len(proj["pavimentos"])

    def pavimento(cota, altura):
        achado = next((p for p in proj["pavimentos"] if abs(p["cota"] - cota) < 0.05), None)
        if achado is None:
            base, nomes = "{}º pavimento" if altura else "Cobertura {}", {p["nome"] for p in proj["pavimentos"]}
            nome = next(x for x in (base.format(k) for k in range(1, 1000)) if x not in nomes)
            achado = {"nome": nome, "cota": cota, "altura": altura or 3.0}
            proj["pavimentos"].append(achado)
        return achado["nome"]

    grupos = []

    def novo(tipo, camada, **extra):
        grupos.append(E._solido(E._novo_dado(cena, tipo, extra), camada))

    for g, d in alvo:
        for cota, altura, pts in andares(g, d):
            if not altura:
                if "cobertura" in partes and d.get("escala_topo", 1.0) > 0.05:       # em ponta não há cobertura plana
                    novo("laje", pavimento(cota, 0.0), pontos=pts, z=cota, nome="Cobertura")
                continue
            if set(partes) == {"cobertura"}:
                continue
            camada = pavimento(cota, altura)
            if "lajes" in partes:
                novo("laje", camada, pontos=pts, z=cota)
            if "paredes" in partes:
                novo("parede", camada, pontos=pts, z=cota, altura=altura, fechada=True)
            if "fachada" in partes:
                novo("cortina", camada, pontos=pts, z=cota, altura=altura, fechada=True)
    if not grupos:
        raise ValueError("a massa termina em ponta: não há cobertura plana para criar")
    for g in grupos:
        E._camada(cena, g.layer)
    comandos = [InsertGroupCommand(g) for g in grupos]
    if len(proj["pavimentos"]) != antes:
        comandos.insert(0, SetPluginDataCommand(E.CHAVE, proj))
    E._executar(historia, CompoundCommand(comandos))
    return grupos, len(proj["pavimentos"]) - antes


def indices(cena):
    """{lote, projecao, construida, taxa, coeficiente} das massas sobre as divisas fechadas (None sem lote)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    tudo = E.todos(cena)                # a massa escondida depois de virar prédio continua contando
    lote = sum(d["area_m2"] for _g, d in tudo if d["tipo"] == "divisa" and d.get("fechada"))
    polis = [Polygon(pts).buffer(0) for g, d in tudo if d["tipo"] == "massa" for _z, altura, pts in andares(g, d) if altura]
    construida = sum(p.area for p in polis)
    projecao = unary_union(polis).area if polis else 0.0
    return {"lote": lote, "projecao": projecao, "construida": construida,
            "taxa": 100 * projecao / lote if lote else None, "coeficiente": construida / lote if lote else None}
