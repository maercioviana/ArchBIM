# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferências do projeto e ambiente de trabalho (como o Project Preferences e o Work Environment do ArchiCAD).

* Preferências do projeto: gravadas dentro do projeto (informações, unidades, referência, padrões dos elementos).
* Ambiente de trabalho: perfis do USUÁRIO (parâmetros das ferramentas, unidade da régua, snaps) que se salvam,
  carregam, exportam e importam, valendo para qualquer projeto.
"""
from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path

from core.history import SetPluginDataCommand

from . import elementos as E
from .regua import UNIDADES

CHAVE_PREFS = "preferencias"
PADRAO = {
    "info": {"nome": "", "cliente": "", "endereco": "", "autor": "", "numero": "", "revisao": "A"},
    "grupos_info": [["Projeto", ["nome", "numero", "endereco"]], ["Cliente", ["cliente"]],
                    ["Responsável", ["autor", "revisao"]]],
    "unidades": {"comprimento": "m", "casas": 2, "angulo_casas": 1},
    "referencia": {"cota_zero": 0.0, "norte": 0.0},
    "padroes": {},
}
#: perfis que acompanham o programa (o usuário pode salvar os dele ao lado)
INCLUIDOS = {
    "Padrão": {},
    "Residencial": {"parametros": {"parede": {"espessura": 0.15, "altura": 2.8}, "porta": {"largura": 0.80, "altura": 2.10},
                                   "janela": {"peitoril": 1.10}, "laje": {"espessura": 0.10},
                                   "escada": {"largura": 0.90}}, "regua": "m"},
    "Estrutura": {"parametros": {"pilar": {"largura": 0.30, "profundidade": 0.30}, "viga": {"largura": 0.20, "profundidade": 0.50},
                                 "laje": {"espessura": 0.15}, "trelica": {"secao": "retangular", "paineis": 8}}, "regua": "cm"},
    "Interiores": {"parametros": {"parede": {"espessura": 0.10, "altura": 2.7}, "moldura": {}, "objeto": {"elevacao": 0.0}},
                   "regua": "cm"},
}


def ler(cena) -> dict:
    """As preferências gravadas no projeto, completas (o que faltar vem do padrão)."""
    gravado = E.projeto(cena).get(CHAVE_PREFS) or {}
    saida = copy.deepcopy(PADRAO)
    for bloco, valores in gravado.items():
        if bloco in saida and isinstance(valores, dict):
            saida[bloco].update(valores)
        elif bloco == "grupos_info" and isinstance(valores, list):
            saida[bloco] = copy.deepcopy(valores)
    return saida


def validar(prefs) -> dict:
    """A cópia limpa das preferências; levanta ValueError se algo não fizer sentido."""
    p = copy.deepcopy(PADRAO)
    for bloco in p:
        if bloco == "grupos_info":
            continue
        novo = (prefs or {}).get(bloco, {})
        if not isinstance(novo, dict):
            raise ValueError(f"{bloco}: bloco inválido")
        p[bloco].update(novo)
    grupos = copy.deepcopy((prefs or {}).get("grupos_info", p["grupos_info"]))
    if not (isinstance(grupos, list) and all(len(g) == 2 and isinstance(g[0], str) and isinstance(g[1], list) for g in grupos)):
        raise ValueError("os grupos das informações do projeto estão inválidos")
    p["grupos_info"] = grupos
    u = p["unidades"]
    if u["comprimento"] not in UNIDADES:
        raise ValueError("unidade de comprimento desconhecida")
    if not (isinstance(u["casas"], int) and 0 <= u["casas"] <= 4 and isinstance(u["angulo_casas"], int)
            and 0 <= u["angulo_casas"] <= 3):
        raise ValueError("as casas decimais ficam entre 0 e 4 (ângulos: 0 a 3)")
    r = p["referencia"]
    for chave in ("cota_zero", "norte"):
        if not (isinstance(r[chave], (int, float)) and math.isfinite(r[chave])):
            raise ValueError("a referência precisa ser numérica")
    for chave, v in p["info"].items():
        if not isinstance(v, str):
            raise ValueError(f"{chave}: texto esperado")
    padroes = p["padroes"]
    if not isinstance(padroes, dict):
        raise ValueError("padrões inválidos")
    for tipo, params in padroes.items():
        if tipo not in E.TIPOS:
            raise ValueError(f"tipo desconhecido nos padrões: {tipo}")
        modelo = {**E.COMUNS, **E.TIPOS[tipo][3]}
        for nome, valor in params.items():
            if nome not in modelo:
                raise ValueError(f"{tipo} não tem o parâmetro «{nome}»")
            alvo = modelo[nome]
            if alvo is not None and isinstance(alvo, bool) != isinstance(valor, bool):
                raise ValueError(f"{tipo}.{nome}: valor do tipo errado")
            if isinstance(alvo, (int, float)) and not isinstance(alvo, bool) and not (
                    isinstance(valor, (int, float)) and math.isfinite(valor)):
                raise ValueError(f"{tipo}.{nome}: número esperado")
            if isinstance(alvo, str) and not isinstance(valor, str):
                raise ValueError(f"{tipo}.{nome}: texto esperado")
    return p


def gravar(cena, historia, prefs):
    p = validar(prefs)
    d = E.projeto(cena)
    d[CHAVE_PREFS] = p
    E._executar(historia, SetPluginDataCommand(E.CHAVE, d))
    return p


# ---- padrões em texto: «parede.espessura = 0.15» ----------------------------------------
def padroes_em_texto(padroes) -> str:
    return "\n".join(f"{t}.{n} = {v}" for t, ps in sorted(padroes.items()) for n, v in sorted(ps.items()))


def padroes_de_texto(texto) -> dict:
    saida = {}
    for numero, linha in enumerate((texto or "").splitlines(), 1):
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        m = re.fullmatch(r"(\w+)\.(\w+)\s*=\s*(.+)", linha)
        if not m:
            raise ValueError(f"linha {numero}: use «tipo.parâmetro = valor»")
        tipo, nome, bruto = m.groups()
        bruto = bruto.strip()
        if bruto.lower() in ("true", "verdadeiro", "sim"):
            valor = True
        elif bruto.lower() in ("false", "falso", "não", "nao"):
            valor = False
        else:
            try:
                valor = float(bruto.replace(",", "."))
                valor = int(valor) if isinstance(E.TIPOS.get(tipo, ("", "", "", {}))[3].get(nome), int) and \
                    not isinstance(E.TIPOS[tipo][3][nome], bool) and valor == int(valor) else valor
            except ValueError:
                valor = bruto.strip("\"'")
        saida.setdefault(tipo, {})[nome] = valor
    return saida


def aplicar_padroes(parametros, prefs):
    """Põe os padrões do projeto nos parâmetros que as ferramentas usam (ignora o que não existe mais)."""
    for tipo, params in prefs.get("padroes", {}).items():
        if tipo in parametros:
            parametros[tipo].update({k: v for k, v in params.items() if k in parametros[tipo]})


# ---- formatação com as unidades do projeto --------------------------------------------------
def comprimento(prefs, metros) -> str:
    u = prefs["unidades"]
    fator, sufixo = UNIDADES[u["comprimento"]]
    return f"{metros * fator:.{u['casas']}f} {sufixo}"


def cota_do_projeto(prefs, z) -> str:
    """Cota relativa ao zero do projeto, nas unidades escolhidas."""
    return comprimento(prefs, z - prefs["referencia"]["cota_zero"])


def angulo(prefs, graus) -> str:
    return f"{graus:.{prefs['unidades']['angulo_casas']}f}°"


# ---- ambiente de trabalho --------------------------------------------------------------------
def perfil_do_usuario(parametros, regua, snaps_off) -> dict:
    """Só o que o usuário mudou em relação ao padrão de cada ferramenta."""
    base = {t: {**E.COMUNS, **E.TIPOS[t][3]} for t in E.TIPOS}
    mudou = {}
    for tipo, valores in parametros.items():
        dif = {k: v for k, v in valores.items() if k in base[tipo] and v != base[tipo][k] and isinstance(
            v, (bool, int, float, str, type(None)))}
        if dif:
            mudou[tipo] = dif
    return {"parametros": mudou, "regua": regua, "snaps_desligados": sorted(snaps_off)}


def validar_perfil(perfil) -> dict:
    if not isinstance(perfil, dict):
        raise ValueError("arquivo de ambiente inválido")
    saida = {"parametros": {}, "regua": perfil.get("regua"), "snaps_desligados": list(perfil.get("snaps_desligados", []))}
    if saida["regua"] is not None and saida["regua"] not in UNIDADES:
        raise ValueError("unidade da régua desconhecida")
    if not isinstance(perfil.get("parametros", {}), dict):
        raise ValueError("parâmetros inválidos no ambiente")
    for tipo, valores in perfil.get("parametros", {}).items():
        if tipo not in E.TIPOS or not isinstance(valores, dict):
            raise ValueError(f"tipo desconhecido no ambiente: {tipo}")
        saida["parametros"][tipo] = {k: v for k, v in valores.items() if k in {**E.COMUNS, **E.TIPOS[tipo][3]}}
    return saida


def aplicar_perfil(perfil, parametros):
    """Restaura os padrões e aplica o perfil: devolve (unidade da régua ou None, snaps desligados ou None)."""
    perfil = validar_perfil(perfil)
    for tipo in parametros:
        parametros[tipo].clear()
        parametros[tipo].update({**E.COMUNS, **E.TIPOS[tipo][3]})
    for tipo, valores in perfil["parametros"].items():
        parametros[tipo].update(valores)
    return perfil["regua"], (perfil["snaps_desligados"] if "snaps_desligados" in perfil else None)


def _arquivo(pasta, nome):
    limpo = re.sub(r"[^\w\- ]", "_", nome).strip()
    if not limpo:
        raise ValueError("dê um nome ao ambiente")
    return Path(pasta) / f"{limpo}.json"


def salvar_perfil(pasta, nome, perfil):
    Path(pasta).mkdir(parents=True, exist_ok=True)
    destino = _arquivo(pasta, nome)
    destino.with_suffix(".tmp").write_text(json.dumps(perfil, ensure_ascii=False, indent=1), encoding="utf-8")
    destino.with_suffix(".tmp").replace(destino)
    return destino


def listar_perfis(pasta) -> list:
    """Nomes: os incluídos e os salvos pelo usuário."""
    salvos = sorted(p.stem for p in Path(pasta).glob("*.json")) if Path(pasta).is_dir() else []
    return list(INCLUIDOS) + [s for s in salvos if s not in INCLUIDOS]


def carregar_perfil(pasta, nome) -> dict:
    arq = _arquivo(pasta, nome)
    if arq.is_file():
        try:
            return json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ValueError(f"não consegui ler o ambiente «{nome}»") from None
    if nome in INCLUIDOS:
        return INCLUIDOS[nome]
    raise ValueError(f"não existe o ambiente «{nome}»")


def excluir_perfil(pasta, nome):
    if nome in INCLUIDOS:
        raise ValueError("os ambientes que acompanham o programa não se excluem")
    arq = _arquivo(pasta, nome)
    if not arq.is_file():
        raise ValueError(f"não existe o ambiente «{nome}»")
    arq.unlink()
