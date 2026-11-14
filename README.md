# Distribuição de cargas de cimento com geração de colunas

Código e dados do Trabalho de Conclusão de Curso *"Aplicação de modelagem e otimização ao problema de distribuição de cargas de cimento em caminhões utilizando programação linear inteira e geração de colunas"* (FGV EMAp, 2026).

O problema diário é tratado como uma variante capacitada do *Team Orienteering Problem*: cada pedido tem uma prioridade que cresce com o tempo de espera, e o modelo escolhe quais pedidos atender e em quais rotas, minimizando

```
soma das prioridades dos pedidos não atendidos + tempo total de viagem (min)
```

respeitando a capacidade de cada caminhão e a duração de cada turno (manhã: 240 min; tarde: 300 min). O modelo é resolvido por *branch-cut-and-price* com o BaPCod/VRPSolver, por meio do [VRPSolverEasy](https://github.com/inria-UFF/VRPSolverEasy). Uma simulação de 15 dias encadeia os dias: os pedidos não atendidos passam para o dia seguinte com prioridade maior.

## Estrutura

```
dados/
  frota.csv               caminhões (V1..V7) e capacidade em kg
  distancias_km.csv       distância Haversine (km) entre o centro de distribuição (CD) e os clientes (C01..C18)
  pedidos_reais.csv       41 pedidos reais, agrupados nos dias 1 e 2
  instancias/             pedidos que chegam em cada dia (dias 1-2 reais, 3-15 sintéticos)
src/
  comum.py                parâmetros e funções compartilhadas
  gerar_instancias.py     gera dados/instancias/ (semente 2025)
  modelo_ctop.py          modelo diário no VRPSolverEasy
  simulacao.py            simulação de 15 dias com o BCP
  heuristica_gulosa.py    heurística gulosa de referência
  comparar_heuristica.py  comparação BCP x heurística
  gerar_figuras.py        figuras e tabela-resumo
resultados/               saídas da execução usada no TCC
figuras/, tabelas/        figuras e tabelas LaTeX do TCC
```

### Dicionário de dados

| Arquivo | Coluna | Descrição |
|---|---|---|
| `pedidos_reais.csv` | `dia` | grupo do experimento (1: entrega desejada até 30/01/2025; 2: depois) |
| pedidos (todos) | `cliente` | código do cliente (C01..C18) |
| | `sacos` | quantidade de sacos; tempo de serviço = arred(sacos / 7) min |
| | `material` | tipo de cimento (M1, M2 e M3: sacos de 25 kg; M4: sacos de 50 kg) |
| | `peso_kg` | peso do pedido = sacos x peso do saco |
| `frota.csv` | `caminhao`, `capacidade_kg` | caminhão e capacidade; cada caminhão opera dois turnos |
| `distancias_km.csv` | — | matriz de distâncias em linha reta (km) |

### Anonimização

Os dados reais foram anonimizados antes da publicação:
- os nomes dos clientes e dos motoristas foram substituídos por códigos;
- as coordenadas geográficas foram substituídas pela matriz de distâncias que o modelo usa;
- bairro, cidade, datas e demais campos do sistema de vendas foram removidos.

Os códigos dos clientes preservam a ordem usada na geração das instâncias, de modo que os resultados publicados são reproduzidos exatamente.

## Como executar

Requer Python 3.10. O VRPSolverEasy 0.1.4 inclui uma biblioteca pré-compilada do BaPCod que usa o solucionador de PL COIN-OR CLP. Os resultados do TCC foram obtidos em Windows 11.

```bash
pip install -r requirements.txt
cd src
python gerar_instancias.py      # regenera dados/instancias/ (idêntico ao publicado)
python simulacao.py             # simulação completa; limite de 30 min por dia
python comparar_heuristica.py   # comparação com a heurística gulosa
python gerar_figuras.py         # figuras e tabela-resumo
```

A simulação completa leva cerca de 45 minutos, porque o Dia 1 leva cerca de 13 minutos e o Dia 5 para no limite de 30 minutos. Para rodar só alguns dias, informe-os em ordem: `python simulacao.py 1,2,3`. Como o Dia 5 termina por limite de tempo, uma nova execução pode encontrar uma solução diferente nesse dia e, portanto, propagar diferenças para os dias seguintes.

## Principais parâmetros

| Parâmetro | Valor |
|---|---|
| Velocidade média | 35 km/h |
| Fator de tortuosidade | 1,3 |
| Taxa de descarga | 7 sacos/min |
| Prioridade | 10 000 + 8 000 x dias de espera |
| Limite de tempo do BaPCod | 1 800 s por dia |

A velocidade, a tortuosidade, a taxa de descarga e os parâmetros de prioridade são premissas do trabalho; não foram calibrados com dados da operação.
