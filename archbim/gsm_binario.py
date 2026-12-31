# SPDX-License-Identifier: GPL-3.0-or-later
"""Desenho 3D gravado em binário nos objetos do ArchiCAD (o que o comando BINARY do GDL mostra).

Guarda corpos feitos de polígonos, arestas, vértices e vetores, como as primitivas do GDL. Os índices de cada
corpo contam a partir dele mesmo, e corpos iguais dividem polígonos e arestas. O tamanho dos registros mudou
com as versões do ArchiCAD: vale a disposição em que todos os índices fecham.
"""
from __future__ import annotations

import struct

import numpy as np

#: versão: (começo dos polígonos sem os corpos, corpo, faixas do 1º corpo, polígono, aresta, coordenada, material)
_DISPOSICOES = {
    4001: (52, 76, 88, 24, 20, "<f4", 70),
    4008: (60, 76, 96, 28, 20, "<f4", 70),
    4012: (60, 76, 96, 28, 20, "<f8", 100),
    4017: (68, 124, 116, 32, 24, "<f8", 100),
    4020: (68, 136, 116, 32, 24, "<f8", 100),
    4029: (68, 140, 116, 32, 24, "<f8", 100),
}


def ler(p: bytes):
    """(corpos, materiais): cada corpo é [(contornos, nº do material)], e os materiais, [(nome, cor)]."""
    versao, _, nb, ng, npe, ne, nv = struct.unpack_from("<7I", p, 0)
    if not nb or not ng:
        return [], []
    # a versão gravada diz por onde começar; as intermediárias usam a disposição de uma vizinha
    for v in sorted(_DISPOSICOES, key=lambda k: abs(k - versao)):
        try:
            return _corpos(p, _DISPOSICOES[v], nb, ng, npe, ne, nv), _materiais(p, _DISPOSICOES[v][6])
        except (ValueError, IndexError, struct.error):
            continue
    raise ValueError("a geometria binária é de uma versão que o ArchBIM não conhece")


def _corpos(p, disposicao, nb, ng, npe, ne, nv):
    cabeca, corpo, faixas, pol, ar, real, _ = disposicao
    longo = pol == 32
    o = cabeca + corpo * nb
    poligonos = np.frombuffer(p, "<i4", ng * pol // 4, o).reshape(ng, -1)
    o += ng * pol
    lados = np.frombuffer(p, "<i4", npe, o)
    o += 4 * npe
    arestas = np.frombuffer(p, "<i4", ne * ar // 4, o).reshape(ne, -1)[:, (2, 3) if longo else (1, 2)]
    o += ne * ar
    vertices = np.frombuffer(p, real, 3 * nv, o).reshape(nv, 3).astype(float)
    if not np.isfinite(vertices).all():
        raise ValueError
    estado = poligonos[:, 0] & 0xFFFF                   # nos registros curtos divide a palavra com o material
    material = poligonos[:, 1 if longo else 0] >> 16
    trechos = poligonos[:, (4, 5) if longo else (3, 4)]
    saida = []
    for k in range(nb):
        g0, g1, l0, l1, a0, a1, v0, v1 = struct.unpack_from("<8i", p, faixas + corpo * k)
        if g1 < g0:
            saida.append([])
            continue
        if not (1 <= g0 <= g1 <= ng and 1 <= l0 <= l1 <= npe and 1 <= a0 <= a1 <= ne and 1 <= v0 <= v1 <= nv):
            raise ValueError
        sinal, liga, pontos = lados[l0 - 1:l1], arestas[a0 - 1:a1], vertices[v0 - 1:v1]
        if abs(sinal).max() > len(liga) or liga.min() < 0 or liga.max() >= len(pontos):
            raise ValueError
        sinal, liga, pontos = sinal.tolist(), liga.tolist(), [tuple(q) for q in pontos.tolist()]
        faces = []
        for i in range(g0 - 1, g1):
            a, b = trechos[i].tolist()
            if not 0 <= a <= b < len(sinal):
                raise ValueError
            loops, atual = [], []
            for s in [*sinal[a:b + 1], 0]:              # o zero separa os furos
                if s:
                    atual.append(pontos[liga[abs(s) - 1][0 if s > 0 else 1]])
                elif atual:
                    loops.append(atual)
                    atual = []
            if loops and len(loops[0]) > 2 and not estado[i] & 1:       # 1: polígono invisível
                faces.append(([c for c in loops if len(c) > 2], int(material[i])))
        saida.append(faces)
    return saida


def _materiais(p, tamanho):
    n = struct.unpack_from("<I", p, 48)[0]
    saida = []
    for i in range(n) if n * tamanho < len(p) else ():
        r = p[len(p) - tamanho * (n - i):][:tamanho]
        nome = r[:32].split(b"\0")[0].decode("latin-1").strip()
        if not nome.isprintable():
            return []
        saida.append((nome, tuple(c / 65535 for c in struct.unpack_from("<3H", r, 34))))
    return saida
