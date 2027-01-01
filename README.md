# ArchBIM

Programa livre de modelagem BIM e 3D para arquitetura e construção civil, em português, para Windows.

No ArchBIM você desenha a edificação com elementos paramétricos (paredes, lajes, telhados, escadas) e tira do mesmo modelo as plantas, os cortes, as pranchas, o quantitativo, o orçamento e o cronograma da obra.

Versão atual: 0.45.0. O programa está em desenvolvimento; leia os [limites conhecidos](#limites-conhecidos) antes de usar em projeto real.

![Estudo de massa sobre terreno com curvas de nível no ArchBIM](docs/archbim/massa-e-terreno.png)

## O que ele faz

- Modela paredes, lajes, pilares, vigas, portas, janelas, escadas, rampas, guarda-corpos, paredes cortina e treliças, com 215 itens paramétricos na biblioteca.
- Desenha paredes retas, curvas, trapezoidais ou por contorno, com camadas, saliências e frisos editados numa janela própria.
- Aplica materiais com textura e dados técnicos a cada parte dos objetos.
- Desloca, estende, anexa e copia elementos entre pavimentos.
- Une as paredes que se encontram, sem linhas no encontro, e mantém cada trecho editável.
- Chanfra ou arredonda arestas de peças e elementos e cantos de linhas, com raio a partir de 0,5 mm.
- Cria sólidos de revolução a partir de um perfil.
- Monta telhados com tesouras, terças, caibros, ripas e telhas, e gera a lista de madeira e telhas.
- Cria estudos de massa, terreno com curvas de nível e platôs com volumes de corte e aterro.
- Gera plantas, plantas de forro, elevações e cortes, com cotas automáticas. As pranchas saem em PDF, com carimbos em modelos ABNT de A0 a A4.
- Calcula quantitativos e orçamento com BDI, usando a tabela de preços que você importar (SINAPI em .xlsx ou .csv). Nenhum preço vem de fábrica.
- Ensina cada comando com um tutorial ilustrado, numa janela flutuante que acompanha o uso da ferramenta.
- Faz o cronograma da obra em gráfico de Gantt e exporta para o MS Project, com cronograma físico-financeiro e curva S.

| Estrutura do telhado | Cronograma em Gantt |
| --- | --- |
| ![Tesouras, terças, caibros e ripas de um telhado](docs/archbim/telhado-estrutura.png) | ![Cronograma da obra em gráfico de Gantt](docs/archbim/cronograma-gantt.png) |

| Paredes unidas | Chanfro e boleado |
| --- | --- |
| ![Paredes que se encontram sem linhas no encontro](docs/archbim/paredes-unidas.png) | ![Pilares com arestas chanfradas e boleadas](docs/archbim/chanfro.png) |

| Formas de parede | Montagem em camadas |
| --- | --- |
| ![Paredes retas, curva, trapezoidal, circular e por contorno](docs/archbim/paredes-formas.png) | ![Janela Editar montagem com as camadas de uma parede](docs/archbim/montagem.png) |

## Formatos de arquivo

| | Formatos |
| --- | --- |
| Abre | IGZ, SKP, IFC, DWG (até a versão 2018), DXF, DAE, OBJ, STL, GLB, GSM, LCF, 3DM, KMZ, RFA (com o Revit 2026) |
| Exporta | IFC, DXF, DAE, OBJ, STL, glTF, USD, PDF |

Os objetos do ArchiCAD (.gsm) entram como componente, com as medidas salvas no arquivo. Alguns dependem de macros da biblioteca do ArchiCAD: sem ela no computador, o programa avisa o que faltou.

As famílias do Revit (.rfa) são lidas pelo Revit 2026 ou mais novo, que o ArchBIM abre e fecha sozinho. Cada tipo vira uma peça da biblioteca, com as medidas fixas, e daí em diante abre também sem o Revit.

Arquivos .rvt e .pln são fechados. Exporte em IFC no programa de origem.

## Instalar

Baixe o instalador na página de [versões](../../releases/latest) e execute. Não é preciso ter Python. O manual em PDF está na mesma página.

O instalador não tem assinatura digital, então o Windows pode mostrar um aviso. Confira se o arquivo veio desta página antes de escolher "Mais informações" e "Executar assim mesmo".

Para rodar pelo código-fonte, com Python 3.13 e Git:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-delivery.txt
.venv\Scripts\python.exe main.py
```

## Limites conhecidos

- O IFC e os quantitativos de paredes compostas, oitões e elementos inclinados ainda não foram conferidos.
- Paredes trapezoidais, por contorno e de perfil complexo não aceitam portas e janelas.
- Resistência térmica, transmitância, massa e carbono são cálculos preliminares, com valores de referência.
- Consumos e produtividades do orçamento são estimativas. Confira antes de contratar ou comprar.
- O ArchBIM não faz cálculo estrutural, e as medidas de guarda-corpos e corrimãos não são verificadas por norma.
- O chanfro não é descontado dos quantitativos, e a exportação em IFC de peças chanfradas não foi conferida.

## Origem e licença

O ArchBIM é uma versão modificada do [IngeTrazo](https://github.com/ingelibre/ingetrazo) 0.6.6, © 2026 Marco Sumari Tellez e colaboradores (veja [AUTHORS](AUTHORS)). O código próprio do ArchBIM fica na pasta [`archbim`](archbim). O README original está em [README.ingetrazo.md](README.ingetrazo.md).

Licença [GPL-3.0-or-later](LICENSE), sem qualquer garantia. Você pode usar, estudar, modificar e redistribuir o programa nos termos dessa licença.

Achou um erro? Abra uma [issue](../../issues) com a versão do programa e os passos para repetir o problema.
