# SPDX-License-Identifier: GPL-3.0-or-later
"""Objetos paramétricos da biblioteca: móveis, louças, equipamentos e entorno.

Cada peça é uma receita de caixas e cilindros proporcional a largura x
profundidade x altura. Coordenadas locais: x na largura, y na profundidade
(y = 0 é a frente, +y vai para o fundo), z para cima; origem no centro da base.
"""
from __future__ import annotations

import math

from . import geometria as G

CORES = {"madeira": "#a9744f", "tecido": "#6d86a8", "branco": "#f2f2ee", "metal": "#9aa0a6", "escuro": "#3a3d41",
         "vidro": "#8fc0e6", "verde": "#4f8f46", "tronco": "#7a5a3a", "luz": "#f6e58d", "colchao": "#e8e4da"}


class _Peca:
    def __init__(self, w, d, h):
        self.w, self.d, self.h, self.partes = w, d, h, []

    def c(self, x0, y0, z0, x1, y1, z1, cor=None):
        """Caixa em metros; ``cor`` None = a cor principal do objeto."""
        if x1 - x0 > 1e-4 and y1 - y0 > 1e-4 and z1 - z0 > 1e-4:
            self.partes.append((G.caixa(x0, y0, z0, x1, y1, z1), cor))

    def cil(self, x, y, z0, z1, r, cor=None, r2=None, n=16):
        """Cilindro vertical; ``r2`` dá um raio diferente em y (elipse)."""
        base = [(x + r * math.cos(2 * math.pi * i / n), y + (r2 or r) * math.sin(2 * math.pi * i / n), z0)
                for i in range(n)]
        self.partes.append((G.extrusao(base, (0.0, 0.0, z1 - z0)), cor))

    def pes(self, altura, secao=0.05, folga=0.03, cor=None):
        x, y = self.w / 2 - folga, self.d / 2 - folga
        for sx in (-1, 1):
            for sy in (-1, 1):
                a, b = sorted((sx * x, sx * (x - secao)))
                c, d = sorted((sy * y, sy * (y - secao)))
                self.c(a, c, 0, b, d, altura, cor)


def mesa(p):
    w, d, h = p.w / 2, p.d / 2, p.h
    p.c(-w, -d, h - 0.04, w, d, h)
    p.pes(h - 0.04)


def mesa_redonda(p):
    p.cil(0, 0, p.h - 0.04, p.h, p.w / 2, r2=p.d / 2, n=32)
    p.cil(0, 0, 0.03, p.h - 0.04, 0.05, "metal")
    p.cil(0, 0, 0, 0.03, p.w * 0.25, "metal", r2=p.d * 0.25)


def cadeira(p):
    w, d, assento = p.w / 2, p.d / 2, min(0.45, p.h * 0.55)
    p.c(-w, -d, assento - 0.05, w, d, assento)
    p.pes(assento - 0.05, 0.04, 0.01)
    p.c(-w, d - 0.04, assento, w, d, p.h)


def cadeira_giratoria(p):
    assento = 0.48
    p.c(-p.w / 2, -p.d / 2, assento - 0.07, p.w / 2, p.d / 2, assento)
    p.c(-p.w * 0.4, p.d / 2 - 0.06, assento + 0.1, p.w * 0.4, p.d / 2, p.h)
    p.cil(0, 0, 0.05, assento - 0.07, 0.035, "metal")
    p.cil(0, 0, 0, 0.05, p.w * 0.45, "escuro", n=5)


def sofa(p):
    w, d, braco = p.w / 2, p.d / 2, min(0.18, p.w * 0.15)
    p.c(-w, -d, 0.08, w, d, 0.40)
    p.c(-w, d - 0.20, 0.40, w, d, p.h)
    for x0, x1 in ((-w, -w + braco), (w - braco, w)):
        p.c(x0, -d, 0.40, x1, d - 0.20, 0.62)
    lugares = max(1, round((p.w - 2 * braco) / 0.7))
    vao = (p.w - 2 * braco) / lugares
    for i in range(lugares):
        x = -w + braco + i * vao
        p.c(x + 0.01, -d + 0.02, 0.40, x + vao - 0.01, d - 0.21, 0.50, "tecido")
    p.pes(0.08, 0.06, 0.05, "escuro")


def cama(p):
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d, 0.10, w, d, 0.32, "madeira")
    p.c(-w + 0.03, -d + 0.03, 0.32, w - 0.03, d - 0.08, p.h * 0.5, "colchao")
    p.c(-w, d - 0.06, 0.10, w, d, p.h, "madeira")
    travesseiros = 2 if p.w >= 1.2 else 1
    for i in range(travesseiros):
        x = -w + 0.1 + i * (p.w - 0.2) / travesseiros
        p.c(x + 0.04, d - 0.48, p.h * 0.5, x + (p.w - 0.2) / travesseiros - 0.04, d - 0.14, p.h * 0.5 + 0.10, "branco")
    p.c(-w + 0.02, -d + 0.02, p.h * 0.5, w - 0.02, d - 0.55, p.h * 0.5 + 0.04, None)
    p.pes(0.10, 0.07, 0.03, "madeira")


def armario(p):
    """Corpo com portas frontais e puxadores."""
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d + 0.02, 0, w, d, p.h)
    portas = max(1, round(p.w / 0.5))
    vao = p.w / portas
    for i in range(portas):
        x = -w + i * vao
        p.c(x + 0.004, -d, 0.08, x + vao - 0.004, -d + 0.02, p.h - 0.004)
        px = x + vao - 0.05 if i % 2 == 0 else x + 0.03
        meio = min(1.05, p.h * 0.55)
        p.c(px, -d - 0.02, meio - 0.08, px + 0.02, -d, meio + 0.08, "metal")


def estante(p):
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d, 0, -w + 0.02, d, p.h)
    p.c(w - 0.02, -d, 0, w, d, p.h)
    prateleiras = max(2, round(p.h / 0.38) + 1)
    for i in range(prateleiras):
        z = (p.h - 0.02) * i / (prateleiras - 1)
        p.c(-w + 0.02, -d, z, w - 0.02, d, z + 0.02)


def bancada(p):
    """Gabinete com tampo de pedra e cuba."""
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d + 0.04, 0.10, w, d, p.h - 0.04)
    p.c(-w, -d + 0.09, 0, w, d, 0.10, "escuro")
    p.c(-w, -d, p.h - 0.04, w, d, p.h, "metal")
    p.c(-0.25, -d + 0.10, p.h, 0.25, d - 0.12, p.h + 0.005, "escuro")
    p.cil(0, d - 0.07, p.h, p.h + 0.28, 0.018, "metal")
    p.c(-0.012, d - 0.25, p.h + 0.26, 0.012, d - 0.07, p.h + 0.28, "metal")
    for i in range(max(1, round(p.w / 0.45))):
        x = -w + (i + 0.5) * p.w / max(1, round(p.w / 0.45))
        p.c(x - 0.07, -d + 0.02, p.h - 0.14, x + 0.07, -d + 0.04, p.h - 0.12, "metal")


def fogao(p):
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d + 0.02, 0.05, w, d, p.h)
    p.c(-w + 0.05, -d, 0.20, w - 0.05, -d + 0.02, p.h - 0.25, "escuro")
    p.c(-w + 0.05, -d - 0.02, p.h - 0.23, w - 0.05, -d + 0.02, p.h - 0.21, "metal")
    for sx in (-0.22, 0.22):
        for sy in (-0.2, 0.2):
            p.cil(sx * p.w, sy * p.d, p.h, p.h + 0.02, min(p.w, p.d) * 0.13, "escuro")
    p.pes(0.05, 0.04, 0.03, "escuro")


def geladeira(p):
    w, d, corte = p.w / 2, p.d / 2, p.h * 0.65
    p.c(-w, -d + 0.05, 0, w, d, p.h)
    for z0, z1 in ((0.03, corte - 0.01), (corte + 0.01, p.h - 0.01)):
        p.c(-w, -d, z0, w, -d + 0.05, z1)
        p.c(w - 0.08, -d - 0.035, z0 + 0.1, w - 0.05, -d, min(z1 - 0.05, z0 + 0.6), "metal")


def maquina(p):
    """Máquina de lavar de abertura frontal."""
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d + 0.02, 0, w, d, p.h)
    p.c(-w, -d, p.h - 0.14, w, -d + 0.02, p.h, "metal")
    r = min(p.w, p.h) * 0.30
    aro = [(r * math.cos(2 * math.pi * i / 24), -d + 0.02, p.h * 0.45 + r * math.sin(2 * math.pi * i / 24))
           for i in range(24)]
    p.partes.append((G.extrusao(aro, (0.0, -0.035, 0.0)), "escuro"))


def vaso(p):
    w, d, h = p.w / 2, p.d / 2, p.h
    p.c(-w, d - 0.20, 0.38, w, d, h)                                   # caixa acoplada
    p.cil(0, -d * 0.25, 0.02, 0.36, w * 0.55, r2=d * 0.45)              # base
    p.cil(0, -d * 0.2, 0.36, 0.42, w * 0.95, r2=d * 0.78, n=24)         # bacia
    p.c(-w * 0.5, -d * 0.2, 0, w * 0.5, d, 0.38)
    p.cil(0, -d * 0.25, 0.42, 0.44, w * 0.85, "branco", r2=d * 0.68, n=24)


def lavatorio(p):
    w, d, h = p.w / 2, p.d / 2, p.h
    p.c(-w, -d, h - 0.15, w, d, h)
    p.cil(0, -0.03, h, h + 0.004, w * 0.7, "vidro", r2=d * 0.6, n=24)
    p.cil(0, d - 0.08, 0, h - 0.15, 0.08)
    p.cil(0, d - 0.05, h, h + 0.12, 0.015, "metal")
    p.c(-0.01, d - 0.17, h + 0.10, 0.01, d - 0.05, h + 0.12, "metal")


def banheira(p):
    w, d, h, b = p.w / 2, p.d / 2, p.h, 0.08
    p.c(-w, -d, 0, w, d, 0.12)
    p.c(-w, -d, 0.12, -w + b, d, h)
    p.c(w - b, -d, 0.12, w, d, h)
    p.c(-w + b, -d, 0.12, w - b, -d + b, h)
    p.c(-w + b, d - b, 0.12, w - b, d, h)
    p.c(-w + b, -d + b, 0.12, w - b, d - b, 0.14, "vidro")


def box_chuveiro(p):
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d, 0, w, d, 0.05, "branco")
    p.c(-w, -d, 0.05, w, -d + 0.01, p.h, "vidro")
    p.c(w - 0.01, -d + 0.01, 0.05, w, d, p.h, "vidro")
    for x, y in ((-w, -d), (w - 0.03, -d), (w - 0.03, d - 0.03)):
        p.c(x, y, 0.05, x + 0.03, y + 0.03, p.h + 0.02, "metal")
    p.c(-0.015, d - 0.25, p.h + 0.05, 0.015, d, p.h + 0.08, "metal")
    p.cil(0, d - 0.25, p.h, p.h + 0.05, 0.10, "metal")


def tanque(p):
    w, d, h = p.w / 2, p.d / 2, p.h
    p.c(-w, -d, h - 0.35, w, d, h - 0.32)
    p.c(-w, -d, h - 0.32, -w + 0.04, d, h)
    p.c(w - 0.04, -d, h - 0.32, w, d, h)
    p.c(-w + 0.04, -d, h - 0.32, w - 0.04, -d + 0.04, h)
    p.c(-w + 0.04, d - 0.04, h - 0.32, w - 0.04, d, h)
    p.cil(0, d - 0.10, 0, h - 0.35, 0.09)


def balcao(p):
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d + 0.15, 0, w, d, p.h - 0.04)
    p.c(-w - 0.02, -d, p.h - 0.04, w + 0.02, d, p.h, "escuro")


def mesa_escritorio(p):
    w, d, h = p.w / 2, p.d / 2, p.h
    p.c(-w, -d, h - 0.03, w, d, h)
    p.c(-w + 0.03, -d + 0.05, 0, -w + 0.07, d - 0.05, h - 0.03, "metal")
    p.c(w - 0.45, -d + 0.05, 0.08, w - 0.03, d - 0.05, h - 0.03)
    for z in (0.25, 0.45):
        p.c(w - 0.31, -d + 0.03, z, w - 0.17, -d + 0.05, z + 0.02, "metal")
    p.c(-w + 0.07, d - 0.07, h * 0.45, w - 0.45, d - 0.05, h - 0.03)


def carro(p):
    w, d, h = p.w / 2, p.d / 2, p.h              # largura x comprimento
    p.c(-w, -d, 0.30, w, d, h * 0.58)
    p.c(-w * 0.92, -d * 0.35, h * 0.58, w * 0.92, d * 0.5, h * 0.92, "vidro")
    p.c(-w * 0.92, -d * 0.30, h * 0.92, w * 0.92, d * 0.45, h)
    r = min(0.34, h * 0.23)
    for y in (-d * 0.62, d * 0.62):
        for x0, x1 in ((-w - 0.02, -w + 0.18), (w - 0.18, w + 0.02)):
            roda = [(x0, y + r * math.cos(2 * math.pi * i / 16), r + r * math.sin(2 * math.pi * i / 16))
                    for i in range(16)]
            p.partes.append((G.extrusao(roda, (x1 - x0, 0.0, 0.0)), "escuro"))


def arvore(p):
    r = p.w / 2
    p.cil(0, 0, 0, p.h * 0.45, max(0.05, r * 0.10), "tronco", n=10)
    for z0, z1, k in ((0.35, 0.50, 0.65), (0.50, 0.72, 1.0), (0.72, 0.88, 0.75), (0.88, 1.0, 0.40)):
        p.cil(0, 0, p.h * z0, p.h * z1, r * k, "verde", r2=p.d / 2 * k, n=12)


def arbusto(p):
    for z0, z1, k in ((0.0, 0.35, 0.8), (0.35, 0.75, 1.0), (0.75, 1.0, 0.6)):
        p.cil(0, 0, p.h * z0, p.h * z1, p.w / 2 * k, "verde", r2=p.d / 2 * k, n=12)


def luminaria_piso(p):
    p.cil(0, 0, 0, 0.03, p.w * 0.35, "escuro")
    p.cil(0, 0, 0.03, p.h - 0.30, 0.015, "metal")
    p.cil(0, 0, p.h - 0.30, p.h, p.w / 2, "luz")


def ar_condicionado(p):
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d, 0, w, d, p.h, "branco")
    p.c(-w + 0.04, -d - 0.005, 0.03, w - 0.04, -d, 0.08, "escuro")


def condensadora(p):
    w, d = p.w / 2, p.d / 2
    p.c(-w, -d, 0.05, w, d, p.h)
    r = min(p.w * 0.55, p.h) * 0.40
    aro = [(-p.w * 0.12 + r * math.cos(2 * math.pi * i / 24), -d,
            (p.h + 0.05) / 2 + r * math.sin(2 * math.pi * i / 24)) for i in range(24)]
    p.partes.append((G.extrusao(aro, (0.0, -0.02, 0.0)), "escuro"))
    p.pes(0.05, 0.06, 0.04, "escuro")


def caixa_dagua(p):
    p.cil(0, 0, 0, p.h * 0.9, p.w / 2, r2=p.d / 2, n=32)
    p.cil(0, 0, p.h * 0.9, p.h, p.w / 2 * 1.04, "escuro", r2=p.d / 2 * 1.04, n=32)


def volume(p):
    p.c(-p.w / 2, -p.d / 2, 0, p.w / 2, p.d / 2, p.h)


#: peça -> (receita, categoria, classe IFC, cor principal, [(nome, largura, profundidade, altura[, elevação])])
PECAS = {
    "mesa": (mesa, "Móveis - sala", "IfcFurniture", "madeira",
             [("Mesa 4 lugares", 1.20, 0.80, 0.76), ("Mesa 6 lugares", 1.60, 0.90, 0.76),
              ("Mesa 8 lugares", 2.20, 1.00, 0.76), ("Mesa de centro", 0.90, 0.60, 0.42),
              ("Aparador", 1.40, 0.40, 0.80)]),
    "mesa redonda": (mesa_redonda, "Móveis - sala", "IfcFurniture", "madeira",
                     [("Mesa redonda Ø90", 0.90, 0.90, 0.76), ("Mesa redonda Ø120", 1.20, 1.20, 0.76)]),
    "cadeira": (cadeira, "Móveis - sala", "IfcFurniture", "madeira",
                [("Cadeira", 0.45, 0.50, 0.90), ("Banqueta", 0.38, 0.38, 0.75)]),
    "sofá": (sofa, "Móveis - sala", "IfcFurniture", "tecido",
             [("Poltrona", 0.90, 0.85, 0.85), ("Sofá 2 lugares", 1.60, 0.90, 0.85),
              ("Sofá 3 lugares", 2.20, 0.90, 0.85)]),
    "estante": (estante, "Móveis - sala", "IfcFurniture", "madeira",
                [("Estante 80", 0.80, 0.35, 1.80), ("Estante 120", 1.20, 0.35, 2.10)]),
    "cama": (cama, "Móveis - quarto", "IfcFurniture", "tecido",
             [("Cama de solteiro", 0.90, 1.95, 1.00), ("Cama de casal", 1.40, 1.95, 1.00),
              ("Cama queen", 1.60, 2.05, 1.05), ("Cama king", 1.95, 2.05, 1.10)]),
    "armário": (armario, "Móveis - quarto", "IfcFurniture", "madeira",
                [("Criado-mudo", 0.45, 0.40, 0.55), ("Cômoda", 1.20, 0.45, 0.85),
                 ("Guarda-roupa 1,50", 1.50, 0.60, 2.40), ("Guarda-roupa 2,50", 2.50, 0.60, 2.40),
                 ("Armário aéreo de cozinha", 1.20, 0.35, 0.70, 1.50)]),
    "bancada": (bancada, "Cozinha e serviço", "IfcFurniture", "branco",
                [("Pia de cozinha 1,20", 1.20, 0.60, 0.90), ("Pia de cozinha 1,80", 1.80, 0.60, 0.90)]),
    "fogão": (fogao, "Cozinha e serviço", "IfcElectricAppliance", "metal",
              [("Fogão 4 bocas", 0.55, 0.60, 0.90), ("Fogão 6 bocas", 0.76, 0.65, 0.90)]),
    "geladeira": (geladeira, "Cozinha e serviço", "IfcElectricAppliance", "branco",
                  [("Geladeira", 0.70, 0.70, 1.75), ("Geladeira grande", 0.90, 0.75, 1.80)]),
    "máquina de lavar": (maquina, "Cozinha e serviço", "IfcElectricAppliance", "branco",
                         [("Máquina de lavar", 0.60, 0.60, 0.85)]),
    "tanque": (tanque, "Cozinha e serviço", "IfcSanitaryTerminal", "branco",
               [("Tanque", 0.55, 0.45, 0.90)]),
    "vaso sanitário": (vaso, "Louças e banho", "IfcSanitaryTerminal", "branco",
                       [("Vaso com caixa acoplada", 0.38, 0.68, 0.78)]),
    "lavatório": (lavatorio, "Louças e banho", "IfcSanitaryTerminal", "branco",
                  [("Lavatório com coluna", 0.50, 0.40, 0.85), ("Lavatório grande", 0.70, 0.50, 0.85)]),
    "banheira": (banheira, "Louças e banho", "IfcSanitaryTerminal", "branco",
                 [("Banheira 1,50", 1.50, 0.70, 0.55), ("Banheira 1,70", 1.70, 0.75, 0.55)]),
    "box de chuveiro": (box_chuveiro, "Louças e banho", "IfcSanitaryTerminal", "vidro",
                        [("Box 90 x 90", 0.90, 0.90, 1.90), ("Box 120 x 90", 1.20, 0.90, 1.90)]),
    "mesa de escritório": (mesa_escritorio, "Escritório e comércio", "IfcFurniture", "madeira",
                           [("Mesa de escritório 1,20", 1.20, 0.60, 0.75), ("Mesa de escritório 1,60", 1.60, 0.70, 0.75)]),
    "cadeira giratória": (cadeira_giratoria, "Escritório e comércio", "IfcFurniture", "escuro",
                          [("Cadeira giratória", 0.55, 0.55, 1.05)]),
    "balcão": (balcao, "Escritório e comércio", "IfcFurniture", "madeira",
               [("Balcão de atendimento", 1.80, 0.70, 1.10)]),
    "luminária de piso": (luminaria_piso, "Instalações e equipamentos", "IfcLightFixture", "luz",
                          [("Luminária de piso", 0.40, 0.40, 1.60)]),
    "ar-condicionado": (ar_condicionado, "Instalações e equipamentos", "IfcUnitaryEquipment", "branco",
                        [("Split - evaporadora", 0.85, 0.22, 0.30, 2.20)]),
    "condensadora": (condensadora, "Instalações e equipamentos", "IfcUnitaryEquipment", "branco",
                     [("Split - condensadora", 0.80, 0.30, 0.55)]),
    "caixa d'água": (caixa_dagua, "Instalações e equipamentos", "IfcTank", "vidro",
                     [("Caixa d'água 500 L", 1.00, 1.00, 0.75), ("Caixa d'água 1000 L", 1.30, 1.30, 0.95)]),
    "carro": (carro, "Entorno", "IfcBuildingElementProxy", "metal",
              [("Carro de passeio", 1.80, 4.40, 1.45), ("Utilitário", 1.95, 5.20, 1.85)]),
    "árvore": (arvore, "Entorno", "IfcGeographicElement", "verde",
               [("Árvore pequena", 2.00, 2.00, 3.50), ("Árvore grande", 4.00, 4.00, 7.00)]),
    "arbusto": (arbusto, "Entorno", "IfcGeographicElement", "verde", [("Arbusto", 0.80, 0.80, 0.70)]),
    "volume": (volume, "Entorno", "IfcBuildingElementProxy", "colchao", [("Volume livre", 1.00, 1.00, 1.00)]),
}


def montar(d):
    """[(faces, nome da cor ou None = principal)] já girado e posicionado."""
    receita = PECAS.get(d["peca"], PECAS["volume"])[0]
    w, prof, h = d["largura"], d["profundidade"], d["altura"]
    G._positivo(largura=w, profundidade=prof, altura=h)
    p = _Peca(w, prof, h)
    receita(p)
    c, s = math.cos(math.radians(d["angulo"])), math.sin(math.radians(d["angulo"]))
    x0, y0 = d["ponto"]
    z0 = d["z"] + d["elevacao"]
    return [([[(x0 + x * c - y * s, y0 + x * s + y * c, z0 + z) for x, y, z in f] for f in faces], cor)
            for faces, cor in p.partes]
