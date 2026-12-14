# Relatório de validação do Data Warehouse

Gerado por `etl/06_validacao.py` em 2026-11-30 19:46, consultando o banco `dw_prf` (schema `dw`) no PostgreSQL 18.4.

## Resumo

**22 verificações: 21 OK, 1 ATENÇÃO, 0 FALHA.**

ATENÇÃO é informativo: indica uma característica dos dados da fonte, já documentada, que não impede o uso do DW.

| seção | verificação | resultado | situação |
|---|---|---|---|
| Conciliação | Acidentes: linhas por ano (fonte → DW) | 851.233 linhas no DW | OK |
| Conciliação | Acidentes: medidas por ano (pessoas, mortos, feridos, veículos) | 64.089 mortos no DW | OK |
| Conciliação | Infrações: linhas e qtd_infracoes por ano (staging → DW) | 69.536.340 linhas e 69.536.343 infrações no DW | OK |
| Integridade | Chaves primárias | 10 de 10 | OK |
| Integridade | Chaves estrangeiras validadas | 13 de 13 | OK |
| Integridade | Membro -1 ("Não informado") em todas as dimensões | 9 de 9 | OK |
| Integridade | f_acidente: chaves no membro -1 | todas abaixo de 5% | OK |
| Integridade | f_infracao.sk_veiculo no membro -1 | 24,55% das linhas (acima de 5%); limitação da fonte F-04 (radar sem veículo identificado, 2015–2021) | ATENÇÃO |
| Coerência | D_TEMPO cobre 01/01/2015 a 31/12/2025 sem buracos | 4.018 dias, de 2015-01-01 a 2025-12-31 | OK |
| Coerência | D_TEMPO: sk_tempo = AAAAMMDD da data | 0 divergências | OK |
| Coerência | D_HORA: horas de 0 a 23, sk_hora = hora | 0 divergências | OK |
| Coerência | F_ACIDENTE: todas as linhas com data válida (sk_tempo ≠ -1) | 0 sem data | OK |
| Coerência | F_ACIDENTE: nenhuma medida negativa | 0 linhas | OK |
| Coerência | F_ACIDENTE: flags coerentes com as contagens de vítimas (R-30) | 0 divergências | OK |
| Coerência | F_ACIDENTE: coordenadas dentro da caixa do Brasil (R-29) | 0 fora | OK |
| Coerência | F_ACIDENTE: acidentes sem coordenadas | 218.554 (25,67%), informativo: a fonte só traz coordenadas a partir de 2017 (R-29) | OK |
| Coerência | F_ACIDENTE: pessoas ≥ mortos + feridos | 0 linhas com menos pessoas que vítimas | OK |
| Coerência | F_INFRACAO: todas as linhas com data válida (sk_tempo ≠ -1) | 0 sem data | OK |
| Coerência | F_INFRACAO: qtd_infracoes ≥ 1 | 0 linhas | OK |
| Coerência | F_INFRACAO: flags 0/1 e radar nunca com abordagem (R-28) | 0 divergências | OK |
| Coerência | Acidentes: meses sem dados | nenhum | OK |
| Coerência | Infrações: meses sem dados | 2024-06 (esperado: limitação da fonte F-01) | OK |

## 1. Conciliação fonte → DW

Cadeia de cada ano: linhas lidas nos CSVs brutos → rejeitadas na leitura ou pelas regras → staging → duplicatas descartadas (R-26) → linhas esperadas no DW, comparadas com o que está no PostgreSQL.

### F_ACIDENTE: linhas

| ano | lidas nos CSVs | rejeitadas | staging | duplicatas (R-26) | esperado no DW | no DW | situação |
|---|---|---|---|---|---|---|---|
| 2015 | 122.161 | 0 | 122.161 | 3 | 122.158 | 122.158 | OK |
| 2016 | 96.363 | 0 | 96.363 | 1 | 96.362 | 96.362 | OK |
| 2017 | 89.567 | 0 | 89.567 | 0 | 89.567 | 89.567 | OK |
| 2018 | 69.333 | 0 | 69.333 | 0 | 69.333 | 69.333 | OK |
| 2019 | 67.558 | 0 | 67.558 | 0 | 67.558 | 67.558 | OK |
| 2020 | 63.585 | 0 | 63.585 | 0 | 63.585 | 63.585 | OK |
| 2021 | 64.567 | 0 | 64.567 | 0 | 64.567 | 64.567 | OK |
| 2022 | 64.606 | 0 | 64.606 | 0 | 64.606 | 64.606 | OK |
| 2023 | 67.766 | 0 | 67.766 | 0 | 67.766 | 67.766 | OK |
| 2024 | 73.202 | 0 | 73.202 | 0 | 73.202 | 73.202 | OK |
| 2025 | 72.529 | 0 | 72.529 | 0 | 72.529 | 72.529 | OK |

### F_ACIDENTE: medidas (staging − duplicatas = DW)

As vítimas dos acidentes duplicados (R-26) saem junto com eles, por isso o DW pode ter um pouco menos que o staging no mesmo ano.

| ano | mortos staging | mortos duplicatas | mortos DW | feridos graves staging | feridos graves duplicatas | feridos graves DW | feridos leves staging | feridos leves duplicatas | feridos leves DW | situação |
|---|---|---|---|---|---|---|---|---|---|---|
| 2015 | 6.867 | 1 | 6.866 | 22.508 | 0 | 22.508 | 67.743 | 0 | 67.743 | OK |
| 2016 | 6.398 | 0 | 6.398 | 21.423 | 0 | 21.423 | 65.249 | 2 | 65.247 | OK |
| 2017 | 6.248 | 0 | 6.248 | 18.716 | 0 | 18.716 | 65.603 | 0 | 65.603 | OK |
| 2018 | 5.274 | 0 | 5.274 | 17.724 | 0 | 17.724 | 58.971 | 0 | 58.971 | OK |
| 2019 | 5.340 | 0 | 5.340 | 18.631 | 0 | 18.631 | 60.564 | 0 | 60.564 | OK |
| 2020 | 5.292 | 0 | 5.292 | 17.134 | 0 | 17.134 | 54.384 | 0 | 54.384 | OK |
| 2021 | 5.397 | 0 | 5.397 | 17.681 | 0 | 17.681 | 54.192 | 0 | 54.192 | OK |
| 2022 | 5.441 | 0 | 5.441 | 18.173 | 0 | 18.173 | 54.892 | 0 | 54.892 | OK |
| 2023 | 5.627 | 0 | 5.627 | 18.958 | 0 | 18.958 | 59.505 | 0 | 59.505 | OK |
| 2024 | 6.163 | 0 | 6.163 | 20.372 | 0 | 20.372 | 64.223 | 0 | 64.223 | OK |
| 2025 | 6.043 | 0 | 6.043 | 20.018 | 0 | 20.018 | 63.532 | 0 | 63.532 | OK |

Totais do período (staging − duplicatas × DW):

| medida | esperado | no DW | situação |
|---|---|---|---|
| linhas | 851.233 | 851.233 | OK |
| pessoas | 2.088.400 | 2.088.400 | OK |
| mortos | 64.089 | 64.089 | OK |
| feridos_graves | 211.338 | 211.338 | OK |
| feridos_leves | 668.856 | 668.856 | OK |
| veiculos | 1.609.707 | 1.609.707 | OK |

### F_INFRACAO: linhas e quantidade de infrações

Rejeitadas: a linha com aspas sem fechamento de dez/2024 (F-03). O staging precisa ter exatamente as linhas válidas do passo 02, e o DW, exatamente as linhas do staging. A quantidade de infrações pode passar das linhas porque, a partir de 2020, algumas linhas têm `qtd_infracoes` > 1 (R-21).

| ano | lidas nos CSVs | rejeitadas | linhas staging | linhas DW | qtd staging | qtd DW | situação |
|---|---|---|---|---|---|---|---|
| 2015 | 5.408.986 | 0 | 5.408.986 | 5.408.986 | 5.408.986 | 5.408.986 | OK |
| 2016 | 5.584.915 | 0 | 5.584.915 | 5.584.915 | 5.584.915 | 5.584.915 | OK |
| 2017 | 6.023.833 | 0 | 6.023.833 | 6.023.833 | 6.023.833 | 6.023.833 | OK |
| 2018 | 7.356.159 | 0 | 7.356.159 | 7.356.159 | 7.356.159 | 7.356.159 | OK |
| 2019 | 5.742.110 | 0 | 5.742.110 | 5.742.110 | 5.742.110 | 5.742.110 | OK |
| 2020 | 5.182.537 | 0 | 5.182.537 | 5.182.537 | 5.182.540 | 5.182.540 | OK |
| 2021 | 5.241.299 | 0 | 5.241.299 | 5.241.299 | 5.241.299 | 5.241.299 | OK |
| 2022 | 4.135.523 | 0 | 4.135.523 | 4.135.523 | 4.135.523 | 4.135.523 | OK |
| 2023 | 5.946.483 | 0 | 5.946.483 | 5.946.483 | 5.946.483 | 5.946.483 | OK |
| 2024 | 8.710.021 | 1 | 8.710.021 | 8.710.021 | 8.710.021 | 8.710.021 | OK |
| 2025 | 10.204.474 | 0 | 10.204.474 | 10.204.474 | 10.204.474 | 10.204.474 | OK |

## 2. Integridade

### Restrições no banco

- Chaves primárias: 10 (9 dimensões + F_ACIDENTE; a F_INFRACAO não tem identificador do auto antes de 2019).
- Chaves estrangeiras: 13, todas validadas pelo PostgreSQL: sim. Uma FK validada garante que **nenhuma** linha de fato aponta para uma dimensão inexistente.

| tabela | chave estrangeira | validada |
|---|---|---|
| dw.f_acidente | fk_acid_causa | sim |
| dw.f_acidente | fk_acid_condicao | sim |
| dw.f_acidente | fk_acid_hora | sim |
| dw.f_acidente | fk_acid_municipio | sim |
| dw.f_acidente | fk_acid_tempo | sim |
| dw.f_acidente | fk_acid_tipo | sim |
| dw.f_acidente | fk_acid_trecho | sim |
| dw.f_infracao | fk_infr_hora | sim |
| dw.f_infracao | fk_infr_infracao | sim |
| dw.f_infracao | fk_infr_municipio | sim |
| dw.f_infracao | fk_infr_tempo | sim |
| dw.f_infracao | fk_infr_trecho | sim |
| dw.f_infracao | fk_infr_veiculo | sim |

### Dimensões

| dimensão | linhas (com o -1) | tem membro -1 |
|---|---|---|
| d_tempo | 4.019 | sim |
| d_hora | 25 | sim |
| d_trecho | 8.630 | sim |
| d_municipio | 3.070 | sim |
| d_causa | 96 | sim |
| d_tipo_acidente | 28 | sim |
| d_condicao | 222 | sim |
| d_infracao | 545 | sim |
| d_veiculo | 9 | sim |

### F_ACIDENTE: linhas no membro -1 ("Não informado")

| chave | linhas em -1 | % do total | situação |
|---|---|---|---|
| sk_tempo | 0 | 0,00 | OK |
| sk_hora | 0 | 0,00 | OK |
| sk_trecho | 1.410 | 0,17 | OK |
| sk_municipio | 0 | 0,00 | OK |
| sk_causa | 0 | 0,00 | OK |
| sk_tipo_acidente | 41 | 0,00 | OK |
| sk_condicao | 0 | 0,00 | OK |

### F_INFRACAO: linhas no membro -1 ("Não informado")

| chave | linhas em -1 | % do total | situação |
|---|---|---|---|
| sk_tempo | 0 | 0,00 | OK |
| sk_hora | 42 | 0,00 | OK |
| sk_trecho | 158 | 0,00 | OK |
| sk_municipio | 908 | 0,00 | OK |
| sk_infracao | 0 | 0,00 | OK |
| sk_veiculo | 17.073.167 | 24,55 | ATENÇÃO |

F_INFRACAO.sk_veiculo no membro -1, por ano. A espécie do veículo vem vazia na própria fonte, quase sempre em autuações sem abordagem (radar), em que o veículo não foi identificado. Limitação investigada e documentada como **F-04** em `documentacao/regras_transformacao.md`.

| ano | linhas | sk_veiculo = -1 | % | % dos -1 sem abordagem |
|---|---|---|---|---|
| 2015 | 5.408.986 | 1.075.522 | 19,88 | 100,00 |
| 2016 | 5.584.915 | 1.204.454 | 21,57 | 100,00 |
| 2017 | 6.023.833 | 1.888.831 | 31,36 | 100,00 |
| 2018 | 7.356.159 | 4.813.537 | 65,44 | 100,00 |
| 2019 | 5.742.110 | 3.027.027 | 52,72 | 100,00 |
| 2020 | 5.182.537 | 2.389.858 | 46,11 | 100,00 |
| 2021 | 5.241.299 | 2.201.084 | 42,00 | 100,00 |
| 2022 | 4.135.523 | 209.901 | 5,08 | 39,47 |
| 2023 | 5.946.483 | 80.108 | 1,35 | 39,69 |
| 2024 | 8.710.021 | 50.128 | 0,58 | 82,01 |
| 2025 | 10.204.474 | 132.717 | 1,30 | 99,98 |

## 3. Coerência dos dados

| verificação | resultado | situação |
|---|---|---|
| D_TEMPO cobre 01/01/2015 a 31/12/2025 sem buracos | 4.018 dias, de 2015-01-01 a 2025-12-31 | OK |
| D_TEMPO: sk_tempo = AAAAMMDD da data | 0 divergências | OK |
| D_HORA: horas de 0 a 23, sk_hora = hora | 0 divergências | OK |
| F_ACIDENTE: todas as linhas com data válida (sk_tempo ≠ -1) | 0 sem data | OK |
| F_ACIDENTE: nenhuma medida negativa | 0 linhas | OK |
| F_ACIDENTE: flags coerentes com as contagens de vítimas (R-30) | 0 divergências | OK |
| F_ACIDENTE: coordenadas dentro da caixa do Brasil (R-29) | 0 fora | OK |
| F_ACIDENTE: acidentes sem coordenadas | 218.554 (25,67%), informativo: a fonte só traz coordenadas a partir de 2017 (R-29) | OK |
| F_ACIDENTE: pessoas ≥ mortos + feridos | 0 linhas com menos pessoas que vítimas | OK |
| F_INFRACAO: todas as linhas com data válida (sk_tempo ≠ -1) | 0 sem data | OK |
| F_INFRACAO: qtd_infracoes ≥ 1 | 0 linhas | OK |
| F_INFRACAO: flags 0/1 e radar nunca com abordagem (R-28) | 0 divergências | OK |
| Acidentes: meses sem dados | nenhum | OK |
| Infrações: meses sem dados | 2024-06 (esperado: limitação da fonte F-01) | OK |

## 4. Consultas de exemplo

Consultas típicas de BI rodadas direto no DW. As que cruzam acidentes e infrações usam **drill-across**: cada fato é agregada pela dimensão conformada (D_TEMPO, D_HORA ou D_TRECHO) e só então os resultados são unidos. Assim nenhuma fato multiplica as linhas da outra.

### 4.1 Série anual: acidentes, mortos e infrações

```sql
WITH acid AS (
    SELECT t.ano, count(*) AS acidentes, sum(f.mortos) AS mortos
    FROM dw.f_acidente f JOIN dw.d_tempo t USING (sk_tempo) GROUP BY t.ano
), infr AS (
    SELECT t.ano, sum(f.qtd_infracoes) AS infracoes
    FROM dw.f_infracao f JOIN dw.d_tempo t USING (sk_tempo) GROUP BY t.ano
)
SELECT a.ano, a.acidentes, a.mortos, i.infracoes,
       round(i.infracoes::numeric / a.acidentes, 1) AS infracoes_por_acidente
FROM acid a LEFT JOIN infr i USING (ano)
ORDER BY a.ano;
```

| ano | acidentes | mortos | infrações | infrações por acidente |
|---|---|---|---|---|
| 2015 | 122.158 | 6.866 | 5.408.986 | 44,3 |
| 2016 | 96.362 | 6.398 | 5.584.915 | 58,0 |
| 2017 | 89.567 | 6.248 | 6.023.833 | 67,3 |
| 2018 | 69.333 | 5.274 | 7.356.159 | 106,1 |
| 2019 | 67.558 | 5.340 | 5.742.110 | 85,0 |
| 2020 | 63.585 | 5.292 | 5.182.540 | 81,5 |
| 2021 | 64.567 | 5.397 | 5.241.299 | 81,2 |
| 2022 | 64.606 | 5.441 | 4.135.523 | 64,0 |
| 2023 | 67.766 | 5.627 | 5.946.483 | 87,8 |
| 2024 | 73.202 | 6.163 | 8.710.021 | 119,0 |
| 2025 | 72.529 | 6.043 | 10.204.474 | 140,7 |

### 4.2 Os 10 trechos de 10 km com mais mortes e a fiscalização no mesmo trecho

```sql
-- drill-across: cada fato é agregada separadamente pela dimensão conformada
-- D_TRECHO e só depois os resultados são combinados
WITH acid AS (
    SELECT sk_trecho, count(*) AS acidentes, sum(mortos) AS mortos
    FROM dw.f_acidente WHERE sk_trecho <> -1 GROUP BY sk_trecho
), infr AS (
    SELECT sk_trecho, sum(qtd_infracoes) AS infracoes, sum(flag_radar) AS radar
    FROM dw.f_infracao WHERE sk_trecho <> -1 GROUP BY sk_trecho
)
SELECT t.trecho_label, a.acidentes, a.mortos,
       coalesce(i.infracoes, 0) AS infracoes,
       round(100.0 * coalesce(i.radar, 0) / nullif(i.infracoes, 0), 1) AS pct_radar
FROM acid a
JOIN dw.d_trecho t USING (sk_trecho)
LEFT JOIN infr i USING (sk_trecho)
ORDER BY a.mortos DESC
LIMIT 10;
```

| trecho | acidentes | mortos | infrações | % radar |
|---|---|---|---|---|
| BR-116/SP km 220–230 | 4.621 | 140 | 539.748 | 77,5 |
| BR-381/SP km 80–90 | 1.651 | 134 | 85.086 | 35,6 |
| BR-116/SP km 210–220 | 4.000 | 133 | 243.983 | 55,7 |
| BR-116/RJ km 170–180 | 2.487 | 110 | 523.988 | 75,0 |
| BR-101/SC km 200–210 | 7.010 | 110 | 508.808 | 72,9 |
| BR-116/RJ km 180–190 | 1.972 | 109 | 240.331 | 67,6 |
| BR-101/PE km 50–60 | 1.620 | 99 | 48.982 | 0,0 |
| BR-101/PE km 70–80 | 2.054 | 97 | 70.829 | 0,0 |
| BR-101/PE km 40–50 | 1.986 | 93 | 43.634 | 0,0 |
| BR-381/MG km 480–490 | 3.035 | 92 | 102.091 | 65,0 |

### 4.3 Faixa horária: onde estão os acidentes graves e as infrações

```sql
WITH acid AS (
    SELECT h.faixa_horaria, h.faixa_ordem, count(*) AS acidentes, sum(f.flag_grave) AS graves
    FROM dw.f_acidente f JOIN dw.d_hora h USING (sk_hora)
    WHERE f.sk_hora <> -1 GROUP BY 1, 2
), infr AS (
    SELECT h.faixa_horaria, sum(f.qtd_infracoes) AS infracoes
    FROM dw.f_infracao f JOIN dw.d_hora h USING (sk_hora)
    WHERE f.sk_hora <> -1 GROUP BY 1
)
SELECT a.faixa_horaria,
       round(100.0 * a.graves / sum(a.graves) OVER (), 1) AS pct_acidentes_graves,
       round(100.0 * i.infracoes / sum(i.infracoes) OVER (), 1) AS pct_infracoes
FROM acid a JOIN infr i USING (faixa_horaria)
ORDER BY a.faixa_ordem;
```

| faixa horária | % dos acidentes graves | % das infrações |
|---|---|---|
| Madrugada | 13,9 | 6,2 |
| Manhã | 24,1 | 37,9 |
| Tarde | 28,3 | 40,2 |
| Noite | 33,8 | 15,8 |

