# SPDX-License-Identifier: GPL-3.0-or-later
"""Rótulo do snap: texto preto sobre placa branca, com o ponto na cor do tipo de captura."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter  # noqa: E402

from core import snap  # noqa: E402


def test_placa_branca_texto_preto_e_ponto_colorido():
    QGuiApplication.instance() or QGuiApplication([])
    from views.viewport import overlay
    classe = next(v for v in vars(overlay).values() if isinstance(v, type) and hasattr(v, "_draw_snap_tip"))
    img = QImage(300, 80, QImage.Format_ARGB32)
    img.fill(QColor(40, 40, 40))                       # geometria escura sob o cursor
    p = QPainter(img)
    vermelho = QColor.fromRgbF(*snap.COLOR_ON_EDGE, 1.0)
    classe._draw_snap_tip(p, 10, 10, "Sobre aresta", vermelho)
    p.end()
    cores = [img.pixelColor(x, y) for x in range(22, 300) for y in range(16, 50)]
    brancos = sum(c.lightness() > 215 for c in cores)
    pretos = sum(c.lightness() < 40 and c.red() < 40 for c in cores)
    vermelhos = sum(c.red() > 180 and c.green() < 110 and c.blue() < 110 for c in cores)
    assert brancos > 300, "sem a placa branca"
    assert pretos > 30, "sem o texto preto"
    assert vermelhos > 10, "sem o ponto na cor do snap"
