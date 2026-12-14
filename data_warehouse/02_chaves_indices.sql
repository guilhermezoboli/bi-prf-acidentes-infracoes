-- =====================================================================
-- 02_chaves_indices.sql - Chaves estrangeiras e índices
--
-- Executado por etl/05_carga.py DEPOIS da carga dos dados. Se alguma linha
-- de fato apontar para uma sk inexistente, a criação da FK falha e a carga
-- inteira é desfeita (tudo roda numa única transação).
-- =====================================================================

-- ---------------------------------------------------------------------
-- F_ACIDENTE -> dimensões
-- ---------------------------------------------------------------------
ALTER TABLE dw.f_acidente
    ADD CONSTRAINT fk_acid_tempo     FOREIGN KEY (sk_tempo)         REFERENCES dw.d_tempo (sk_tempo),
    ADD CONSTRAINT fk_acid_hora      FOREIGN KEY (sk_hora)          REFERENCES dw.d_hora (sk_hora),
    ADD CONSTRAINT fk_acid_trecho    FOREIGN KEY (sk_trecho)        REFERENCES dw.d_trecho (sk_trecho),
    ADD CONSTRAINT fk_acid_municipio FOREIGN KEY (sk_municipio)     REFERENCES dw.d_municipio (sk_municipio),
    ADD CONSTRAINT fk_acid_causa     FOREIGN KEY (sk_causa)         REFERENCES dw.d_causa (sk_causa),
    ADD CONSTRAINT fk_acid_tipo      FOREIGN KEY (sk_tipo_acidente) REFERENCES dw.d_tipo_acidente (sk_tipo_acidente),
    ADD CONSTRAINT fk_acid_condicao  FOREIGN KEY (sk_condicao)      REFERENCES dw.d_condicao (sk_condicao);

-- ---------------------------------------------------------------------
-- F_INFRACAO -> dimensões
-- ---------------------------------------------------------------------
ALTER TABLE dw.f_infracao
    ADD CONSTRAINT fk_infr_tempo     FOREIGN KEY (sk_tempo)     REFERENCES dw.d_tempo (sk_tempo),
    ADD CONSTRAINT fk_infr_hora      FOREIGN KEY (sk_hora)      REFERENCES dw.d_hora (sk_hora),
    ADD CONSTRAINT fk_infr_trecho    FOREIGN KEY (sk_trecho)    REFERENCES dw.d_trecho (sk_trecho),
    ADD CONSTRAINT fk_infr_municipio FOREIGN KEY (sk_municipio) REFERENCES dw.d_municipio (sk_municipio),
    ADD CONSTRAINT fk_infr_infracao  FOREIGN KEY (sk_infracao)  REFERENCES dw.d_infracao (sk_infracao),
    ADD CONSTRAINT fk_infr_veiculo   FOREIGN KEY (sk_veiculo)   REFERENCES dw.d_veiculo (sk_veiculo);

-- ---------------------------------------------------------------------
-- Índices nas chaves das fatos
--   F_ACIDENTE (0,85 mi linhas): todas as chaves.
--   F_INFRACAO (69,5 mi linhas): só as chaves de alta cardinalidade, que são
--   os eixos de análise e do drill-across. sk_hora (25 valores) e
--   sk_veiculo (9 valores) não ganham índice: o PostgreSQL faria varredura
--   completa de qualquer forma.
-- ---------------------------------------------------------------------
CREATE INDEX ix_acid_tempo     ON dw.f_acidente (sk_tempo);
CREATE INDEX ix_acid_hora      ON dw.f_acidente (sk_hora);
CREATE INDEX ix_acid_trecho    ON dw.f_acidente (sk_trecho);
CREATE INDEX ix_acid_municipio ON dw.f_acidente (sk_municipio);
CREATE INDEX ix_acid_causa     ON dw.f_acidente (sk_causa);
CREATE INDEX ix_acid_tipo      ON dw.f_acidente (sk_tipo_acidente);
CREATE INDEX ix_acid_condicao  ON dw.f_acidente (sk_condicao);

CREATE INDEX ix_infr_tempo     ON dw.f_infracao (sk_tempo);
CREATE INDEX ix_infr_trecho    ON dw.f_infracao (sk_trecho);
CREATE INDEX ix_infr_municipio ON dw.f_infracao (sk_municipio);
CREATE INDEX ix_infr_infracao  ON dw.f_infracao (sk_infracao);

-- estatísticas atualizadas para o otimizador
ANALYZE dw.d_tempo, dw.d_hora, dw.d_trecho, dw.d_municipio, dw.d_causa, dw.d_tipo_acidente,
        dw.d_condicao, dw.d_infracao, dw.d_veiculo, dw.f_acidente, dw.f_infracao;
