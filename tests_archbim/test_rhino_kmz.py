# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelos do Rhino (.3dm) e do Google Earth (.kmz), montados aqui."""
import zipfile

import pytest
import rhino3dm as r3
from PySide6.QtGui import QVector3D

from archbim import bibliotecas, kmz, rhino
from core.group import iter_placements, placement_points
from core.scene import Scene
from formats.dae import save_dae


def caixa(g):
    p = placement_points(g)
    return [round(float(v), 2) for v in (*p.min(0), *p.max(0))]


def quadrado(lado):
    m = r3.Mesh()
    for p in ((0, 0, 0), (lado, 0, 0), (lado, lado, 0), (0, lado, 0)):
        m.Vertices.Add(*p)
    m.Faces.AddFace(0, 1, 2, 3)
    return m


@pytest.fixture
def modelo():
    m = r3.File3dm()
    m.Settings.ModelUnitSystem = r3.UnitSystem.Millimeters
    for nome, visivel in (("Pecas", True), ("Oculta", False)):
        c = r3.Layer()
        c.Name, c.Color, c.IsVisible = nome, (255, 0, 0, 255), visivel
        m.Layers.Add(c)
    return m


def na_camada(k):
    a = r3.ObjectAttributes()
    a.LayerIndex = k
    return a


def test_rhino_malha_em_metros_por_camada_e_sem_a_oculta(modelo, tmp_path):
    modelo.Objects.AddMesh(quadrado(1000), na_camada(0))
    modelo.Objects.AddMesh(quadrado(9000), na_camada(1))
    modelo.Objects.AddLine(r3.Point3d(0, 0, 0), r3.Point3d(1, 1, 1))
    assert modelo.Write(str(tmp_path / "a.3dm"), 7)
    cena = Scene()
    avisos = rhino.carregar(cena, tmp_path / "a.3dm")
    (g,) = cena.groups
    assert g.name == "Pecas" and caixa(g) == [0, 0, 0, 1, 1, 0] and len(g.mesh.faces) == 1
    assert len(avisos) == 1 and avisos[0].startswith("1 objetos")
    assert any(m.color[:3] == (1.0, 0.0, 0.0) for m in cena.materials.values())


def test_rhino_bloco_inserido_e_nao_a_definicao(modelo, tmp_path):
    k = modelo.InstanceDefinitions.Add("Mesa", "", r3.Point3d(0, 0, 0), [quadrado(1000)], [na_camada(0)])
    modelo.Objects.AddInstanceObject(k, r3.Transform.Translation(5000, 0, 0), na_camada(0))
    modelo.Write(str(tmp_path / "b.3dm"), 7)
    cena = Scene()
    assert rhino.carregar(cena, tmp_path / "b.3dm") == []
    assert [caixa(g) for g in cena.groups] == [[5, 0, 0, 6, 1, 0]]


def test_rhino_solido_sem_malha_avisa(modelo, tmp_path):
    modelo.Objects.AddBrep(r3.Sphere(r3.Point3d(0, 0, 0), 500).ToBrep())
    modelo.Write(str(tmp_path / "c.3dm"), 7)
    avisos = rhino.carregar(Scene(), tmp_path / "c.3dm")
    assert len(avisos) == 1 and "modo sombreado" in avisos[0]


def test_rhino_arquivo_estranho(tmp_path):
    (tmp_path / "x.3dm").write_bytes(b"nada")
    with pytest.raises(ValueError):
        rhino.carregar(Scene(), tmp_path / "x.3dm")


def um_kmz(pasta, modelos, kml=None):
    s = Scene()
    s.mesh.add_face([QVector3D(*p) for p in ((0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0))])
    save_dae(s, pasta / "m.dae")
    marcas = "".join(
        f"<Placemark><Model><Location><longitude>{lon}</longitude><latitude>{lat}</latitude><altitude>0</altitude></Location>"
        f"<Orientation><heading>{rumo}</heading></Orientation><Scale><x>1</x><y>1</y><z>1</z></Scale>"
        f"<Link><href>models/m.dae</href></Link></Model></Placemark>" for lat, lon, rumo in modelos)
    with zipfile.ZipFile(pasta / "a.kmz", "w") as z:
        z.writestr("doc.kml", kml or f'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>{marcas}</Document></kml>')
        z.write(pasta / "m.dae", "models/m.dae")
    return pasta / "a.kmz"


def test_kmz_poe_cada_modelo_no_lugar_e_no_rumo(tmp_path):
    cena = Scene()
    assert kmz.carregar(cena, um_kmz(tmp_path, [(0, 0, 0), (0, 0.001, 90)])) == []
    a, b = cena.groups
    assert caixa(a) == [0, 0, 0, 2, 1, 0]
    # 0,001° no equador = 111,32 m a leste; o rumo de 90° leva o eixo X para o sul
    assert caixa(b) == pytest.approx([111.32, -2, 0, 112.32, 0, 0], abs=0.02)


def test_kmz_sem_modelo_indica_o_caminho_certo(tmp_path):
    with pytest.raises(ValueError, match="Topografia"):
        kmz.carregar(Scene(), um_kmz(tmp_path, [], '<kml xmlns="http://www.opengis.net/kml/2.2"/>'))
    (tmp_path / "x.kmz").write_bytes(b"nada")
    with pytest.raises(ValueError, match="danificado"):
        kmz.carregar(Scene(), tmp_path / "x.kmz")


def test_a_biblioteca_entrega_a_peca_pronta(modelo, tmp_path):
    modelo.Objects.AddMesh(quadrado(1000), na_camada(0))
    modelo.Write(str(tmp_path / "a.3dm"), 7)
    for arquivo, largura in ((tmp_path / "a.3dm", 1), (um_kmz(tmp_path, [(0, 0, 0)]), 2)):
        comp = bibliotecas.componente(Scene(), arquivo, 1.0, [])
        assert sum(len(g.mesh.faces) for g, _m in iter_placements(comp)) == 1 and caixa(comp)[3] == largura
