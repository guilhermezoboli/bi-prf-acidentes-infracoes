-- =====================================================================
-- 01_criar_tabelas.sql - Data Warehouse PRF (modelo estrela v2)
--
-- Cria o schema dw e as 11 tabelas (9 dimensões + 2 fatos), só com as
-- chaves primárias. As chaves estrangeiras e os índices ficam em
-- 02_chaves_indices.sql, executado DEPOIS da carga (carregar sem FK e
-- índices é bem mais rápido, e a criação das FK no fim valida tudo de uma vez).
--
-- Executado por etl/05_carga.py. A carga é completa: as tabelas são
-- apagadas e recriadas a cada execução.
--
-- Chaves substitutas (sk): calculadas no ETL (Python/DuckDB), não pelo banco.
--   sk_tempo = AAAAMMDD; sk_hora = hora; demais sequenciais; -1 = "Não informado".
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS dw;

DROP TABLE IF EXISTS dw.f_acidente, dw.f_infracao CASCADE;
DROP TABLE IF EXISTS dw.d_tempo, dw.d_hora, dw.d_trecho, dw.d_municipio, dw.d_causa,
                     dw.d_tipo_acidente, dw.d_condicao, dw.d_infracao, dw.d_veiculo CASCADE;

-- ---------------------------------------------------------------------
-- Dimensões conformadas (usadas pelas duas fatos)
-- ---------------------------------------------------------------------
CREATE TABLE dw.d_tempo (
    sk_tempo        INTEGER  PRIMARY KEY,      -- AAAAMMDD
    data            DATE,
    dia             SMALLINT,
    dia_semana      TEXT,
    dia_semana_num  SMALLINT,                  -- 1 = segunda ... 7 = domingo
    mes             SMALLINT,
    nome_mes        TEXT,
    trimestre       SMALLINT,
    semestre        SMALLINT,
    ano             SMALLINT,
    fim_de_semana   TEXT,                      -- S/N
    feriado         TEXT,                      -- S/N
    nome_feriado    TEXT,
    tipo_feriado    TEXT,                      -- Nacional / Ponto facultativo
    periodo         TEXT                       -- Pré-pandemia / Pandemia / Pós-pandemia
);

CREATE TABLE dw.d_hora (
    sk_hora         INTEGER  PRIMARY KEY,      -- = hora (0-23)
    hora            SMALLINT,
    faixa_horaria   TEXT,                      -- Madrugada / Manhã / Tarde / Noite
    faixa_ordem     SMALLINT
);

CREATE TABLE dw.d_trecho (
    sk_trecho       INTEGER  PRIMARY KEY,
    regiao          TEXT,
    uf              TEXT,
    br              SMALLINT,
    km_inicio       SMALLINT,                  -- NULL = "km não informado" daquela UF+BR
    km_fim          SMALLINT,
    trecho_label    TEXT                       -- ex.: BR-101/ES km 250–260
);

CREATE TABLE dw.d_municipio (
    sk_municipio    INTEGER  PRIMARY KEY,
    uf              TEXT,
    municipio       TEXT,                      -- maiúsculas, sem acento (R-14)
    local_mapa      TEXT                       -- "Município, UF, Brasil" (para mapas)
);

-- ---------------------------------------------------------------------
-- Dimensões exclusivas de acidentes
-- ---------------------------------------------------------------------
CREATE TABLE dw.d_causa (
    sk_causa        INTEGER  PRIMARY KEY,
    causa_acidente  TEXT,
    grupo_causa     TEXT,                      -- de-para manual (R-15)
    vocabulario     TEXT                       -- 2015–2016 / 2017+ / 2015–2025
);

CREATE TABLE dw.d_tipo_acidente (
    sk_tipo_acidente INTEGER PRIMARY KEY,
    tipo_acidente    TEXT,
    grupo_tipo       TEXT,
    vocabulario      TEXT
);

CREATE TABLE dw.d_condicao (                   -- dimensão "junk" (R-16b)
    sk_condicao            INTEGER PRIMARY KEY,
    condicao_meteorologica TEXT,               -- agrupada
    fase_dia               TEXT,
    tracado_simplificado   TEXT,               -- Reta / Curva / Outros
    tipo_pista             TEXT
);

-- ---------------------------------------------------------------------
-- Dimensões exclusivas de infrações
-- ---------------------------------------------------------------------
CREATE TABLE dw.d_infracao (
    sk_infracao        INTEGER PRIMARY KEY,
    enquadramento      TEXT,                   -- artigo do CTB padronizado (R-27)
    descricao_infracao TEXT,
    cod_infracao       TEXT,
    grupo_infracao     TEXT,
    ano_inicio         SMALLINT,
    ano_fim            SMALLINT
);

CREATE TABLE dw.d_veiculo (
    sk_veiculo      INTEGER  PRIMARY KEY,
    especie_chave   TEXT,                      -- forma normalizada usada no lookup
    especie_veiculo TEXT                       -- forma de exibição
);

-- ---------------------------------------------------------------------
-- Fatos
-- ---------------------------------------------------------------------
CREATE TABLE dw.f_acidente (                   -- grão: 1 acidente
    sk_tempo          INTEGER  NOT NULL,
    sk_hora           INTEGER  NOT NULL,
    sk_trecho         INTEGER  NOT NULL,
    sk_municipio      INTEGER  NOT NULL,
    sk_causa          INTEGER  NOT NULL,
    sk_tipo_acidente  INTEGER  NOT NULL,
    sk_condicao       INTEGER  NOT NULL,
    id_acidente       BIGINT   NOT NULL,       -- degenerada (id do datatran)
    latitude          DOUBLE PRECISION,        -- degenerada (2017+)
    longitude         DOUBLE PRECISION,
    pessoas           INTEGER  NOT NULL,
    mortos            INTEGER  NOT NULL,
    feridos_graves    INTEGER  NOT NULL,
    feridos_leves     INTEGER  NOT NULL,
    veiculos          INTEGER  NOT NULL,
    flag_com_vitima   SMALLINT NOT NULL,       -- 0/1 (R-30)
    flag_grave        SMALLINT NOT NULL,
    flag_fatal        SMALLINT NOT NULL,
    PRIMARY KEY (id_acidente, sk_tempo)        -- R-26: id + data identifica o acidente
);

CREATE TABLE dw.f_infracao (                   -- grão: 1 linha da fonte (~1 auto)
    sk_tempo           INTEGER  NOT NULL,
    sk_hora            INTEGER  NOT NULL,
    sk_trecho          INTEGER  NOT NULL,
    sk_municipio       INTEGER  NOT NULL,
    sk_infracao        INTEGER  NOT NULL,
    sk_veiculo         INTEGER  NOT NULL,
    qtd_infracoes      INTEGER  NOT NULL,
    flag_com_abordagem SMALLINT NOT NULL,      -- 0/1 (R-28)
    flag_radar         SMALLINT NOT NULL       -- 0/1: velocidade sem abordagem
    -- sem chave primária: a fonte não tem identificador do auto antes de 2019
);

COMMENT ON SCHEMA dw IS 'Data Warehouse PRF 2015-2025: acidentes (datatran) x infrações. Carga: etl/05_carga.py';
COMMENT ON TABLE dw.f_acidente IS 'Grão: 1 acidente. Fonte: datatran PRF 2015-2025.';
COMMENT ON TABLE dw.f_infracao IS 'Grão: 1 linha do arquivo de infrações (~1 auto). Fonte: PRF 2015-2025 (sem jun/2024).';
