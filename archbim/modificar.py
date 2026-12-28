# SPDX-License-Identifier: GPL-3.0-or-later
"""Ferramentas de modificar elementos BIM: matriz, espelhar, alinhar, aparar para o canto e dividir.

Trabalham nos dados do elemento (pontos no mundo), por isso o resultado continua paramétrico.
Portas, janelas, rodapés e telhados ficam de fora: dependem de outro elemento.
"""
from __future__ import annotations

import copy
import math

from PySide6.QtGui import QMatrix4x4, QVector3D

from shapely.geometry import Polygon

from core.history import CompoundCommand, MoveGroupCommand

from . import chanfro
from . import formas_parede as FP
from . import geometria as G
from . import elementos as E
from . import revolver

TIPOS_OK = ("parede", "laje", "viga", "escada", "rampa", "guarda", "cortina", "membrana", "malha", "morph", "massa",
            "subregiao", "divisa", "estacionamento", "pilar", "objeto", "luminaria", "revolucao")
LADOS = ("esquerda", "direita", "frente", "fundo", "centro em x", "centro em y", "base", "topo")
#: o que não se copia: o elemento novo ganha identificador e relevo próprios
_NAO_COPIA = ("id", "tipo", "relevo", "canto", "hospedeira")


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


# ---- deslocar, estender, anexar e copiar entre pavimentos -----------------------------------
LADOS_DO_TRACADO = ("esquerda (externa)", "direita (interna)")


def _deslocados(ds, passo):
    """Os traçados ``passo`` metros à esquerda; os retos que se tocam na ponta continuam se tocando."""
    retas = [([p[:2] for p in d["pontos"]], G._meias_esquadrias([p[:2] for p in d["pontos"]], bool(d.get("fechada")), passo))
             for d in ds]
    novos = [[[x + dx, y + dy] for (x, y), (dx, dy) in zip(pts, n)] for pts, n in retas]
    for i, (a, _n) in enumerate(retas):
        for j, (b, _m) in enumerate(retas):
            if i == j or ds[i].get("fechada") or ds[j].get("fechada"):
                continue
            for ki, kj in ((0, 0), (0, -1), (-1, 0), (-1, -1)):
                if math.dist(a[ki], b[kj]) > 0.01:
                    continue
                p, p2 = novos[i][ki], novos[i][1 if ki == 0 else -2]
                q, q2 = novos[j][kj], novos[j][1 if kj == 0 else -2]
                u, v = (p2[0] - p[0], p2[1] - p[1]), (q2[0] - q[0], q2[1] - q[1])
                den = u[0] * v[1] - u[1] * v[0]
                if i < j and abs(den) > 0.05 * math.hypot(*u) * math.hypot(*v):
                    k = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / den
                    novos[i][ki] = novos[j][kj] = [p[0] + u[0] * k, p[1] + u[1] * k]
    return novos


def deslocar(cena, historia, grupos, distancia, lado=LADOS_DO_TRACADO[0], copiar=True):
    """Paralela a ``distancia``: paredes, vigas e divisas para o lado do traçado; lajes crescem (externa) ou encolhem."""
    itens = [(g, _mundo(g)) for g in grupos if (E.dados(g) or {}).get("tipo") in ("parede", "viga", "laje", "divisa")]
    if not itens:
        raise ValueError("selecione paredes, vigas, lajes ou divisas")
    if not distancia > 0:
        raise ValueError("a distância precisa ser maior que zero")
    passo = distancia if lado == LADOS_DO_TRACADO[0] else -distancia
    tracados = [(g, d) for g, d in itens if d["tipo"] != "laje" and FP.forma(d) == FP.RETA]
    novos = {id(g): pts for (g, _d), pts in zip(tracados, _deslocados([d for _g, d in tracados], passo))}
    for g, d in itens:
        if id(g) in novos:
            continue
        if FP.forma(d) == FP.CURVA:
            cx, cy, r, a0, giro = FP.do_tracado(d["pontos"], d.get("fechada"))
            r2 = r - passo * (1 if giro > 0 else -1)        # a esquerda de um arco anti-horário é o centro
            if r2 < 0.05:
                raise ValueError("a distância passa do centro da curva")
            novos[id(g)] = [list(p) for p in FP.facetar((cx, cy, r2, a0, giro))[0]]
            continue
        forma = Polygon([p[:2] for p in d["pontos"]]).buffer(passo, join_style="mitre")
        if forma.geom_type != "Polygon" or forma.is_empty:
            raise ValueError("a distância é grande demais para encolher este contorno")
        novos[id(g)] = [list(p) for p in forma.exterior.coords[:-1]]
    with E.um_passo(historia):
        if not copiar:
            return [E.editar(cena, historia, g, pontos=[_local(g, p) for p in novos[id(g)]]) for g, _d in itens]
        return [E.criar_varios(cena, historia, d["tipo"], [{**{k: v for k, v in d.items() if k not in _NAO_COPIA and k != "chanfros"},
                                                            "pontos": novos[id(g)]}])[0] for g, d in itens]


def estender(cena, historia, grupos, limite):
    """Leva a ponta mais próxima de cada parede ou viga até o eixo de ``limite`` (estende ou apara)."""
    (q0, q1), folga = _reta_do_mundo(limite), 0.05 + (E.dados(limite).get("espessura") or E.dados(limite).get("largura") or 0.0)
    comp_q = math.dist(q0, q1)
    v = ((q1[0] - q0[0]) / comp_q, (q1[1] - q0[1]) / comp_q)
    novos = []
    for g in (g for g in grupos if g is not limite):
        p0, p1 = _reta_do_mundo(g)
        comp = math.dist(p0, p1)
        u = ((p1[0] - p0[0]) / comp, (p1[1] - p0[1]) / comp)
        den = u[0] * v[1] - u[1] * v[0]
        if abs(den) < 0.02:
            raise ValueError("uma das selecionadas é paralela ao limite")
        w = (q0[0] - p0[0], q0[1] - p0[1])
        t, no_limite = (w[0] * v[1] - w[1] * v[0]) / den, (w[0] * u[1] - w[1] * u[0]) / den
        if not -folga <= no_limite <= comp_q + folga:
            raise ValueError("uma das selecionadas passa fora do limite escolhido")
        novos.append((g, t, [p0[0] + u[0] * t, p0[1] + u[1] * t], p0, p1, comp))
    if not novos:
        raise ValueError("selecione antes as paredes ou vigas que vão até o limite")
    saida = []
    with E.um_passo(historia):
        for g, t, ponto, p0, p1, comp in novos:
            no_inicio = abs(t) <= abs(comp - t)
            if (comp - t if no_inicio else t) < 0.05:
                raise ValueError("o elemento ficaria sem comprimento")
            vaos = [(E.dados(x)["id"], E.dados(x)["posicao"]) for x in E.vaos_de(cena, g)] if no_inicio else []
            novo = E.editar(cena, historia, g, pontos=[_local(g, p) for p in ((ponto, p1) if no_inicio else (p0, ponto))])
            for ident, pos in vaos:                         # contam do início: ficam onde estavam
                E.editar(cena, historia, E.por_id(cena, ident), posicao=pos - t)
            saida.append(novo)
    return saida


def anexar(cena, historia, grupos, alvo, qual="topo"):
    """O topo vai até a face de baixo de ``alvo`` (sob o telhado, a parede é aparada por ele); a base, até a de cima."""
    a, telhado = _caixa_do_mundo(alvo), E.dados(alvo)["tipo"] == "telhado"
    valem = [g for g in grupos if g is not alvo and (E.dados(g) or {}).get("tipo") in ("parede", "pilar")]
    if not valem:
        raise ValueError("selecione paredes ou pilares")
    if telhado and (qual == "base" or any(E.dados(g)["tipo"] == "pilar" for g in valem)):
        raise ValueError("no telhado, só o topo das paredes se anexa")
    saida = []
    with E.um_passo(historia):
        for g in valem:
            c = _caixa_do_mundo(g)
            if any(c[i][0] > a[i][1] + 0.01 or c[i][1] < a[i][0] - 0.01 for i in (0, 1)):
                raise ValueError(f"{g.name} não fica sob nem sobre o elemento escolhido")
            topo = E.dados(g)["z"] + E._matriz(g).column(3).z() + E.dados(g).get("elevacao", 0.0) + E.dados(g)["altura"]
            if qual == "topo":
                saida.append(E.editar(cena, historia, g, altura=round(
                    E.dados(g)["altura"] + (a[2][1] + 0.05 if telhado else a[2][0]) - topo, 4)))
            else:
                sobe = a[2][1] - c[2][0]
                saida.append(E.editar(cena, historia, g, elevacao=round(E.dados(g).get("elevacao", 0.0) + sobe, 4),
                                      altura=round(E.dados(g)["altura"] - sobe, 4)))
    return saida


def copiar_para_pavimentos(cena, historia, grupos, indices):
    """Uma cópia em cada pavimento, com as portas e janelas; o que tem a altura do pavimento fica com a do novo."""
    pavs, daqui = E.projeto(cena)["pavimentos"], E.pavimento(cena)
    destinos = [pavs[i] for i in indices if pavs[i]["cota"] != daqui["cota"]]
    if not destinos:
        raise ValueError("escolha ao menos um pavimento diferente do atual")
    itens, novos = _validos(grupos), []
    with E.um_passo(historia):
        for piso in destinos:
            dz = piso["cota"] - daqui["cota"]
            for g, d in itens:
                copia = _aplicar(d, lambda x, y: (x, y), dz=dz)
                if abs((d.get("altura") or 0.0) - daqui["altura"]) < 1e-3:
                    copia["altura"] = piso["altura"]
                novo, = E.criar_varios(cena, historia, d["tipo"], [copia])
                novo.layer = piso["nome"] if g.layer == daqui["nome"] else g.layer
                E._camada(cena, novo.layer)
                ident = E.dados(novo)["id"]
                for v in E.vaos_de(cena, g) if d["tipo"] == "parede" else ():
                    dv = E.dados(v)
                    onde = E._matriz(v).map(QVector3D(dv["largura"] / 2, dv["altura"] / 2, 0.0)) + QVector3D(0, 0, dz)
                    params = {k: copy.deepcopy(x) for k, x in dv.items()
                              if k not in ("id", "tipo", "parede", "segmento", "posicao", "lado", "z")}
                    vao = E.inserir_vao(cena, historia, dv["tipo"], E.por_id(cena, ident), onde, **params)
                    vao.layer = novo.layer
                novos.append(E.por_id(cena, ident))
    return novos
