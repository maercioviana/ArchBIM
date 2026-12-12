# SPDX-License-Identifier: GPL-3.0-or-later
"""Laje na cota do 1º clique, com a captura de verdade da vista 3D: precisão do ponto capturado."""
import math

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QVector3D as V
from PySide6.QtWidgets import QApplication

from archbim import elementos as E
from conftest import abrir_janela, fechar_janela
from tools.base import ToolContext


@pytest.fixture
def cena3d(app):
    w, c = abrir_janela()
    s, h = c.cena, c.historia
    # cômodo 4 x 3, paredes de 3,00 m: os cantos do topo ficam na cota 3,00
    E.criar(s, h, "parede", pontos=[[0, 0], [0, 3], [4, 3], [4, 0]], fechada=True, espessura=0.2)
    c.tres_d()
    vp = w.viewport
    vp.set_projection("parallel")
    vp.camera.target, vp.camera.distance = V(2, 1.5, 1.5), 14
    vp.camera.yaw, vp.camera.pitch = math.radians(-60), math.radians(35)
    vp.update()
    QApplication.processEvents()
    c.ferramenta("laje")
    QApplication.processEvents()
    yield w, c, vp
    vp.set_active_tool(None)
    fechar_janela(w)


def _cursor(vp, ponto, dx=0.0, dy=0.0, clicar=False):
    px, py = vp._world_to_pixel(ponto)[:2]
    px, py = px + dx, py + dy
    snap = vp._snap_at(round(px), round(py), Qt.NoModifier)
    ctx = ToolContext(vp, snap.point, QPointF(px, py), Qt.NoModifier, snap)
    vp.active_tool.on_hover(ctx)
    if clicar:
        vp.active_tool.on_click(ctx)
    return snap


def _topo_da_parede(s):
    """Os cantos externos do topo das paredes, no mundo."""
    g = next(g for g, d in E.todos(s) if d["tipo"] == "parede")
    zs = [v.position.z() for v in g.mesh.vertices]
    return [v.position for v in g.mesh.vertices if abs(v.position.z() - max(zs)) < 1e-6]


def test_primeiro_clique_num_canto_alto_fixa_a_cota_e_os_seguintes_ficam_no_plano(cena3d):
    w, c, vp = cena3d
    ferramenta = vp.active_tool
    assert vp.snap_threshold_px == 12 and vp.edge_snap_threshold_px == 10
    canto = min(_topo_da_parede(c.cena), key=lambda p: (p - V(-0.2, -0.2, 3)).length())
    snap = _cursor(vp, canto, 3, -2, clicar=True)          # 3,6 px do vértice
    assert snap.kind == "endpoint", snap.kind
    assert ferramenta.nivel == pytest.approx(3.0, abs=1e-6)
    erro = math.dist(ferramenta.pontos[0], (canto.x(), canto.y()))
    assert erro < 1e-6, f"erro do vértice capturado: {erro} m"
    assert ferramenta.value_label() is None or "cota" not in ferramenta.value_label()[0]

    # 2º clique sobre o chão (face lá embaixo): o ponto é o raio no plano da laje, não o do chão
    alvo = V(2.0, 1.5, 3.0)
    px, py = vp._world_to_pixel(alvo)[:2]
    _cursor(vp, alvo, clicar=True)
    no_plano = vp._ray_hit_plane((px, py), (V(0, 0, 3.0), V(0, 0, 1)))
    erro = math.dist(ferramenta.pontos[1], (no_plano.x(), no_plano.y()))
    assert erro < 0.01, f"erro no plano travado: {erro} m"
    assert ferramenta.alturas[1] == pytest.approx(3.0)


def test_rotulo_mostra_a_cota_antes_do_clique_e_desliga_ao_sair(cena3d):
    w, c, vp = cena3d
    ferramenta = vp.active_tool
    canto = max(_topo_da_parede(c.cena), key=lambda p: p.x() + p.y())
    _cursor(vp, canto, 2, 2)
    texto, onde = ferramenta.value_label()
    assert texto == "cota +3,00 m" and onde.z() == pytest.approx(3.0)
    c.ferramenta("parede")
    QApplication.processEvents()
    assert vp.snap_threshold_px == 12 and vp.edge_snap_threshold_px == 10      # o mesmo raio em toda ferramenta


def test_vertice_ganha_da_aresta_perto_do_canto(cena3d):
    w, c, vp = cena3d
    canto = min(_topo_da_parede(c.cena), key=lambda p: (p - V(4.2, -0.2, 3)).length())
    acertos = 0
    for dx, dy in ((7, 0), (0, 7), (-6, 4), (5, -5), (8, 2)):    # até 8,2 px do vértice
        snap = _cursor(vp, canto, dx, dy)
        acertos += snap.kind == "endpoint" and (snap.point - canto).length() < 1e-6
    assert acertos >= 4, f"só {acertos} de 5 capturaram o vértice"


def test_aresta_ganha_do_centro_de_uma_face_estreita(cena3d):
    """No topo da parede (15 a 20 cm) o centro da face tomava o lugar do meio e da aresta sob o cursor."""
    w, c, vp = cena3d
    for ferramenta in ("parede", "laje"):
        c.ferramenta(ferramenta)
        QApplication.processEvents()
        for alvo, tipos in ((V(2, -0.2, 3), ("midpoint",)), (V(1.8, -0.2, 3), ("on_edge", "midpoint"))):
            a = min((e for g in c.cena.groups if E.dados(g) for e in g.mesh.edges),
                    key=lambda e: ((e.v0.position + e.v1.position) / 2 - alvo).length())
            p = a.v0.position + (a.v1.position - a.v0.position) * (0.5 if len(tipos) == 1 else 0.44)
            snap = _cursor(vp, p)
            assert snap.kind in tipos, (ferramenta, snap.kind)


def test_captura_toda_desligada_nao_passa_para_a_proxima_abertura(app):
    from PySide6.QtCore import QSettings
    from core.snap import SNAP_TOGGLES, disabled_snap_toggles, set_disabled_snap_toggles
    w, c = abrir_janela()
    try:
        c.acao_snaps.setChecked(False)                      # um clique no botão Snaps
        assert len(disabled_snap_toggles()) == len(SNAP_TOGGLES) and "DESLIGADOS" in c.acao_snaps.text()
        assert QSettings().value("inference/disabled")
    finally:
        fechar_janela(w)
    w, c = abrir_janela()
    try:
        assert not disabled_snap_toggles() and c.acao_snaps.isChecked() and c.acao_snaps.text() == "Snaps"
        set_disabled_snap_toggles(["midpoint"])             # a escolha de uma ou outra continua guardada
        w._inferences_changed()
    finally:
        fechar_janela(w)
    w, c = abrir_janela()
    try:
        assert disabled_snap_toggles() == {"midpoint"}
        c.acao_snaps.setChecked(False)
        c.acao_snaps.setChecked(True)
        assert disabled_snap_toggles() == {"midpoint"}
    finally:
        set_disabled_snap_toggles(())
        w._inferences_changed()
        fechar_janela(w)
