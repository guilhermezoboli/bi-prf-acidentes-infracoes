-- =====================================================================
-- 03_consultas_teste.sql - Consultas de teste no DW PRF (banco dw_prf, schema dw)
--
-- Todas as consultas são SOMENTE LEITURA (SELECT). Podem ser rodadas uma a uma
-- no pgAdmin / DBeaver, ou todas de uma vez pelo psql:
--     psql -U postgres -d dw_prf -f data_warehouse/03_consultas_teste.sql
--
-- As que leem a f_infracao (69,5 milhões de linhas) podem levar alguns
-- segundos. As marcadas com [LENTA] varrem a tabela inteira.
-- =====================================================================

-- As tabelas estão escritas com o schema (dw.f_acidente), então não é preciso rodar SET search_path.


-- =====================================================================
-- PARTE A - Conferência básica: o DW está lá?
-- =====================================================================

-- A1. Quantas linhas tem cada tabela (contagem exata)
SELECT 'd_tempo' AS tabela, count(*) AS linhas FROM dw.d_tempo
UNION ALL SELECT 'd_hora',          count(*) FROM dw.d_hora
UNION ALL SELECT 'd_trecho',        count(*) FROM dw.d_trecho
UNION ALL SELECT 'd_municipio',     count(*) FROM dw.d_municipio
UNION ALL SELECT 'd_causa',         count(*) FROM dw.d_causa
UNION ALL SELECT 'd_tipo_acidente', count(*) FROM dw.d_tipo_acidente
UNION ALL SELECT 'd_condicao',      count(*) FROM dw.d_condicao
UNION ALL SELECT 'd_infracao',      count(*) FROM dw.d_infracao
UNION ALL SELECT 'd_veiculo',       count(*) FROM dw.d_veiculo
UNION ALL SELECT 'f_acidente',      count(*) FROM dw.f_acidente
UNION ALL SELECT 'f_infracao',      count(*) FROM dw.f_infracao;   -- [LENTA] esperado: 851.233 e 69.536.340

-- A2. O membro -1 ("Não informado") existe nas dimensões?
SELECT * FROM dw.d_trecho    WHERE sk_trecho    = -1;
SELECT * FROM dw.d_municipio WHERE sk_municipio = -1;
SELECT * FROM dw.d_veiculo   WHERE sk_veiculo   = -1;

-- A3. Uma olhada nas dimensões
SELECT * FROM dw.d_tempo WHERE ano = 2024 AND feriado = 'S' ORDER BY data;   -- feriados de 2024
SELECT * FROM dw.d_hora ORDER BY hora;                                       -- as 24 horas e as faixas
SELECT * FROM dw.d_trecho WHERE uf = 'ES' AND br = 101 ORDER BY km_inicio LIMIT 20;


-- =====================================================================
-- PARTE B - Acidentes (F_ACIDENTE)
-- =====================================================================

-- B1. Série anual: acidentes, mortos e feridos graves
SELECT t.ano,
       count(*)              AS acidentes,
       sum(f.mortos)         AS mortos,
       sum(f.feridos_graves) AS feridos_graves,
       sum(f.flag_fatal)     AS acidentes_fatais
FROM dw.f_acidente f
JOIN dw.d_tempo t USING (sk_tempo)
GROUP BY t.ano
ORDER BY t.ano;                         -- total de mortos esperado: 64.089

-- B2. Os 10 estados com mais mortes
SELECT tr.uf, count(*) AS acidentes, sum(f.mortos) AS mortos,
       round(100.0 * sum(f.flag_fatal) / count(*), 2) AS pct_acidentes_fatais
FROM dw.f_acidente f
JOIN dw.d_trecho tr USING (sk_trecho)
WHERE f.sk_trecho <> -1
GROUP BY tr.uf
ORDER BY mortos DESC
LIMIT 10;

-- B3. Os 10 trechos de 10 km mais letais do país
SELECT tr.trecho_label, count(*) AS acidentes, sum(f.mortos) AS mortos
FROM dw.f_acidente f
JOIN dw.d_trecho tr USING (sk_trecho)
WHERE tr.km_inicio IS NOT NULL
GROUP BY tr.trecho_label
ORDER BY mortos DESC
LIMIT 10;                               -- esperado no topo: BR-116/SP km 220–230 (140 mortos)

-- B4. Grupos de causa: quais matam mais (comparável em todos os anos graças ao "grupo")
SELECT c.grupo_causa, count(*) AS acidentes, sum(f.mortos) AS mortos
FROM dw.f_acidente f
JOIN dw.d_causa c USING (sk_causa)
GROUP BY c.grupo_causa
ORDER BY mortos DESC;

-- B5. Faixa horária: onde estão os acidentes graves
SELECT h.faixa_horaria,
       count(*)          AS acidentes,
       sum(f.flag_grave) AS acidentes_graves,
       round(100.0 * sum(f.flag_grave) / sum(sum(f.flag_grave)) OVER (), 1) AS pct_dos_graves
FROM dw.f_acidente f
JOIN dw.d_hora h USING (sk_hora)
GROUP BY h.faixa_horaria, h.faixa_ordem
ORDER BY h.faixa_ordem;                 -- esperado: Noite ~33,8% dos graves

-- B6. Dia da semana × fim de semana
SELECT t.dia_semana_num, t.dia_semana, count(*) AS acidentes, sum(f.mortos) AS mortos
FROM dw.f_acidente f
JOIN dw.d_tempo t USING (sk_tempo)
GROUP BY t.dia_semana_num, t.dia_semana
ORDER BY t.dia_semana_num;

-- B7. Pré-pandemia × pandemia × pós-pandemia (média anual, para comparar períodos de tamanhos diferentes)
SELECT t.periodo,
       count(DISTINCT t.ano)                      AS anos,
       round(count(*)::numeric / count(DISTINCT t.ano))      AS acidentes_por_ano,
       round(sum(f.mortos)::numeric / count(DISTINCT t.ano)) AS mortos_por_ano
FROM dw.f_acidente f
JOIN dw.d_tempo t USING (sk_tempo)
GROUP BY t.periodo
ORDER BY min(t.ano);

-- B8. Condições: clima × traçado (dimensão junk)
SELECT c.condicao_meteorologica, c.tracado_simplificado,
       count(*) AS acidentes, sum(f.mortos) AS mortos,
       round(100.0 * sum(f.flag_fatal) / count(*), 2) AS pct_fatais
FROM dw.f_acidente f
JOIN dw.d_condicao c USING (sk_condicao)
GROUP BY 1, 2
HAVING count(*) > 1000
ORDER BY pct_fatais DESC
LIMIT 15;

-- B9. Feriados: o dia de feriado é mais perigoso?
SELECT t.feriado,
       count(DISTINCT t.sk_tempo)                                   AS dias,
       round(count(*)::numeric / count(DISTINCT t.sk_tempo), 1)     AS acidentes_por_dia,
       round(sum(f.mortos)::numeric / count(DISTINCT t.sk_tempo), 2) AS mortos_por_dia
FROM dw.f_acidente f
JOIN dw.d_tempo t USING (sk_tempo)
GROUP BY t.feriado;


-- =====================================================================
-- PARTE C - Infrações (F_INFRACAO)  [todas varrem 69,5 mi de linhas]
-- =====================================================================

-- C1. Série anual: infrações, % radar e % com abordagem
SELECT t.ano,
       sum(f.qtd_infracoes)                                        AS infracoes,
       round(100.0 * sum(f.flag_radar) / count(*), 1)              AS pct_radar,
       round(100.0 * sum(f.flag_com_abordagem) / count(*), 1)      AS pct_abordagem
FROM dw.f_infracao f
JOIN dw.d_tempo t USING (sk_tempo)
GROUP BY t.ano
ORDER BY t.ano;

-- C2. Os 10 grupos de infração mais autuados
SELECT i.grupo_infracao, sum(f.qtd_infracoes) AS infracoes
FROM dw.f_infracao f
JOIN dw.d_infracao i USING (sk_infracao)
GROUP BY i.grupo_infracao
ORDER BY infracoes DESC
LIMIT 10;

-- C3. Espécie de veículo (mostra o "Não informado" do F-04)
SELECT v.especie_veiculo, sum(f.qtd_infracoes) AS infracoes,
       round(100.0 * sum(f.qtd_infracoes) / sum(sum(f.qtd_infracoes)) OVER (), 2) AS pct
FROM dw.f_infracao f
JOIN dw.d_veiculo v USING (sk_veiculo)
GROUP BY v.especie_veiculo
ORDER BY infracoes DESC
LIMIT 10;                               -- "Não informado" ~24,55%

-- C4. Meses sem infrações (deve aparecer só 2024-06, limitação F-01)
SELECT t.ano, t.mes
FROM dw.d_tempo t
WHERE t.sk_tempo <> -1
GROUP BY t.ano, t.mes
HAVING NOT EXISTS (
    SELECT 1 FROM dw.f_infracao f
    WHERE f.sk_tempo BETWEEN t.ano * 10000 + t.mes * 100 + 1
                         AND t.ano * 10000 + t.mes * 100 + 31
)
ORDER BY 1, 2;


-- =====================================================================
-- PARTE D - Drill-across: acidentes × fiscalização (a pergunta central)
--   Cada fato é agregada SEPARADAMENTE pela dimensão conformada e só
--   depois as duas são juntadas. (Juntar as fatos linha a linha
--   multiplicaria os números.)
-- =====================================================================

-- D1. Faixa horária: % dos acidentes graves × % das infrações
WITH acid AS (
    SELECT h.faixa_horaria, h.faixa_ordem, sum(f.flag_grave) AS graves
    FROM dw.f_acidente f JOIN dw.d_hora h USING (sk_hora)
    GROUP BY 1, 2
), infr AS (
    SELECT h.faixa_horaria, sum(f.qtd_infracoes) AS infracoes
    FROM dw.f_infracao f JOIN dw.d_hora h USING (sk_hora)
    GROUP BY 1
)
SELECT a.faixa_horaria,
       round(100.0 * a.graves    / sum(a.graves)    OVER (), 1) AS pct_acidentes_graves,
       round(100.0 * i.infracoes / sum(i.infracoes) OVER (), 1) AS pct_infracoes
FROM acid a JOIN infr i USING (faixa_horaria)
ORDER BY a.faixa_ordem;                 -- esperado: Noite 33,8% × 15,8%

-- D2. Os 20 trechos mais letais e a fiscalização no mesmo trecho
WITH acid AS (
    SELECT sk_trecho, count(*) AS acidentes, sum(mortos) AS mortos
    FROM dw.f_acidente WHERE sk_trecho <> -1 GROUP BY sk_trecho
), infr AS (
    SELECT sk_trecho, sum(qtd_infracoes) AS infracoes, sum(flag_radar) AS radar
    FROM dw.f_infracao WHERE sk_trecho <> -1 GROUP BY sk_trecho
)
SELECT t.trecho_label, a.acidentes, a.mortos,
       coalesce(i.infracoes, 0)                                    AS infracoes,
       round(100.0 * coalesce(i.radar, 0) / nullif(i.infracoes, 0), 1) AS pct_radar,
       round(coalesce(i.infracoes, 0)::numeric / a.mortos, 0)      AS infracoes_por_morto
FROM acid a
JOIN dw.d_trecho t USING (sk_trecho)
LEFT JOIN infr i USING (sk_trecho)
WHERE t.km_inicio IS NOT NULL
ORDER BY a.mortos DESC
LIMIT 20;

-- D3. Por UF: mortos × infrações (quem fiscaliza mais por morte?)
WITH acid AS (
    SELECT t.uf, sum(f.mortos) AS mortos
    FROM dw.f_acidente f JOIN dw.d_trecho t USING (sk_trecho)
    WHERE f.sk_trecho <> -1 GROUP BY t.uf
), infr AS (
    SELECT t.uf, sum(f.qtd_infracoes) AS infracoes
    FROM dw.f_infracao f JOIN dw.d_trecho t USING (sk_trecho)
    WHERE f.sk_trecho <> -1 GROUP BY t.uf
)
SELECT a.uf, a.mortos, i.infracoes,
       round(i.infracoes::numeric / a.mortos) AS infracoes_por_morto
FROM acid a JOIN infr i USING (uf)
ORDER BY infracoes_por_morto;           -- no topo: estados com MENOS fiscalização por morte

-- D4. Infrações por acidente, ano a ano (esperado: de ~44 em 2015 a ~141 em 2025)
WITH acid AS (
    SELECT t.ano, count(*) AS acidentes
    FROM dw.f_acidente f JOIN dw.d_tempo t USING (sk_tempo) GROUP BY t.ano
), infr AS (
    SELECT t.ano, sum(f.qtd_infracoes) AS infracoes
    FROM dw.f_infracao f JOIN dw.d_tempo t USING (sk_tempo) GROUP BY t.ano
)
SELECT ano, acidentes, infracoes, round(infracoes::numeric / acidentes) AS infracoes_por_acidente
FROM acid JOIN infr USING (ano)
ORDER BY ano;

-- D5. Municípios com mais mortes e quanto foram fiscalizados
WITH acid AS (
    SELECT sk_municipio, sum(mortos) AS mortos
    FROM dw.f_acidente WHERE sk_municipio <> -1 GROUP BY sk_municipio
), infr AS (
    SELECT sk_municipio, sum(qtd_infracoes) AS infracoes
    FROM dw.f_infracao WHERE sk_municipio <> -1 GROUP BY sk_municipio
)
SELECT m.municipio, m.uf, a.mortos, coalesce(i.infracoes, 0) AS infracoes
FROM acid a
JOIN dw.d_municipio m USING (sk_municipio)
LEFT JOIN infr i USING (sk_municipio)
ORDER BY a.mortos DESC
LIMIT 15;
