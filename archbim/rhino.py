# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelos do Rhino (.3dm), lidos pelo rhino3dm, a biblioteca livre da McNeel; não precisa do Rhino.

Superfícies e sólidos do Rhino são curvos: o que se aproveita é a malha de visualização que ele grava no arquivo.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .gdl_formas import Corpo

_METROS = {"Microns": 1e-6, "Millimeters": 1e-3, "Centimeters": 0.01, "Decimeters": 0.1, "Meters": 1.0, "Dekameters": 10.0,
           "Hectometers": 100.0, "Kilometers": 1000.0, "Mils": 2.54e-5, "Inches": 0.0254, "Feet": 0.3048, "Yards": 0.9144,
           "Miles": 1609.344}
_FUNDO = 20                                             # blocos dentro de blocos


def carregar(cena, caminho) -> list:
    """Um grupo por camada em ``cena``; devolve os avisos."""
    import rhino3dm as r3

    from core.group import Group
    from core.materials import Material, register

    from .gsm import malha_de

    modelo = r3.File3dm.Read(str(caminho))
    if modelo is None:
        raise ValueError("o arquivo não parece um modelo do Rhino (.3dm)")
    unidade = modelo.Settings.ModelUnitSystem.name
    escala, avisos = _METROS.get(unidade, 1.0), []
    if unidade not in _METROS:
        avisos.append("o arquivo não diz a unidade; entrou em metros")
    camadas = {c.Index: c for c in modelo.Layers}
    objetos = {str(o.Attributes.ObjectId): o for o in modelo.Objects}
    blocos = {str(d.Id): d for d in modelo.InstanceDefinitions}
    por_camada, faltou = {}, {"sem_malha": 0, "outros": 0}

    def cor(atributos):
        k = atributos.MaterialIndex
        if k < 0 and atributos.LayerIndex in camadas:
            k = camadas[atributos.LayerIndex].RenderMaterialIndex
        rgb = (modelo.Materials[k].DiffuseColor if 0 <= k < len(modelo.Materials) else atributos.DrawColor(modelo))[:3]
        return tuple(round(v / 255, 4) for v in rgb) if any(rgb) else (0.8, 0.8, 0.8)      # preto é «sem cor» no Rhino

    def malhas(g):
        if isinstance(g, r3.Mesh):
            return [g]
        if isinstance(g, r3.Extrusion):
            return [g.GetMesh(r3.MeshType.Any)]
        if isinstance(g, r3.Brep):
            return [f.GetMesh(r3.MeshType.Any) for f in g.Faces]
        return [] if isinstance(g, r3.Surface) else None

    def visivel(atributos):
        camada = camadas.get(atributos.LayerIndex)
        return atributos.Visible and (camada is None or camada.IsVisible)

    def por(objeto, matriz, fundo):
        g, a = objeto.Geometry, objeto.Attributes
        if not visivel(a):
            return
        if isinstance(g, r3.InstanceReferenceGeometry):
            bloco = blocos.get(str(g.ParentIdefId))
            if bloco is None or fundo >= _FUNDO:
                faltou["outros"] += 1
                return
            m = matriz @ np.array(g.Xform.ToFloatArray(True), float).reshape(4, 4)
            for i in bloco.GetObjectIds():
                if str(i) in objetos:
                    por(objetos[str(i)], m, fundo + 1)
            return
        partes = malhas(g)
        if partes is None:
            faltou["outros"] += 1
            return
        faces, tom = [], cor(a)
        for malha in partes:
            if malha is None:
                continue
            malha.Faces.ConvertNonPlanarQuadsToTriangles(1e-6, 0.001, 0)
            v = [(p.X, p.Y, p.Z) for p in malha.Vertices]
            for i in range(len(malha.Faces)):
                n = malha.Faces[i]
                faces.append(([[v[k] for k in (n[:3] if n[2] == n[3] else n)]], tom))
        if faces:
            por_camada.setdefault(a.LayerIndex, []).append(Corpo(faces).levar(matriz))
        if any(m is None for m in partes) or not partes:
            faltou["sem_malha"] += 1

    raiz = np.diag([escala, escala, escala, 1.0])
    for o in modelo.Objects:
        if not o.Attributes.IsInstanceDefinitionObject:
            por(o, raiz, 0)

    nomes = {}

    def atributos(tom):
        if tom not in nomes:
            m = Material("Rhino " + "".join(f"{round(c * 255):02X}" for c in tom), color=tom)
            m.name = register(cena.materials, m)
            nomes[tom] = m.face_attrs()
        return nomes[tom]

    for k, corpos in por_camada.items():
        malha = malha_de(corpos, atributos)
        if malha.faces:
            cena.groups.append(Group(malha, name=camadas[k].Name if k in camadas else Path(caminho).stem))
    if faltou["sem_malha"]:
        avisos.append(f"{faltou['sem_malha']} superfícies ou sólidos vieram sem a malha de visualização: "
                      "no Rhino, abra em modo sombreado e salve sem a opção «Salvar pequeno»")
    if faltou["outros"]:
        avisos.append(f"{faltou['outros']} objetos que não são malha nem sólido (curvas, pontos, textos, SubD) ficaram de fora")
    return avisos
