# Layouts dos arquivos brutos

Gerado por `etl/00_perfil.py` em 2026-11-23 12:17.

## acidentes

- **acidentes_L1**: anos 2015 · latin-1 ';'
- **acidentes_L2**: anos 2016 · latin-1 ';'
- **acidentes_L3**: anos 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025 · latin-1 ';'

| coluna | acidentes_L1 | acidentes_L2 | acidentes_L3 |
|---|---|---|---|
| id | ✓ | ✓ | ✓ |
| data_inversa | ✓ | ✓ | ✓ |
| dia_semana | ✓ | ✓ | ✓ |
| horario | ✓ | ✓ | ✓ |
| uf | ✓ | ✓ | ✓ |
| br | ✓ | ✓ | ✓ |
| km | ✓ | ✓ | ✓ |
| municipio | ✓ | ✓ | ✓ |
| causa_acidente | ✓ | ✓ | ✓ |
| tipo_acidente | ✓ | ✓ | ✓ |
| classificacao_acidente | ✓ | ✓ | ✓ |
| fase_dia | ✓ | ✓ | ✓ |
| sentido_via | ✓ | ✓ | ✓ |
| condicao_metereologica | ✓ | ✓ | ✓ |
| tipo_pista | ✓ | ✓ | ✓ |
| tracado_via | ✓ | ✓ | ✓ |
| uso_solo | ✓ | ✓ | ✓ |
| ano | ✓ |  |  |
| pessoas | ✓ | ✓ | ✓ |
| mortos | ✓ | ✓ | ✓ |
| feridos_leves | ✓ | ✓ | ✓ |
| feridos_graves | ✓ | ✓ | ✓ |
| ilesos | ✓ | ✓ | ✓ |
| ignorados | ✓ | ✓ | ✓ |
| feridos | ✓ | ✓ | ✓ |
| veiculos | ✓ | ✓ | ✓ |
| latitude |  |  | ✓ |
| longitude |  |  | ✓ |
| regional |  |  | ✓ |
| delegacia |  |  | ✓ |
| uop |  |  | ✓ |

## infracoes

- **infracoes_L1**: anos 2015, 2016 · utf-8 ','
- **infracoes_L2**: anos 2017, 2018 · latin-1 ','
- **infracoes_L3**: anos 2019 · utf-8 ';'
- **infracoes_L4**: anos 2020 · latin-1 ';'
- **infracoes_L5**: anos 2020, 2021 · latin-1 ';'
- **infracoes_L6**: anos 2022, 2023, 2024, 2025 · cp1252 ';'; latin-1 ';'

| coluna | infracoes_L1 | infracoes_L2 | infracoes_L3 | infracoes_L4 | infracoes_L5 | infracoes_L6 |
|---|---|---|---|---|---|---|
| dat_infracao | ✓ | ✓ |  |  |  |  |
| tip_abordagem | ✓ | ✓ |  |  |  |  |
| ind_assinou_auto | ✓ | ✓ |  |  |  |  |
| ind_veiculo_estrangeiro | ✓ | ✓ |  |  |  |  |
| ind_sentido_trafego | ✓ | ✓ |  |  |  |  |
| uf_placa | ✓ | ✓ | ✓ | ✓ |  | ✓ |
| uf_infracao | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| num_br_infracao | ✓ | ✓ |  |  |  |  |
| num_km_infracao | ✓ | ✓ |  |  |  |  |
| nom_municipio | ✓ | ✓ |  |  |  |  |
| descricao_abreviada | ✓ | ✓ |  |  |  |  |
| enquadramento | ✓ | ✓ |  |  |  |  |
| data_inicio_vigencia | ✓ | ✓ |  |  |  |  |
| data_fim_vigencia | ✓ | ✓ |  |  |  |  |
| med_realizada | ✓ | ✓ |  |  |  |  |
| med_considerada | ✓ | ✓ |  |  |  |  |
| exc_verificado | ✓ | ✓ |  |  |  |  |
| especie | ✓ | ✓ |  |  |  |  |
| nome_veiculo_marca | ✓ | ✓ |  |  |  |  |
| nom_modelo_veiculo | ✓ | ✓ |  |  |  |  |
| hora | ✓ | ✓ |  |  |  |  |
| cod_infracao |  | ✓ |  |  |  |  |
| numero_do_auto |  |  | ✓ | ✓ | ✓ | ✓ |
| data_da_infracao_dd_mm_aaaa |  |  | ✓ | ✓ | ✓ | ✓ |
| indicador_de_abordagem |  |  | ✓ | ✓ | ✓ | ✓ |
| assinatura_do_auto |  |  | ✓ | ✓ | ✓ | ✓ |
| indicador_veiculo_estrangeiro |  |  | ✓ | ✓ | ✓ | ✓ |
| sentido_trafego |  |  | ✓ | ✓ | ✓ | ✓ |
| br_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| km_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| municipio |  |  | ✓ | ✓ | ✓ | ✓ |
| codigo_da_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| descricao_abreviada_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| enquadramento_da_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| inicio_vigencia_da_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| fim_vigencia_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| medicao_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| descricao_especie_veiculo |  |  | ✓ | ✓ | ✓ | ✓ |
| descricao_marca_veiculo |  |  | ✓ | ✓ | ✓ | ✓ |
| hora_infracao |  |  | ✓ | ✓ | ✓ | ✓ |
| medicao_considerada |  |  | ✓ | ✓ | ✓ | ✓ |
| excesso_verificado |  |  | ✓ | ✓ | ✓ | ✓ |
| qtd_infracoes |  |  |  | ✓ | ✓ | ✓ |
| descricao_tipo_veiculo |  |  |  |  |  | ✓ |
| descricao_modelo_veiculo |  |  |  |  |  | ✓ |
