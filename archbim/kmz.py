# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelos 3D do Google Earth (.kmz): um zip com o .kml, que diz onde fica cada modelo, e os COLLADA (.dae)."""
from __future__ import annotations

import math
import posixpath
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import unquote

from PySide6.QtGui import QMatrix4x4

_RAIO = 6378137.0


def _numero(no, nome, padrao=0.0):
    try:
        return float(no.findtext(f".//{{*}}{nome}"))
    except (TypeError, ValueError):
        return padrao


def carregar(cena, caminho) -> list:
    """Os modelos em ``cena``, com o primeiro na origem e o norte no eixo Y; devolve os avisos."""
    from core import zip_limits
    from core.group import Group
    from core.insert import import_document_as_component
    from core.mesh import Mesh
    from core.scene import Scene
    from formats.dae import load_dae

    avisos, primeiro = [], None
    try:
        with zipfile.ZipFile(caminho) as z, tempfile.TemporaryDirectory() as pasta:
            zip_limits.check(z, Path(caminho).name)
            nomes = {n.lower(): n for n in z.namelist()}
            kml = nomes.get("doc.kml") or next((n for k, n in nomes.items() if k.endswith(".kml")), None)
            if kml is None:
                raise ValueError("o arquivo não parece um .kmz do Google Earth")
            for i, no in enumerate(ET.fromstring(z.read(kml)).iterfind(".//{*}Model")):
                href = unquote((no.findtext("./{*}Link/{*}href") or "").strip())
                dentro = nomes.get(posixpath.normpath(posixpath.join(posixpath.dirname(kml), href)).lower())
                if dentro is None:
                    avisos.append(f"o modelo {href or i + 1} não está no arquivo")
                    continue
                dae = Path(pasta) / f"{i}.dae"
                dae.write_bytes(z.read(dentro))
                parte = Scene()
                desvio = load_dae(parte, dae) or (0.0, 0.0, 0.0)
                comp = import_document_as_component(cena, parte, Path(dentro).stem)
                if comp is None:
                    continue
                lat, lon, alt = (_numero(no, n) for n in ("latitude", "longitude", "altitude"))
                primeiro = primeiro or (lat, lon, alt)
                m = QMatrix4x4()
                m.translate(math.radians(lon - primeiro[1]) * _RAIO * math.cos(math.radians(primeiro[0])),
                            math.radians(lat - primeiro[0]) * _RAIO, alt - primeiro[2])
                m.rotate(-_numero(no, "heading"), 0, 0, 1)      # o rumo do KML gira no sentido do relógio
                m.rotate(-_numero(no, "tilt"), 1, 0, 0)
                m.rotate(-_numero(no, "roll"), 0, 1, 0)
                m.scale(*(_numero(no, e, 1.0) for e in "xyz"))
                m.translate(*(float(v) for v in tuple(desvio)[:3]))
                fora = Group(Mesh(), name=comp.name)
                fora.adopt([comp])
                fora.xform = m
                cena.groups.append(fora)
    except (zipfile.BadZipFile, ET.ParseError) as erro:
        raise ValueError(f"o .kmz está danificado ({erro})") from None
    if not cena.groups and not avisos:
        raise ValueError("o .kmz não traz modelo 3D. Se ele tem caminhos ou terrenos, use Topografia e mapas")
    return avisos
