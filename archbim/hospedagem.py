# SPDX-License-Identifier: GPL-3.0-or-later
"""Parede hospedada em outra: um revestimento ou uma segunda parede que acompanha a hospedeira.

Ela segue o traçado, a base e, se pedido, a altura; as portas e janelas da hospedeira a atravessam
(quem abre o vão é ``juntas``). A hospedada guarda só de quem depende e a que distância fica.
"""
from __future__ import annotations

import copy

from core import history

from . import elementos as E
from . import formas_parede as FP
from . import geometria as G
from . import juntas

LADOS = ("externa", "interna")
_DA_ALTURA = ("altura", "cotas", "forma_topo", "altura_pico")


def hospedeira_de(cena, d):
    """O grupo da hospedeira; None se é uma cópia solta, se não tem ou se foi apagada."""
    h = d.get("hospedeira")
    return E.por_id(cena, h["id"]) if h and h["eu"] == d["id"] else None


def _seguir(cena, d, todas):
    """Os dados de ``d`` conforme a hospedeira está agora; ``todas``: as paredes com as pontas unidas."""
    from . import modificar as MD
    h = d["hospedeira"]
    dona = MD._mundo(hospedeira_de(cena, d))
    lado = 1 if h["lado"] == "externa" else -1
    passo = lado * (dona["espessura"] / 2 + h["afastamento"] + d["espessura"] / 2)
    eixo, fechada = G.eixo(dona), bool(dona.get("fechada"))
    pontos = [[x + dx, y + dy] for (x, y), (dx, dy) in zip(eixo, G._meias_esquadrias(eixo, fechada, passo))]
    unida = todas.get(h["id"])
    for k, reta in (unida.pontas if unida else {}).items():      # no canto, até a reta do encontro das hospedeiras
        i, j = (0, 1) if k == 0 else (-1, -2)
        pontos[i] = list(G._ate_a_reta(pontos[i], eixo[j], eixo[i], reta))
    grupo = E.por_id(cena, d["id"])
    novo = {**copy.deepcopy(d), "referencia": "eixo", "fechada": fechada, "z": dona["z"],
            "elevacao": dona.get("elevacao", 0.0) if h["altura"] else d.get("elevacao", 0.0),
            "pontos": [[round(v, 6) for v in (MD._local(grupo, p) if grupo else p)] for p in pontos]}
    if grupo is not None:
        novo["z"] -= E._matriz(grupo).column(3).z()
    if h["altura"]:
        for c in _DA_ALTURA:
            if dona.get(c) is not None:
                novo[c] = copy.deepcopy(dona[c])
            else:
                novo.pop(c, None)
    return novo


def _com_pontas(cena):
    todas = juntas.paredes(cena)
    juntas._definir_pontas(todas, juntas._aceitas(todas, juntas._encostadas(todas)))
    return todas


def hospedar(cena, historia, grupos, lado="externa", afastamento=0.0, altura=True, **definicoes):
    """Uma parede nova ao lado de cada uma de ``grupos``, com as ``definicoes`` pedidas (espessura, estrutura…)."""
    donas = [E.dados(g) for g in grupos if (E.dados(g) or {}).get("tipo") == "parede"]
    if not donas:
        raise ValueError("selecione as paredes que vão receber a outra")
    if any(FP.forma(d) == FP.POLIGONAL or d.get("espessura_fim") for d in donas):
        raise ValueError("a parede trapezoidal ou poligonal não hospeda outra")
    if afastamento < 0:
        raise ValueError("o afastamento não pode ser negativo")
    todas, novas = _com_pontas(cena), []
    for dona in donas:
        d = E._novo_dado(cena, "parede", {"altura": dona["altura"], **definicoes, "pontos": dona["pontos"]})
        if FP.forma(dona) == FP.CURVA:
            d["forma_planta"] = FP.CURVA
        d["hospedeira"] = {"id": dona["id"], "eu": d["id"], "lado": lado, "afastamento": afastamento, "altura": altura}
        E._solido(d, "")                                    # a composta acerta a espessura pela soma das camadas
        d = _seguir(cena, d, todas)
        novas.append({k: v for k, v in d.items() if k not in ("tipo",)})
    return E.criar_varios(cena, historia, "parede", novas)


def mudar(cena, historia, grupos, **mudancas):
    """Outro lado, afastamento ou altura para as hospedadas."""
    if mudancas.get("afastamento", 0.0) < 0:
        raise ValueError("o afastamento não pode ser negativo")
    com = [g for g in grupos if (E.dados(g) or {}).get("hospedeira")]
    with E.um_passo(historia):
        return [E.editar(cena, historia, g, hospedeira={**E.dados(g)["hospedeira"], **mudancas}) for g in com]


def soltar(cena, historia, grupos):
    """As hospedadas viram paredes independentes, no lugar em que estão."""
    com = [g for g in grupos if (E.dados(g) or {}).get("hospedeira")]
    if not com:
        raise ValueError("selecione uma parede hospedada em outra")
    with E.um_passo(historia):
        return [E.editar(cena, historia, g, hospedeira=None) for g in com]


class Seguidor:
    """Depois de cada comando: a hospedada vai para onde a hospedeira está, no mesmo passo de desfazer."""

    @staticmethod
    def antes(_cena):
        return None

    @staticmethod
    def depois(cena, _antes):
        if getattr(cena, "edit_group", None) is not None:
            return None
        presas = [(g, d) for g, d in E.todos(cena) if d.get("hospedeira") and hospedeira_de(cena, d) is not None]
        if not presas:
            return None
        todas, trocas, exts = _com_pontas(cena), [], []
        for g, d in presas:
            try:
                novo = _seguir(cena, d, todas)
                if all(novo.get(c) == d.get(c) for c in ("pontos", "fechada", "z", "elevacao", *_DA_ALTURA)):
                    continue
                malha = E._solido(novo, g.layer, g.xform).mesh
            except (ValueError, ZeroDivisionError):         # a hospedeira ficou de um jeito que ela não acompanha
                continue
            ext = {k: v for k, v in copy.deepcopy(g.ext).items() if k not in (juntas.CHAVE, juntas.CHANFRADA)}
            trocas.append((g, g.mesh, malha))
            exts.append((g, copy.deepcopy(g.ext), {**ext, E.CHAVE: novo}))
        if not trocas:
            return None
        comando = juntas.RefazerParedes(trocas, exts)
        comando.do(cena)
        return comando


history.SEGUIDORES.insert(0, Seguidor)      # antes da união, que refaz os cantos com as hospedadas já no lugar
