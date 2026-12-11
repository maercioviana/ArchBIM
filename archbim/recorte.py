# SPDX-License-Identifier: GPL-3.0-or-later
"""Paredes sob o telhado: cortadas pela face de baixo dos caibros e entalhadas para as terças e a cumeeira."""
from __future__ import annotations

import math

from PySide6.QtGui import QMatrix4x4, QVector3D

from core import solids
from core.group import Group
from core.mesh import Mesh

from . import telhado as T

#: acima do telhado, o sólido de corte sobe isto (maior que qualquer parede)
_TETO = 60.0


def _solido(faces):
    m = Mesh()
    for pts in faces:
        m.add_face([QVector3D(*p) for p in pts])
    return Group(m, name="corte")


def _acima_da_agua(xy, plano):
    """Prisma que vai do plano da água (face de baixo dos caibros) para cima."""
    a, b, c = plano
    if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(xy, xy[1:] + xy[:1])) < 0:
        xy = xy[::-1]
    base = [(x, y, a * x + b * y + c) for x, y in xy]
    topo = max(p[2] for p in base) + _TETO
    alto = [(x, y, topo) for x, y, _z in base]
    faces = [base[::-1], alto]
    for i in range(len(base)):
        j = (i + 1) % len(base)
        faces.append([base[i], base[j], alto[j], alto[i]])
    return faces


def cortadores(telhados):
    """[(caixa, faces)] em coordenadas do mundo, para os telhados [(dados, matriz)]."""
    saida = []
    for d, matriz in telhados:
        if d.get("forma") == "plana":
            continue
        m = matriz if matriz is not None else QMatrix4x4()

        def no_mundo(faces, m=m):
            return [[tuple(m.map(QVector3D(*p)).toTuple()) for p in f] for f in faces]

        solidos = []
        for parte in T.partes(d):
            solidos += [_acima_da_agua(xy, plano) for _uv, _o, _u, _s, plano, xy in parte.aguas]
        if d.get("montagem") == "completo" and d.get("tercas", True):
            for faces in (f for f, cor in T.pecas_telhado(d) if cor == T._TERCA):
                # o entalhe sobe até passar da água: sem a lâmina de parede de 1 mm entre a terça e o caibro
                chao = min(p[2] for f in faces for p in f)
                solidos.append([[(x, y, z + 0.01 if z > chao + 0.02 else z) for x, y, z in f] for f in faces])
        for faces in solidos:
            faces = no_mundo(faces)
            pts = [p for f in faces for p in f]
            caixa = (*(min(p[i] for p in pts) for i in range(3)), *(max(p[i] for p in pts) for i in range(3)))
            saida.append((caixa, faces, d["z"] + d["base"]))
    return saida


def recortar(parede, telhados):
    """A parede cortada pelos telhados que passam sobre ela; sem nada a cortar (ou se não for um sólido), a própria."""
    if not telhados or not solids.is_solid(parede):
        return parede
    matriz = parede.xform if parede.xform is not None else QMatrix4x4()
    volta, ok = matriz.inverted()
    if not ok:
        return parede
    pts = [matriz.map(v.position) for v in parede.mesh.vertices]
    lo = [min(p.toTuple()[i] for p in pts) for i in range(3)]
    hi = [max(p.toTuple()[i] for p in pts) for i in range(3)]
    corta = [faces for caixa, faces, apoio in cortadores(telhados)
             if apoio >= lo[2] + 0.5                      # um telhado de baixo não corta a parede de cima
             and all(caixa[i] < hi[i] - 1e-4 and caixa[i + 3] > lo[i] + 1e-4 for i in range(3))]
    if not corta:
        return parede
    local = Group(parede.mesh, name=parede.name)          # a conta é feita nas coordenadas da parede
    fontes = solids._Sources()
    corpo = solids._to_manifold(local, fontes, 0)
    antes = corpo.volume()
    for i, faces in enumerate(corta, 1):
        faca = _solido([[tuple(volta.map(QVector3D(*p)).toTuple()) for p in f] for f in faces])
        corpo = corpo - solids._to_manifold(faca, fontes, i)
    if corpo.is_empty() or math.isclose(corpo.volume(), antes, rel_tol=1e-6):
        return parede
    novo = solids._group_from_loops(solids._loops_from(corpo, fontes), fontes, parede.name, parede.layer)
    for atributo in ("ext", "ifc"):
        setattr(novo, atributo, getattr(parede, atributo, None))
    novo.layer, novo.xform, novo.hidden = parede.layer, parede.xform, parede.hidden
    return novo
