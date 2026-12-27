# SPDX-License-Identifier: GPL-3.0-or-later
"""Sólido de revolução: um perfil (raio, altura, curva) que gira em torno de um eixo.

O perfil é uma lista de nós ``[r, h, b]``: distância ao eixo, altura ao longo dele e a curva do trecho até o
nó seguinte (``b`` = tangente de um quarto do ângulo do arco, como no DXF; 0 = reto). A posição é a do pé do
eixo (``ponto`` e ``z``); a direção do eixo sai de ``angulo`` (para onde ele tomba) e ``inclinacao_eixo``, e
``inicio`` diz de onde o giro começa.
"""
from __future__ import annotations

import math

from PySide6.QtGui import QVector3D as V

from .geometria import FaceFurada, _positivo

CORPOS = ("sólido", "casca", "superfície")
LADOS_CASCA = ("para dentro", "para fora", "no centro")
SENTIDOS = ("anti-horário", "horário", "para os dois lados")
CLASSES = {"genérico": "IfcBuildingElementProxy", "pilar": "IfcColumn", "laje": "IfcSlab", "parede": "IfcWall",
           "cobertura": "IfcRoof", "guarda-corpo": "IfcRailing", "mobiliário": "IfcFurniture"}
TIPO = ("Revolução", "IfcBuildingElementProxy", (0.82, 0.76, 0.66), {
    "angulo_giro": 360.0, "inicio": 0.0, "sentido_giro": "anti-horário", "subida": 0.0, "escala_final": 1.0,
    "corpo_rev": "sólido", "espessura_casca": 0.05, "lado_casca": "para dentro",
    "tampa_base": True, "tampa_topo": True, "tampa_inicio": True, "tampa_fim": True,
    "gomos": 0, "fundo_gomo": 0.10, "segmentos": 48, "facetas_arco": 8, "suave": True,
    "inclinacao_eixo": 0.0, "angulo": 0.0, "elevacao": 0.0, "classe_rev": "genérico",
    "perfil": [[0.5, 0.0, 0.0], [0.5, 1.0, 0.0]], "perfil_fechado": False})
ESCOLHAS = {"corpo_rev": CORPOS, "lado_casca": LADOS_CASCA, "sentido_giro": SENTIDOS, "classe_rev": tuple(CLASSES)}
#: faces demais travam a vista
MAXIMO = 30000
_Q = math.tan(math.pi / 8)              # curva de um quarto de círculo

#: perfis prontos: nome -> (nós, fechado?, parâmetros próprios)
MODELOS = {
    "cilindro": ([[0.5, 0, 0], [0.5, 1, 0]], False, {}),
    "cone": ([[0.5, 0, 0], [0, 1, 0]], False, {}),
    "esfera": ([[0, 0, _Q], [0.5, 0.5, _Q], [0, 1, 0]], False, {}),
    "cúpula": ([[3, 0, _Q], [0, 3, 0]], False, {"corpo_rev": "casca", "espessura_casca": 0.12, "classe_rev": "cobertura"}),
    "coluna": ([[0.30, 0, 0], [0.30, 0.12, 0], [0.24, 0.12, _Q], [0.20, 0.22, 0], [0.17, 2.70, 0], [0.22, 2.70, _Q],
                [0.22, 2.80, 0], [0.28, 2.80, 0], [0.28, 3.0, 0]], False, {"classe_rev": "pilar"}),
    "balaústre": ([[0.06, 0, 0], [0.06, 0.08, 0], [0.03, 0.10, 0.35], [0.065, 0.28, 0.25], [0.025, 0.55, -0.1],
                   [0.03, 0.72, 0.6], [0.03, 0.76, 0], [0.06, 0.80, 0], [0.06, 0.88, 0]], False, {"classe_rev": "guarda-corpo"}),
    "vaso": ([[0, 0, 0], [0.14, 0, 0], [0.16, 0.03, 0.30], [0.26, 0.32, 0.25], [0.12, 0.62, -0.35], [0.18, 0.75, 0]], False,
             {"corpo_rev": "casca", "espessura_casca": 0.02, "classe_rev": "mobiliário"}),
    "taça": ([[0.45, 0, 0], [0.42, 0.06, -0.35], [0.08, 0.35, 0], [0.08, 0.70, -0.30], [0.60, 1.0, 0]], False,
             {"classe_rev": "mobiliário"}),
    "cálice de fonte": ([[0, 0, 0], [0.9, 0.35, 0.15], [1.0, 0.6, 0]], False,
                        {"corpo_rev": "casca", "espessura_casca": 0.08, "gomos": 12, "fundo_gomo": 0.08}),
    "anel (toro)": ([[0.8, 0.2, 1.0], [1.2, 0.2, 1.0]], True, {}),
    "muro curvo": ([[3.0, 0, 0], [3.15, 0, 0], [3.15, 2.5, 0], [3.0, 2.5, 0]], True,
                   {"angulo_giro": 90.0, "classe_rev": "parede"}),
    "mola": ([[0.45, 0.05, 1.0], [0.55, 0.05, 1.0]], True, {"angulo_giro": 1440.0, "subida": 0.25, "segmentos": 24}),
}


# ---- perfil --------------------------------------------------------------------
def arco(a, b, curva, n):
    """Os pontos do trecho de ``a`` a ``b`` (sem ``b``); ``curva`` > 0 abaula para a direita de quem vai."""
    if abs(curva) < 1e-6 or math.dist(a[:2], b[:2]) < 1e-9:
        return [(a[0], a[1])]
    ang = 4 * math.atan(curva)
    dx, dy = b[0] - a[0], b[1] - a[1]
    # centro: do meio da corda, na perpendicular
    k = (1 - curva * curva) / (4 * curva)
    cx, cy = (a[0] + b[0]) / 2 - dy * k, (a[1] + b[1]) / 2 + dx * k
    ux, uy = a[0] - cx, a[1] - cy
    return [(cx + ux * math.cos(ang * i / n) - uy * math.sin(ang * i / n),
             cy + ux * math.sin(ang * i / n) + uy * math.cos(ang * i / n)) for i in range(n)]


def meio_do_trecho(a, b):
    """O ponto do meio de um trecho reto ou curvo."""
    return arco(a, b, a[2], 2)[1] if abs(a[2]) >= 1e-6 else ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def curva_por(a, b, p):
    """A curva do trecho ``a``-``b`` para o meio dele passar na altura (sagita) de ``p``."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    c = math.hypot(dx, dy)
    if c < 1e-9:
        return 0.0
    s = ((p[0] - (a[0] + b[0]) / 2) * dy - (p[1] - (a[1] + b[1]) / 2) * dx) / c
    curva = max(-2.4, min(2.4, 2 * s / c))
    return 0.0 if abs(curva) < 0.02 else curva


def linha(perfil, fechado=False, facetas=8):
    """O perfil em pontos (raio, altura), com as curvas facetadas; confere se ele fica de um lado só do eixo."""
    nos = [[float(n[0]), float(n[1]), float(n[2]) if len(n) > 2 else 0.0] for n in perfil]
    if len(nos) < 2:
        raise ValueError("o perfil precisa de pelo menos dois pontos")
    pts = []
    for a, b in zip(nos, nos[1:] + (nos[:1] if fechado else [])):
        # num semicírculo ou mais, o dobro das facetas de um quarto
        pts += arco(a, b, a[2], max(1, round(facetas * max(1.0, abs(4 * math.atan(a[2])) / (math.pi / 2)))))
    if not fechado:
        pts.append((nos[-1][0], nos[-1][1]))
    if min(r for r, _h in pts) < -1e-4:
        raise ValueError("o perfil passa para o outro lado do eixo; afaste o perfil ou mude o eixo")
    pts = [(0.0 if r < 1e-6 else r, h) for r, h in pts]
    limpos = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 1e-6]
    if fechado and len(limpos) > 1 and math.dist(limpos[0], limpos[-1]) < 1e-6:
        limpos.pop()
    if len(limpos) < (3 if fechado else 2):
        raise ValueError("o perfil ficou sem tamanho")
    if max(r for r, _h in limpos) < 1e-6:
        raise ValueError("o perfil está em cima do eixo")
    return limpos


def area(pts):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) / 2


def _cruza(pts, fechado=True):
    """Dois trechos não vizinhos se cortam?"""
    segs = list(zip(pts, pts[1:] + (pts[:1] if fechado else [])))

    def lado(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    for i, (a, b) in enumerate(segs):
        for c, d in segs[i + 2:len(segs) - (1 if fechado and i == 0 else 0)]:
            if lado(a, b, c) * lado(a, b, d) < -1e-14 and lado(c, d, a) * lado(c, d, b) < -1e-14:
                return True
    return False


def afastar(pts, dist, fechado):
    """O perfil paralelo, ``dist`` à esquerda de quem o percorre; a ponta sobre o eixo continua sobre ele."""
    n = len(pts)
    dirs = []
    for a, b in zip(pts, pts[1:] + (pts[:1] if fechado else [])):
        c = math.dist(a, b)
        dirs.append(((b[0] - a[0]) / c, (b[1] - a[1]) / c))
    saida = []
    for i, (r, h) in enumerate(pts):
        if fechado or 0 < i < n - 1:
            (ux, uy), (vx, vy) = dirs[i - 1], dirs[i]
            nx, ny = -(uy + vy), ux + vx
            k = nx * -vy + ny * vx                          # esquadria: a normal média até a paralela
            if k < 0.15:                                    # dobra muito fechada: canto cortado
                k = max(math.hypot(nx, ny), 1e-6)
            saida.append((r + nx / k * dist, h + ny / k * dist))
            continue
        ux, uy = dirs[0] if i == 0 else dirs[-1]
        p = (r - uy * dist, h + ux * dist)
        if r < 1e-6 and abs(ux) > 1e-3:                     # a ponta no eixo corre pela paralela até o eixo
            p = (0.0, p[1] - uy / ux * p[0])
        saida.append(p)
    return [(max(r, 0.0), h) for r, h in saida]


def secao(d):
    """(laços, trechos sem face, tem área?): a região girada. O 1º laço é o de fora; os outros são vazios."""
    fechado = bool(d.get("perfil_fechado"))
    pts = linha(d["perfil"], fechado, int(d.get("facetas_arco", 8)))
    corpo = d.get("corpo_rev", "sólido")
    if corpo == "superfície":
        return [pts], set() if fechado else {len(pts) - 1}, False
    if _cruza(pts, fechado):
        raise ValueError("o perfil cruza com ele mesmo; use o corpo «superfície» ou arrume os nós")
    if corpo == "casca":
        e = d.get("espessura_casca", 0.05)
        _positivo(espessura=e)
        if fechado:
            if area(pts) < 0:
                pts = pts[::-1]
            dentro = {"para dentro": e, "para fora": 0.0, "no centro": e / 2}[d["lado_casca"]]
            fora = afastar(pts, dentro - e, True) if dentro < e else pts
            vazio = afastar(pts, dentro, True) if dentro > 0 else pts
            if _cruza(vazio) or area(vazio) <= 0 or area(vazio) >= area(fora):
                raise ValueError("a espessura da casca não cabe no perfil")
            return [fora, vazio[::-1]], set(), True
        # «para dentro» é o lado do eixo
        s = 1 if _lado_do_eixo(pts) else -1
        a, b = {"para dentro": (0.0, e), "para fora": (-e, 0.0), "no centro": (-e / 2, e / 2)}[d["lado_casca"]]
        um, outro = (pts if not x else afastar(pts, x * s, False) for x in (a, b))
        laco = _sem_repetidos(um + outro[::-1])
        if _cruza(laco):
            raise ValueError("a espessura da casca não cabe nas curvas do perfil; diminua a espessura")
        return [laco if area(laco) > 0 else laco[::-1]], set(), True
    if fechado:
        return [pts if area(pts) > 0 else pts[::-1]], set(), True
    # sólido: o perfil aberto é ligado ao eixo pelas duas pontas
    laco, abertos = list(pts), []
    if pts[-1][0] > 0:
        laco.append((0.0, pts[-1][1]))
        abertos.append((pts[-1], laco[-1], "fim"))
    if pts[0][0] > 0:
        laco.append((0.0, pts[0][1]))
        abertos.append((laco[-1], pts[0], "inicio"))
    laco = _sem_repetidos(laco)
    if len(laco) < 3 or abs(area(laco)) < 1e-9:
        raise ValueError("o perfil não envolve volume; use o corpo «casca» ou «superfície»")
    if _cruza(laco):
        raise ValueError("o perfil dobra sobre a tampa; use o corpo «casca» ou «superfície»")
    if area(laco) < 0:
        laco = laco[::-1]
    # base é a ponta mais baixa do perfil
    base = "inicio" if pts[0][1] <= pts[-1][1] else "fim"
    sem = set()
    for a, b, ponta in abertos:
        if not d.get("tampa_base" if ponta == base else "tampa_topo", True):
            sem |= {i for i, (p, q) in enumerate(zip(laco, laco[1:] + laco[:1])) if {p, q} == {a, b}}
    return [laco], sem, True


def _sem_repetidos(pts):
    saida = [p for i, p in enumerate(pts) if math.dist(p, pts[i - 1]) > 1e-6]
    return saida


def _lado_do_eixo(pts):
    """O eixo fica à esquerda de quem percorre o perfil?"""
    fechado = pts + [(0.0, pts[-1][1]), (0.0, pts[0][1])]
    return area(fechado) >= 0


# ---- giro ------------------------------------------------------------------------
def passos(d):
    """(ângulos em radianos, escala do raio, subida) de cada parada do giro, e se a volta fecha."""
    total = abs(float(d.get("angulo_giro", 360.0)))
    subida, escala = float(d.get("subida", 0.0)), float(d.get("escala_final", 1.0))
    if total < 0.1:
        raise ValueError("o ângulo do giro precisa ser maior que zero")
    if not subida and total > 360:
        raise ValueError("para girar mais de uma volta, informe a subida por volta")
    if total > 36000:
        raise ValueError("são voltas demais (o máximo é 100)")
    if not 0.01 <= escala <= 20:
        raise ValueError("a escala no fim do giro fica entre 0,01 e 20")
    gomos, fundo = int(d.get("gomos", 0)), float(d.get("fundo_gomo", 0.0))
    if gomos and not 0 <= fundo <= 0.9:
        raise ValueError("a profundidade dos gomos fica entre 0 e 0,9 do raio")
    por_volta = max(int(d.get("segmentos", 48)), 3)
    if gomos and fundo:                                     # cada gomo precisa de facetas para aparecer
        por_volta = max(por_volta, gomos * 6)
        por_volta += -por_volta % gomos
    n = max(math.ceil(por_volta * total / 360 - 1e-9), 1)
    volta = abs(total - 360) < 1e-6 and not subida and abs(escala - 1) < 1e-9
    sentido = d.get("sentido_giro", "anti-horário")
    s = -1 if (sentido == "horário") != (float(d.get("angulo_giro", 360.0)) < 0) else 1
    de = -total / 2 if sentido == "para os dois lados" else 0.0
    saida = []
    for i in range(n if volta else n + 1):
        f = i / n
        t = math.radians(de + total * f)
        k = 1 + (escala - 1) * f
        if gomos and fundo:
            k *= 1 - fundo * (1 - math.cos(gomos * t)) / 2
        saida.append((s * t, k, subida * total / 360 * f))
    return saida, volta, s


def matriz(d):
    """(origem, x, y, z): o pé do eixo e as três direções, no mundo."""
    a, b, g = (math.radians(float(d.get(k, 0.0))) for k in ("angulo", "inclinacao_eixo", "inicio"))
    ca, sa, cb, sb, cg, sg = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(g), math.sin(g)
    e1, e2 = (cb * ca, cb * sa, -sb), (-sa, ca, 0.0)
    x = tuple(cg * p + sg * q for p, q in zip(e1, e2))
    y = tuple(-sg * p + cg * q for p, q in zip(e1, e2))
    px, py = d.get("ponto") or (0.0, 0.0)
    return (float(px), float(py), float(d.get("z", 0.0)) + float(d.get("elevacao", 0.0))), x, y, (sb * ca, sb * sa, cb)


def faces(d):
    """As faces do elemento, viradas para fora, no mundo."""
    lacos, sem, cheio = secao(d)
    paradas, volta, s = passos(d)
    n_faces = len(paradas) * sum(map(len, lacos))
    if n_faces > MAXIMO:
        raise ValueError(f"o giro daria {n_faces} faces; diminua as facetas ou as voltas")
    subida = float(d.get("subida", 0.0))
    if subida and cheio:
        alturas = [h for _r, h in lacos[0]]
        if min(r for r, _h in lacos[0]) < 1e-6:
            raise ValueError("com subida, o perfil não pode encostar no eixo; afaste o perfil")
        if len(paradas) > 1 and abs(float(d["angulo_giro"])) > 360 and abs(subida) < max(alturas) - min(alturas) - 1e-9:
            raise ValueError("a subida por volta é menor que a altura do perfil, e uma volta entraria na outra")
    o, x, y, z = matriz(d)

    def mundo(parada, p):
        t, k, dz = parada
        r, h = p[0] * k, p[1] + dz
        c, e = r * math.cos(t), r * math.sin(t)
        return tuple(o[i] + x[i] * c + y[i] * e + z[i] * h for i in range(3))

    saida = []
    pares = list(zip(paradas, paradas[1:] + (paradas[:1] if volta else [])))
    for n_laco, laco in enumerate(lacos):
        for i, (a, b) in enumerate(zip(laco, laco[1:] + laco[:1])):
            if n_laco == 0 and i in sem or a[0] < 1e-9 and b[0] < 1e-9:
                continue
            for p0, p1 in pares:
                quad = [mundo(p0, a), mundo(p1, a), mundo(p1, b), mundo(p0, b)]
                if a[0] < 1e-9:                             # encosta no eixo: triângulo
                    quad = [quad[0], quad[2], quad[3]]
                elif b[0] < 1e-9:
                    quad = quad[:3]
                if s < 0:
                    quad = quad[::-1]
                if len(quad) == 4 and subida and abs(a[0] - b[0]) > 1e-9:
                    saida += [quad[:3], [quad[0], quad[2], quad[3]]]
                else:
                    saida.append(quad)
    if cheio and not volta:
        for parada, tampa, frente in ((paradas[0], "tampa_inicio", True), (paradas[-1], "tampa_fim", False)):
            if not d.get(tampa, True):
                continue
            aneis = [[mundo(parada, p) for p in laco] for laco in lacos]
            if frente != (s > 0):
                aneis = [a[::-1] for a in aneis]
            saida.append(FaceFurada(aneis[0], aneis[1:]) if len(aneis) > 1 else aneis[0])
    return saida


def pecas(d):
    return [(faces(d), None)]


def suavizar(malha, d):
    """As facetas do giro e das curvas se leem lisas; os cantos do perfil continuam marcados."""
    limite = math.cos(math.radians(max(35.0, 360.0 / max(int(d.get("segmentos", 48)), 3) + 1)))
    for aresta in malha.edges:
        fs = aresta.faces
        aresta.soft = len(fs) == 2 and V.dotProduct(fs[0].normal(), fs[1].normal()) > limite


def medidas(d):
    """(volume em m³, área da superfície em m², diâmetro, altura) do elemento pronto."""
    fs = faces(d)
    volume = superficie = 0.0
    for f in fs:
        for anel in (f, *getattr(f, "furos", ())):
            a = V(*anel[0])
            soma = V()
            for p, q in zip(anel[1:], anel[2:]):
                c = V.crossProduct(V(*p) - a, V(*q) - a)
                volume += (a.x() * (p[1] * q[2] - p[2] * q[1]) + a.y() * (p[2] * q[0] - p[0] * q[2])
                           + a.z() * (p[0] * q[1] - p[1] * q[0])) / 6
                soma += c
            superficie += soma.length() / 2 * (1 if anel is f else -1)
    laco = secao(d)[0][0]
    hs = [h for _r, h in laco]
    return abs(volume), superficie, 2 * max(r for r, _h in laco), max(hs) - min(hs) + abs(
        float(d.get("subida", 0.0)) * float(d.get("angulo_giro", 360.0)) / 360)


# ---- do desenho para o elemento -----------------------------------------------------
def do_desenho(pontos, eixo_a, eixo_b, fechado=False, em_pe=False):
    """Os dados do elemento a partir do perfil e do eixo desenhados no espaço (listas de QVector3D)."""
    u = eixo_b - eixo_a
    if u.length() < 1e-4:
        raise ValueError("os dois pontos do eixo são iguais")
    u.normalize()
    if u.z() < -1e-6 or abs(u.z()) <= 1e-6 and (u.y() < -1e-6 or abs(u.y()) <= 1e-6 and u.x() < 0):
        u = -u
    longe = max(((p - eixo_a) - u * V.dotProduct(p - eixo_a, u) for p in pontos), key=lambda v: v.length())
    if longe.length() < 1e-4:
        raise ValueError("o perfil está em cima do eixo")
    r = longe.normalized()
    lado = V.crossProduct(u, r)
    nos = []
    for p in pontos:
        v = p - eixo_a
        if abs(V.dotProduct(v, lado)) > 2e-3:
            raise ValueError("o eixo precisa estar no mesmo plano do perfil")
        nos.append([V.dotProduct(v, r), V.dotProduct(v, u), 0.0])
    if min(n[0] for n in nos) < -1e-4:
        raise ValueError("o eixo corta o perfil; clique o eixo ao lado dele ou encostado")
    piso = min(n[1] for n in nos)
    nos = [[round(max(a, 0.0), 6), round(h - piso, 6), 0.0] for a, h, _b in nos]
    pe = eixo_a + u * piso
    d = {"perfil": nos, "perfil_fechado": bool(fechado), "ponto": [pe.x(), pe.y()], "z": pe.z(),
         "angulo": 0.0, "inclinacao_eixo": 0.0, "inicio": 0.0}
    if not em_pe:
        b = math.acos(max(-1.0, min(1.0, u.z())))
        a = math.atan2(u.y(), u.x()) if math.sin(b) > 1e-6 else 0.0
        e1 = V(math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), -math.sin(b))
        e2 = V(-math.sin(a), math.cos(a), 0)
        d.update(angulo=math.degrees(a), inclinacao_eixo=math.degrees(b),
                 inicio=math.degrees(math.atan2(V.dotProduct(r, e2), V.dotProduct(r, e1))))
    return d


def espelhar(d):
    """O que muda no giro quando o elemento é espelhado por um plano em pé (o ângulo do eixo já veio trocado)."""
    d["inicio"] = -float(d.get("inicio", 0.0))
    if d.get("sentido_giro") != "para os dois lados":
        d["sentido_giro"] = "horário" if d.get("sentido_giro", "anti-horário") == "anti-horário" else "anti-horário"
    return d
