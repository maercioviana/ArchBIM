# SPDX-License-Identifier: GPL-3.0-or-later
"""Montagem de paredes e lajes: camadas próprias, contorno desenhado, saliências e frisos.

O elemento guarda a montagem inteira (``camadas_def``, ``perfil_def`` e ``saliencias``), para o projeto abrir igual
noutro computador; a biblioteca do usuário (``montagens.json``) só serve para usá-la de novo.
"""
from __future__ import annotations

import copy
import json
import math

from core.paths import user_log_dir

from . import acabamentos as AC
from . import geometria as G
from . import molduras as M

FUNCOES = ("estrutura", "substrato", "isolante", "câmara de ar", "acabamento externo", "acabamento interno", "membrana")
TIPOS_SALIENCIA, LADOS, DE = ("saliência", "friso"), ("externa", "interna"), ("base", "topo")
#: o que a montagem ocupa nos dados do elemento
CHAVES = ("camadas_def", "perfil_def", "saliencias")
#: nome de uma montagem que não está na biblioteca
PROPRIA = "personalizada"
#: material da biblioteca que dá os dados térmicos das camadas que já vinham com o programa
TECNICO = {"reboco externo": "Reboco", "reboco interno": "Reboco", "bloco": "Bloco cerâmico", "isolante": "Lã de vidro",
           "chapa de gesso": "Gesso acartonado", "lã mineral": "Lã de vidro", "cerâmica": "Cerâmica branca",
           "contrapiso": "Contrapiso", "concreto": "Concreto armado", "proteção": "Contrapiso", "manta": "Manta asfáltica",
           "regularização": "Contrapiso", "forro": "Gesso acartonado"}


# ---- camadas ------------------------------------------------------------------
def _funcao(nome, nucleo, i, n):
    if nucleo:
        return "estrutura"
    if nome in ("isolante", "lã mineral"):
        return "isolante"
    if nome == "manta":
        return "membrana"
    return "acabamento externo" if i == 0 else "acabamento interno" if i == n - 1 else "substrato"


def camadas_de(d):
    """As camadas do elemento como a janela as edita: [{funcao, nome, espessura, nucleo, cor ou receita}]."""
    if d.get("camadas_def"):
        return copy.deepcopy(d["camadas_def"])
    if d.get("estrutura") != "composta":
        return [{"funcao": "estrutura", "nome": "corpo", "espessura": d["espessura"], "nucleo": True,
                 "cor": list(G._BLOCO if d["tipo"] == "parede" else G._CONCRETO)}]
    lista = G.camadas(d["tipo"], d)
    return [{"funcao": _funcao(nome, nucleo, i, len(lista)), "nome": nome, "espessura": e, "nucleo": nucleo, "cor": list(cor)}
            for i, (nome, e, cor, nucleo) in enumerate(lista)]


def validar_camadas(camadas):
    if not camadas:
        raise ValueError("a montagem precisa de pelo menos uma camada")
    for i, c in enumerate(camadas, 1):
        if not (math.isfinite(c["espessura"]) and 0.0005 <= c["espessura"] <= 2.0):
            raise ValueError(f"camada {i} ({c['nome']}): a espessura precisa ficar entre 0,5 mm e 2 m")
    if not any(c["nucleo"] for c in camadas):
        raise ValueError("marque ao menos uma camada como núcleo")
    nucleo = [i for i, c in enumerate(camadas) if c["nucleo"]]
    if nucleo[-1] - nucleo[0] + 1 != len(nucleo):
        raise ValueError("as camadas do núcleo precisam ficar juntas")
    return camadas


def validar_contorno(pontos):
    """O contorno em mm, encostado em x = 0 e na base."""
    try:
        return M.validar(pontos, 30000)
    except ValueError as erro:
        raise ValueError(str(erro).replace("o perfil", "o contorno")) from None


def resumo(cena, camadas, horizontal=False):
    """Espessura (m), resistência das camadas, U, massa (kg/m²), carbono (kg CO₂e/m²) e os nomes sem dado térmico."""
    def tecnico(nome):
        return nome if nome in cena.materials or nome in AC.biblioteca() else TECNICO.get(nome, nome)

    pares = [(tecnico(c["nome"]), c["espessura"]) for c in camadas]
    r, faltam = AC.resistencia(cena, pares)
    dados = [(AC.dados_tecnicos(cena, n), e) for n, e in pares]
    massa = [f["densidade"] * e for f, e in dados]
    return {"espessura": sum(e for _n, e in pares), "resistencia": r, "u": AC.transmitancia(r, horizontal),
            "massa": sum(massa), "carbono": sum(f["carbono"] * e for f, e in dados), "faltam": faltam}


# ---- a biblioteca do usuário ------------------------------------------------------
def _arquivo():
    return user_log_dir() / "montagens.json"


def minhas(tipo=None) -> dict:
    """{nome: {"tipo", "estrutura", "espessura", …CHAVES}} guardadas neste computador."""
    try:
        lidas = json.loads(_arquivo().read_text(encoding="utf-8"))
        return {str(n): m for n, m in lidas.items() if m["estrutura"] in G.ESTRUTURAS and tipo in (None, m["tipo"])}
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return {}


def _gravar(todas):
    novo = _arquivo().with_suffix(".tmp")
    novo.write_text(json.dumps(todas, ensure_ascii=False, indent=1), encoding="utf-8")
    novo.replace(_arquivo())


def guardar(nome, tipo, montagem):
    nome = nome.strip()
    if not nome or nome == PROPRIA:
        raise ValueError("dê um nome à montagem")
    if nome in G.COMPOSICOES[tipo] or nome in G.PERFIS_PAREDE:
        raise ValueError("esse nome é de um tipo que vem com o programa; escolha outro")
    if minhas().get(nome, {}).get("tipo", tipo) != tipo:
        raise ValueError("esse nome já é de uma montagem de outro tipo de elemento")
    _gravar({**minhas(), nome: {"tipo": tipo, **montagem}})


def excluir(nome):
    _gravar({n: m for n, m in minhas().items() if n != nome})


def nomes(tipo, estrutura):
    return [n for n, m in minhas(tipo).items() if m["estrutura"] == estrutura]


def preparar(cena, d, mudou=()):
    """Escolher a composição ou o perfil troca a montagem inteira; a montagem pedida junto vale mais."""
    if not any(c in mudou and d.get(c) for c in CHAVES):
        for chave, estrutura in (("composicao", "composta"), ("perfil", "perfil complexo")):
            if chave not in mudou or d.get("estrutura") != estrutura or d.get(chave) == PROPRIA:
                continue
            m = minhas(d["tipo"]).get(d[chave])
            if m is None and d[chave] not in (G.COMPOSICOES[d["tipo"]] if chave == "composicao" else G.PERFIS_PAREDE):
                continue                                    # projeto de outro computador: fica com a que trouxe
            for c in CHAVES:
                d.pop(c, None)
            d.update(copy.deepcopy({c: m[c] for c in CHAVES if m.get(c)}) if m else {})
            for item in [*(d.get("camadas_def") or []), *(d.get("saliencias") or [])] if m else ():
                if item.get("receita") and (item["nome"] in cena.materials or item["nome"] in AC.biblioteca()):
                    item["receita"] = AC.receita(cena, item["nome"])
    for c in CHAVES:
        if not d.get(c):
            d.pop(c, None)
    if d.get("camadas_def"):
        validar_camadas(d["camadas_def"])
    if d.get("perfil_def") and d.get("estrutura") == "perfil complexo":
        d["espessura"] = round(max(p[0] for p in d["perfil_def"]["pontos"]) / 1000, 4)
