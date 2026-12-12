# SPDX-License-Identifier: GPL-3.0-or-later
"""Como a vista e a prancha mostram anotações e ambientes.

A anotação fica por cima de tudo, até do preenchimento do corte; o ambiente é um volume de medida: não
é material, então não aparece cortado nem esconde o que está dentro dele.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QMatrix4x4

from . import elementos as E
from .anotacao import todas


def _tipo(g):
    return ((getattr(g, "ext", None) or {}).get(E.CHAVE) or {}).get("tipo")


def nao_e_material(g) -> bool:
    """Ambiente (volume de medida) e anotação (papel): nem cortam, nem escondem, nem entram no traço."""
    return _tipo(g) in ("ambiente", "anotacao")


def material(idx):
    """Máscara das entidades do índice que são material (tudo menos ambientes e anotações); None = todas."""
    lugares, onde = getattr(idx, "ent_placements", None), getattr(idx, "ent_place_idx", None)
    if lugares is None or onde is None:
        return None
    fora = np.array([nao_e_material(g) for g in lugares] + [False], dtype=bool)          # -1 = fora de grupo
    return ~fora[onde] if fora.any() else None


def _visiveis(cena):
    return [g for g, _d in todas(cena) if cena.entity_visible(g)]


def aneis(cena):
    """[([anel de pontos no mundo], (r, g, b))] das faces das anotações visíveis, na ordem de pintar."""
    saida = []
    for g in _visiveis(cena):
        m = g.xform if g.xform is not None else QMatrix4x4()
        saida += [([[m.map(p) for p in anel] for anel in (f.vertices, *f.holes)], tuple(f.attrs["color"][:3])) for f in g.mesh.faces]
    return saida


def _triangulos(g):
    """[(cor, (n, 3, 3) no mundo)], guardado no grupo enquanto a forma e o lugar não mudam."""
    m = g.xform if g.xform is not None else QMatrix4x4()
    chave = (tuple(m.data()), len(g.mesh.faces), g.mesh.vertices[0].position.toTuple() if g.mesh.vertices else None)
    guardado = getattr(g.mesh, "_archbim_tris", None)
    if guardado is not None and guardado[0] == chave:
        return guardado[1]
    partes = []
    for f in g.mesh.faces:
        cor = tuple(f.attrs["color"][:3])
        if not partes or partes[-1][0] != cor:
            partes.append((cor, []))
        partes[-1][1].extend([m.map(p).toTuple() for p in t] for t in f.triangulate())
    partes = [(cor, np.array(t, dtype=np.float32)) for cor, t in partes if t]
    try:
        g.mesh._archbim_tris = (chave, partes)
    except AttributeError:
        pass
    return partes


def desenhar(vp):
    """No fim do quadro, sem teste de profundidade e fora do corte."""
    from views.viewport.render import GL_DEPTH_TEST
    from views.viewport.sections import GL_TRIANGLES
    grupos = _visiveis(vp.scene)
    if not grupos:
        return
    vp._gl.glDisable(GL_DEPTH_TEST)
    for g in grupos:
        for cor, tris in _triangulos(g):
            vp._draw_section_arrays(tris, cor, GL_TRIANGLES)
    vp._gl.glEnable(GL_DEPTH_TEST)
