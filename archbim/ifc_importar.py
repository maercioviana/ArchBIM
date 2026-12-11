# SPDX-License-Identifier: GPL-3.0-or-later
"""Leitor de IFC: um grupo por produto, em metros, com a classe e o pavimento."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QVector3D

from core.group import Group
from core.history import CompoundCommand, InsertGroupCommand
from core.layers import Layer
from core.mesh import Mesh
from formats.fuse import fuse_coplanar_loops

# shortcut: juntar triângulos é quadrático; acima disto o produto entra triangulado.
_MAX_FUNDIR = 400


def ler(caminho) -> list:
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element

    arquivo = ifcopenshell.open(str(caminho))
    cfg = ifcopenshell.geom.settings()
    cfg.set("use-world-coords", True)
    it = ifcopenshell.geom.iterator(cfg, arquivo, 1, exclude=["IfcOpeningElement", "IfcSpace"])
    grupos = []
    if not it.initialize():
        return grupos
    while True:
        forma = it.get()
        g = forma.geometry
        v = g.verts                                     # o ifcopenshell já devolve metros
        cores = [(m.diffuse.r(), m.diffuse.g(), m.diffuse.b(), 1.0 - (m.transparency or 0.0)
                  if m.transparency == m.transparency else 1.0) for m in g.materials]
        loops = []
        for i in range(len(g.faces) // 3):
            pts = [QVector3D(v[3 * j], v[3 * j + 1], v[3 * j + 2]) for j in g.faces[3 * i:3 * i + 3]]
            m = g.material_ids[i] if g.material_ids else -1
            loops.append((pts, {"color": cores[m]} if 0 <= m < len(cores) else None))
        if loops:
            produto = arquivo.by_id(forma.id)
            malha = Mesh()
            regioes = (fuse_coplanar_loops(loops) if len(loops) <= _MAX_FUNDIR
                       else [(p, [], a, [p]) for p, a in loops])
            for fora, furos, atributos, originais in regioes:
                try:
                    faces = [malha.add_face(fora, furos or None)]
                except Exception:  # noqa: BLE001 - região irregular: entra em pedaços
                    faces = [malha.add_face(p) for p in originais]
                for f in faces:
                    if atributos:
                        f.attrs.update(atributos)
            nome = produto.Name or produto.is_a()
            grupo = Group(malha, name=nome)
            grupo.ifc = {"class": produto.is_a(), "name": nome}
            piso = ifcopenshell.util.element.get_container(produto)
            if piso is not None and piso.is_a("IfcBuildingStorey") and piso.Name:
                grupo.layer = piso.Name
            grupos.append(grupo)
        if not it.next():
            break
    return grupos


def importar(cena, historia, caminho) -> int:
    grupos = ler(Path(caminho))
    if not grupos:
        raise ValueError("o arquivo IFC não tem geometria que se possa ler")
    existentes = {c.name for c in cena.layers}
    for nome in sorted({g.layer for g in grupos if g.layer} - existentes):
        cena.layers.append(Layer(nome))
    if not historia.execute(CompoundCommand([InsertGroupCommand(g) for g in grupos])):
        raise ValueError(historia.last_error or "não foi possível inserir o IFC")
    return len(grupos)
