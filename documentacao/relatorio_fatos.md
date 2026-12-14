# Relatório das tabelas fato

Gerado por `etl/04_fatos.py` em 2026-11-30 19:37.

## F_ACIDENTE

| ano | linhas staging | linhas fato | diferença | mortos staging | mortos fato |
|---|---|---|---|---|---|
| 2015 | 122.161 | 122.158 | 3 | 6.867 | 6.866 |
| 2016 | 96.363 | 96.362 | 1 | 6.398 | 6.398 |
| 2017 | 89.567 | 89.567 | 0 | 6.248 | 6.248 |
| 2018 | 69.333 | 69.333 | 0 | 5.274 | 5.274 |
| 2019 | 67.558 | 67.558 | 0 | 5.340 | 5.340 |
| 2020 | 63.585 | 63.585 | 0 | 5.292 | 5.292 |
| 2021 | 64.567 | 64.567 | 0 | 5.397 | 5.397 |
| 2022 | 64.606 | 64.606 | 0 | 5.441 | 5.441 |
| 2023 | 67.766 | 67.766 | 0 | 5.627 | 5.627 |
| 2024 | 73.202 | 73.202 | 0 | 6.163 | 6.163 |
| 2025 | 72.529 | 72.529 | 0 | 6.043 | 6.043 |

Linhas que caíram no membro -1 ("Não informado"):

| chave | linhas em -1 | % do total |
|---|---|---|
| sk_trecho | 1.410 | 0,17 |
| sk_municipio | 0 | 0,00 |
| sk_causa | 0 | 0,00 |
| sk_tipo_acidente | 41 | 0,00 |
| sk_condicao | 0 | 0,00 |
| sk_tempo | 0 | 0,00 |
| sk_hora | 0 | 0,00 |

Integridade referencial (deve ser 0 em todas):

| chave | dimensão | linhas sem correspondência |
|---|---|---|
| sk_trecho | d_trecho | 0 |
| sk_municipio | d_municipio | 0 |
| sk_causa | d_causa | 0 |
| sk_tipo_acidente | d_tipo_acidente | 0 |
| sk_condicao | d_condicao | 0 |
| sk_tempo | d_tempo | 0 |
| sk_hora | d_hora | 0 |

## F_INFRACAO

| ano | linhas staging | linhas fato | diferença | qtd staging | qtd fato | flag_radar | flag_com_abordagem |
|---|---|---|---|---|---|---|---|
| 2015 | 5.408.986 | 5.408.986 | 0 | 5.408.986 | 5.408.986 | 3.236.552 | 1.310.937 |
| 2016 | 5.584.915 | 5.584.915 | 0 | 5.584.915 | 5.584.915 | 3.263.157 | 1.189.640 |
| 2017 | 6.023.833 | 6.023.833 | 0 | 6.023.833 | 6.023.833 | 3.044.967 | 1.409.558 |
| 2018 | 7.356.159 | 7.356.159 | 0 | 7.356.159 | 7.356.159 | 4.832.700 | 1.340.629 |
| 2019 | 5.742.110 | 5.742.110 | 0 | 5.742.110 | 5.742.110 | 3.035.718 | 1.617.168 |
| 2020 | 5.182.537 | 5.182.537 | 0 | 5.182.540 | 5.182.540 | 2.390.261 | 1.490.274 |
| 2021 | 5.241.299 | 5.241.299 | 0 | 5.241.299 | 5.241.299 | 2.626.505 | 1.563.691 |
| 2022 | 4.135.523 | 4.135.523 | 0 | 4.135.523 | 4.135.523 | 1.294.856 | 2.001.923 |
| 2023 | 5.946.483 | 5.946.483 | 0 | 5.946.483 | 5.946.483 | 3.036.703 | 1.865.099 |
| 2024 | 8.710.021 | 8.710.021 | 0 | 8.710.021 | 8.710.021 | 6.035.652 | 1.617.913 |
| 2025 | 10.204.474 | 10.204.474 | 0 | 10.204.474 | 10.204.474 | 7.237.391 | 1.791.414 |

Linhas que caíram no membro -1 ("Não informado"):

| chave | linhas em -1 | % do total |
|---|---|---|
| sk_trecho | 158 | 0,00 |
| sk_municipio | 908 | 0,00 |
| sk_infracao | 0 | 0,00 |
| sk_veiculo | 17.073.167 | 24,55 |
| sk_tempo | 0 | 0,00 |
| sk_hora | 42 | 0,00 |

Integridade referencial (deve ser 0 em todas):

| chave | dimensão | linhas sem correspondência |
|---|---|---|
| sk_trecho | d_trecho | 0 |
| sk_municipio | d_municipio | 0 |
| sk_infracao | d_infracao | 0 |
| sk_veiculo | d_veiculo | 0 |
| sk_tempo | d_tempo | 0 |
| sk_hora | d_hora | 0 |

