# SPDX-License-Identifier: GPL-3.0-or-later
"""Ferramentas de modificar elementos BIM: matriz, espelhar, alinhar, aparar para o canto e dividir.

Trabalham nos dados do elemento (pontos no mundo), por isso o resultado continua paramétrico.
Portas, janelas, rodapés e telhados ficam de fora: dependem de outro elemento.
"""
from __future__ import annotations

import copy
import math

from PySide6.QtGui import QMatrix4x4, QVector3D

from core.history import CompoundCommand, MoveGroupCommand

from . import chanfro
from . import elementos as E
from . import revolver

TIPOS_OK = ("parede", "laje", "viga", "escada", "rampa", "guarda", "cortina", "membrana", "malha", "morph", "massa",
            "subregiao", "divisa", "estacionamento", "pilar", "objeto", "luminaria", "revolucao")
LADOS = ("esquerda", "direita", "frente", "fundo", "centro em x", "centro em y", "base", "topo")
#: o que não se copia: o elemento novo ganha identificador e relevo próprios
_NAO_COPIA = ("id", "tipo", "relevo", "canto")


def _mundo(g):
    """Os dados do elemento com os pontos, o ângulo e a cota já no mundo."""
    d = copy.deepcopy(E.dados(g))
    m = g.xform if g.xform is not None else QMatrix4x4()

    def mapa(x, y):
        p = m.map(QVector3D(x, y, 0.0))
        return [p.x(), p.y()]

    if "pontos" in d:
        d["pontos"] = [mapa(*p[:2]) for p in d["pontos"]]
    if d.get("furos"):
        d["furos"] = [[mapa(*p[:2]) for p in h] for h in d["furos"]]
    if "ponto" in d:
        d["ponto"] = mapa(*d["ponto"][:2])
    if d.get("chanfros"):
        d["chanfros"] = chanfro.soltos(d, lambda p: m.map(QVector3D(*p)).toTuple())
    d["z"] = d.get("z", 0.0) + m.column(3).z()
    if "angulo" in d:
        d["angulo"] += math.degrees(math.atan2(m.column(0).y(), m.column(0).x()))
    return d


def _validos(grupos):
    itens = [(g, _mundo(g)) for g in grupos if E.dados(g) and E.dados(g)["tipo"] in TIPOS_OK]
    if not itens:
        raise ValueError("selecione paredes, lajes, vigas, pilares, objetos ou outras peças soltas "
                         "(portas, janelas, rodapés e telhados não entram)")
    return itens


def _aplicar(d, f, dang=0.0, dz=0.0, eixo=None):
    """Cópia do elemento passada pela função de mapa f(x, y); ``eixo`` (ângulo, graus) = espelhamento."""
    novo = {k: copy.deepcopy(v) for k, v in d.items() if k not in _NAO_COPIA}
    if "pontos" in novo:
        novo["pontos"] = [list(f(*p[:2])) for p in novo["pontos"]]
    if novo.get("furos"):               # os furos da laje vão junto com o contorno
        novo["furos"] = [[list(f(*p[:2])) for p in h] for h in novo["furos"]]
    if "ponto" in novo:
        novo["ponto"] = list(f(*novo["ponto"][:2]))
    if "angulo" in novo:
        novo["angulo"] = 2 * eixo - novo["angulo"] if eixo is not None else novo["angulo"] + dang
    if novo.get("encaixe") and eixo is not None:            # refletida, a seção troca de lado em Y
        lx, ly = E.G.ENCAIXES[novo["encaixe"]]
        novo["encaixe"] = next(n for n, lado in E.G.ENCAIXES.items() if lado == (lx, -ly))
    if d["tipo"] == "revolucao" and eixo is not None:
        revolver.espelhar(novo)
    if novo.get("chanfros"):
        novo["chanfros"] = chanfro.soltos(novo, lambda p: (*f(*p[:2]), p[2] + dz))
    novo["z"] = novo["z"] + dz
    return novo


def _criar(cena, historia, itens, variantes):
    """Uma cópia de cada elemento por variante, num passo só de desfazer por tipo."""
    por_tipo = {}
    for kwargs in variantes:
        for _g, d in itens:
            por_tipo.setdefault(d["tipo"], []).append(_aplicar(d, **kwargs))
    novos = []
    for tipo, lista in por_tipo.items():
        novos += E.criar_varios(cena, historia, tipo, lista)
    return novos


def espelhar(cena, historia, grupos, p1, p2, copiar=True):
    """Reflete em relação à reta p1-p2; sem ``copiar`` os originais são apagados."""
    ux, uy = p2[0] - p1[0], p2[1] - p1[1]
    comp = math.hypot(ux, uy)
    if comp < 1e-6:
        raise ValueError("os dois pontos do eixo são iguais")
    ux, uy = ux / comp, uy / comp

    def reflete(x, y):
        t = (x - p1[0]) * ux + (y - p1[1]) * uy
        fx, fy = p1[0] + ux * t, p1[1] + uy * t
        return 2 * fx - x, 2 * fy - y

    itens = _validos(grupos)
    novos = _criar(cena, historia, itens, [{"f": reflete, "eixo": math.degrees(math.atan2(uy, ux))}])
    if not copiar:
        for g, _d in itens:
            E.apagar(cena, historia, g)
    return novos


def espelhar_vao(cena, historia, grupo, eixo):
    """Espelha a porta ou janela no próprio vão, pela reta paralela ao eixo do mundo («x» ou «y») que passa
    pelo centro dela. O batente não sai da parede: só trocam o lado para onde abre ou a dobradiça.

    Em parede inclinada em relação aos eixos vale o eixo mais próximo da direção dela.
    """
    d = E.dados(grupo)
    if not d or d["tipo"] not in E.VAOS:
        raise ValueError("selecione portas ou janelas")
    ao_longo = (grupo.xform or QMatrix4x4()).column(0)             # x do vão = direção da parede
    parede_em_x = abs(ao_longo.x()) >= abs(ao_longo.y())
    outro = "esquerda" if d.get("sentido") == "direita" else "direita"
    if parede_em_x == (eixo == "x"):
        # trocar a face também inverte o x do vão: a dobradiça troca junto para ficar na mesma ponta
        return E.editar(cena, historia, grupo, lado=-d["lado"], sentido=outro)
    if d.get("folhas", 1) > 1:
        raise ValueError(f"com folhas iguais dos dois lados, espelhar em {eixo.upper()} não muda nada")
    return E.editar(cena, historia, grupo, sentido=outro)


def _caixa_do_mundo(g):
    m = g.xform if g.xform is not None else QMatrix4x4()
    pts = [m.map(v.position) for v in g.mesh.vertices]
    if not pts:
        raise ValueError("o elemento está vazio")
    return [(min(c), max(c)) for c in ([p.x() for p in pts], [p.y() for p in pts], [p.z() for p in pts])]


def alinhar(cena, historia, grupos, lado):
    """Leva todos ao limite da seleção: ``lado`` é um dos LADOS."""
    if lado not in LADOS:
        raise ValueError("lado inválido")
    grupos = list(grupos)
    if len(grupos) < 2:
        raise ValueError("selecione ao menos dois elementos")
    eixo = {"esquerda": 0, "direita": 0, "centro em x": 0, "frente": 1, "fundo": 1, "centro em y": 1,
            "base": 2, "topo": 2}[lado]
    caixas = [_caixa_do_mundo(g) for g in grupos]

    def alvo(c):
        lo, hi = c[eixo]
        return {"esquerda": lo, "frente": lo, "base": lo, "direita": hi, "fundo": hi, "topo": hi}.get(lado, (lo + hi) / 2)

    referencia = {"esquerda": min, "frente": min, "base": min, "direita": max, "fundo": max, "topo": max}.get(lado)
    valores = [alvo(c) for c in caixas]
    meta = referencia(valores) if referencia else (min(c[eixo][0] for c in caixas) + max(c[eixo][1] for c in caixas)) / 2
    comandos = []
    for g, v in zip(grupos, valores):
        delta = [0.0, 0.0, 0.0]
        delta[eixo] = meta - v
        if abs(delta[eixo]) > 1e-9:
            comandos.append(MoveGroupCommand(g, QVector3D(*delta)))
    if not comandos:
        raise ValueError("já estão alinhados")
    if not historia.execute(CompoundCommand(comandos)):
        raise ValueError(historia.last_rejected or historia.last_error or "o comando falhou")


def _reta_do_mundo(g):
    d = _mundo(g)
    if d["tipo"] not in ("parede", "viga") or len(d["pontos"]) != 2:
        raise ValueError("só paredes e vigas de um trecho só")
    return d["pontos"]


def _local(g, ponto):
    inv, _ = (g.xform if g.xform is not None else QMatrix4x4()).inverted()
    p = inv.map(QVector3D(ponto[0], ponto[1], 0.0))
    return [p.x(), p.y()]


def aparar_para_canto(cena, historia, a, b):
    """Leva o extremo mais próximo de cada uma ao cruzamento das duas retas (encurta ou estende)."""
    (a0, a1), (b0, b1) = _reta_do_mundo(a), _reta_do_mundo(b)
    rx, ry, sx, sy = a1[0] - a0[0], a1[1] - a0[1], b1[0] - b0[0], b1[1] - b0[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-9 * (math.hypot(rx, ry) * math.hypot(sx, sy) or 1.0):
        raise ValueError("as duas são paralelas: não há canto")
    t = ((b0[0] - a0[0]) * sy - (b0[1] - a0[1]) * sx) / den
    canto = (a0[0] + rx * t, a0[1] + ry * t)
    for g, (p0, p1) in ((a, (a0, a1)), (b, (b0, b1))):
        novos = [canto, p1] if math.dist(p0, canto) <= math.dist(p1, canto) else [p0, canto]
        E.editar(cena, historia, g, pontos=[_local(g, p) for p in novos])
    return canto


def dividir(cena, historia, grupo, distancia):
    """Parte uma parede ou viga reta em duas, ``distancia`` metros depois do início."""
    d = _mundo(grupo)
    p0, p1 = _reta_do_mundo(grupo)
    comp = math.dist(p0, p1)
    if not 0.01 < distancia < comp - 0.01:
        raise ValueError(f"a distância fica entre 0 e {comp:.2f} m")
    if E.vaos_de(cena, grupo):
        raise ValueError("a parede tem portas ou janelas: apague-as antes de dividir")
    ponto = [p0[0] + (p1[0] - p0[0]) * distancia / comp, p0[1] + (p1[1] - p0[1]) * distancia / comp]
    segunda = {k: v for k, v in d.items() if k not in _NAO_COPIA}
    segunda["pontos"] = [ponto, list(p1)]
    if d.get("cotas"):
        segunda["cotas"] = [d["cotas"][0] + (d["cotas"][-1] - d["cotas"][0]) * distancia / comp, d["cotas"][-1]]
    chanfros = {"chanfros": chanfro.soltos(E.dados(grupo))} if d.get("chanfros") else {}
    primeira = E.editar(cena, historia, grupo, **chanfros, pontos=[_local(grupo, p0), _local(grupo, ponto)],
                        **({"cotas": [d["cotas"][0], segunda["cotas"][0]]} if d.get("cotas") else {}))
    return primeira, E.criar_varios(cena, historia, d["tipo"], [segunda])[0]
