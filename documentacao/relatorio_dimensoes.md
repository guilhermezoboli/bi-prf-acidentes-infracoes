# Relatório das dimensões

Gerado por `etl/03_dimensoes.py` em 2026-11-30 19:37.

## Linhas por dimensão (incluindo o membro -1)

| dimensão | linhas |
|---|---|
| d_tempo | 4.019 |
| d_hora | 25 |
| d_trecho | 8.630 |
| d_municipio | 3.070 |
| d_causa | 96 |
| d_tipo_acidente | 28 |
| d_condicao | 222 |
| d_infracao | 545 |
| d_veiculo | 9 |

## Municípios (UF + município): presença nas bases (R-14)

| presença | itens | acidentes | infrações |
|---|---|---|---|
| nas duas bases | 2.175 | 851.051 | 68.807.506 |
| só em acidentes | 105 | 186 | 0 |
| só em infrações | 789 | 0 | 727.929 |

## Trechos (UF + BR + km_inicio): presença nas bases (R-14)

| presença | itens | acidentes | infrações |
|---|---|---|---|
| nas duas bases | 6.816 | 849.582 | 68.772.498 |
| só em acidentes | 158 | 245 | 0 |
| só em infrações | 1.655 | 0 | 763.687 |

Municípios só em acidentes com mais acidentes (candidatos a diferença de grafia):

| UF | município | acidentes |
|---|---|---|
| MT | POXOREU | 17 |
| PB | SAO BENTO DE POMBAL | 7 |
| AL | OLHO DAGUA GRANDE | 7 |
| PR | ARAPOTI | 5 |
| RO | VILA NOVA DO MAMORE | 4 |
| BA | TANHACU | 4 |
| MT | SAO FELIX DO ARAGUAIA | 4 |
| BA | NAZARE | 4 |
| MT | NOVA BRASILANDIA | 3 |
| AM | NOVO ARIPUANA | 3 |
| AM | MANAQUIRI | 3 |
| BA | UTINGA | 3 |
| BA | DARIO MEIRA | 3 |
| SP | PEDRO DE TOLEDO | 3 |
| PR | SERTANOPOLIS | 3 |

## Grupos de causa (D_CAUSA)

| grupo | valores distintos | registros |
|---|---|---|
| Desatenção e reação | 5 | 263.348 |
| Manobra e desrespeito às normas | 16 | 147.978 |
| Velocidade | 2 | 80.278 |
| Distância de segurança | 3 | 60.246 |
| Falha do veículo | 10 | 57.859 |
| Álcool e drogas | 4 | 56.203 |
| Outras | 2 | 54.816 |
| Via e infraestrutura | 32 | 46.009 |
| Sono e saúde do condutor | 6 | 35.988 |
| Pedestre | 9 | 21.312 |
| Animais na pista | 1 | 19.465 |
| Clima e fenômenos naturais | 5 | 7.735 |

## Grupos de tipo de acidente (D_TIPO_ACIDENTE)

| grupo | valores distintos | registros |
|---|---|---|
| Colisão lateral ou transversal | 3 | 200.717 |
| Colisão traseira | 2 | 178.577 |
| Saída de pista | 2 | 136.261 |
| Tombamento ou capotamento | 2 | 95.884 |
| Colisão com objeto | 5 | 63.905 |
| Colisão frontal | 2 | 62.010 |
| Queda de ocupante ou veículo | 2 | 39.981 |
| Atropelamento de pedestre | 2 | 35.732 |
| Atropelamento de animal | 1 | 16.069 |
| Incêndio | 1 | 13.568 |
| Outros | 5 | 8.492 |
|  | 0 | 41 |

## Grupos de infração (D_INFRACAO)

| grupo | valores distintos | registros |
|---|---|---|
| Velocidade | 3 | 40.071.244 |
| Condição e equipamentos do veículo | 22 | 6.913.122 |
| Habilitação e documentação | 22 | 4.630.331 |
| Cinto, capacete e cadeirinha | 26 | 3.518.501 |
| Faróis e iluminação | 8 | 3.140.132 |
| Ultrapassagem | 11 | 2.991.402 |
| Circulação e posicionamento na via | 11 | 2.251.194 |
| Outras | 93 | 1.561.882 |
| Desobediência e evasão | 7 | 1.279.007 |
| Comportamento do condutor | 10 | 1.162.594 |
| Estacionamento e parada | 32 | 752.889 |
| Peso, dimensão e carga | 12 | 686.350 |
| Álcool e drogas | 10 | 577.695 |
