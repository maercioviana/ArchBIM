# SPDX-License-Identifier: GPL-3.0-or-later
"""«Converter em BIM»: geometria solta de nome/forma conhecidos vira elemento paramétrico."""
import pytest
from PySide6.QtGui import QMatrix4x4, QVector3D

from archbim import converter as C
from archbim import elementos as E
from archbim import geometria as G
from core.bim import face_set_volume
from core.group import Group
from core.history import History, InsertGroupCommand
from core.mesh import Mesh
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def bruto(s, h, faces, nome="Group 1"):
    m = Mesh()
    for pts in faces:
        m.add_face([QVector3D(*p) for p in pts])
    g = Group(m, name=nome)
    h.execute(InsertGroupCommand(g))
    return g


def despido(s, h, nome):
    """Parede do ArchBIM com os vãos abertos, sem nada que diga o que ela é (como vem de um .skp)."""
    p = E.criar(s, h, "parede", pontos=[[0, 0], [5, 0]], espessura=0.2, altura=3.0)
    for tipo, x, extra in (("porta", 1.0, {}), ("janela", 3.5, {"largura": 1.2, "altura": 1.0, "peitoril": 1.0})):
        v = E.inserir_vao(s, h, tipo, p, QVector3D(x, -0.1, 1.2), **extra)
        v.ext = {k: x for k, x in v.ext.items() if k != "openings"}
    for g in list(s.groups):
        if g is not p:
            s.groups.remove(g)
    p.ext, p.ifc, p.name = None, None, nome
    return p


def converter_tudo(s, h):
    itens = C.analisar(s)
    return itens, C.converter(s, h, itens)


def tipos(s):
    return sorted(d["tipo"] for _, d in E.todos(s))


def volume_total(s):
    return sum(face_set_volume(list(g.mesh.faces)) for g, d in E.todos(s) if d["tipo"] not in E.VAOS)


@pytest.mark.parametrize("nome", ["Parede externa", "Group 7"])
def test_parede_com_vaos_pelo_nome_ou_pela_forma(cena, nome):
    s, h = cena
    despido(s, h, nome)
    itens, (convertidos, _) = converter_tudo(s, h)
    assert [(i.tipo, i.por) for i in itens] == [("parede", "nome" if "Parede" in nome else "forma")]
    assert convertidos == 1 and tipos(s) == ["janela", "parede", "porta"]
    d = next(d for _, d in E.todos(s) if d["tipo"] == "parede")
    assert (d["espessura"], d["altura"]) == (pytest.approx(0.2, abs=1e-3), pytest.approx(3.0, abs=1e-3))
    assert volume_total(s) == pytest.approx((5 * 3 - 0.8 * 2.1 - 1.2 * 1.0) * 0.2, rel=1e-3)
    j = next(d for _, d in E.todos(s) if d["tipo"] == "janela")
    assert (j["largura"], j["peitoril"]) == (pytest.approx(1.2, abs=1e-3), pytest.approx(1.0, abs=1e-3))
    h.undo()
    assert tipos(s) == [] and len(s.groups) == 1 and s.groups[0].name == nome


def test_caixas_viram_pilar_viga_laje(cena):
    s, h = cena
    bruto(s, h, G.caixa(0, 0, 0, 0.2, 0.4, 3))
    bruto(s, h, G.caixa(0, 0, 3, 5, 0.15, 3.4))
    bruto(s, h, G.extrusao([(0, 0, 3), (4, 0, 3), (4, 2, 3), (2, 2, 3), (2, 4, 3), (0, 4, 3)], (0, 0, 0.12)))
    converter_tudo(s, h)
    assert tipos(s) == ["laje", "pilar", "viga"]
    assert volume_total(s) == pytest.approx(0.2 * 0.4 * 3 + 5 * 0.15 * 0.4 + 12 * 0.12, rel=1e-3)
    zs = {d["tipo"]: [v.position.z() for v in g.mesh.vertices] for g, d in E.todos(s)}
    assert min(zs["viga"]) == pytest.approx(3.0, abs=1e-3) and max(zs["laje"]) == pytest.approx(3.12, abs=1e-3)


def test_girado_e_dentro_de_componente(cena):
    s, h = cena
    m = Mesh()
    for pts in G.caixa(0, 0, 0, 4, 0.15, 2.8):
        m.add_face([QVector3D(*p) for p in pts])
    filho = Group(m, name="Muro")
    pai = Group(Mesh(), name="Casa")
    pai.children = [filho]
    pai.xform = QMatrix4x4()
    pai.xform.translate(10, 5, 0)
    pai.xform.rotate(30, 0, 0, 1)
    h.execute(InsertGroupCommand(pai))
    converter_tudo(s, h)
    d = next(d for _, d in E.todos(s))
    esperado = pai.xform.map(QVector3D(0, 0.075, 0))
    pontas = [QVector3D(x, y, 0) for x, y in d["pontos"]]
    assert min((p - QVector3D(esperado.x(), esperado.y(), 0)).length() for p in pontas) < 1e-3
    assert volume_total(s) == pytest.approx(4 * 0.15 * 2.8, rel=1e-3)
    assert pai.children == []
    h.undo()
    assert pai.children == [filho]


def test_porta_modelada_no_vao_e_substituida(cena):
    s, h = cena
    despido(s, h, "Parede")
    bruto(s, h, G.caixa(0.62, -0.08, 0.0, 1.38, -0.03, 2.08), "Porta de madeira")
    converter_tudo(s, h)
    assert tipos(s) == ["janela", "parede", "porta"]
    assert len(s.groups) == 3, "a porta antiga ficou sobreposta"


def test_sem_seguranca_fica_como_esta(cena):
    s, h = cena
    piramide = [[(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)], [(0, 0, 0), (1, 0, 0), (.5, .5, 3)],
                [(1, 0, 0), (1, 1, 0), (.5, .5, 3)], [(1, 1, 0), (0, 1, 0), (.5, .5, 3)],
                [(0, 1, 0), (0, 0, 0), (.5, .5, 3)]]
    torta = bruto(s, h, piramide, "Parede torta")
    solto = bruto(s, h, piramide, "Enfeite")
    itens, (convertidos, classificados) = converter_tudo(s, h)
    assert (convertidos, classificados) == (0, 1)
    assert torta.ifc["class"] == "IfcWall" and solto.ifc is None and len(s.groups) == 2
    h.undo()
    assert torta.ifc is None


def test_desmarcado_nao_muda_e_trocar_o_tipo_reanalisa(cena):
    s, h = cena
    bruto(s, h, G.caixa(0, 0, 0, 0.15, 0.7, 2.8))
    itens = C.analisar(s)
    assert itens[0].tipo == "parede"
    itens[0].marcado = False
    assert C.converter(s, h, itens) == (0, 0) and tipos(s) == []
    C.definir_tipo(itens[0], "pilar")
    itens[0].marcado = True
    C.converter(s, h, itens)
    assert tipos(s) == ["pilar"]


def test_ida_e_volta_por_um_skp(cena, tmp_path):
    from formats import skp_out
    from formats.skp import apply_payload, parse_skp
    s, h = cena
    despido(s, h, "Parede frontal")
    bruto(s, h, G.caixa(0, 2, 0, 0.2, 2.3, 3), "Pilar P1")
    bruto(s, h, G.caixa(0, 4, 0, 5, 7, 0.12), "Laje L1")
    arquivo = tmp_path / "casa.skp"
    skp_out.save_skp(s, arquivo)
    outra = Scene()
    hist = History(outra)
    apply_payload(outra, parse_skp(arquivo))
    itens = C.analisar(outra)
    assert sorted(i.tipo for i in itens) == ["laje", "parede", "pilar"], [(i.nome, i.resumo) for i in itens]
    assert C.converter(outra, hist, itens) == (3, 0), [(i.nome, i.resumo) for i in itens]
    assert tipos(outra) == ["janela", "laje", "parede", "pilar", "porta"]
    assert volume_total(outra) == pytest.approx((15 - 0.8 * 2.1 - 1.2) * 0.2 + 0.2 * 0.3 * 3 + 15 * 0.12, rel=1e-3)
