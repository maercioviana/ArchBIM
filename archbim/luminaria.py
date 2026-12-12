# SPDX-License-Identifier: GPL-3.0-or-later
"""Luminária: aparelho, lâmpada e símbolo de planta; pode acender como luz na renderização.

Coordenadas locais: origem no ponto de fixação (teto, parede ou piso), x na largura, y para o fundo
(a parede, na arandela) e z para cima. O que pende do teto fica em z negativo.
"""
from __future__ import annotations

import math

from PySide6.QtGui import QMatrix4x4, QVector3D

from . import geometria as G
from .objetos import CORES, _Peca

CORES_LUZ = {**CORES, "luz": "#ffefb0", "apagada": "#d9d9d4"}
#: modelo -> (onde fixa, medidas, lâmpada)
MODELOS = {
    "plafon": ("teto", dict(largura=0.40, profundidade=0.40, altura=0.08, haste=0.0), (24, 2000, 3000, 120)),
    "pendente": ("teto", dict(largura=0.40, profundidade=0.40, altura=0.25, haste=0.60), (12, 1100, 3000, 120)),
    "spot embutido": ("teto", dict(largura=0.10, profundidade=0.10, altura=0.06, haste=0.0), (7, 600, 3000, 36)),
    "spot de sobrepor": ("teto", dict(largura=0.09, profundidade=0.09, altura=0.12, haste=0.0), (9, 800, 3000, 36)),
    "painel": ("teto", dict(largura=0.60, profundidade=0.60, altura=0.03, haste=0.0), (40, 4000, 4000, 120)),
    "trilho com spots": ("teto", dict(largura=1.50, profundidade=0.08, altura=0.20, haste=0.0), (21, 1800, 3000, 36)),
    "perfil linear": ("teto", dict(largura=1.50, profundidade=0.05, altura=0.06, haste=0.0), (30, 2700, 4000, 120)),
    "lustre": ("teto", dict(largura=0.80, profundidade=0.80, altura=0.45, haste=0.50), (40, 3600, 2700, 180)),
    "ventilador com luz": ("teto", dict(largura=1.20, profundidade=1.20, altura=0.20, haste=0.20), (24, 2000, 4000, 120)),
    "arandela": ("parede", dict(largura=0.12, profundidade=0.12, altura=0.25, haste=0.0), (10, 800, 3000, 120)),
    "refletor de parede": ("parede", dict(largura=0.25, profundidade=0.12, altura=0.20, haste=0.0), (50, 5000, 5000, 90)),
    "balizador": ("parede", dict(largura=0.12, profundidade=0.03, altura=0.08, haste=0.0), (3, 150, 3000, 90)),
    "luminária de piso": ("piso", dict(largura=0.40, profundidade=0.40, altura=1.60, haste=0.0), (12, 1100, 3000, 150)),
    "abajur": ("piso", dict(largura=0.30, profundidade=0.30, altura=0.50, haste=0.0), (9, 800, 2700, 150)),
    "poste": ("piso", dict(largura=0.35, profundidade=0.35, altura=3.00, haste=0.0), (50, 5500, 4000, 150)),
    "embutido de solo": ("piso", dict(largura=0.15, profundidade=0.15, altura=0.10, haste=0.0), (9, 700, 3000, 30)),
}
#: altura de montagem de quem não vai ao forro
ALTURAS = {"arandela": 1.80, "refletor de parede": 2.50, "balizador": 0.30, "abajur": 0.75}
FACHO = {"spot embutido", "spot de sobrepor", "trilho com spots", "refletor de parede", "embutido de solo"}
_LAMPADA = ("potencia", "fluxo", "temperatura_cor", "facho")

TIPO = ("Luminária", "IfcLightFixture", (0.95, 0.95, 0.93), {
    "modelo_luminaria": "pendente", **MODELOS["pendente"][1], "angulo": 0.0, "no_forro": True, "elevacao": 0.0,
    **dict(zip(_LAMPADA, MODELOS["pendente"][2])), "ligada": True, "circuito": ""})
ESCOLHAS = {"modelo_luminaria": tuple(MODELOS)}


def onde_fixa(d):
    return MODELOS[d["modelo_luminaria"]][0]


def medidas(modelo):
    """As medidas, a altura de montagem e a lâmpada que o modelo traz."""
    _onde, dims, lampada = MODELOS[modelo]
    return {**dims, "elevacao": ALTURAS.get(modelo, 0.0), **dict(zip(_LAMPADA, lampada))}


def preparar(d, pedidos, teto):
    """O modelo traz medidas e lâmpada; a altura vem do forro, do modelo ou do que foi pedido.

    ``teto`` = altura do forro acima do piso do pavimento.
    """
    if d["modelo_luminaria"] not in MODELOS:
        raise ValueError(f"não há o modelo de luminária «{d['modelo_luminaria']}»")
    if "modelo_luminaria" in pedidos:
        d.update({k: v for k, v in medidas(d["modelo_luminaria"]).items() if k not in pedidos})
    G._positivo(largura=d["largura"], profundidade=d["profundidade"], altura=d["altura"])
    if min(d["potencia"], d["fluxo"], d["haste"]) < 0:
        raise ValueError("luminária: potência, fluxo e haste não podem ser negativos")
    if onde_fixa(d) == "teto" and d["no_forro"]:
        d["elevacao"] = teto


def _tronco(p, x, y, z0, r0, z1, r1, cor=None, n=24):
    """Cone truncado fechado, de z0 (embaixo) a z1."""
    a, b = ([(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n), z) for i in range(n)]
            for r, z in ((r0, z0), (r1, z1)))
    p.partes.append(([a[::-1], b] + [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for i in range(n)], cor))


def _partes(d):
    p = _Peca(d["largura"], d["profundidade"], d["altura"])
    w, prof, h, haste, m = p.w / 2, p.d / 2, p.h, d["haste"], d["modelo_luminaria"]
    if haste > 0 and m in ("pendente", "lustre", "ventilador com luz"):
        p.cil(0, 0, -0.03, 0, min(0.06, w), "metal")
        p.cil(0, 0, -haste, -0.03, 0.006 if m == "pendente" else 0.015, "escuro", n=8)
    if m == "plafon":
        p.cil(0, 0, -h * 0.35, 0, w, None, r2=prof, n=32)
        p.cil(0, 0, -h, -h * 0.35, w * 0.94, "luz", r2=prof * 0.94, n=32)
    elif m == "pendente":
        _tronco(p, 0, 0, -haste - h, w, -haste, w * 0.25)
        p.cil(0, 0, -haste - h - 0.004, -haste - h, w * 0.9, "luz", n=24)
    elif m == "spot embutido":                      # o corpo entra no forro; só o aro aparece
        p.cil(0, 0, -0.008, 0, w, None, n=24)
        p.cil(0, 0, -0.012, -0.008, w * 0.75, "luz", n=24)
        p.cil(0, 0, 0, h, w * 0.8, "metal", n=24)
    elif m == "spot de sobrepor":
        p.cil(0, 0, -h, 0, w, None, n=24)
        p.cil(0, 0, -h - 0.004, -h, w * 0.8, "luz", n=24)
    elif m == "painel":
        p.c(-w, -prof, -h, w, prof, 0)
        p.c(-w + 0.015, -prof + 0.015, -h - 0.004, w - 0.015, prof - 0.015, -h, "luz")
    elif m == "perfil linear":
        p.c(-w, -prof, -h, w, prof, 0, "metal")
        p.c(-w + 0.005, -prof + 0.005, -h - 0.004, w - 0.005, prof - 0.005, -h, "luz")
    elif m == "trilho com spots":
        p.c(-w, -0.0175, -0.03, w, 0.0175, 0, "escuro")
        for x in _spots(d):
            p.cil(x, 0, -h, -0.03, prof, None, n=16)
            p.cil(x, 0, -h - 0.004, -h, prof * 0.8, "luz", n=16)
    elif m == "lustre":
        p.cil(0, 0, -haste - h * 0.6, -haste, 0.04, "metal")
        for i in range(6):
            x, y = w * 0.85 * math.cos(math.pi * i / 3), prof * 0.85 * math.sin(math.pi * i / 3)
            p.partes.append((_braco(x, y, -haste - h * 0.55), "metal"))
            _tronco(p, x, y, -haste - h * 0.5, w * 0.08, -haste - h * 0.15, w * 0.15, "luz", 12)
    elif m == "ventilador com luz":
        p.cil(0, 0, -haste - h * 0.5, -haste, 0.10)
        p.cil(0, 0, -haste - h, -haste - h * 0.5, 0.12, "luz")
        for i in range(4):
            p.partes.append((_braco(w * math.cos(math.pi * i / 2 + 0.4), w * math.sin(math.pi * i / 2 + 0.4),
                                    -haste - h * 0.3, 0.14, 0.012), "madeira"))
    elif m == "arandela":                           # y = 0 é a parede
        p.c(-w * 0.6, -0.02, -h / 2, w * 0.6, 0, h / 2, "metal")
        _tronco(p, 0, -0.02 - min(w, prof), -h / 2, min(w, prof) * 0.7, h / 2, min(w, prof), "luz")
    elif m in ("refletor de parede", "balizador"):
        p.c(-w, -p.d, -h / 2, w, 0, h / 2)
        p.c(-w * 0.85, -p.d - 0.004, -h * 0.42, w * 0.85, -p.d, h * 0.42, "luz")
    elif m in ("luminária de piso", "abajur"):
        cupula = min(0.30, h * 0.5)
        p.cil(0, 0, 0, 0.03, w * 0.6, "escuro")
        p.cil(0, 0, 0.03, h - cupula, 0.012, "metal", n=12)
        _tronco(p, 0, 0, h - cupula, w, h, w * 0.65, "luz")
    elif m == "poste":
        p.cil(0, 0, 0, 0.05, w * 0.7, "escuro")
        p.cil(0, 0, 0.05, h - 0.30, 0.04, "escuro")
        _tronco(p, 0, 0, h - 0.30, w * 0.6, h - 0.04, w, "luz")
        p.cil(0, 0, h - 0.04, h, w, "escuro")
    else:                                           # embutido de solo
        p.cil(0, 0, -h, 0, w * 0.85, "metal")
        p.cil(0, 0, 0, 0.006, w, None)
        p.cil(0, 0, 0.006, 0.010, w * 0.75, "luz")
    return p.partes


def _spots(d):
    """Posição de cada spot do trilho: um a cada 50 cm."""
    n = max(2, round(d["largura"] / 0.5))
    return [-d["largura"] / 2 + d["largura"] * (i + 0.5) / n for i in range(n)]


def _braco(x, y, z, largura=0.02, altura=0.02):
    """Barra do centro até (x, y), na cota z."""
    r = math.hypot(x, y)
    nx, ny = -y / r * largura / 2, x / r * largura / 2
    return G.extrusao([(nx, ny, z), (-nx, -ny, z), (x - nx, y - ny, z), (x + nx, y + ny, z)], (0.0, 0.0, altura))


def _mundo(d):
    c, s = math.cos(math.radians(d["angulo"])), math.sin(math.radians(d["angulo"]))
    x0, y0 = d["ponto"]
    z0 = d["z"] + d["elevacao"]
    return lambda q: (x0 + q[0] * c - q[1] * s, y0 + q[0] * s + q[1] * c, z0 + q[2])


def pecas(d):
    mundo = _mundo(d)
    return [([[mundo(q) for q in f] for f in faces], "apagada" if cor == "luz" and not d["ligada"] else cor)
            for faces, cor in _partes(d)]


# ---- símbolo na planta -------------------------------------------------------
def simbolo(d):
    """[linha de pontos (x, y)] do símbolo, em coordenadas locais."""
    w, prof, m = d["largura"] / 2, d["profundidade"] / 2, d["modelo_luminaria"]

    def arco(rx, ry, de=0.0, ate=360.0, cx=0.0, cy=0.0):
        return [(cx + rx * math.cos(math.radians(de + (ate - de) * i / 32)),
                 cy + ry * math.sin(math.radians(de + (ate - de) * i / 32))) for i in range(33)]

    caixa = [(-w, -prof), (w, -prof), (w, prof), (-w, prof), (-w, -prof)]
    if onde_fixa(d) == "parede":
        r = max(w, 0.10)
        return [arco(r, r, 180, 360), [(-r, 0), (r, 0)], [(0, 0), (0, -r)]]
    if m == "painel":
        return [caixa, [(-w, -prof), (w, prof)], [(w, -prof), (-w, prof)]]
    if m == "perfil linear":
        return [caixa, [(-w, 0), (w, 0)]]
    if m == "trilho com spots":
        return [[(-w, 0), (w, 0)]] + [arco(0.06, 0.06, cx=x) for x in _spots(d)]
    if m.startswith("spot") or m == "embutido de solo":
        r = max(w, 0.08)
        return [arco(r, r), arco(r * 0.35, r * 0.35)]
    if m == "ventilador com luz":
        return [arco(0.15, 0.15), arco(w, w)] + [[(0.15 * math.cos(a), 0.15 * math.sin(a)), (w * math.cos(a), w * math.sin(a))]
                                                 for a in (0.4, 0.4 + math.pi / 2, 0.4 + math.pi, 0.4 + 1.5 * math.pi)]
    k = math.sqrt(0.5)
    return [arco(w, prof), [(-w * k, -prof * k), (w * k, prof * k)], [(w * k, -prof * k), (-w * k, prof * k)]]


def simbolo_no_mundo(g, d):
    mundo, m = _mundo(d), g.xform if g.xform is not None else QMatrix4x4()
    return [[m.map(QVector3D(*mundo((x, y, 0.0)))) for x, y in linha] for linha in simbolo(d)]


# ---- luz na renderização -----------------------------------------------------
NOME_DA_LUZ = "ArchBIM · "


def luzes(elementos):
    """As luzes das luminárias visíveis, no formato da extensão de renderização.

    shortcut: lúmen -> potência por um fator único (0,5 em ponto, 1,0 em facho), que dá o brilho de partida da
    extensão para uma lâmpada comum; para cálculo luminotécnico, usar um programa próprio.
    """
    saida = []
    for g, d in elementos:
        if d["tipo"] != "luminaria" or g.hidden:
            continue
        m = g.xform if g.xform is not None else QMatrix4x4()
        mundo, modelo, onde = _mundo(d), d["modelo_luminaria"], onde_fixa(d)
        alturas = [q[2] for faces, cor in _partes(d) if cor == "luz" for f in faces for q in f]
        z = min(alturas) - 0.03 if onde == "teto" else max(alturas) + 0.03 if modelo == "embutido de solo" else (
            min(alturas) + max(alturas)) / 2
        y = -d["profundidade"] - 0.05 if onde == "parede" else 0.0
        mira = (0.0, 0.0, 1.0) if modelo == "embutido de solo" else (0.0, -0.8, -0.6) if onde == "parede" else (0.0, 0.0, -1.0)
        pontos = [(x, y, z) for x in _spots(d)] if modelo == "trilho com spots" else [(0.0, y, z)]
        tipo = "spot" if modelo in FACHO else "point"
        a = m.map(QVector3D(*mundo((0.0, 0.0, 0.0))))
        b = m.map(QVector3D(*mundo(mira)))
        for q in pontos:
            p = m.map(QVector3D(*mundo(q)))
            saida.append({"kind": tipo, "pos": [p.x(), p.y(), p.z()], "dir": [b.x() - a.x(), b.y() - a.y(), b.z() - a.z()],
                          "kelvin": int(d["temperatura_cor"]), "power": d["fluxo"] / len(pontos) * (1.0 if tipo == "spot" else 0.5),
                          "angle": float(d["facho"]), "on": bool(d["ligada"]), "name": NOME_DA_LUZ + (d.get("nome") or modelo)})
    return saida


def comando_das_luzes(cena, elementos):
    """(quantas, comando) que troca, no documento, as luzes vindas das luminárias; as feitas à mão ficam."""
    from core.history import SetPluginDataCommand
    dados = dict(cena.plugin_data.get("render_blender") or {})
    novas = luzes(elementos)
    dados["lights"] = [lz for lz in dados.get("lights") or [] if not str(lz.get("name", "")).startswith(NOME_DA_LUZ)] + novas
    return len(novas), SetPluginDataCommand("render_blender", dados)
