# SPDX-License-Identifier: GPL-3.0-or-later
"""O texto e os desenhos dos tutoriais passo a passo; a janela que os mostra está em ``tutorial``.

Um tutorial é ``(resumo, [passo])`` e um passo é ``(texto, desenho, espera)``. ``espera`` é o que faz o
guia avançar sozinho: "clique" na vista, "feito" (o comando mudou o modelo), "selecao", "comando" (o
botão foi clicado), "ok" (a janela do comando foi confirmada) ou "" (só com «Próximo»).

``desenho``: "comando" | "cena nome n" | "barra título|campo|campo*" | "janela título|campo*|[Botão]" |
"teclas Ctrl+Z" | "menu A|B" | "arquivo .ifc". O asterisco destaca o item.
"""
from __future__ import annotations

#: Desenhos na grade de 100 x 60: «fundo; passo 1; passo 2…», formas separadas por vírgula.
#: W parede, L linha, D tracejado, F face, X furo, V vão, E círculo (x y raio), A arco (x y raio início fim),
#: S seta, T texto (_ é espaço e ~ é vírgula), C clique numerado, M cursor, Q seleção
_SALA = "W 20 50 20 12 75 12 75 50 20 50"
_FACE = "F 20 50 20 12 76 12 76 50"
CENAS = {
    "parede": ";C 18 48;W 18 48 18 14, C 18 14;W 18 14 78 14, C 78 14;W 78 14 78 48, M 78 48",
    "encadeada": ";C 16 46;L 16 46 30 16, C 30 16;L 30 16 82 16, C 82 16;L 82 16 82 46, M 82 46",
    "contorno": ";C 20 46;L 20 46 24 14, C 24 14;L 24 14 76 12 80 44, C 76 12, C 80 44;F 20 46 24 14 76 12 80 44, M 20 46",
    "retangular": ";C 20 46;F 20 46 20 14 78 14 78 46, D 20 46 78 14, C 78 14",
    "rotacionado": ";C 18 36;L 18 36 62 50, C 62 50;F 18 36 62 50 70 23 26 9, C 70 23",
    "reta": ";C 18 40;W 18 40 82 22, C 82 22",
    "dois_pontos": ";C 18 42;L 18 42 82 20, C 82 20",
    "tres_pontos": ";C 18 46;L 18 46 50 20, C 50 20;L 50 20 82 46, C 82 46",
    "arco_centro": ";C 50 48;D 50 48 20 48, C 20 48;A 50 48 30 0 180, C 80 48",
    "arco_tres": ";C 20 48;C 50 18;A 50 48 30 0 180, C 80 48",
    "arco_tangente": ";C 20 48;S 20 48 20 22, C 20 22;A 50 48 30 0 180, C 80 48",
    "trapezoidal": ";C 16 32;F 16 29 84 18 84 46 16 35, C 84 32",
    "um_ponto": _SALA + ";F 42 24 58 24 58 38 42 38, C 50 31",
    "porta": "W 14 36 86 36;V 40 36 60 36, L 40 36 40 16, A 40 36 20 0 90, C 50 36",
    "janela": "W 14 34 86 34;V 38 34 62 34, L 38 32 62 32, L 38 36 62 36, C 50 34",
    "pilar": "D 50 6 50 56, D 12 32 88 32;F 42 24 58 24 58 40 42 40, C 50 32",
    "pilar_dois": ";C 38 44;F 38 44 38 18 62 18 62 44, C 62 18",
    "pilar_girado": ";F 38 30 50 24 56 36 44 42, C 47 33;D 47 33 80 16, C 80 16",
    "pilar_alinhado": "W 12 38 88 38;F 42 34 56 34 56 50 42 50, C 49 38",
    "viga": "F 12 26 22 26 22 36 12 36, F 78 26 88 26 88 36 78 36;C 17 31;W 17 31 83 31, C 83 31",
    "ambiente": _SALA + ";F 23 47 23 15 72 15 72 47, T 40 42 Sala, C 48 28",
    "por_paredes": _SALA + ";C 20 30, C 48 12, C 75 30, C 48 50;F 20 50 20 12 75 12 75 50",
    "trelica": ";C 12 46;L 12 46 88 46 50 16 12 46, L 31 46 31 31 50 46 50 16, L 50 46 69 31 69 46, C 88 46",
    "vagas": ";C 12 46;L 12 46 88 46, L 12 18 12 46, L 31 18 31 46, L 50 18 50 46, L 69 18 69 46, L 88 18 88 46, C 88 46",
    "telhado": "D 22 46 22 16 74 16 74 46 22 46;C 16 52;F 16 52 16 10 80 10 80 52, L 16 52 36 31 60 31 80 52, L 16 10 36 31, "
               "L 80 10 60 31, C 80 10",
    "escada": ";C 16 32;F 16 22 84 22 84 42 16 42, L 30 22 30 42, L 43 22 43 42, L 56 22 56 42, L 70 22 70 42, S 16 32 78 32, C 78 32",
    "rampa": ";C 16 32;F 16 22 84 22 84 42 16 42, S 16 32 78 32, T 42 18 sobe, C 78 32",
    "luminaria": _SALA + ";E 48 31 8, L 42 25 54 37, L 54 25 42 37, C 48 31",
    "rodape": _SALA + ";L 24 46 24 16 71 16 71 46 24 46, C 48 30",
    "janela_canto": "W 24 54 24 16 84 16;V 24 32 24 16 44 16, L 24 32 24 16 44 16, C 38 16",
    "malha": ";C 14 44, T 18 52 0~00;L 14 44 34 14, C 34 14, C 74 12;L 14 44 84 46 74 12 34 14 14 44, L 34 14 84 46, M 84 46",
    "volume": ";C 16 48;L 16 48 30 36, C 30 36;L 30 36 76 36 62 48, C 76 36, C 62 48;F 16 48 62 48 62 20 16 20, "
              "F 16 20 30 8 76 8 62 20, F 62 48 76 36 76 8 62 20",
    "na_laje": _FACE + ";L 20 50 20 12 76 12 76 50 20 50, L 23 47 23 15 73 15 73 47 23 47, C 48 30",
    "furo": "F 12 54 12 8 88 8 88 54;C 36 42;X 36 42 36 20 64 20 64 42, C 64 20",
    "furo_circular": "F 12 54 12 8 88 8 88 54;C 50 31;E 50 31 16, C 66 31",
    "furo_poligonal": "F 12 54 12 8 88 8 88 54;C 34 44;L 34 44 38 18 64 20, C 38 18, C 64 20;X 34 44 38 18 64 20 68 42, M 34 44",
    "editar_furo": "F 12 54 12 8 88 8 88 54, X 30 40 30 24 48 24 48 40;Q 9 5 91 57, M 76 46;X 58 40 58 20 80 20 80 40, S 40 32 62 32",
    "perimetro": _FACE + ";Q 17 9 79 53, M 60 40;F 76 50 76 12 90 12 90 50, S 70 30 90 30",
    "selecao": "W 16 44 84 44, W 16 44 16 14;Q 12 39 88 49, M 60 44;T 40 30 pronto",
    "selecao_laje": _FACE + ";Q 17 9 79 53, M 50 34",
    "selecao_vao": "W 14 36 86 36, V 40 36 60 36, L 40 36 40 16, A 40 36 20 0 90;Q 36 12 64 40, M 52 26",
    "selecao_telhado": "F 16 52 16 10 80 10 80 52, L 16 52 36 31 60 31 80 52, L 16 10 36 31, L 80 10 60 31;Q 13 7 83 55, M 50 40",
    "selecao_trelica": "L 12 46 88 46 50 16 12 46, L 31 46 31 31 50 46 50 16, L 50 46 69 31 69 46;Q 9 12 91 50, M 60 40",
    "selecao_varias": _SALA + ";Q 14 6 82 56, D 14 56 82 6, M 82 6",
    "selecao_massa": "F 16 48 62 48 62 20 16 20, F 16 20 30 8 76 8 62 20, F 62 48 76 36 76 8 62 20;Q 12 5 80 52, M 40 34",
    "massa_andares": "D 16 48 62 48 62 20 16 20 16 48;F 16 48 62 48 76 36 30 36;F 16 34 62 34 76 22 30 22, F 16 20 62 20 76 8 30 8",
    "deslocar": "W 16 44 84 44;Q 12 39 88 49, M 64 44;W 16 20 84 20, S 50 42 50 25",
    "estender": "W 80 8 80 54, W 14 30 48 30;Q 10 25 52 35, M 40 30;C 80 30;W 48 30 80 30",
    "anexar_topo": "F 10 8 90 8 90 14 10 14, W 30 52 30 28, W 70 52 70 28;Q 25 25 75 55, M 70 42;C 50 11;W 30 28 30 16, W 70 28 70 16",
    "anexar_base": "F 10 48 90 48 90 54 10 54, W 30 8 30 32, W 70 8 70 32;Q 25 5 75 35, M 70 20;C 50 51;W 30 32 30 46, W 70 32 70 46",
    "pavimentos": "F 20 48 80 48 80 52 20 52, W 24 46 24 34, W 76 46 76 34;Q 17 30 83 55, M 60 44;F 20 24 80 24 80 28 20 28, "
                  "W 24 22 24 10, W 76 22 76 10, S 50 44 50 16",
    "hospedar": "W 14 36 86 36;Q 10 31 90 41, M 62 36;L 14 30 86 30 86 27 14 27 14 30",
    "unir": "W 16 40 48 40, W 56 54 56 12;Q 11 8 62 57, M 56 26;W 48 40 56 40",
    "separar": "W 16 40 56 40, W 56 54 56 12;Q 11 8 62 57, M 56 26;V 47 40 51 40",
    "agrupar": "W 16 46 16 14, W 16 14 50 14, W 60 30 84 30;Q 11 9 89 51, M 70 30;D 9 7 91 7 91 53 9 53 9 7",
    "trechos": "W 16 46 16 14 80 14 80 46;Q 11 9 85 51, M 50 14;V 16 20 16 23, V 74 14 77 14, C 16 34, C 46 14, C 80 32",
    "matriz": "F 10 26 22 26 22 38 10 38;Q 7 22 25 42, M 16 32;F 32 26 44 26 44 38 32 38, F 54 26 66 26 66 38 54 38, "
              "F 76 26 88 26 88 38 76 38, S 16 48 84 48",
    "espelhar": "W 14 14 14 46 40 46;Q 9 9 44 51, M 30 46;D 50 4 50 56, W 86 14 86 46 60 46",
    "alinhar": "F 20 8 50 8 50 18 20 18, F 36 26 66 26 66 36 36 36, F 46 44 80 44 80 54 46 54;Q 16 4 84 58, M 66 50;D 20 2 20 58, "
               "S 36 31 22 31, S 46 49 22 49",
    "aparar": "W 14 44 58 44, W 76 28 76 8;Q 10 4 81 49, M 76 18;W 58 44 76 44 76 28",
    "dividir": "W 12 32 88 32;Q 8 27 92 37, M 70 32;V 48 32 52 32, L 50 18 50 46",
    "espelhar_vao": "W 14 36 86 36, V 40 36 60 36;Q 36 12 64 40, M 52 26;L 60 36 60 16, A 60 36 20 90 180",
    "corte": _SALA + ";C 8 30;D 8 30 90 30, C 90 30;S 48 30 48 18, C 48 14",
    "elevacao": "W 20 42 20 10 75 10 75 42 20 42;C 14 52;D 14 52 84 52, C 84 52;S 48 52 48 34, C 48 30",
    "corte_mover": _SALA + ", D 8 30 90 30;S 48 30 48 44, M 48 44",
    "corte3d": "F 16 48 62 48 62 20 16 20, F 16 20 30 8 76 8 62 20, F 62 48 76 36 76 8 62 20;C 34 6;D 34 6 34 56, C 34 56;S 34 32 50 32, C 52 32",
    "cota": "W 20 46 80 46;C 20 46;C 80 46;L 20 46 20 18, L 80 46 80 18, L 20 22 80 22, T 43 18 6~00, C 50 22",
    "cotas_auto": _SALA + ";L 20 4 75 4, L 20 2 20 6, L 75 2 75 6, L 86 12 86 50, L 84 12 88 12, L 84 50 88 50",
    "angulo": "L 16 48 84 48, L 16 48 66 10;C 16 48;C 74 48;C 56 18;A 16 48 28 0 37, C 42 39",
    "raio": "E 50 31 22;C 50 31;L 50 31 66 16, C 66 16",
    "diametro": "E 50 31 22;C 50 31;L 34 46 66 16, C 66 16",
    "arco_cota": "A 50 46 34 0 180;C 50 46;C 84 46;C 16 46, D 84 46 50 46 16 46",
    "nivel": "L 10 42 90 42;L 50 42 45 35 55 35 50 42, T 58 36 +0~00, C 50 42",
    "chamada": _SALA + ";C 20 34;L 20 34 40 24 62 24, T 42 21 texto, C 62 24",
    "texto": _SALA + ";T 36 32 Texto, C 34 32",
    "inclinacao": ";C 18 18;S 18 18 82 44, T 52 26 i_%, C 82 44",
    "seta": ";C 18 32;S 18 32 82 32, T 42 26 sobe, C 82 32",
    "nuvem": ";C 20 46;A 27 14 7 0 180, A 41 14 7 0 180, A 55 14 7 0 180, A 69 14 7 0 180, L 20 14 20 46 76 46 76 14, C 76 14",
    "curvas": "L 8 12 40 8 92 16, L 8 26 46 20 92 30, L 8 40 50 34 92 44;C 50 54;D 50 54 50 4, T 54 20 102, T 54 34 101, C 50 4",
    "ambientes_cor": _SALA + ", W 48 12 48 50;F 23 47 23 15 46 15 46 47, T 28 32 Sala;X 51 47 51 15 72 15 72 47, T 53 32 Quarto",
    "legenda": _SALA + ";F 80 14 85 14 85 19 80 19, T 87 19 Sala, X 80 26 85 26 85 31 80 31, T 87 31 Qto, C 80 12",
    "chanfro": "F 24 12 70 12 70 50 24 50;L 70 12 70 50, C 70 12;X 58 8 74 8 74 24 70 24 58 12, L 58 12 70 24",
    "revolver": "D 50 4 50 56;L 50 50 66 50 58 30 64 12 50 12, C 58 30;C 50 6, C 50 54;F 34 50 66 50 58 30 64 12 36 12 42 30",
    "centro_clique": "D 50 4 50 56, D 8 50 92 50;C 50 50;F 36 50 64 50 56 30 62 12 38 12 44 30",
    "mover": "F 12 32 32 32 32 50 12 50;C 22 41;F 62 10 82 10 82 28 62 28, S 22 41 70 20, C 72 19",
    "girar": "F 30 40 62 40 62 50 30 50;C 30 50;D 30 50 86 50, A 30 50 34 0 50, C 52 24",
    "escala": "F 24 24 56 24 56 50 24 50;C 56 24;F 24 12 72 12 72 50 24 50, S 56 24 70 13",
    "puxar": "F 20 50 60 50 60 40 20 40, F 20 40 34 28 74 28 60 40, F 60 50 74 38 74 28 60 40;C 47 34;F 20 40 60 40 60 20 20 20, "
             "F 20 20 34 8 74 8 60 20, F 60 40 74 28 74 8 60 20, S 47 34 47 12",
    "seguir": "L 20 50 20 14 80 14;F 14 46 26 46 26 54 14 54, C 20 50;L 14 50 14 8 80 8, L 26 50 26 20 80 20, S 20 50 20 24",
    "paralela": "F 20 50 20 12 76 12 76 50;C 20 32;X 28 43 28 19 68 19 68 43, S 20 32 28 32",
    "circulo": ";C 50 31;E 50 31 20, D 50 31 70 31, C 70 31",
    "arco": ";C 20 46;D 20 46 80 46, C 80 46, A 50 46 30 0 180, C 50 16",
    "livre": ";C 14 40;L 14 40 24 22 36 18 46 30 58 42 72 36 84 16, M 84 16",
    "solidos": "F 16 22 52 22 52 50 16 50, F 42 10 84 10 84 38 42 38;C 26 42;C 74 18;D 12 6 88 6 88 54 12 54 12 6",
    "subtracao": "F 14 20 58 20 58 52 14 52, F 42 10 84 10 84 36 42 36;C 76 18;C 24 44;X 42 8 88 8 88 36 42 36, L 42 20 42 36 58 36",
    "vao_solido": "F 14 10 86 10 86 52 14 52;C 36 42;X 36 42 36 20 62 20 62 42, C 62 20",
    "pintar": _FACE + ";X 20 50 20 12 48 12 48 50, M 34 32;F 20 50 20 12 48 12 48 50",
    "borracha": "L 16 46 84 46, L 16 30 84 30;M 50 30;V 30 30 70 30",
    "medir": "W 20 42 80 42;C 20 42;D 20 42 80 42, T 42 34 6~00_m, C 80 42",
    "camera": _SALA + ";C 48 42;S 48 42 48 20, D 48 42 32 18, D 48 42 64 18",
    "passeio": _SALA + ", V 20 28 20 38, E 48 32 4;S 48 32 48 18, S 48 32 62 32, S 48 32 48 46, S 48 32 34 32;S 34 32 14 33",
    "folhas": "W 12 36 88 36, V 40 36 60 36, L 40 36 60 36;M 50 36;L 40 36 40 16, A 40 36 20 0 90",
    "dois_planos": "F 20 12 76 12 76 50 20 50;Q 16 8 80 54, M 60 40;D 48 2 48 58, V 48 12 48 50",
    "converter": "L 16 46 16 14 78 14 78 46;Q 12 10 82 50, M 60 14;W 16 46 16 14 78 14 78 46",
}


def _c(nome, n):
    return f"cena {nome} {n}"


def _ok(texto, titulo, *campos, botao="OK", espera="ok"):
    return texto, "janela " + "|".join((titulo, *campos, f"[{botao}]*")), espera


def _sel(texto, nome="selecao"):
    return texto, _c(nome, 1), "selecao"


def _arq(texto, ext):
    return texto, "arquivo " + ext, ""


CMD = ("Com a seleção feita, clique no comando.", "comando", "comando")
DESFAZ = ("Confira o resultado. Ctrl+Z desfaz.", "teclas Ctrl+Z", "")
EDITAR = ("Para mudar depois, use a Seta, clique no elemento, altere os valores na barra de edição e clique em Aplicar.",
          "barra Editar|[Aplicar]*|Base|Topo", "")
_LISTA = ("Confira as linhas. «Exportar CSV…» grava a lista para abrir no Excel.", "janela Lista|Nome|Medidas|Área|[Exportar CSV…]*", "")

# ---- ferramentas de Projeto: preparo de cada tipo + cliques do método escolhido ------------------------------
#: tipo -> (resumo, campos da barra, texto do preparo)
ELEMENTOS = {
    "parede": ("Desenha paredes clicando os cantos. Cada trecho vira uma parede, e elas se unem nos encontros.",
               "Método*|Referência|Estrutura|Espessura|Altura", "Na barra acima do desenho, escolha o método, a espessura e a altura."),
    "laje": ("Desenha uma laje pelo contorno.", "Método*|Plano|Estrutura|Espessura|Nível",
             "Na barra, escolha o método, a espessura e o plano de referência (topo ou base)."),
    "porta": ("Coloca uma porta: o vão se abre sozinho na parede.", "Largura*|Altura*", "Na barra, confira a largura e a altura da porta."),
    "janela": ("Coloca uma janela: o vão se abre sozinho na parede.", "Largura*|Altura*|Peitoril",
               "Na barra, confira a largura, a altura e o peitoril."),
    "pilar": ("Coloca pilares retangulares, circulares ou de perfil metálico.", "Encaixe*|Seção|Largura|Profundidade|Altura",
              "Na barra, escolha a seção e as medidas. O Encaixe diz que ponto do pilar cai no clique."),
    "viga": ("Desenha vigas entre apoios.", "Método*|Referência|Seção|Largura|Profundidade|Topo", "Na barra, escolha a seção, as medidas e o topo da viga."),
    "ambiente": ("Cria um ambiente com nome, número, área, perímetro e acabamentos.", "Método*|Nome|Número",
                 "Deixe aberta a planta do pavimento. Na barra, o método «por ambiente» acha o contorno pelas paredes."),
    "trelica": ("Cria uma treliça plana entre dois apoios.", "Sistema*|Forma|Altura|Painéis",
                "Na barra, escolha o sistema (Pratt, Howe, Warren…), a forma e a altura."),
    "estacionamento": ("Desenha uma fileira de vagas.", "Largura*|Comprimento*|Ângulo|Vagas PCD",
                       "Na barra, confira as medidas e o ângulo das vagas."),
    "telhado": ("Cria o telhado com a forma, a inclinação e o beiral escolhidos.", "Método*|Forma|Inclinação|Beiral",
                "Na barra, escolha o método, a forma e a inclinação."),
    "escada": ("Cria a escada e calcula os degraus pela altura.", "Tipo*|Material|Largura|Altura|Guarda-corpo",
               "Na barra, escolha o tipo, o material e a largura. Ela mostra quantos degraus resultam e o valor de 2e + p."),
    "rampa": ("Cria uma rampa pela direção da subida.", "Largura*|Altura*|Inclinação", "Na barra, confira a largura e a altura a vencer."),
    "luminaria": ("Coloca luminárias no forro, na parede ou no piso.", "Modelo*|Potência|Elevação",
                  "Na barra, escolha o modelo. Arandela e refletor encostam na parede mais próxima."),
    "objeto": ("Coloca móveis, louças e outros objetos.", "Peça*|Largura|Profundidade|Altura",
               "Na barra, escolha a peça e as medidas. A Biblioteca, à direita, tem mais opções."),
    "moldura": ("Aplica rodapé ou rodateto seguindo as paredes.", "Método*|Modelo|[Perfil e modelos…]",
                "Na barra, escolha o método e o modelo. «Em todos os ambientes» aplica no projeto inteiro."),
    "cortina": ("Cria uma parede cortina com montantes, travessas e vidro.", "Método*|Altura|Montantes|Travessas",
                "Na barra, escolha o método, a altura e a divisão dos painéis."),
    "janela_canto": ("Coloca duas janelas ligadas no canto de duas paredes.", "Largura*|Altura|Peitoril", "Na barra, confira as larguras, a altura e o peitoril."),
    "membrana": ("Cria uma cobertura fina: plana, em abóbada ou em cúpula.", "Método*|Curvatura|Flecha|Elevação",
                 "Na barra, escolha o método, a curvatura e a elevação."),
    "malha": ("Cria o terreno a partir de pontos com cota.", "Método*|Cota do ponto|Curvas",
              "Deixe o método em «por pontos». Na planta, digite na barra a cota antes de clicar cada ponto."),
    "morph": ("Cria um volume livre a partir de um contorno.", "Método*|Altura", "Na barra, escolha o método e a altura do volume."),
    "massa": ("Cria um volume de estudo dividido em andares.", "Método*|Altura|Altura do andar", "Na barra, escolha o método e a altura da massa."),
    "subregiao": ("Muda o material de uma parte do terreno.", "Método*|Material",
                  "É preciso ter um terreno. Na barra, escolha o método e o material."),
    "divisa": ("Desenha o lote e calcula a área e o perímetro.", "Método*|Recuo", "Na barra, escolha o método e o recuo."),
    "guarda": ("Cria guarda-corpos e corrimãos.", "Método*|Modelo|Altura", "Na barra, escolha o método e o modelo."),
}


def _varios(primeiro, seguintes, fim, nome="contorno"):
    return [(primeiro, _c(nome, 1), "clique"),
            (seguintes + " Para uma medida exata, aponte a direção, digite o valor e tecle Enter. Backspace volta um ponto.", _c(nome, 3), ""),
            (fim, _c(nome, CENAS[nome].count(";")), "feito")]


_FECHA = "Tecle Enter, dê dois cliques ou clique no primeiro ponto para terminar."
_CONTORNO = _varios("Clique o primeiro canto do contorno.", "Clique os outros cantos, em ordem.", _FECHA)
_RET = [("Clique o primeiro canto.", _c("retangular", 1), "clique"), ("Clique o canto oposto.", _c("retangular", 2), "feito")]
#: método da ferramenta -> passos; (tipo, método) vale mais que o método sozinho
METODOS = {
    "poligonal": _CONTORNO, "encadeada": _varios("Clique o começo.", "Clique os outros pontos, em ordem.",
                                                 "Tecle Enter para terminar, ou clique no primeiro ponto para fechar.", "encadeada"),
    ("parede", "poligonal"): _varios("Clique o primeiro canto da parede.", "Clique os outros cantos, um a um.",
                                     "Tecle Enter ou dê dois cliques para terminar. Clicar no primeiro ponto fecha o contorno.", "parede"),
    ("viga", "poligonal"): [("Clique o início da viga, no eixo do apoio.", _c("viga", 1), "clique"),
                            ("Clique o fim. A próxima viga continua daí; Esc encerra a sequência.", _c("viga", 2), "feito")],
    ("cortina", "poligonal"): _varios("Clique o começo da parede cortina.", "Clique os outros pontos.",
                                      "Tecle Enter para terminar, ou clique no primeiro ponto para fechar.", "encadeada"),
    "retangular": _RET,
    ("telhado", "retangular"): [("Clique um canto do telhado. Vale o canto de uma parede.", _c("telhado", 1), "clique"),
                                ("Clique o canto oposto.", _c("telhado", 2), "feito")],
    "retangular rotacionado": [("Clique o começo de um lado.", _c("rotacionado", 1), "clique"),
                               ("Clique o fim desse lado.", _c("rotacionado", 2), "clique"),
                               ("Clique para dar a largura.", _c("rotacionado", 3), "feito")],
    "reta": [("Clique o início da parede.", _c("reta", 1), "clique"),
             ("Clique o fim, ou digite o comprimento e tecle Enter.", _c("reta", 2), "feito")],
    "curva: centro e raio": [("Clique o centro do arco.", _c("arco_centro", 1), "clique"),
                             ("Clique o início do arco. A distância até o centro é o raio.", _c("arco_centro", 2), "clique"),
                             ("Clique o fim. Clicar de novo no início fecha o círculo.", _c("arco_centro", 3), "feito")],
    "curva: três pontos": [("Clique o início da curva.", _c("arco_tres", 1), "clique"),
                           ("Clique um ponto por onde a curva passa.", _c("arco_tres", 2), "clique"),
                           ("Clique o fim.", _c("arco_tres", 3), "feito")],
    "curva: tangente": [("Clique o início da curva.", _c("arco_tangente", 1), "clique"),
                        ("Clique a direção em que a curva sai.", _c("arco_tangente", 2), "clique"),
                        ("Clique o fim do arco.", _c("arco_tangente", 3), "feito")],
    "trapezoidal": [("Clique o início. Ali vale a «espessura» da barra.", _c("trapezoidal", 1), "clique"),
                    ("Clique o fim. Ali vale a «espessura no fim».", _c("trapezoidal", 2), "feito")],
    "contorno": _CONTORNO,
    "por paredes": [("Clique nas paredes que fecham o recinto.", _c("por_paredes", 1), ""),
                    _ok("Tecle Enter. Na janela, escolha o contorno, piso ou teto e a espessura, e confirme.", "Laje por paredes",
                        "Contorno", "Criar", "Espessura", espera="feito")],
    "furo retangular": [("Clique um canto do furo, sobre a laje.", _c("furo", 1), "clique"), ("Clique o canto oposto.", _c("furo", 2), "feito")],
    "furo poligonal": _varios("Clique o primeiro canto do furo, sobre a laje.", "Clique os outros cantos.", _FECHA, "furo_poligonal")[:2]
    + [(_FECHA, _c("furo_poligonal", 3), "feito")],
    "furo circular": [("Clique o centro do furo, sobre a laje.", _c("furo_circular", 1), "clique"),
                      ("Clique a borda do círculo.", _c("furo_circular", 2), "feito")],
    "simples": [("Clique a posição do pilar. O contorno aparece no cursor antes do clique.", _c("pilar", 1), "feito")],
    "dois cliques": [("Clique um canto da seção.", _c("pilar_dois", 1), "clique"),
                     ("Clique o canto oposto: os dois cliques dão as medidas.", _c("pilar_dois", 2), "feito")],
    "rotacionado": [("Clique a posição do pilar.", _c("pilar_girado", 1), "clique"),
                    ("Clique a direção para girá-lo.", _c("pilar_girado", 2), "feito")],
    "alinhado": [("Clique junto à parede ou à borda da laje: o pilar encosta nela.", _c("pilar_alinhado", 1), "feito")],
    "por ambiente": [("Clique dentro do ambiente, longe das paredes.", _c("rodape", 1), "feito")],
    ("ambiente", "por ambiente"): [("Clique dentro do recinto fechado por paredes. Se nada for encontrado, confira se elas fecham o cômodo.",
                                    _c("ambiente", 1), "feito")],
    "contorno da laje": [("Clique sobre a laje: o guarda-corpo segue a borda dela.", _c("na_laje", 1), "feito")],
    "por pontos": _varios("Clique o primeiro ponto do terreno.", "Clique os outros pontos, cada um com a sua cota.",
                          "Tecle Enter: o programa liga os pontos e forma o terreno.", "malha"),
    "platô retangular": [("Clique um canto do platô, sobre o terreno.", _c("retangular", 1), "clique"),
                         ("Clique o canto oposto. O rodapé mostra os volumes de corte e aterro.", _c("retangular", 2), "feito")],
    "platô poligonal": _CONTORNO,
    # os que não têm método na barra
    "porta": [("Clique sobre a parede, do lado para onde fica a face da porta.", _c("porta", 1), "feito")],
    "janela": [("Clique sobre a parede, no lugar da janela.", _c("janela", 1), "feito")],
    "janela_canto": [("Clique numa parede, perto do canto em que ela encontra a outra.", _c("janela_canto", 1), "feito")],
    "trelica": [("Clique o primeiro apoio.", _c("trelica", 1), "clique"), ("Clique o segundo apoio.", _c("trelica", 2), "feito")],
    "estacionamento": [("Clique o início da fileira.", _c("vagas", 1), "clique"),
                       ("Clique o fim. As vagas ficam do lado esquerdo da linha.", _c("vagas", 2), "feito")],
    "escada": [("Clique o pé da escada.", _c("escada", 1), "clique"), ("Clique a direção da subida.", _c("escada", 2), "feito")],
    "rampa": [("Clique o pé da rampa.", _c("rampa", 1), "clique"), ("Clique a direção da subida.", _c("rampa", 2), "feito")],
    "luminaria": [("Clique o lugar da luminária.", _c("luminaria", 1), "feito")],
    "objeto": [("Clique o lugar do objeto.", _c("um_ponto", 1), "feito")],
}
#: nestes o contorno vira volume
for _t in ("massa", "morph"):
    METODOS[_t, "poligonal"] = _varios("Clique o primeiro canto do volume.", "Clique os outros cantos.", _FECHA, "volume")
DEPOIS = {
    "parede": ("Com a Seta, clique na parede para abrir a janela de edição. Portas e janelas acompanham as mudanças.",
               "barra Editar: Parede|[Aplicar]*|Espessura|Altura", ""),
    "ambiente": ("Com a Seta, clique no ambiente para dar nome, piso, acabamento das paredes e forro.", "barra Editar: Ambiente|[Aplicar]*|Nome|Piso|Forro", ""),
    "telhado": ("Selecione o telhado e use «Águas…» para dar uma inclinação a cada lado.", "barra Editar: Telhado|[Águas…]*|Inclinação|Beiral", ""),
}


def do_elemento(tipo, metodo=None):
    """O tutorial da ferramenta ``tipo`` com o método que está na barra."""
    resumo, barra, preparo = ELEMENTOS[tipo]
    if metodo and metodo.startswith("furo"):
        resumo, barra = "Abre um furo na laje. No Shaft, o mesmo furo atravessa todas as lajes.", "Método*"
        preparo = "Na barra, o método diz a forma do furo: retangular, poligonal ou circular."
    if metodo and metodo.startswith("alinhado"):
        metodo = "alinhado"
    chave = metodo or tipo
    passos = METODOS.get((tipo, chave)) or METODOS[chave]
    fim = EDITAR if "Abre um furo" not in resumo else ("Para mover, mudar a medida ou tirar o furo, selecione a laje e use «Furos da laje selecionada…».", _c("editar_furo", 2), "")
    return resumo, [(preparo, f"barra Ferramenta|{barra}", ""), *passos, DEPOIS.get(tipo, fim)]


# ---- os outros comandos: nomes separados por « / » (o texto do menu ou do botão, sem reticências) ---------------
_T = {}


def _t(nomes, resumo, *passos):
    for nome in nomes.split(" / "):
        _T[nome.casefold()] = (resumo, list(passos))


# Projeto
_t("Abrir qualquer formato / Abrir (qualquer formato)", "Abre projetos e modelos de vários programas.",
   _arq("Na janela do Windows, escolha o arquivo: IGZ, IFC, DWG, DXF, SKP, OBJ, GSM, RFA, 3DM, KMZ e outros.", ".igz"),
   ("Clique em Abrir. Arquivos .rvt e .pln são fechados: exporte em IFC no programa de origem.", "janela Abrir|Nome do arquivo*|[Abrir]*", ""),
   ("Também dá para arrastar o arquivo do Windows para dentro da janela.", _c("mover", 2), ""))
_t("Exportar IFC (BIM)", "Grava o modelo em IFC, para abrir em outros programas BIM.",
   ("Antes, deixe visível tudo o que deve ir no arquivo.", _c("selecao_varias", 1), ""),
   ("Escolha a pasta e o nome e clique em Salvar.", "janela Exportar IFC|Nome do arquivo*|[Salvar]*", ""))
_t("Abrir este projeto no IngeTrazo", "Abre o mesmo arquivo no IngeTrazo.",
   ("Salve o projeto antes, com Ctrl+S.", "teclas Ctrl+S", ""), ("Clique no comando: o IngeTrazo abre com o projeto.", "comando", ""))
_t("Novo pavimento", "Acrescenta um pavimento ao projeto.",
   _ok("Digite o nome do pavimento.", "Novo pavimento", "Nome*", espera=""), _ok("Digite a cota do piso.", "Novo pavimento", "Cota (m)*", espera=""),
   _ok("Digite a altura até o próximo piso.", "Novo pavimento", "Altura (m)*", espera="feito"),
   ("O pavimento novo aparece no Navegador. Clique nele para desenhar ali.", "janela Navegador|Térreo|1º pavimento*", ""))
_t("Pavimentos e níveis", "Muda nomes, cotas e alturas dos pavimentos.",
   ("Dê dois cliques no nome, na cota ou na altura para editar.", "janela Pavimentos|Nome|Cota do piso*|Altura*|[Acrescentar acima]", ""),
   ("Marque se os pavimentos de cima e os elementos devem acompanhar a mudança.", "janela Pavimentos|Pavimentos acima acompanham*|Paredes e pilares acompanham*", ""),
   _ok("Clique em Aplicar.", "Pavimentos", "Nome", "Cota do piso", "Altura", botao="Aplicar"), DESFAZ)
_t("Preferências do projeto", "Guarda os dados da obra, as unidades, o nível zero e os padrões dos elementos.",
   ("Na aba Informações, dê dois cliques num campo para preencher. «+ Campo» cria os seus.", "janela Preferências do projeto|Projeto*|Cliente|Endereço|[+ Campo]", ""),
   ("Nas abas Unidades e Referência, escolha a unidade, a cota zero e o Norte.", "janela Preferências do projeto|Unidade*|Cota zero|Norte", ""),
   ("Em Padrões dos elementos, escreva um por linha.", "janela Padrões dos elementos|parede.espessura = 0.15*|porta.largura = 0.9", ""),
   _ok("Confirme. Os elementos novos já nascem com esses valores.", "Preferências do projeto"))
_t("Ambiente de trabalho", "Guarda e troca a arrumação de barras, snaps e ferramentas.",
   ("Escolha um perfil da lista e clique em Carregar.", "janela Ambiente de trabalho|Padrão*|[Carregar]*", ""),
   ("Para guardar o seu, use «Salvar atual como…».", "janela Ambiente de trabalho|[Salvar atual como…]*|[Exportar…]", ""),
   ("Trocar de perfil não mexe no desenho.", _c("selecao", 2), ""))
_t("Adicionar pasta de biblioteca / Adicionar pasta à biblioteca", "Mostra os arquivos de uma pasta no painel Biblioteca.",
   ("Escolha a pasta com os seus componentes.", "janela Escolher pasta|Meus componentes*|[Selecionar pasta]*", ""),
   ("No painel Biblioteca, clique num item da pasta e depois no desenho.", "janela Biblioteca|Procurar…|Meus componentes*", ""),
   ("Clique o lugar do componente.", _c("um_ponto", 1), "feito"))
_t("Controle de tempo", "Anota as horas trabalhadas numa planilha.",
   ("Escreva o trabalho e a tarefa.", "janela Controle de tempo|Trabalho*|Tarefa*", ""),
   ("Clique em Iniciar. Pode continuar desenhando com a janela aberta.", "janela Controle de tempo|00:12:30|[Iniciar]*", ""),
   ("«Parar e anotar» grava a linha na folha de horas, que abre no Excel.", "janela Controle de tempo|00:45:00|[Parar e anotar]*", ""))
_t("Sobre o ArchBIM", "Mostra a versão, os autores e a licença.",
   ("Leia a versão instalada no alto da janela e clique em OK.", "janela Sobre o ArchBIM|Versão*|Licença|[OK]", ""))
_t("Tutoriais dos comandos", "Lista o passo a passo de todos os comandos.",
   ("Digite parte do nome do comando.", "janela Tutoriais|Procurar…*|Parede|Porta", ""),
   ("Dê dois cliques no comando para abrir o tutorial dele.", "janela Tutoriais|Procurar…|Parede*|[Abrir tutorial]*", ""),
   ("Também dá para clicar com o botão direito num botão da faixa ou da caixa Ferramentas.", "comando", ""))
_t("Oferecer tutorial ao clicar", "Liga ou desliga o aviso «Ver tutorial» que aparece quando você usa um comando.",
   ("Clique para ligar ou desligar.", "comando", "comando"),
   ("Ligado, o aviso aparece no canto do desenho e some sozinho.", "janela Parede|[Ver tutorial]*", ""))

# Parâmetros
_t("Todos os parâmetros", "Abre a lista completa de parâmetros do elemento ou da ferramenta.",
   ("Selecione um elemento. Sem seleção, os valores vão para a ferramenta.", _c("selecao", 1), ""),
   ("Use «Procurar parâmetro…» para achar o campo e mude o valor.", "janela Todos os parâmetros|Procurar parâmetro…*|Espessura|Altura", ""),
   _ok("Confirme com OK.", "Todos os parâmetros", "Espessura", "Altura"))
_t("Capturar parâmetros (Alt+clique) / Capturar parâmetros", "Copia as definições de um elemento para desenhar outro igual.",
   ("Clique no elemento de origem. Alt + clique faz o mesmo a qualquer momento.", _c("selecao", 1), "clique"),
   ("A ferramenta já está com os valores dele. Desenhe o elemento novo.", _c("deslocar", 2), "feito"))
_t("Aplicar parâmetros (Ctrl+Alt+clique) / Aplicar parâmetros", "Passa as definições capturadas para elementos do mesmo tipo.",
   ("Antes, capture de um elemento com Alt + clique.", "teclas Alt+clique", ""),
   ("Clique no elemento que vai receber. Ctrl + Alt + clique faz o mesmo.", "teclas Ctrl+Alt+clique", "feito"),
   ("A posição e o traçado não mudam. Ctrl+Z desfaz.", "teclas Ctrl+Z", ""))

# Modificar
_t("Matriz (copiar em série) / Matriz", "Faz cópias em linha, em volta de um centro, em raios ou ao longo de um traçado.",
   _sel("Selecione o que vai copiar. Para seguir um traçado, selecione também as linhas dele.", "matriz"), CMD,
   _ok("Escolha o tipo, o número de cópias e a distância ou o deslocamento.", "Matriz", "Tipo de matriz*", "Número de cópias*", "Distância"),
   ("Nos tipos polar e radial, clique o centro. Nos outros, as cópias já aparecem.", _c("matriz", 2), "feito"), DESFAZ)
_t("Chanfrar ou bolear arestas e segmentos / Chanfrar / Bolear / Chanfrar Bolear", "Corta de reto ou arredonda arestas e cantos de linhas.",
   ("Clique nas arestas ou nos segmentos. Clicar de novo tira da escolha.", _c("chanfro", 1), "clique"),
   ("Na janela, escolha Reto ou Curvo e digite as medidas. A vista mostra a prévia.", "janela Chanfrar / Bolear|Reto*|Curvo|Medida*", ""),
   ("Tecle Enter ou clique em Aplicar. Esc limpa a escolha.", _c("chanfro", 2), "feito"))
_T["chanfrar / bolear"] = _T["chanfrar"]
_t("Revolver um perfil em torno de um eixo / Revolver", "Gira um perfil em torno de um eixo e cria um sólido: coluna, vaso, cúpula, anel.",
   ("Na janela, escolha o modo. «Um clique» usa um perfil pronto.", "janela Revolver|Um clique*|Centro e raio|Desenhar perfil|Usar linhas", ""),
   ("Escolha um perfil e ajuste a altura e o raio maior. Arraste os nós para mudar a forma.", "janela Revolver|Perfil*|Raio maior|Altura", ""),
   ("Clique na vista onde fica o pé do eixo.", _c("centro_clique", 1), "feito"),
   ("Selecione o sólido para voltar a editá-lo na mesma janela.", _c("centro_clique", 2), ""))
_t("Localizar e selecionar por critérios", "Encontra e seleciona elementos pelo tipo e pelos valores.",
   ("Escolha o tipo de elemento.", "janela Localizar e selecionar|Tipo de elemento*|[+ Critério]", ""),
   ("Use «+ Critério» e escolha o parâmetro, a comparação e o valor. A contagem muda na hora.", "janela Localizar e selecionar|Espessura*|maior que*|0,15*", ""),
   ("Clique em Selecionar, Somar à seleção ou Tirar da seleção.", "janela Localizar e selecionar|12 elementos|[Selecionar]*|[Somar à seleção]", "selecao"))
_t("Converter em BIM", "Transforma objetos importados em paredes, lajes, portas e outros elementos editáveis.",
   ("Selecione os grupos a converter. Sem seleção, o programa analisa o projeto inteiro.", _c("converter", 1), ""), CMD,
   _ok("Confira o tipo proposto para cada objeto e desmarque o que não deve mudar.", "Converter em BIM", "Parede 1*", "Porta 1*"),
   ("Os objetos viram elementos com parâmetros. A cor e a textura originais se perdem.", _c("converter", 2), ""))
_t("Apagar elemento selecionado", "Apaga os elementos selecionados. As portas e janelas saem junto com a parede.",
   _sel("Selecione o que vai apagar."), ("Clique em Apagar. A tecla Delete faz o mesmo.", "teclas Delete", "feito"), DESFAZ)
_t("Deslocar: paralela a uma distância / Deslocar (paralela)", "Cria uma paralela de paredes, vigas e divisas. A laje cresce ou encolhe.",
   _sel("Selecione as paredes, vigas ou lajes.", "deslocar"), CMD,
   _ok("Digite a distância entre eixos, escolha o lado e diga se mantém o original.", "Deslocar", "Distância entre eixos*", "Lado do traçado*", "Manter o original"),
   ("A paralela aparece na distância pedida. Ctrl+Z desfaz.", _c("deslocar", 2), ""))
_t("Estender ou aparar até outra parede ou viga / Estender até", "Leva a ponta das paredes ou vigas até um limite, esticando ou aparando.",
   _sel("Selecione o que vai esticar ou aparar.", "estender"), CMD,
   ("Clique na parede ou viga que serve de limite.", _c("estender", 2), "feito"), ("A ponta mais próxima vai até o limite.", _c("estender", 3), ""))
_t("Anexar o topo a uma laje, viga ou telhado / Anexar o topo a", "Leva o topo dos elementos até a face de baixo de outro.",
   _sel("Selecione as paredes ou os pilares.", "anexar_topo"), CMD,
   ("Clique na laje, viga ou telhado de cima.", _c("anexar_topo", 2), "feito"), ("O topo encosta nele. Sob o telhado, a parede é aparada.", _c("anexar_topo", 3), ""))
_t("Anexar a base a uma laje ou outro elemento / Anexar a base a", "Leva a base dos elementos até a face de cima de outro.",
   _sel("Selecione as paredes ou os pilares.", "anexar_base"), CMD,
   ("Clique no elemento de apoio.", _c("anexar_base", 2), "feito"), ("A base encosta nele.", _c("anexar_base", 3), ""))
_t("Copiar para outros pavimentos / Copiar para pavimentos", "Copia os elementos, com portas e janelas, para outros pavimentos.",
   _sel("Selecione o que vai copiar.", "pavimentos"), CMD,
   _ok("Marque os pavimentos de destino.", "Copiar para pavimentos", "1º pavimento*", "2º pavimento*"), ("As cópias ficam na mesma posição, em cada pavimento.", _c("pavimentos", 2), ""))
_t("Espelhar por eixo", "Reflete os elementos em torno de um eixo, com ou sem o original.",
   _sel("Selecione os elementos.", "espelhar"), CMD,
   _ok("Escolha o eixo, o ponto por onde ele passa e se mantém o original.", "Espelhar", "Eixo*", "Passa por X", "Passa por Y", "Manter o original"),
   ("O reflexo aparece do outro lado do eixo.", _c("espelhar", 2), ""))
_t("Alinhar", "Alinha os elementos pelo primeiro selecionado.",
   _sel("Clique primeiro no elemento de referência. Com Shift, some os outros.", "alinhar"), CMD,
   _ok("Escolha o lado: esquerda, direita, frente, fundo, centro, base ou topo.", "Alinhar", "Alinhar pela*"), ("Os elementos ficam na mesma linha.", _c("alinhar", 2), ""))
_t("Aparar para o canto", "Leva duas paredes ou vigas até se encontrarem num canto.",
   _sel("Selecione exatamente duas paredes, ou duas vigas.", "aparar"), CMD, ("As duas se encontram no canto.", _c("aparar", 2), "feito"))
_t("Dividir elemento", "Parte uma parede ou viga em duas.",
   _sel("Selecione uma parede ou viga.", "dividir"), CMD,
   _ok("Digite a distância do início até a divisão. O valor proposto é o meio.", "Dividir", "Distância desde o início*"), ("Agora são dois elementos.", _c("dividir", 2), ""))

# Paredes
_t("Hospedar uma parede nova nas selecionadas / Hospedar parede em outra", "Cria uma parede encostada em outra, como um revestimento, que a acompanha.",
   _sel("Selecione a parede principal.", "hospedar"), CMD,
   _ok("Escolha o tipo, a espessura, a face e o afastamento.", "Hospedar parede em outra", "Parede nova*", "Espessura", "Face da hospedeira*"),
   ("A parede nova segue a principal e recebe os vãos dela.", _c("hospedar", 2), ""))
_t("Soltar a parede hospedada / Soltar parede hospedada", "Deixa a parede hospedada independente da principal.",
   _sel("Selecione a parede hospedada.", "hospedar"), CMD, ("Ela fica no lugar, mas não acompanha mais a outra.", _c("hospedar", 2), "feito"))
_t("Editar montagem: camadas, contorno, saliências e frisos", "Edita a construção da parede ou da laje por dentro.",
   ("Selecione a parede ou a laje. Sem seleção, a montagem vai para a ferramenta.", _c("selecao", 1), ""), CMD,
   ("Em Camadas, use Inserir, Apagar, Subir e Descer. A primeira é a externa.", "janela Editar montagem|Reboco|Tijolo*|Reboco|[Inserir]*|[Apagar]", ""),
   ("Em Contorno e em Saliências e frisos, ajuste o perfil. O desenho ao lado muda na hora.", "janela Editar montagem|Contorno|Saliências e frisos*", ""),
   ("Clique em Aplicar para levar ao modelo.", "janela Editar montagem|[Aplicar]*|[Salvar na biblioteca…]", "feito"))
_t("Unir paredes (seleção) / Unir paredes", "Junta as paredes que se tocam num volume só, sem linhas no encontro.",
   _sel("Selecione as paredes.", "unir"), CMD, ("O encontro fica limpo. Cada parede continua sendo um elemento.", _c("unir", 2), "feito"))
_t("Separar paredes (seleção) / Separar paredes", "Desliga a união das paredes com as vizinhas.",
   _sel("Selecione as paredes unidas.", "separar"), CMD, ("A linha do encontro volta a aparecer.", _c("separar", 2), "feito"))
_t("Agrupar os selecionados / Agrupar", "Junta elementos num grupo, para selecionar todos de uma vez.",
   _sel("Selecione os elementos.", "agrupar"), CMD, ("O grupo foi criado. Use «Selecionar o grupo» para pegar todos.", _c("agrupar", 2), "feito"))
_t("Tirar os selecionados do grupo / Desagrupar", "Tira os elementos do grupo.",
   _sel("Selecione os elementos que vão sair do grupo.", "agrupar"), CMD, ("Eles voltam a ser selecionados sozinhos.", _c("agrupar", 1), "feito"))
_t("Selecionar o grupo do elemento / Selecionar o grupo", "Seleciona todos os elementos do mesmo grupo.",
   _sel("Clique em um elemento do grupo."), CMD, ("Todos ficam selecionados. Mude os valores na barra de edição.", _c("agrupar", 1), ""))
_t("Partir a parede antiga em um elemento por trecho / Parede em trechos", "Parte a parede de vários trechos em uma parede por trecho.",
   _sel("Selecione a parede com mais de um trecho.", "trechos"), CMD, ("Cada trecho vira uma parede, editada sozinha.", _c("trechos", 2), "feito"))
_t("Espelhar porta ou janela no eixo X / Espelhar porta ou janela no eixo Y", "Inverte o lado de abrir da porta ou da janela, no mesmo vão.",
   _sel("Selecione a porta ou a janela.", "selecao_vao"), CMD, ("A folha passa para o outro lado. Use o outro eixo se não for esse o lado.", _c("espelhar_vao", 2), "feito"))
_t("Editar treliça", "Remove barras e desloca nós da treliça.",
   _sel("Selecione uma treliça.", "selecao_trelica"), CMD,
   ("Na aba Barras, marque as que quer remover.", "janela Editar treliça|Barra 1|Barra 2*|Remover*", ""),
   _ok("Na aba Nós, digite os deslocamentos. Confirme.", "Editar treliça", "Nó 3", "Deslocar ds*", "Deslocar dz*"))

# Lajes
_t("Laje por paredes (seleção)", "Cria a laje de piso, de teto ou as duas pelo contorno das paredes.",
   _sel("Selecione as paredes do recinto.", "selecao_varias"), CMD,
   _ok("Escolha o contorno, piso ou teto, e a espessura.", "Laje por paredes", "Contorno*", "Criar*", "Espessura"), ("A laje segue o contorno das paredes.", _c("por_paredes", 2), ""))
_t("Furos da laje selecionada", "Move, redimensiona ou remove um furo da laje.",
   _sel("Selecione uma laje que tenha furo.", "editar_furo"), CMD,
   _ok("Escolha o furo e a ação. Digite o deslocamento ou a nova medida; 0 mantém.", "Furos da laje", "Furo*", "Ação*", "Deslocar em X", "Nova largura"),
   ("O furo muda sem redesenhar a laje.", _c("editar_furo", 2), ""))
_t("Ajustar perímetro da laje", "Alonga ou encurta a laje pela medida digitada.",
   _sel("Selecione uma laje.", "perimetro"), CMD,
   _ok("Digite quanto alongar em X e Y. Valor negativo encurta. Escolha o lado que fica parado.", "Ajustar perímetro da laje", "Alongar em X*", "Alongar em Y*", "Fica parado"),
   ("A laje ganha a nova medida.", _c("perimetro", 2), ""))
_t("Usar as luminárias como luzes na renderização", "Leva as luminárias do projeto para as luzes do render.",
   ("Coloque as luminárias e deixe-as visíveis.", _c("luminaria", 1), ""), ("Clique no comando: o rodapé diz quantas luzes foram criadas.", "comando", "feito"),
   ("Abra Extensões ▸ Renderizar… e escolha o ambiente de noite.", "menu Extensões|Renderizar…", ""))
_t("Rodapés e rodatetos (modelos)", "Cria e edita perfis de rodapé e rodateto.",
   ("Escolha um modelo da lista ou clique em Novo.", "janela Rodapés e rodatetos|Modelo 1*|[Novo]*", ""),
   ("Arraste os pontos do perfil, ou digite X e Y na tabela. Ajuste a altura e a saliência.", "janela Rodapés e rodatetos|Altura*|Saliência*|[Inserir ponto]", ""),
   ("Use o modelo na ferramenta e clique dentro do ambiente.", _c("rodape", 1), "feito"))
_t("Guarda-corpos e corrimãos (modelos)", "Cria e edita modelos de guarda-corpo.",
   ("Escolha um modelo da lista ou clique em «Novo (cópia)».", "janela Guarda-corpos e corrimãos|Modelo 1*|[Novo (cópia)]*", ""),
   ("Mude as medidas. A vista mostra o resultado, e a outra aba tem o perfil do corrimão.", "janela Guarda-corpos e corrimãos|Altura*|Espaçamento*", ""),
   ("Clique em «Salvar modelo» e use-o na ferramenta ou na escada.", "janela Guarda-corpos e corrimãos|[Salvar modelo]*", ""))

# Vistas
_t("Nova elevação (marcar na planta)", "Cria uma elevação marcando a linha na planta.",
   ("Clique a primeira ponta da linha.", _c("elevacao", 1), "clique"), ("Clique a outra ponta.", _c("elevacao", 2), "clique"),
   ("Clique o lado para onde quer olhar.", _c("elevacao", 3), "feito"), ("A elevação abre numa aba e fica no Navegador.", "janela Navegador|Elevações|Elevação 1*", ""))
_t("Renomear a elevação aberta", "Muda o nome de uma elevação criada por você.",
   ("Abra a elevação pelo Navegador.", "janela Navegador|Elevações|Elevação 1*", ""), _ok("Digite o novo nome.", "Elevação", "Nome*"))
_t("Excluir a elevação aberta", "Exclui a elevação que está na tela. O desenho não muda.",
   ("Abra, pelo Navegador, a elevação que vai sair.", "janela Navegador|Elevações|Elevação 1*", ""), ("Clique no comando. Norte, Sul, Leste e Oeste não se excluem.", "comando", "feito"))
_t("Ajustar o corte (ângulo e posição)", "Muda o ângulo, a posição e o lado do corte.",
   ("Abra o corte pelo Navegador.", "janela Navegador|Cortes|Corte A*", ""),
   _ok("Digite o ângulo e quanto deslocar. Marque «olhar para o outro lado» se precisar.", "Corte A", "Ângulo em Z*", "Deslocar*", "olhar para o outro lado"),
   ("Na planta, também dá para arrastar a linha do corte.", _c("corte_mover", 1), ""))
_t("Excluir o corte", "Exclui o corte aberto. O desenho não muda.",
   ("Abra o corte pelo Navegador.", "janela Navegador|Cortes|Corte A*", ""), ("Clique no comando.", "comando", "feito"), DESFAZ)
_t("Cortes 3D (vários planos) / Corte 3D", "Abre o modelo em 3D com até seis planos de corte.",
   ("No painel, clique em «Marcar (2 pontos)». Ou use + X, + Y e + Z para planos prontos.", "janela Cortes 3D|Modo de corte 3D ligado|[Marcar (2 pontos)]*|[+ X]|[+ Y]", ""),
   ("Clique o primeiro ponto da linha do corte.", _c("corte3d", 1), "clique"), ("Clique o segundo ponto.", _c("corte3d", 2), "clique"),
   ("Clique o lado que deve sumir.", _c("corte3d", 3), "clique"), ("No painel, ajuste o giro, a inclinação e a posição de cada plano.", "janela Cortes 3D|Giro*|Inclinação*|Posição*", ""))
_t("Corte / Plano de Seção", "Cria um corte vertical.",
   ("Clique um ponto por onde o corte passa.", _c("corte", 1), "clique"), ("Clique a direção, ou digite o ângulo e tecle Enter.", _c("corte", 2), "clique"),
   ("Clique o lado para onde olhar.", _c("corte", 3), "feito"), ("Abra o corte em Navegador ▸ Cortes.", "janela Navegador|Cortes|Corte A*", ""))
_t("Linhas finas", "Mostra todas as linhas com a mesma espessura na tela.",
   ("Clique para ligar. Clique de novo para voltar às espessuras de impressão.", "comando", "comando"))
_t("Ver na escala da vista", "Aproxima a vista até a escala dela.",
   ("Escolha a escala da vista na barra de baixo, por exemplo 1:50.", "barra Vista|Escala 1:50*", ""), ("Clique no comando.", "comando", "comando"))
_t("Compositor de pranchas / Pranchas / Compositor de folhas", "Monta as folhas para imprimir e gera o PDF.",
   ("Em Navegador ▸ Layouts, crie um layout e escolha o papel.", "janela Navegador|Layouts*|[Novo layout]*", ""),
   ("No compositor, coloque uma moldura de vista e escolha a vista e a escala.", "janela Compositor|Vista*|Escala 1:50*", ""),
   ("Exporte a folha em PDF.", "arquivo .pdf", ""))
_t("Carimbo da prancha (ABNT)", "Edita o carimbo da prancha.",
   ("Crie uma prancha antes, em Navegador ▸ Layouts.", "janela Navegador|Layouts*", ""),
   ("Escolha um modelo e confira as medidas, as linhas e as colunas.", "janela Carimbo da prancha|Modelo*|Largura × altura|Linhas|Colunas", ""),
   ("Preencha as células. «Inserir» põe um dado do projeto, como {nome}.", "janela Carimbo da prancha|Inserir vínculo no valor*|[Inserir]*", ""),
   ("Clique em «Aplicar na prancha».", "janela Carimbo da prancha|[Aplicar na prancha]*|[Fechar]", "feito"))
_t("Lista de materiais / Lista de materiais do telhado", "Lista madeira, telhas, rodapés, guarda-corpos e escadas.",
   ("Selecione os elementos. Sem seleção, entra o projeto inteiro.", _c("selecao_telhado", 1), ""), CMD,
   ("Ajuste a perda em % e confira as quantidades.", "janela Lista de materiais|Perda*|Telhas|Caibros|[Exportar CSV…]", ""), _LISTA)

# Telhados
for _nome, _forma in (("Telhado de uma água", "uma água"), ("Telhado de duas águas", "duas águas"), ("Telhado de quatro águas", "quatro águas")):
    _t(_nome, f"Liga a ferramenta Telhado já em {_forma}.", ("Na barra, confira a inclinação e o beiral.", "barra Telhado|Forma|Inclinação*|Beiral*", ""),
       *METODOS["telhado", "retangular"], DEPOIS["telhado"])
_t("Telhado em planta irregular (poligonal)", "Cria um telhado sobre um contorno qualquer.",
   ("Na barra, confira a inclinação e o beiral.", "barra Telhado|Forma|Inclinação*|Beiral*", ""), *_CONTORNO, DEPOIS["telhado"])
_t("Cobertura plana", "Cria uma cobertura quase plana, com 1° de inclinação.", ("Na barra, confira a inclinação.", "barra Telhado|Forma: plana|Inclinação*", ""), *_RET, EDITAR)
_t("Abóbada / Cúpula", "Cria uma cobertura curva na altura do pavimento.", ("Na barra, confira a flecha e a elevação.", "barra Membrana|Curvatura|Flecha*|Elevação*", ""), *_RET, EDITAR)
_t("Telhado pelas paredes", "Cria o telhado apoiado no topo das paredes.",
   ("Selecione as paredes de apoio. Sem seleção, valem todas as do pavimento.", _c("selecao_varias", 1), ""), CMD,
   _ok("Escolha a forma, a inclinação, o beiral e a telha.", "Telhado pelas paredes", "Forma*", "Inclinação*", "Beiral", "Telha"), ("O telhado segue o contorno das paredes.", _c("telhado", 2), ""))
_t("Platibanda sobre as paredes", "Levanta uma platibanda no contorno das paredes.",
   ("Selecione as paredes. Sem seleção, valem todas as do pavimento.", _c("selecao_varias", 1), ""), CMD,
   _ok("Digite a altura e a espessura.", "Platibanda sobre as paredes", "Altura*", "Espessura*"), DESFAZ)
for _nome, _texto in (("Montagem do telhado", "a estrutura completa ou só o volume"), ("Tesoura", "o tipo de tesoura"), ("Telha", "o tipo de telha")):
    _t(_nome, f"Escolhe {_texto}.", ("Selecione o telhado. Sem seleção, vale para os próximos.", _c("selecao_telhado", 1), ""),
       ("Abra o botão e clique na opção.", f"menu {_nome}|Opção", "comando"), ("O telhado é refeito com a escolha.", _c("telhado", 2), ""))
_t("Treliça avulsa", ELEMENTOS["trelica"][0], *do_elemento("trelica")[1])
_t("Águas do telhado selecionado", "Dá uma inclinação, ou uma empena, a cada lado do telhado.",
   _sel("Selecione um telhado.", "selecao_telhado"), CMD,
   _ok("Mude a inclinação de cada lado, ou marque a empena.", "Águas do telhado", "Lado 1*", "Lado 2*", "Empena"), ("O telhado é refeito.", _c("telhado", 2), ""))
_t("Inclinação, beiral e apoio", "Muda a inclinação, o beiral e a altura do apoio.",
   ("Selecione o telhado. Sem seleção, vale para os próximos.", _c("selecao_telhado", 1), ""), CMD,
   _ok("Digite os valores.", "Inclinação, beiral e apoio", "Inclinação*", "Beiral*", "Altura do apoio*"))
_t("Unir com os telhados vizinhos / Separar dos telhados vizinhos", "Liga ou desliga o recorte entre telhados que se cruzam.",
   _sel("Selecione o telhado.", "selecao_telhado"), CMD, ("Unidos, os telhados se recortam e formam o rincão.", _c("telhado", 2), "feito"))
_t("Atualizar junções dos telhados", "Refaz os encontros entre todos os telhados.",
   ("Clique no comando depois de mover ou mudar telhados.", "comando", "comando"), ("O rodapé diz quantos foram atualizados.", _c("telhado", 2), ""))

# Massa e terreno
_massa = METODOS["massa", "poligonal"]
_t("Massa reta / Outras formas de massa / Morph (volume livre)", "Desenha um volume de estudo: reto, afunilado, em ponta, torcido ou livre.",
   ("Na barra, confira o método e a altura.", "barra Massa|Método*|Altura*", ""), *_massa, EDITAR)
_t("Mostrar ou esconder as massas", "Esconde todas as massas do projeto ou mostra de novo.",
   ("Clique no comando para esconder.", _c("selecao_massa", 1), "comando"), ("Clique outra vez para mostrar.", "comando", "comando"))
_t("Índices do lote (taxa de ocupação e coeficiente)", "Calcula a taxa de ocupação e o coeficiente de aproveitamento.",
   ("Desenhe as massas e feche a linha de divisa do lote.", _c("contorno", 4), ""), ("Clique no comando e leia os índices. Compare com a lei do município.", "janela Índices do lote|Taxa de ocupação*|Coeficiente*|[OK]", ""))
_t("Quadro das massas", "Lista as massas com área e volume.", ("Desenhe ao menos uma massa antes.", _c("volume", 4), ""), _LISTA)
_t("Lajes em cada andar da massa / Paredes em cada andar da massa / Fachada de vidro em cada andar da massa / Cobertura plana no topo da massa / "
   "Prédio completo: lajes, paredes e cobertura", "Cria elementos de verdade a partir da massa.",
   ("Selecione a massa. Sem seleção, valem todas.", _c("selecao_massa", 1), ""), CMD,
   ("Os elementos aparecem em cada andar, e os pavimentos que faltam são criados.", _c("massa_andares", 2), "feito"),
   ("A massa continua no lugar. Use «Mostrar massas» para escondê-la.", "comando", ""))
_t("Terreno por pontos (clicando)", ELEMENTOS["malha"][0], *do_elemento("malha", "por pontos")[1])
_t("Terreno de arquivo de pontos (CSV, TXT, XYZ)", "Cria o terreno de um levantamento com X, Y e cota.",
   _arq("Escolha o arquivo de pontos.", ".csv"),
   _ok("Diga a altitude que será o nível 0,00, o intervalo das curvas e a espessura do sólido.", "Terreno", "Altitude do nível 0,00*", "Curvas de nível a cada*", "Espessura", espera="feito"),
   ("O terreno aparece enquadrado na vista.", _c("malha", 3), ""))
_t("Terreno pelas curvas de nível selecionadas", "Cria o terreno a partir das curvas de um desenho.",
   _sel("Selecione as curvas de nível. Cada uma precisa estar na sua altura.", "selecao_varias"), CMD,
   _ok("Diga a altitude que será o nível 0,00 e o intervalo das curvas.", "Terreno", "Altitude do nível 0,00*", "Curvas de nível a cada*", espera="feito"),
   ("O terreno passa pelas curvas.", _c("malha", 3), ""))
_t("Curvas de nível no terreno", "Mostra as curvas de nível sobre o terreno.",
   ("Havendo mais de um terreno, selecione o que vai receber.", _c("selecao_laje", 1), ""),
   _ok("Digite o intervalo entre as curvas. 0 tira as curvas.", "Curvas de nível", "Uma curva a cada (m)*"))
_t("Cotas das curvas de nível (dois cliques na planta)", "Escreve a cota em cada curva cruzada por uma linha.",
   ("Com a planta aberta, clique o começo da linha.", _c("curvas", 1), "clique"), ("Clique o fim, atravessando as curvas.", _c("curvas", 2), "feito"))
_t("Platô retangular", "Nivela um retângulo do terreno, com talude em volta.",
   _ok("Digite a altura do platô e o talude. Talude 0 é corte a prumo.", "Platô no terreno", "Altura do platô*", "Talude*"), *METODOS["platô retangular"])
_t("Platô com contorno livre", "Nivela um contorno qualquer do terreno.",
   _ok("Digite a altura do platô e o talude.", "Platô no terreno", "Altura do platô*", "Talude*"), *_CONTORNO)
_t("Platô sob o que está selecionado", "Nivela o terreno sob uma laje, massa, ambiente ou paredes.",
   _sel("Selecione a laje, a massa, o ambiente ou as paredes.", "selecao_laje"), CMD,
   _ok("Digite a altura, o talude e a folga em volta.", "Platô sob a seleção", "Altura do platô*", "Talude*", "Folga em volta*"),
   ("O rodapé mostra os volumes de corte e aterro.", _c("na_laje", 1), ""))
_t("Mudar ou tirar um platô", "Muda a altura e o talude de um platô, ou o remove.",
   ("Havendo mais de um platô, escolha qual.", "janela Platôs do terreno|Platô 1*|[OK]", ""),
   _ok("Mude os valores, ou marque «Tirar este platô».", "Platô 1", "Altura*", "Talude*", "Tirar este platô"))
_t("Volumes de corte e aterro", "Lista os volumes de corte e de aterro do terreno.", ("É preciso ter um terreno com platô.", _c("retangular", 2), ""), _LISTA)
_t("Linha de divisa do lote", ELEMENTOS["divisa"][0], *do_elemento("divisa", "poligonal")[1])
_t("Subregião do terreno (grama, água, asfalto…)", "Desenha uma área do terreno com outro material.",
   ("Abra o botão e escolha o material.", "menu Subregião|Grama", "comando"), *_CONTORNO)
_t("Vagas de estacionamento", ELEMENTOS["estacionamento"][0], *do_elemento("estacionamento")[1])
_t("Vegetação e carro", "Coloca árvores, arbustos e carros.", ("Abra o botão e escolha a peça.", "menu Entorno|Árvore", "comando"), *METODOS["objeto"], EDITAR)

# Materiais
_t("Painel de materiais", "Mostra a biblioteca de materiais.",
   ("Procure e escolha o material na lista.", "janela Materiais|Procurar…*|Madeira|Concreto", ""), _sel("Selecione os elementos que vão recebê-lo."),
   ("Em «Em:», escolha a parte do elemento e clique em Aplicar à seleção.", "janela Materiais|Em: face externa*|[Aplicar à seleção]*", "feito"))
_t("Novo material", "Cria um material seu.",
   ("Dê um nome e escolha a cor, a textura e a opacidade.", "janela Materiais|Nome*|[Cor…]*|[Textura…]", ""),
   ("Preencha os dados técnicos, se tiver, e clique em Gravar.", "janela Materiais|Condutividade|Densidade|[Gravar]*", ""))
_t("Guardar o material na sua biblioteca", "Deixa o material disponível nos outros projetos.",
   ("Escolha o material na lista do painel.", "janela Materiais|Meu material*", ""), ("Clique no comando.", "janela Materiais|[Pôr na biblioteca]*", "comando"))
_t("Aplicar o material à seleção", "Aplica o material escolhido aos elementos selecionados.",
   _sel("Selecione os elementos."), ("No painel Materiais, escolha o material e a parte em «Em:».", "janela Materiais|Concreto*|Em: corpo*", ""),
   ("Clique em Aplicar à seleção.", "janela Materiais|[Aplicar à seleção]*", "feito"), DESFAZ)
_t("Retirar o material da seleção", "Devolve a aparência anterior.",
   _sel("Selecione os elementos."), ("Escolha a parte em «Em:».", "janela Materiais|Em: corpo*|[Retirar]", ""), ("Clique em Retirar.", "janela Materiais|[Retirar]*", "feito"))

# Documentação
_t("Cota linear / Cota / Dimensão", "Mede e cota a distância entre dois pontos.",
   ("Clique o primeiro ponto.", _c("cota", 1), "clique"), ("Clique o segundo ponto.", _c("cota", 2), "clique"),
   ("Afaste o cursor e clique o lugar da cota.", _c("cota", 3), "feito"))
_t("Cotas automáticas (planta, elevação ou corte)", "Cota a vista aberta de uma vez.",
   ("Abra, pelo Navegador, a planta, a elevação ou o corte.", "janela Navegador|Térreo*|Elevação Sul|Corte A", ""),
   _ok("Escolha externas, internas ou ambas e o afastamento.", "Cotas automáticas", "Cotas*", "Afastamento*"),
   ("Depois de mudar o desenho, rode de novo: as cotas desta vista são refeitas.", _c("cotas_auto", 1), ""))
_t("Cotar paredes automaticamente", "Cria uma cota por trecho de parede, e as totais.",
   ("Selecione as paredes. Sem seleção, valem todas.", _c("selecao_varias", 1), ""), CMD, ("As cotas entram na camada Cotas.", _c("cotas_auto", 1), "feito"))
_t("Cotas de ângulo, raio, diâmetro e arco", "Cotas de ângulo e de curvas.", ("Abra o botão e escolha o tipo de cota.", "menu Ângulo e raio|Cota angular", ""))
_t("Cota angular", "Cota o ângulo entre duas direções.",
   ("Clique o vértice do ângulo.", _c("angulo", 1), "clique"), ("Clique um ponto no primeiro lado.", _c("angulo", 2), "clique"),
   ("Clique um ponto no segundo lado.", _c("angulo", 3), "clique"), ("Clique o lugar do arco.", _c("angulo", 4), "feito"))
_t("Cota de raio", "Cota o raio de uma curva.", ("Clique o centro.", _c("raio", 1), "clique"), ("Clique um ponto da curva.", _c("raio", 2), "feito"))
_t("Cota de diâmetro", "Cota o diâmetro de um círculo.", ("Clique o centro.", _c("diametro", 1), "clique"), ("Clique um ponto da curva.", _c("diametro", 2), "feito"))
_t("Cota do comprimento de arco", "Cota o comprimento da curva.", ("Clique o centro.", _c("arco_cota", 1), "clique"), ("Clique o começo do arco.", _c("arco_cota", 2), "clique"),
   ("Clique o fim, no sentido anti-horário.", _c("arco_cota", 3), "feito"))
_t("Linhas de chamada das cotas", "Muda o traço, a cor e o comprimento das linhas de chamada.",
   ("Selecione as cotas. Sem seleção, muda o padrão do projeto.", _c("cota", 3), ""),
   _ok("Ajuste o início e o fim: tipo de linha, cor, avanço e folga.", "Linhas de chamada", "Tipo de linha*", "Cor", "Avanço", "Folga"))
_t("Cota de nível", "Escreve o nível de um ponto.", ("Clique o ponto.", _c("nivel", 1), "feito"))
_t("Coordenada do ponto", "Escreve as coordenadas de um ponto.", ("Clique o ponto.", _c("chamada", 1), "clique"), ("Clique o lugar do texto.", _c("chamada", 2), "feito"))
_t("Inclinação", "Indica a inclinação com uma seta.", ("Clique o ponto alto.", _c("inclinacao", 1), "clique"), ("Clique o ponto baixo, no sentido da descida.", _c("inclinacao", 2), "feito"))
_t("Coordenada e inclinação", "Coordenada de um ponto ou inclinação entre dois.", ("Abra o botão e escolha o comando.", "menu Ponto|Coordenada do ponto", ""))
_t("Documentação/Texto", "Escreve um texto no desenho.", ("Clique o lugar do texto.", _c("texto", 1), "clique"), _ok("Digite o texto e confirme.", "Texto", "Texto*"))
_t("Texto com linha de chamada", "Escreve um texto com uma linha que aponta para o desenho.",
   ("Clique o ponto apontado.", _c("chamada", 1), "clique"), ("Clique o lugar do texto.", _c("chamada", 2), "clique"), _ok("Digite o texto e confirme.", "Texto", "Texto*"))
_t("Localizar e substituir texto", "Troca uma palavra em todos os textos do projeto.",
   _ok("Digite o que procurar e o que pôr no lugar.", "Localizar e substituir texto", "Localizar*", "Substituir por*"), ("O rodapé diz quantos textos mudaram. Ctrl+Z desfaz.", "teclas Ctrl+Z", ""))
_t("Maiúsculas e minúsculas", "Muda a caixa dos textos de uma vez.",
   ("Selecione os textos. Sem seleção, mudam todos os do projeto.", _c("texto", 1), ""), _ok("Escolha MAIÚSCULAS, minúsculas ou só a primeira letra.", "Maiúsculas e minúsculas", "Passar para*"))
_t("Etiqueta do elemento", "Escreve os dados do elemento, como o nome e as medidas.",
   ("Clique o elemento.", _c("chamada", 1), "clique"), ("Clique o lugar da etiqueta.", _c("chamada", 2), "feito"))
_t("Etiqueta de material (camadas)", "Lista as camadas e as espessuras do elemento.",
   ("Clique a parede ou a laje.", _c("chamada", 1), "clique"), ("Clique o lugar do texto.", _c("chamada", 2), "feito"))
_t("Etiquetar todos", "Põe etiquetas em todos os elementos de um tipo, na vista aberta.",
   ("Abra a planta do pavimento.", "janela Navegador|Térreo*", ""), _ok("Escolha os elementos.", "Etiquetar todos", "Elementos: portas e janelas*"))
_t("Atualizar etiquetas, níveis e símbolos", "Traz para as anotações os dados atuais do modelo.",
   ("Clique no comando depois de mudar os elementos.", "comando", "comando"), ("O rodapé diz quantas anotações mudaram.", _c("chamada", 2), ""))
_t("Numerar por regra", "Numera portas, pilares, ambientes e outros pela posição na planta.",
   ("Para numerar só alguns, selecione-os antes.", _c("selecao_varias", 1), ""),
   _ok("Escolha os elementos, o prefixo, o número inicial e a ordem.", "Numerar por regra", "Elementos*", "Prefixo*", "Começar em", "Ordem na planta"))
_t("Cores dos ambientes", "Pinta os ambientes por nome, piso, área ou pavimento.",
   ("É preciso ter ambientes no projeto.", _c("ambiente", 1), ""), _ok("Escolha o critério. «Nenhum» volta à cor de sempre.", "Cores dos ambientes", "Uma cor para cada*"),
   ("Cada valor ganha a sua cor.", _c("ambientes_cor", 2), ""))
_t("Legenda das cores dos ambientes", "Põe na planta o quadro com o significado das cores.",
   ("Aplique antes as cores dos ambientes.", _c("ambientes_cor", 2), ""), ("Clique o canto de cima, à esquerda, da legenda.", _c("legenda", 1), "feito"))
_t("Linha de detalhe", "Desenha linhas que aparecem só na vista aberta.",
   *_varios("Clique o primeiro ponto.", "Clique os outros pontos.", "Tecle Enter para terminar.", "encadeada"))
_t("Região com hachura", "Preenche um contorno com hachura.",
   *_varios("Clique o primeiro canto.", "Clique os outros cantos.", "Tecle Enter para fechar."), ("Em «Estilo das anotações…» você escolhe a hachura das próximas.", "janela Estilo das anotações|Hachura*", ""))
_t("Região de máscara (esconde o que está atrás)", "Cobre uma parte do desenho com uma área branca.",
   *_varios("Clique o primeiro canto.", "Clique os outros cantos.", "Tecle Enter para fechar."))
_t("Isolamento (manta) / Linha de quebra", "Desenha o símbolo entre dois pontos.", ("Clique o começo.", _c("dois_pontos", 1), "clique"), ("Clique o fim.", _c("dois_pontos", 2), "feito"))
_t("Quebra de canto", "Desenha a quebra num canto.", ("Clique uma ponta.", _c("tres_pontos", 1), "clique"), ("Clique o canto.", _c("tres_pontos", 2), "clique"), ("Clique a outra ponta.", _c("tres_pontos", 3), "feito"))
_t("Prego ou parafuso", "Desenha um prego no detalhe.", ("Clique a cabeça.", _c("dois_pontos", 1), "clique"), ("Clique a ponta.", _c("dois_pontos", 2), "feito"))
_t("Chamada de detalhe", "Marca a área que será ampliada.", ("Clique um canto da área.", _c("retangular", 1), "clique"), ("Clique o canto oposto.", _c("retangular", 2), "feito"))
_t("Nuvem de revisão", "Marca o que mudou na revisão.", ("Clique um canto.", _c("nuvem", 1), "clique"), ("Clique o canto oposto.", _c("nuvem", 2), "feito"))
_t("Título da vista com escala / Símbolos/Norte / Escala gráfica", "Põe o símbolo na vista.", ("Clique o lugar do símbolo.", _c("texto", 1), "feito"))
_t("Eixo com bolinha", "Desenha um eixo com a bolinha de identificação.", ("Clique o lado da bolinha.", _c("dois_pontos", 1), "clique"), ("Clique o outro extremo.", _c("dois_pontos", 2), "feito"))
_t("Seta com texto (sobe, desce, acesso)", "Desenha uma seta com texto.", ("Clique o começo da seta.", _c("seta", 1), "clique"), ("Clique a ponta.", _c("seta", 2), "clique"), _ok("Digite o texto e confirme.", "Texto", "Texto*"))
_t("Símbolos das luminárias", "Desenha os símbolos das luminárias na planta.",
   ("Abra a planta do pavimento ou a planta de forro.", "janela Navegador|Térreo*|Forro", ""), ("Clique no comando: cada luminária ganha o seu símbolo.", _c("luminaria", 1), "feito"))
_t("Estilo das anotações", "Muda a altura do texto, o traço e a cor das próximas anotações.",
   _ok("Ajuste os valores e confirme. As anotações prontas não mudam.", "Estilo das próximas anotações", "Altura do texto*", "Espessura da linha", "Hachura", "Moldura do texto"))
_t("Listas (quadros)", "Mostra uma tabela com os elementos visíveis do projeto.", ("Abra o botão e escolha a lista.", "menu Listas|Portas", "comando"), _LISTA)
_t("Orçamento e cronograma", "Tira as quantidades do modelo e calcula o orçamento com os seus preços.",
   ("Preencha o local, as datas, o BDI e a equipe.", "janela Orçamento e cronograma|Local*|Mês-base*|BDI*|Equipe*", ""),
   ("Importe a tabela de preços (.csv ou .xlsx). O programa não traz preços.", "janela Orçamento e cronograma|[Importar tabela de preços…]*", ""),
   ("Ligue cada serviço a um preço, ou digite o valor na linha.", "janela Orçamento e cronograma|Alvenaria*|[Escolher preço da linha…]*", ""),
   ("«Gerar arquivos…» grava as planilhas. «Salvar e fechar» guarda no projeto.", "janela Orçamento e cronograma|[Gerar arquivos…]*|[Salvar e fechar]*", "ok"))
_t("Cronograma em gráfico de Gantt", "Mostra e edita o cronograma da obra em barras.",
   ("Confira o início da obra e a equipe no alto da janela.", "janela Orçamento e cronograma|Início da obra*|Equipe*", ""),
   ("Na aba Cronograma (Gantt), ajuste as tarefas.", "janela Cronograma (Gantt)|Fundação*|Alvenaria|Cobertura", ""), ("Clique em «Salvar e fechar».", "janela Cronograma (Gantt)|[Salvar e fechar]*", "ok"))
_t("Modelos de vista", "Guarda quais tipos de elemento ficam ocultos e aplica depois.",
   _ok("Escolha aplicar, salvar ou excluir, e o nome do modelo. Ao salvar, escreva os tipos ocultos separados por vírgula.", "Modelos de vista", "O que fazer*", "Modelo*", "Tipos ocultos"))
_t("Revisões", "Registra uma revisão do projeto com data e autor.",
   _ok("Escreva o que mudou e o autor. A letra (A, B, C…) é automática.", "Revisões", "Descrição*", "Autor"), ("A revisão nova vai para as listas e para o carimbo.", "janela Carimbo|Revisão B*", ""))
_t("Publicar o projeto", "Grava listas, IFC, planta em DXF e PDF das pranchas numa pasta.",
   ("Escolha a pasta de destino.", "janela Publicar em…|Publicado*|[Selecionar pasta]*", ""), ("Espere o aviso no rodapé com o número de arquivos.", "arquivo .pdf", ""))

# Integração
_VINC = ("O vínculo entra na origem do projeto. Use Mover para ajustar.", _c("mover", 2), "")
_t("Vincular CAD (DWG ou DXF)", "Mostra um desenho de CAD que pode ser recarregado quando mudar.", _arq("Escolha o arquivo.", ".dwg"),
   ("Se o programa perguntar, confirme a unidade do desenho.", "janela Escala|Unidade do desenho*|[OK]", ""), _VINC)
_t("Vincular IFC", "Mostra um modelo IFC que pode ser recarregado quando mudar.", _arq("Escolha o arquivo.", ".ifc"), _VINC)
_t("Vincular modelo 3D (SketchUp, IngeTrazo, DAE, GLB, OBJ, STL, Rhino, KMZ)", "Mostra um modelo 3D que pode ser recarregado quando mudar.", _arq("Escolha o arquivo.", ".skp"), _VINC)
_t("Gerenciar vínculos", "Recarrega, oculta, incorpora ou remove os arquivos vinculados.",
   ("Selecione o vínculo na tabela e veja a situação.", "janela Gerenciar vínculos|planta.dwg*|mudou", ""),
   ("Clique em Recarregar para trazer a versão nova. A posição é mantida.", "janela Gerenciar vínculos|[Recarregar]*|[Mostrar ou ocultar]|[Remover]", ""))
_POE = ("Clique o lugar no desenho, se a peça vier presa ao cursor.", _c("um_ponto", 1), "feito")
_t("Importar CAD", "Traz um desenho DWG ou DXF para dentro do projeto.", ("Abra o botão e escolha DWG ou DXF.", "menu CAD|AutoCAD DWG…", ""), _arq("Escolha o arquivo e confirme as opções.", ".dwg"))
_t("Importar IFC", "Abre um modelo IFC no projeto.", _arq("Escolha o arquivo.", ".ifc"), ("Use «Converter em BIM» para tornar os objetos editáveis.", _c("converter", 2), ""))
_t("Importar PDF em escala", "Põe uma página de PDF no piso, em tamanho real, para desenhar por cima.",
   _arq("Escolha o PDF.", ".pdf"), _ok("Escolha a página e a escala do desenho.", "Importar PDF", "Página*", "Escala do desenho*"), ("Desenhe por cima da imagem.", _c("parede", 3), ""))
_t("Importar imagem", "Põe uma imagem no desenho.", _arq("Escolha a imagem.", ".png"), ("Clique o primeiro canto.", _c("retangular", 1), "clique"), ("Clique o canto oposto para dar o tamanho.", _c("retangular", 2), "feito"))
_t("Importar modelo 3D", "Traz um modelo de outro programa.", ("Abra o botão e escolha o formato.", "menu Modelo 3D|SKP (.skp)", ""), _arq("Escolha o arquivo.", ".skp"), _POE)
_t("Importar do Rhino ou do Google Earth (.3dm, .kmz)", "Traz malhas do Rhino e modelos do Google Earth.",
   _arq("Escolha o arquivo. No Rhino, salve antes em modo sombreado.", ".3dm"), _POE)
_t("Importar objeto ou biblioteca do ArchiCAD (.gsm, .lcf)", "Traz objetos do ArchiCAD.",
   _arq("Escolha um objeto (.gsm) ou uma biblioteca (.lcf).", ".gsm"), _POE, ("Os objetos de uma .lcf ficam no painel Biblioteca.", "janela Biblioteca|Biblioteca ArchiCAD*", ""))
_t("Importar famílias do Revit (.rfa)", "Traz famílias pelo Revit 2026 instalado neste computador.",
   _arq("Escolha uma ou várias famílias.", ".rfa"),
   ("Confirme a abertura do Revit. Na primeira vez, responda «Sempre carregar».", "janela Famílias do Revit|O Revit vai abrir|[OK]*", ""),
   ("Escolha o tipo e clique o lugar. Várias famílias vão para a Biblioteca.", _c("um_ponto", 1), "feito"))
_t("Topografia e mapas", "Traz pontos, mapas, ortomosaicos e nuvens de pontos.", ("Abra o botão e escolha o tipo de arquivo.", "menu Topografia|Pontos de levantamento CSV", ""), _arq("Escolha o arquivo e confirme as opções.", ".csv"))
_t("Carregar componente de um arquivo", "Coloca um arquivo como componente.", _arq("Escolha o arquivo.", ".skp"), ("Clique o lugar do componente.", _c("um_ponto", 1), "feito"))
_t("Enviar o modelo para", "Exporta o modelo e abre o programa parceiro.",
   ("Abra o botão e escolha o programa. Os que não estão instalados aparecem esmaecidos.", "menu Enviar para|ClashBIM", "comando"),
   ("No EletricaBIM e no EstrutCALC, importe a base DXF pela tela deles. O caminho já foi copiado.", "teclas Ctrl+V", ""))
_t("Abrir programa", "Abre um programa parceiro sem enviar nada.", ("Abra o botão e escolha o programa.", "menu Abrir programa|TubulacaoBIM", "comando"))
_t("Receber da pasta de troca", "Abre um arquivo que voltou de outro programa.", _arq("Escolha o arquivo na pasta de troca.", ".ifc"))
_t("Abrir a pasta de troca", "Mostra no Windows a pasta usada para trocar arquivos.", ("Clique no comando: a pasta Documentos\\ArchBIM\\Troca se abre.", "comando", "comando"))
_t("Programas instalados", "Mostra quais programas parceiros foram encontrados.", ("Leia a situação de cada um e clique em OK.", "janela Programas parceiros|ClashBIM: instalado*|EstrutCALC|[OK]", ""))

# Modelagem 3D
_pecas = ("Deixe cada peça como um sólido agrupado (Ctrl+G).", "teclas Ctrl+G", "")
for _nome, _cena, _um, _dois in (
        ("União viva", "solidos", "Clique a peça que será somada. Ela some da tela e continua guardada.", "Clique o sólido que recebe."),
        ("Subtração viva", "subtracao", "Clique o cortador. Ele some da tela e continua guardado.", "Clique o sólido que vai ser cortado."),
        ("Interseção viva", "solidos", "Clique a primeira peça. Ela some da tela e continua guardada.", "Clique o outro sólido: fica só a parte comum.")):
    _t(_nome, "Combina dois sólidos, e os dois continuam editáveis.", _pecas, (_um, _c(_cena, 1), "clique"), (_dois, _c(_cena, 2), "feito"),
       ("Use «Editar peça» para mover ou mudar a peça guardada.", _c(_cena, 3), ""))
_t("Vão", "Abre um vão na face de um sólido.", ("Clique um canto do vão, na face.", _c("vao_solido", 1), "clique"), ("Clique o canto oposto, ou digite largura;altura e Enter.", _c("vao_solido", 2), "feito"))
_t("Editar peça / Tirar da booleana viva / Aplicar booleana viva / Remover booleana viva", "Trabalha na booleana já pronta: edita a peça, tira, fixa o resultado ou desfaz.",
   _sel("Selecione o sólido que tem a booleana.", "selecao_massa"), CMD,
   ("Editar mostra a peça em raio X. Tirar a devolve. Aplicar fixa o resultado. Remover desfaz tudo.", _c("subtracao", 3), ""))
_t("Dividir com plano", "Parte os sólidos em dois.", _sel("Selecione os sólidos.", "dois_planos"), CMD,
   ("Posicione o plano com Mover ou Girar.", _c("dois_planos", 2), ""), ("Tecle Enter para partir.", "teclas Enter", "feito"))
_t("Cortar abertura", "Faz o componente abrir um vão na face em que se apoia.", _sel("Selecione o componente apoiado na face.", "selecao_laje"), CMD, ("O vão anda junto com o componente.", _c("vao_solido", 2), "feito"))
_t("Inverter direção do corte / Opções do corte", "Muda o lado, o eixo ou a profundidade do vão do componente.",
   _sel("Selecione o componente que corta.", "selecao_laje"), ("Clique no comando e escolha a opção, se houver.", "comando", "comando"), DESFAZ)
_t("Interagir com um clique", "Abre e fecha portas, tampas e gavetas com um clique.",
   ("Antes, clique com o botão direito no grupo e escolha a Dobradiça dele.", "menu Dobradiça|Porta à esquerda", ""),
   ("Clique na peça para abrir ou fechar.", _c("folhas", 2), "clique"), ("Esc encerra.", "teclas Esc", ""))
_t("Abrir todas as peças / Fechar todas as peças / Abrir tudo / Fechar tudo", "Abre ou fecha todas as peças com dobradiça.",
   ("Clique no comando.", "comando", "comando"), ("Todas mudam de uma vez.", _c("folhas", 2), ""))

# Passeio
_t("Percorrer o modelo", "Percorre o projeto com um engenheiro 3D.",
   ("Ande com W, A, S e D. Shift corre.", "teclas W A S D", ""), ("Arraste o mouse para girar a câmera e use a roda para aproximar.", _c("passeio", 1), ""),
   ("Na frente de uma porta ou janela, tecle F para abrir ou fechar.", "teclas F", ""), ("Tecle Esc para sair. O projeto não muda.", "teclas Esc", ""))
_T["sentar / levantar"] = ("Faz o engenheiro sentar no que está à frente.", [("Comece o passeio e chegue perto de uma cadeira ou sofá.", _c("passeio", 1), ""), ("Tecle C para sentar e de novo para levantar.", "teclas C", "")])
_t("Sair do passeio", "Encerra o passeio.", ("Clique no comando ou tecle Esc. As portas voltam a ficar como estavam.", "teclas Esc", "comando"))
_t("Posicionar câmera", "Põe a câmera num ponto, na altura dos olhos.", ("Clique onde ficar.", _c("camera", 1), "clique"), ("Para escolher também a direção, arraste em vez de só clicar.", _c("camera", 2), ""))
_t("Andar", "Anda pelo modelo arrastando o mouse.", ("Arraste para cima e para baixo para avançar e recuar.", _c("camera", 2), ""), ("Arraste para os lados para girar. Ctrl corre.", _c("passeio", 1), ""))
_t("Olhar ao redor", "Gira a cabeça sem sair do lugar.", ("Arraste o mouse na direção para onde quer olhar.", _c("camera", 2), ""))
_t("Primeira pessoa", "Anda pelo modelo como num jogo.", ("Ande com W, A, S e D. Q desce e E sobe.", "teclas W A S D", ""), ("Arraste o mouse para olhar. Shift corre.", _c("camera", 2), ""))
_t("Vista anterior / Próxima vista", "Volta ou avança entre as posições da câmera.", ("Use Alt+← para voltar e Alt+→ para avançar.", "teclas Alt+←", "comando"))
_t("Planta do pavimento", "Abre a planta do pavimento ativo.", ("Escolha o pavimento no Navegador ou na barra de baixo.", "janela Navegador|Térreo*|1º pavimento", ""), ("Clique no comando: a planta abre numa aba.", _c("um_ponto", 1), "comando"))
_t("Vista 3D", "Mostra o modelo em perspectiva.", ("Clique no comando.", _c("volume", 4), "comando"), ("Arraste com o botão do meio para girar a vista e use a roda para aproximar.", "teclas Botão do meio", ""))

#: cena de cada ferramenta da base, pelos passos do rodapé (``views.status_hints``)
CENA_DA_BASE = {
    "line": "dois_pontos", "freehand": "livre", "rectangle": "retangular", "rotated_rect": "rotacionado", "circle": "circulo", "polygon": "circulo",
    "arc": "arco", "arc3": "arco_tres", "center_arc": "arco_centro", "pie": "arco_centro", "move": "mover", "rotate": "girar", "scale": "escala",
    "pushpull": "puxar", "followme": "seguir", "offset": "paralela", "eraser": "borracha", "paint": "pintar", "tape": "medir", "dimension": "cota",
    "dimension_angular": "angulo", "protractor": "angulo", "text": "chamada", "fillet": "chanfro", "flip": "espelhar", "geopath": "encadeada",
    "solid_subtract": "subtracao", "solid_trim": "subtracao", "outer_shell": "solidos", "solid_union": "solidos", "solid_intersect": "solidos",
    "solid_split": "solidos", "select": "selecao", "lasso": "selecao_varias", "guide_point": "um_ponto", "north": "dois_pontos",
    "section_box": "selecao_massa", "walk": "camera", "terrain_grid": "retangular", "terrain_contours": "curvas", "terrain_points": "malha",
    "orbit": "camera", "pan": "mover", "zoom": "escala", "zoom_window": "retangular",
}


def normalizar(texto):
    return " ".join(texto.replace("&", "").replace("\n", " ").rstrip("… .").split()).casefold()


def escrito(nome):
    """O tutorial escrito para o comando ``nome`` (ou «menu/comando»), ou None."""
    return _T.get(normalizar(nome))
