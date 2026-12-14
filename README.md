# BI PRF: acidentes × infrações nas rodovias federais (2015–2025)

Trabalho prático **"Implementação de uma Arquitetura de BI"**. UFES, COM11075, Tópicos Especiais em Banco de Dados II, prof. Antonio Almeida de Barros Junior.

**Pergunta central:** a fiscalização da PRF está onde o risco é maior?

Para responder, o projeto cruza duas bases de dados abertos da Polícia Rodoviária Federal: os **acidentes** (datatran) e os **autos de infração**, de 2015 a 2025. Os dados passam por um ETL em Python e são carregados num Data Warehouse dimensional no PostgreSQL. Os dashboards do Power BI leem esse DW.

---

## Arquitetura

```mermaid
flowchart LR
    A["Portal de dados abertos da PRF<br/>(download manual)"] --> B["dados/brutos/<br/>zip, rar e CSV"]
    B --> C["ETL em Python<br/>DuckDB"]
    C --> D["dados/intermediarios/<br/>Parquet"]
    D --> E[("PostgreSQL<br/>banco dw_prf, schema dw")]
    E --> F["Power BI Desktop<br/>dashboards"]
```

| Camada | Tecnologia | Onde fica |
|---|---|---|
| Fonte | CSVs da PRF (acidentes anuais, infrações mensais) | `dados/brutos/` (fora do repositório) |
| Staging e transformação | Python + DuckDB, gravando em Parquet | `etl/`, `dados/intermediarios/` (fora do repositório) |
| Data Warehouse | PostgreSQL 18 | `data_warehouse/` (DDL e consultas) |
| Visualização | Power BI Desktop, modo Import | `dashboards/` |

---

## Modelo dimensional

O DW é uma **constelação de fatos**: duas tabelas fato compartilham quatro dimensões conformadas. Acidentes e infrações são comparados por **drill-across**: cada fato é agregada separadamente pela dimensão comum e só depois os resultados são unidos.

![Modelo estrela v2](documentacao/modelo_estrela_v2.png)

| Tabela | Grão | Linhas |
|---|---|---:|
| `f_acidente` | 1 acidente | 851.233 |
| `f_infracao` | 1 linha da fonte (≈ 1 auto de infração) | 69.536.340 |

| Dimensão | Tipo | Conteúdo |
|---|---|---|
| `d_tempo` | conformada | 1 linha por dia de 2015 a 2025, com feriados e período da pandemia; `sk_tempo` = AAAAMMDD |
| `d_hora` | conformada | 24 horas e a faixa horária (madrugada, manhã, tarde, noite) |
| `d_trecho` | conformada | UF + BR + trecho de 10 km |
| `d_municipio` | conformada | UF + município |
| `d_causa` | acidentes | causa original e um grupo comum aos vocabulários de antes e depois de 2017 |
| `d_tipo_acidente` | acidentes | tipo original e o grupo |
| `d_condicao` | acidentes | dimensão "junk": clima, fase do dia, traçado e tipo de pista |
| `d_infracao` | infrações | enquadramento, descrição e grupo |
| `d_veiculo` | infrações | espécie do veículo |

Toda dimensão tem o membro `-1` ("Não informado").

O passo 07 cria ainda três **tabelas agregadas** para o Power BI, que não consegue importar os 69,5 milhões de linhas de infrações:

| Tabela | Grão |
|---|---|
| `a_infracao_trecho_mes` | trecho × mês |
| `a_infracao_trecho_grupo` | trecho × ano × grupo de infração |
| `a_trecho_geo` | trecho (coordenada mediana dos acidentes, para o mapa) |

---

## Estrutura do repositório

```
.
├── README.md
├── requirements.txt
├── etl/                         pipeline em Python
│   ├── run_etl.py               executa os passos em sequência
│   ├── comum.py                 funções compartilhadas (encoding, separador, nomes de colunas)
│   ├── 00_perfil.py             perfil exploratório dos brutos (opcional)
│   ├── 01_verificar_fontes.py   confere os brutos contra o manifesto
│   ├── 02_staging.py            leitura, padronização e limpeza → Parquet
│   ├── 03_dimensoes.py          9 dimensões → Parquet
│   ├── 04_fatos.py              2 fatos com chaves substitutas → Parquet
│   ├── 05_carga.py              carga no PostgreSQL
│   ├── 06_validacao.py          conciliação fonte → DW e relatório
│   ├── 07_agregados.py          tabelas agregadas para o Power BI
│   └── mapeamentos/grupos.csv   de-para manual dos grupos de causa, tipo e infração
├── data_warehouse/
│   ├── 01_criar_tabelas.sql     schema dw, tabelas e chaves primárias
│   ├── 02_chaves_indices.sql    chaves estrangeiras e índices
│   ├── 03_consultas_teste.sql   consultas de verificação
│   └── 04_consultas_slide_resultados.sql   consultas de drill-across entre as fatos
├── documentacao/
│   ├── regras_transformacao.md  regras de limpeza R-01 a R-31 e problemas da fonte F-01 a F-04
│   ├── modelo_estrela_v2.png/.svg
│   ├── perfil/                  saída do 00_perfil.py (layouts, colunas, valores)
│   ├── relatorio_dimensoes.md   gerado pelo passo 03
│   ├── relatorio_fatos.md       gerado pelo passo 04
│   ├── relatorio_validacao.md   gerado pelo passo 06
│   └── execucao_etl.md          resumo da última execução do run_etl.py
├── dados/
│   ├── fontes.csv               manifesto dos arquivos baixados (URL, SHA-256, tamanho)
│   ├── extraidos.csv            manifesto dos CSVs extraídos (nome e tamanho)
│   └── rejeitados/              linhas descartadas pelo ETL, com o motivo
└── dashboards/
    ├── prf_dashboards.pbix      relatório do Power BI
    └── tema_prf.json            tema de cores
```

**Fora do repositório** (grandes demais ou regeneráveis): `dados/brutos/` (~17 GB), `dados/intermediarios/` (~1,1 GB), `dados/logs/` e o ambiente virtual `.venv/`.

---

## Como reproduzir

Testado no Windows 11 com PowerShell, Python 3.14 e PostgreSQL 18.4.

### 1. Pré-requisitos

- **Python 3.10 ou mais novo**
- **PostgreSQL** rodando localmente, com um usuário que possa criar bancos (o passo 05 cria o `dw_prf` se ele não existir)
- **7-Zip** ou WinRAR, porque as infrações de 2015 a 2017 vêm em `.rar`
- **Power BI Desktop**, só para abrir os dashboards
- Espaço em disco: ~17 GB para os brutos, ~1,1 GB para os intermediários, mais o banco

### 2. Ambiente Python

```powershell
git clone <url-deste-repositorio>
cd <pasta-do-repositorio>
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Dados brutos

Os brutos não estão no repositório. Baixe-os à mão no [portal de dados abertos da PRF](https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf):

- **Acidentes:** "Agrupados por ocorrência", um arquivo por ano, de 2015 a 2025
- **Infrações:** um arquivo por ano, de 2015 a 2025

Organize-os assim:

```
dados/brutos/
├── acidentes/
│   ├── zips/        datatran2015.zip … datatran2025.zip
│   └── extraidos/   datatran2015.csv … datatran2025.csv
└── infracoes/
    ├── zips/        infracoes_2015.rar … infrações_2025.zip
    └── extraidos/
        ├── 2015/    CSVs mensais de 2015
        ├── …
        └── 2025/    CSVs mensais de 2025
```

Os nomes e caminhos exatos de cada arquivo estão em [`dados/fontes.csv`](dados/fontes.csv) (compactados) e [`dados/extraidos.csv`](dados/extraidos.csv) (CSVs extraídos). O passo 01 confere se todos estão presentes, com o tamanho certo e o mesmo SHA-256 dos arquivos usados neste trabalho. O ETL não baixa nada da internet.

> Se a PRF republicar algum arquivo, o SHA-256 deixa de bater e o passo 01 avisa. Os números do DW podem então diferir dos documentados aqui.

### 4. Senha do PostgreSQL

A senha não fica no código. Os scripts a leem da variável `PGPASSWORD` ou do arquivo `%APPDATA%\postgresql\pgpass.conf`:

```powershell
$env:PGPASSWORD = "sua_senha"
```

Por padrão, a conexão usa `localhost:5432`, o usuário `postgres` e o banco `dw_prf`. Para mudar, use `--host`, `--porta`, `--usuario` e `--banco`.

### 5. Executar o pipeline

```powershell
python etl/run_etl.py
```

Esse comando roda os passos 01 a 07 em sequência e leva cerca de 23 minutos. Ele para no primeiro passo que falhar e grava o log em `dados/logs/` e o resumo em `documentacao/execucao_etl.md`. Todos os passos recriam as próprias saídas, então o pipeline pode ser executado de novo quantas vezes for preciso.

| Opção | Efeito |
|---|---|
| `--listar` | só mostra os passos |
| `--de 05` | retoma a partir de um passo |
| `--de 03 --ate 04` | roda só um intervalo |
| `--rapido` | passo 01 sem calcular o SHA-256 |
| `--com-perfil` | inclui o passo 00 (perfil dos brutos) |

| Passo | O que faz | Saída |
|---|---|---|
| 01 | confere os brutos contra os manifestos | — |
| 02 | lê os 6 layouts de infrações e os 3 de acidentes, aplica as regras de limpeza | Parquet por base e ano, `dados/rejeitados/` |
| 03 | monta as 9 dimensões | Parquet, `relatorio_dimensoes.md` |
| 04 | monta as 2 fatos, achando a chave substituta de cada dimensão | Parquet, `relatorio_fatos.md` |
| 05 | cria as tabelas e carrega tudo numa única transação, com `COPY` | banco `dw_prf` |
| 06 | concilia fonte → staging → DW e confere chaves e coerência | `relatorio_validacao.md` |
| 07 | cria as tabelas agregadas para o Power BI | 3 tabelas `a_*` |

### 6. Conferir o resultado

- [`documentacao/relatorio_validacao.md`](documentacao/relatorio_validacao.md) deve terminar com **0 FALHA**.
- As consultas de [`data_warehouse/03_consultas_teste.sql`](data_warehouse/03_consultas_teste.sql) podem ser rodadas no pgAdmin, no DBeaver ou pelo psql:

```powershell
psql -U postgres -d dw_prf -f data_warehouse/03_consultas_teste.sql
```

### 7. Dashboards

Abra `dashboards/prf_dashboards.pbix` no Power BI Desktop. O arquivo já vem com os dados importados, então dá para navegar sem o banco. Para atualizar a partir do seu DW, clique em **Atualizar**. Se o seu PostgreSQL não estiver em `localhost:5432`, ajuste a conexão antes em *Transformar dados → Configurações da fonte de dados*.

As páginas são Panorama, Trechos críticos, Risco × Fiscalização, Quando acontecem e Por que acontecem.

---

## Validação

Resultado da última execução: **22 verificações, 21 OK, 1 ATENÇÃO e 0 FALHA**.

| Medida | Valor no DW |
|---|---:|
| Acidentes | 851.233 |
| Mortos | 64.089 |
| Linhas de infração | 69.536.340 |
| Infrações (`qtd_infracoes`) | 69.536.343 |
| Chaves estrangeiras validadas | 13 de 13 |

A conciliação bate ano a ano, da linha lida no CSV bruto até a linha no banco. Os detalhes estão no [relatório de validação](documentacao/relatorio_validacao.md).

---

## Limitações da fonte

Estes problemas vêm dos próprios dados da PRF. Eles estão documentados em [`regras_transformacao.md`](documentacao/regras_transformacao.md) e não foram "corrigidos" no ETL.

- **F-01: junho de 2024 não existe nas infrações.** O arquivo oficial não tem esse mês.
- **F-04: falta a espécie do veículo em 24,55% das infrações.** Isso acontece quase só em autuações por radar de 2015 a 2021, quando o veículo não é identificado. Essas linhas ficam com `sk_veiculo = -1`.
- **Acidentes de 2015 e 2016 não têm coordenadas** (25,67% do total), então não aparecem no mapa.
- **Em 2017 a PRF mudou o vocabulário** de causa e de tipo de acidente. A coluna `grupo` das dimensões, mapeada em [`etl/mapeamentos/grupos.csv`](etl/mapeamentos/grupos.csv), permite comparar o período todo.

---

## Fonte dos dados

Polícia Rodoviária Federal: [Dados Abertos da PRF](https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf).

## Autoria

Guilherme Bissoli Zoboli
