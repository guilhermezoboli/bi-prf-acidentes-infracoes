-- =====================================================================
-- 04_consultas_slide_resultados.sql - Consultas que geram os números do
-- slide "07 · Primeiros sinais: o que o DW já mostra"
--
-- Todas são SOMENTE LEITURA. Rode uma de cada vez (selecione e aperte F5).
-- As 4 cruzam acidentes e infrações por DRILL-ACROSS: cada fato é agregada
-- separadamente pela dimensão conformada (D_HORA ou D_TRECHO) e só depois
-- os dois resultados são unidos. Assim uma fato não multiplica a outra.
--
-- Definições usadas (passo 04_fatos.py):
--   flag_grave = 1  se o acidente teve pelo menos 1 morto ou ferido grave
--   flag_radar = 1  se a infração é de velocidade E sem abordagem do condutor
-- Tempo esperado: de alguns segundos a ~1 min cada (f_infracao tem 69,5 mi de linhas).
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1) NOITE e MADRUGADA: % dos acidentes graves × % das infrações
--    Esperado: Madrugada 13,9% × 6,2%  ·  Noite 33,8% × 15,8%
-- ---------------------------------------------------------------------
WITH acid AS (                                   -- acidentes graves por faixa horária
    SELECT h.faixa_horaria, h.faixa_ordem,
           count(*)          AS acidentes,
           sum(f.flag_grave) AS graves
    FROM dw.f_acidente f
    JOIN dw.d_hora h USING (sk_hora)
    WHERE f.sk_hora <> -1
    GROUP BY 1, 2
), infr AS (                                     -- infrações por faixa horária
    SELECT h.faixa_horaria,
           sum(f.qtd_infracoes) AS infracoes
    FROM dw.f_infracao f
    JOIN dw.d_hora h USING (sk_hora)
    WHERE f.sk_hora <> -1
    GROUP BY 1
)
SELECT a.faixa_horaria,
       a.graves                                                  AS acidentes_graves,
       round(100.0 * a.graves    / sum(a.graves)    OVER (), 1)  AS pct_acidentes_graves,
       i.infracoes,
       round(100.0 * i.infracoes / sum(i.infracoes) OVER (), 1)  AS pct_infracoes
FROM acid a
JOIN infr i USING (faixa_horaria)
ORDER BY a.faixa_ordem;


-- ---------------------------------------------------------------------
-- 2) Os 10 trechos de 10 km com mais mortes do país + fiscalização
--    Esperado no topo: BR-116/SP km 220–230 · 140 mortos · 77,5% radar
--    (e BR-101/PE km 40–50, 50–60 e 70–80 com 0% de radar)
-- ---------------------------------------------------------------------
WITH acid AS (
    SELECT sk_trecho, count(*) AS acidentes, sum(mortos) AS mortos
    FROM dw.f_acidente
    WHERE sk_trecho <> -1
    GROUP BY sk_trecho
), infr AS (
    SELECT sk_trecho,
           sum(qtd_infracoes) AS infracoes,
           sum(flag_radar)    AS radar
    FROM dw.f_infracao
    WHERE sk_trecho <> -1
    GROUP BY sk_trecho
)
SELECT t.trecho_label,
       a.acidentes,
       a.mortos,
       coalesce(i.infracoes, 0)                                           AS infracoes,
       round(100.0 * coalesce(i.radar, 0) / nullif(i.infracoes, 0), 1)    AS pct_radar
FROM acid a
JOIN dw.d_trecho t USING (sk_trecho)
LEFT JOIN infr i USING (sk_trecho)
WHERE t.km_inicio IS NOT NULL                    -- ignora o membro "km não informado"
ORDER BY a.mortos DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- 3) BR-101/PE: os trechos mais letais DO ESTADO (Pernambuco)
--    Mostra a posição de cada trecho no ranking de PE, as infrações e o %
--    de radar. Esperado: km 40–80 no topo, com 0% de radar e bem menos
--    infrações que os trechos letais de SP/RJ/SC (consulta 2).
-- ---------------------------------------------------------------------
WITH acid AS (
    SELECT f.sk_trecho, count(*) AS acidentes, sum(f.mortos) AS mortos
    FROM dw.f_acidente f
    JOIN dw.d_trecho t USING (sk_trecho)
    WHERE t.uf = 'PE' AND t.km_inicio IS NOT NULL
    GROUP BY f.sk_trecho
), infr AS (
    SELECT f.sk_trecho,
           sum(f.qtd_infracoes)      AS infracoes,
           sum(f.flag_radar)         AS radar,
           sum(f.flag_com_abordagem) AS abordagens
    FROM dw.f_infracao f
    JOIN dw.d_trecho t USING (sk_trecho)
    WHERE t.uf = 'PE'
    GROUP BY f.sk_trecho
)
SELECT rank() OVER (ORDER BY a.mortos DESC)                               AS posicao_em_pe,
       t.trecho_label,
       a.acidentes,
       a.mortos,
       coalesce(i.infracoes, 0)                                           AS infracoes,
       round(coalesce(i.infracoes, 0)::numeric / a.mortos)                AS infracoes_por_morto,
       round(100.0 * coalesce(i.radar, 0) / nullif(i.infracoes, 0), 1)    AS pct_radar
FROM acid a
JOIN dw.d_trecho t USING (sk_trecho)
LEFT JOIN infr i USING (sk_trecho)
ORDER BY a.mortos DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- 4) BR-116/SP km 220–230: o trecho com mais mortes do país, em detalhe
--    Esperado: 140 mortos · 539.748 infrações · 77,5% radar
-- ---------------------------------------------------------------------
WITH trecho AS (
    SELECT sk_trecho, trecho_label
    FROM dw.d_trecho
    WHERE uf = 'SP' AND br = 116 AND km_inicio = 220
), acid AS (
    SELECT count(*)              AS acidentes,
           sum(f.mortos)         AS mortos,
           sum(f.feridos_graves) AS feridos_graves
    FROM dw.f_acidente f
    WHERE f.sk_trecho IN (SELECT sk_trecho FROM trecho)
), infr AS (
    SELECT sum(f.qtd_infracoes)      AS infracoes,
           sum(f.flag_radar)         AS radar,
           sum(f.flag_com_abordagem) AS abordagens
    FROM dw.f_infracao f
    WHERE f.sk_trecho IN (SELECT sk_trecho FROM trecho)
)
SELECT (SELECT trecho_label FROM trecho)                    AS trecho,
       a.acidentes,
       a.mortos,
       a.feridos_graves,
       i.infracoes,
       round(100.0 * i.radar      / i.infracoes, 1)         AS pct_radar,
       round(100.0 * i.abordagens / i.infracoes, 1)         AS pct_com_abordagem
FROM acid a CROSS JOIN infr i;
