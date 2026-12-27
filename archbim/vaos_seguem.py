# SPDX-License-Identifier: GPL-3.0-or-later
"""As portas e janelas acompanham a parede: movida, girada ou copiada, elas vão junto; apagada, elas saem também.

E uma porta levada ao longo da parede com o Mover guarda a posição nova, para a próxima edição não a puxar de volta.
Roda depois de cada comando (``core.history.SEGUIDORES``), no mesmo passo de desfazer.
"""
from __future__ import annotations

import copy

from PySide6.QtGui import QMatrix4x4, QVector3D

from core import group as _grupos
from core import history

from . import elementos as E
from .juntas import RefazerParedes


class Levar(history.Command):
    """Troca a colocação dos grupos: [(grupo, antes, depois)]."""

    keeps_paint = True

    def __init__(self, trocas):
        self.trocas = trocas

    def _por(self, cena, qual):
        for t in self.trocas:
            t[0].xform = QMatrix4x4(t[qual])
        cena.version += 1
        history._dirty_group_chunks(cena)

    def do(self, cena):
        self._por(cena, 2)

    def undo(self, cena):
        self._por(cena, 1)


def _apagados(comando):
    """Os grupos que o comando apagou (não os que explodiu ou juntou a outro grupo)."""
    if isinstance(comando, history.DeleteGroupCommand):
        return [comando.group]
    return [g for c in getattr(comando, "commands", None) or () for g in _apagados(c)]


def _das_copias(cena, paredes, vaos):
    """Os vãos que faltam nas paredes que acabaram de ser copiadas."""
    novos = []
    for ident, g in paredes.items():
        dona = paredes.get(g.ext.pop(E.COPIA_DE, None))
        if dona is None or any(d.get("parede") == ident for _g, d in vaos):
            continue
        volta, pode = E._matriz(dona).inverted()
        if not pode:
            continue
        for v, d in vaos:
            if d.get("parede") == E.dados(dona)["id"]:
                copia = _grupos.copy_group(v)
                E.dados(copia)["parede"] = ident
                copia.xform = E._matriz(g) * volta * E._matriz(v)
                novos.append(copia)
    return novos


def _levam_junto(cena, grupos):
    """Copiar ou recortar a parede leva as portas e janelas dela."""
    return [v for g in grupos if (E.dados(g) or {}).get("tipo") == "parede" for v in E.vaos_de(cena, g)]


_grupos.COPY_COMPANIONS.append(_levam_junto)


def _posicao(parede, vao, d):
    """O que mudou nos dados do vão pela colocação dele; {} se confere ou se ele saiu da parede."""
    pd = E.dados(parede)
    meio = E._matriz(vao).map(QVector3D(d["largura"] / 2, 0.0, -pd["espessura"] / 2))
    segmento, posicao, _lado, dist = E.localizar(parede, meio)
    if dist > pd["espessura"] / 2 + 0.1:
        return {}
    za, zb = E._cotas_do_trecho(pd, segmento)
    comp = E._local_na_parede(pd, segmento)[3]
    novo = {}
    if segmento != d["segmento"] or abs(posicao - d["posicao"]) > 2e-3:
        novo = {"segmento": segmento, "posicao": posicao}
    if abs(zb - za) < 1e-6:                                 # em parede inclinada o apoio depende da posição
        inv, _ = E._matriz(parede).inverted()
        peitoril = inv.map(meio).z() - pd["z"] - pd.get("elevacao", 0.0) - za
        if abs(peitoril - d["peitoril"]) > 2e-3:
            novo["peitoril"] = max(peitoril, 0.0)
    return novo if 0.0 <= posicao <= comp else {}


class Seguidor:
    com_comando = True

    @staticmethod
    def antes(cena):
        if getattr(cena, "edit_group", None) is not None:
            return None
        return {id(g): (g, d["id"], E._matriz(g)) for g, d in E.todos(cena) if d["tipo"] == "parede" or d["tipo"] in E.VAOS}

    @staticmethod
    def depois(cena, antes, comando):
        if antes is None or getattr(cena, "edit_group", None) is not None:
            return None
        todos = E.todos(cena)
        paredes = {d["id"]: g for g, d in todos if d["tipo"] == "parede"}
        vaos = [(g, d) for g, d in todos if d["tipo"] in E.VAOS]
        if not vaos:
            return None
        feitos = [history.InsertGroupCommand(v) for v in _das_copias(cena, paredes, vaos)]
        sumidas = {E.dados(g)["id"] for g in _apagados(comando) if (E.dados(g) or {}).get("tipo") == "parede"} - set(paredes)
        for g, d in vaos:
            if d.get("parede") in sumidas:
                feitos.append(history.DeleteGroupCommand(g))
        parado = {k: E._matriz(g) == m for k, (g, _i, m) in antes.items()}
        trocas = []
        for g, d in vaos:
            parede = paredes.get(d.get("parede"))
            if parede is not None and parado.get(id(parede)) is False and parado.get(id(g)):
                volta, pode = antes[id(parede)][2].inverted()
                if pode:
                    trocas.append((g, E._matriz(g), E._matriz(parede) * volta * E._matriz(g)))
        if trocas:
            feitos.append(Levar(trocas))
        levados = {id(t[0]) for t in trocas}
        exts = []
        for g, d in vaos:
            parede = paredes.get(d.get("parede"))
            if parede is None or id(g) in levados or parado.get(id(g)):
                continue                                    # só os que andaram ou acabaram de entrar
            novo = _posicao(parede, g, d)
            if novo:
                exts.append((g, copy.deepcopy(g.ext), {**copy.deepcopy(g.ext), E.CHAVE: {**copy.deepcopy(d), **novo}}))
        if exts:
            feitos.append(RefazerParedes([], exts))
        if not feitos:
            return None
        passo = history.CompoundCommand(feitos)
        passo.do(cena)
        return passo


history.SEGUIDORES.insert(0, Seguidor)                      # antes da união: ela já vê os vãos no lugar
