# SPDX-License-Identifier: GPL-3.0-or-later
"""Ícones próprios, desenhados em código (grade de 24 x 24)."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap

TINTA, REALCE = QColor("#2b2f33"), QColor("#2f6fb3")

# L = linha/polilinha, R = retângulo preenchido, B = contorno, E = elipse
FORMAS = {
    "selecionar": [("L", 6, 3, 6, 19, 10, 15, 13, 21, 16, 20, 13, 14, 18, 14, 6, 3)],
    "parede": [("R", 3, 9, 18, 6), ("L", 9, 9, 9, 15), ("L", 15, 9, 15, 15)],
    "porta": [("L", 3, 20, 7, 20), ("L", 17, 20, 21, 20), ("L", 7, 20, 7, 8), ("L", 7, 8, 12, 9, 15, 12, 17, 20)],
    "janela": [("B", 4, 6, 16, 12), ("L", 12, 6, 12, 18), ("L", 4, 12, 20, 12)],
    "pilar": [("R", 8, 4, 8, 16), ("L", 4, 20, 20, 20)],
    "viga": [("L", 4, 6, 20, 6), ("L", 12, 6, 12, 18), ("L", 4, 18, 20, 18)],
    "laje": [("L", 3, 12, 9, 7, 21, 7, 15, 12, 3, 12), ("L", 3, 12, 3, 16, 15, 16, 21, 11, 21, 7),
             ("L", 15, 12, 15, 16)],
    "telhado": [("L", 2, 13, 12, 4, 22, 13), ("L", 5, 11, 5, 20, 19, 20, 19, 11)],
    "escada": [("L", 3, 20, 8, 20, 8, 15, 13, 15, 13, 10, 18, 10, 18, 5, 21, 5)],
    "objeto": [("B", 4, 9, 16, 5), ("L", 6, 14, 6, 21), ("L", 18, 14, 18, 21), ("L", 5, 9, 5, 4, 8, 4, 8, 9)],
    "guarda": [("L", 3, 8, 21, 8), ("L", 5, 8, 5, 20), ("L", 12, 8, 12, 20), ("L", 19, 8, 19, 20),
               ("L", 3, 17, 21, 17)],
    "moldura": [("L", 5, 3, 5, 20, 21, 20), ("L", 5, 12, 9, 12, 11, 15, 11, 20)],
    "cortina": [("B", 3, 4, 18, 16), ("L", 9, 4, 9, 20), ("L", 15, 4, 15, 20), ("L", 3, 12, 21, 12)],
    "janela_canto": [("L", 3, 7, 12, 4, 21, 7), ("L", 3, 7, 3, 17, 12, 21, 21, 17, 21, 7), ("L", 12, 4, 12, 21)],
    "membrana": [("L", 3, 17, 7, 9, 12, 6, 17, 9, 21, 17), ("L", 3, 17, 21, 17)],
    "malha": [("L", 3, 15, 8, 8, 14, 12, 21, 6), ("L", 3, 15, 10, 19, 14, 12), ("L", 8, 8, 10, 19, 21, 6),
              ("L", 10, 19, 21, 14, 21, 6)],
    "morph": [("L", 12, 3, 21, 9, 18, 20, 6, 20, 3, 9, 12, 3), ("L", 12, 3, 12, 14, 21, 9),
              ("L", 12, 14, 3, 9), ("L", 12, 14, 6, 20)],
    "massa": [("B", 4, 9, 11, 11), ("L", 4, 9, 9, 4, 20, 4, 15, 9), ("L", 15, 9, 15, 20, 20, 15, 20, 4)],
    "subregiao": [("L", 3, 16, 8, 8, 14, 12, 21, 6), ("L", 7, 18, 12, 13, 17, 16, 20, 11, 17, 8, 11, 10, 7, 18)],
    "divisa": [("L", 4, 18, 6, 5, 17, 4, 20, 14, 4, 18), ("L", 8, 15, 9, 8, 15, 7, 17, 13, 8, 15)],
    "estacionamento": [("L", 3, 20, 3, 6, 21, 6), ("L", 9, 20, 9, 6), ("L", 15, 20, 15, 6), ("L", 21, 20, 21, 6),
                       ("L", 3, 20, 21, 20)],
    "matriz": [("B", 3, 8, 5, 5), ("B", 10, 8, 5, 5), ("B", 17, 8, 5, 5)],
    "espelhar": [("L", 12, 3, 12, 21), ("L", 3, 18, 3, 8, 9, 13, 3, 18), ("L", 21, 18, 21, 8, 15, 13, 21, 18)],
    "alinhar": [("L", 4, 3, 4, 21), ("B", 6, 6, 12, 4), ("B", 6, 14, 7, 4)],
    "aparar": [("L", 4, 18, 18, 18), ("L", 18, 18, 18, 4), ("L", 14, 22, 22, 14)],
    "dividir": [("L", 3, 12, 10, 12), ("L", 14, 12, 21, 12), ("L", 12, 4, 12, 20)],
    "trelica": [("L", 3, 18, 21, 18), ("L", 3, 18, 12, 6, 21, 18), ("L", 7, 18, 7, 12), ("L", 12, 18, 12, 6), ("L", 17, 18, 17, 12), ("L", 7, 12, 12, 18), ("L", 17, 12, 12, 18)],
    "ambiente": [("B", 4, 4, 16, 16), ("L", 8, 12, 16, 12), ("L", 12, 8, 12, 16)],
    "uniao": [("B", 3, 6, 11, 11), ("B", 10, 8, 11, 11)],
    "subtracao": [("B", 3, 6, 11, 11), ("L", 10, 12, 21, 12), ("L", 10, 16, 21, 16)],
    "intersecao": [("B", 3, 6, 11, 11), ("B", 10, 8, 11, 11), ("R", 10, 8, 4, 9)],
    "recorte": [("B", 4, 8, 16, 10), ("L", 3, 21, 21, 3)],
    "divisao": [("B", 4, 6, 16, 12), ("L", 12, 3, 12, 21)],
    "casca": [("B", 4, 4, 16, 16), ("B", 8, 8, 8, 8)],
    "novo": [("L", 6, 3, 15, 3, 19, 7, 19, 21, 6, 21, 6, 3)],
    "abrir": [("L", 3, 19, 3, 6, 9, 6, 11, 8, 20, 8, 20, 19, 3, 19)],
    "salvar": [("B", 4, 4, 16, 16), ("R", 8, 4, 8, 6), ("B", 7, 13, 10, 7)],
    "desfazer": [("L", 9, 5, 4, 10, 9, 15), ("L", 4, 10, 16, 10, 20, 13, 20, 19)],
    "refazer": [("L", 15, 5, 20, 10, 15, 15), ("L", 20, 10, 8, 10, 4, 13, 4, 19)],
    "planta": [("B", 3, 3, 18, 18), ("L", 3, 12, 11, 12), ("L", 11, 3, 11, 21)],
    "tres_d": [("L", 12, 3, 21, 8, 21, 17, 12, 22, 3, 17, 3, 8, 12, 3), ("L", 3, 8, 12, 13, 21, 8),
               ("L", 12, 13, 12, 22)],
    "enquadrar": [("L", 3, 8, 3, 3, 8, 3), ("L", 16, 3, 21, 3, 21, 8), ("L", 21, 16, 21, 21, 16, 21),
                  ("L", 8, 21, 3, 21, 3, 16), ("B", 8, 8, 8, 8)],
    "cota": [("L", 4, 8, 4, 18), ("L", 20, 8, 20, 18), ("L", 4, 12, 20, 12), ("L", 4, 15, 7, 9),
             ("L", 17, 15, 20, 9)],
    "texto": [("L", 5, 5, 19, 5), ("L", 12, 5, 12, 20)],
    "corte": [("L", 3, 12, 21, 12), ("L", 5, 12, 5, 6), ("L", 19, 12, 19, 6), ("L", 3, 8, 5, 5, 7, 8)],
    "linha": [("L", 5, 19, 19, 5), ("E", 3, 17, 4, 4), ("E", 17, 3, 4, 4)],
    "retangulo": [("B", 4, 7, 16, 11)],
    "circulo": [("E", 4, 4, 16, 16)],
    "puxar": [("B", 5, 13, 14, 7), ("L", 12, 13, 12, 3), ("L", 8, 7, 12, 3, 16, 7)],
    "mover": [("L", 12, 3, 12, 21), ("L", 3, 12, 21, 12), ("L", 9, 6, 12, 3, 15, 6),
              ("L", 9, 18, 12, 21, 15, 18)],
    "girar": [("E", 5, 5, 14, 14), ("L", 16, 3, 19, 8, 14, 9)],
    "medir": [("B", 3, 9, 18, 7), ("L", 7, 9, 7, 12), ("L", 11, 9, 11, 13), ("L", 15, 9, 15, 12)],
    "pranchas": [("B", 3, 5, 18, 14), ("B", 13, 14, 8, 5)],
    "apagar": [("L", 5, 5, 19, 19), ("L", 19, 5, 5, 19)],
}


def icone(nome: str, tamanho: int = 48) -> QIcon:
    pm = QPixmap(tamanho, tamanho)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(tamanho / 24, tamanho / 24)
    p.setPen(QPen(TINTA, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for forma, *n in FORMAS.get(nome, FORMAS["retangulo"]):
        if forma == "L":
            p.drawPolyline([QPointF(n[i], n[i + 1]) for i in range(0, len(n), 2)])
        elif forma == "R":
            p.fillRect(QRectF(*n), REALCE)
            p.drawRect(QRectF(*n))
        elif forma == "B":
            p.drawRect(QRectF(*n))
        else:
            p.drawEllipse(QRectF(*n))
    p.end()
    return QIcon(pm)


def imagem_programa(tamanho: int = 256) -> QPixmap:
    pm = QPixmap(tamanho, tamanho)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(REALCE)
    p.drawRoundedRect(0, 0, tamanho, tamanho, tamanho * .18, tamanho * .18)
    p.setPen(QColor("white"))
    f = QFont("Segoe UI")
    f.setPixelSize(int(tamanho * .55))
    f.setBold(True)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "AB")
    p.end()
    return pm
