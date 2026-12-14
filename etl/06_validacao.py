"""
06_validacao.py - Validação do Data Warehouse carregado no PostgreSQL

Entrada   banco PostgreSQL dw_prf, schema dw            (carregado pelo passo 05)
          dados/intermediarios/resumo_staging.csv       (linhas lidas de cada CSV bruto, passo 02)
          dados/intermediarios/{acidentes,infracoes}/   (staging em Parquet, passo 02)
          dados/rejeitados/acidentes_id_duplicado.csv   (duplicatas descartadas, passo 04)
Saída     documentacao/relatorio_validacao.md

O que é verificado
    1. Conciliação fonte -> DW, por ano: linhas lidas nos CSVs brutos,
       rejeitadas, staging, duplicatas descartadas e linhas no banco. As medidas
       (mortos, feridos, quantidade de infrações...) também precisam bater.
    2. Integridade: chaves primárias e estrangeiras existentes no banco, membro
       -1 ("Não informado") em todas as dimensões e % de fatos que caíram nele.
    3. Coerência: calendário completo, datas dentro de 2015-2025, medidas sem
       valores negativos, flags coerentes com as contagens, coordenadas dentro
       do Brasil e meses sem dados (só jun/2024 nas infrações, limitação F-01).
    4. Consultas de exemplo: série anual, trechos mais letais com a fiscalização
       no mesmo trecho (drill-across entre as duas fatos) e faixa horária.

Cada verificação recebe OK, ATENÇÃO (informativo, não impede o uso) ou FALHA.
Se houver alguma FALHA, o script termina com código 1.

O banco é aberto SOMENTE PARA LEITURA: este passo não altera nada.
Conexão igual à do 05_carga.py (senha em PGPASSWORD ou pgpass.conf).

Uso
    python etl/06_validacao.py
    python etl/06_validacao.py --banco dw_prf --usuario postgres --host localhost --porta 5432
"""

import argparse
import os
import sys
import time
from decimal import Decimal

import duckdb

import comum
from comum import sql_str

try:
    import psycopg
except ImportError:
    sys.exit("ERRO: o pacote psycopg não está instalado no ambiente. Rode:\n"
             "  .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt")

RELATORIO = comum.RAIZ / "documentacao" / "relatorio_validacao.md"
ANOS = list(range(2015, 2026))
DIMENSOES = {          # dimensão -> chave
    "d_tempo": "sk_tempo", "d_hora": "sk_hora", "d_trecho": "sk_trecho",
    "d_municipio": "sk_municipio", "d_causa": "sk_causa", "d_tipo_acidente": "sk_tipo_acidente",
    "d_condicao": "sk_condicao", "d_infracao": "sk_infracao", "d_veiculo": "sk_veiculo",
}
CHAVES_ACID = ["sk_tempo", "sk_hora", "sk_trecho", "sk_municipio", "sk_causa",
               "sk_tipo_acidente", "sk_condicao"]
CHAVES_INFR = ["sk_tempo", "sk_hora", "sk_trecho", "sk_municipio", "sk_infracao", "sk_veiculo"]
MEDIDAS_ACID = ["pessoas", "mortos", "feridos_graves", "feridos_leves", "veiculos"]
LIMITE_ATENCAO_NI = 5.0      # % de fatos no membro -1 acima do qual a chave ganha ATENÇÃO
MESES_SEM_DADOS_ESPERADOS = {"infracoes": {"2024-06"}, "acidentes": set()}   # F-01
NI_EXPLICADO = {             # chaves com % alto no -1 já investigado e documentado
    ("f_infracao", "sk_veiculo"): "limitação da fonte F-04 (radar sem veículo identificado, 2015–2021)",
}
NOME_BASE = {"acidentes": "Acidentes", "infracoes": "Infrações"}

verificacoes = []            # (seção, verificação, resultado, situação)


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------
def fmt(v):
    if isinstance(v, bool):
        return "sim" if v else "não"
    if isinstance(v, int):
        return f"{v:,}".replace(",", ".")
    if isinstance(v, float):
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(v, Decimal):   # numeric do PostgreSQL: mantém as casas que a consulta pediu
        return f"{v:,}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "" if v is None else str(v)


def tabela_md(cabecalho, linhas):
    md = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    md += ["| " + " | ".join(fmt(v) for v in l) + " |" for l in linhas]
    return md + [""]


def checar(secao, nome, ok, resultado, so_atencao=False):
    """Registra uma verificação. so_atencao=True: se não passar, é ATENÇÃO, não FALHA."""
    situacao = "OK" if ok else ("ATENÇÃO" if so_atencao else "FALHA")
    verificacoes.append((secao, nome, resultado, situacao))
    marca = {"OK": "ok", "ATENÇÃO": "ATENÇÃO", "FALHA": "FALHA"}[situacao]
    print(f"    [{marca}] {nome}: {resultado}", flush=True)
    return ok


def pg(cur, sql, params=None):
    return cur.execute(sql, params).fetchall()


def pg1(cur, sql, params=None):
    return cur.execute(sql, params).fetchone()


# ---------------------------------------------------------------------------
# 1. conciliação fonte -> DW
# ---------------------------------------------------------------------------
def conciliacao(cur, duck):
    md = ["## 1. Conciliação fonte → DW", "",
          "Cadeia de cada ano: linhas lidas nos CSVs brutos → rejeitadas na leitura ou pelas regras → "
          "staging → duplicatas descartadas (R-26) → linhas esperadas no DW, comparadas com o que "
          "está no PostgreSQL.", ""]

    resumo = sql_str((comum.INTERMEDIARIOS / "resumo_staging.csv").as_posix())
    brutos = {(b, a): (l, r, v) for b, a, l, r, v in duck.execute(f"""
        SELECT base, CAST(ano AS INTEGER), sum(CAST(linhas_lidas AS BIGINT)),
               sum(CAST(rejeitadas_regras AS BIGINT) + CAST(rejeitadas_leitura AS BIGINT)
                   + CAST(fora_do_ano AS BIGINT)),
               sum(CAST(linhas_validas AS BIGINT))
        FROM read_csv({resumo}, delim=';', header=true, all_varchar=true)
        GROUP BY 1, 2""").fetchall()}

    # ---------------- acidentes ----------------
    stg = (comum.INTERMEDIARIOS / "acidentes").as_posix() + "/*.parquet"
    somas = ", ".join(f"sum(coalesce({m}, 0))" for m in MEDIDAS_ACID)
    staging = {r[0]: r[1:] for r in duck.execute(
        f"SELECT year(data), count(*), {somas} FROM read_parquet({sql_str(stg)}) GROUP BY 1").fetchall()}

    rej = comum.REJEITADOS / "acidentes_id_duplicado.csv"
    dup = {}
    if rej.exists():
        dup = {r[0]: r[1:] for r in duck.execute(
            f"SELECT year(CAST(data AS DATE)), count(*), {somas} "
            f"FROM read_csv({sql_str(rej.as_posix())}, delim=';', header=true) GROUP BY 1").fetchall()}

    somas_pg = ", ".join(f"sum({m})" for m in MEDIDAS_ACID)
    dw = {int(r[0]): [int(x) for x in r[1:]] for r in pg(cur,
          f"SELECT sk_tempo / 10000, count(*), {somas_pg} FROM dw.f_acidente GROUP BY 1")}

    zero = [0] * (len(MEDIDAS_ACID) + 1)
    linhas, linhas_med, erros_linhas, erros_med = [], [], [], []
    tot_esp = [0] * len(zero)
    tot_dw = [0] * len(zero)
    for ano in ANOS:
        lidas, rejeitadas, validas = brutos.get(("acidentes", ano), (0, 0, 0))
        s = list(staging.get(ano, zero))
        d = list(dup.get(ano, zero))
        esperado = [a - b for a, b in zip(s, d)]
        no_dw = dw.get(ano, zero)
        tot_esp = [a + b for a, b in zip(tot_esp, esperado)]
        tot_dw = [a + b for a, b in zip(tot_dw, no_dw)]
        ok = esperado[0] == no_dw[0] and validas == s[0]
        if not ok:
            erros_linhas.append(ano)
        linhas.append([str(ano), int(lidas), int(rejeitadas), s[0], d[0], esperado[0], no_dw[0],
                       "OK" if ok else "FALHA"])
        ok_med = esperado[1:] == list(no_dw[1:])
        if not ok_med:
            erros_med.append(ano)
        linhas_med.append([str(ano), s[2], d[2], no_dw[2], s[3], d[3], no_dw[3], s[4], d[4], no_dw[4],
                           "OK" if ok_med else "FALHA"])

    md += ["### F_ACIDENTE: linhas", ""]
    md += tabela_md(["ano", "lidas nos CSVs", "rejeitadas", "staging", "duplicatas (R-26)",
                     "esperado no DW", "no DW", "situação"], linhas)
    md += ["### F_ACIDENTE: medidas (staging − duplicatas = DW)", "",
           "As vítimas dos acidentes duplicados (R-26) saem junto com eles, por isso o DW pode ter "
           "um pouco menos que o staging no mesmo ano.", ""]
    md += tabela_md(["ano", "mortos staging", "mortos duplicatas", "mortos DW",
                     "feridos graves staging", "feridos graves duplicatas", "feridos graves DW",
                     "feridos leves staging", "feridos leves duplicatas", "feridos leves DW",
                     "situação"], linhas_med)
    totais = [[m, e, d, "OK" if e == d else "FALHA"]
              for m, e, d in zip(["linhas"] + MEDIDAS_ACID, tot_esp, tot_dw)]
    md += ["Totais do período (staging − duplicatas × DW):", ""]
    md += tabela_md(["medida", "esperado", "no DW", "situação"], totais)

    checar("Conciliação", "Acidentes: linhas por ano (fonte → DW)", not erros_linhas,
           f"{fmt(tot_dw[0])} linhas no DW" + (f"; anos com diferença: {erros_linhas}" if erros_linhas else ""))
    checar("Conciliação", "Acidentes: medidas por ano (pessoas, mortos, feridos, veículos)", not erros_med,
           f"{fmt(tot_dw[2])} mortos no DW" + (f"; anos com diferença: {erros_med}" if erros_med else ""))

    # ---------------- infrações ----------------
    stg = (comum.INTERMEDIARIOS / "infracoes").as_posix() + "/*.parquet"
    staging = {r[0]: r[1:] for r in duck.execute(
        f"SELECT year(data), count(*), sum(coalesce(qtd_infracoes, 0)) "
        f"FROM read_parquet({sql_str(stg)}) GROUP BY 1").fetchall()}
    meses = pg(cur, """SELECT sk_tempo / 100, count(*), sum(qtd_infracoes), sum(flag_radar),
                              sum(flag_com_abordagem)
                       FROM dw.f_infracao GROUP BY 1""")
    dw = {}
    for mes, n, q, radar, abord in meses:
        ano = int(mes) // 100
        a = dw.setdefault(ano, [0, 0, 0, 0])
        for i, v in enumerate((n, q, radar, abord)):
            a[i] += int(v)

    linhas, erros = [], []
    tot = [0, 0, 0, 0]
    for ano in ANOS:
        lidas, rejeitadas, validas = brutos.get(("infracoes", ano), (0, 0, 0))
        s = staging.get(ano, (0, 0))
        d = dw.get(ano, [0, 0, 0, 0])
        tot = [a + b for a, b in zip(tot, [s[0], d[0], s[1], d[1]])]
        ok = validas == s[0] and s[0] == d[0] and s[1] == d[1]
        if not ok:
            erros.append(ano)
        linhas.append([str(ano), int(lidas), int(rejeitadas), s[0], d[0], s[1], d[1],
                       "OK" if ok else "FALHA"])
    md += ["### F_INFRACAO: linhas e quantidade de infrações", "",
           "Rejeitadas: a linha com aspas sem fechamento de dez/2024 (F-03). O staging precisa ter "
           "exatamente as linhas válidas do passo 02, e o DW, exatamente as linhas do staging. "
           "A quantidade de infrações pode passar das linhas porque, a partir de 2020, algumas linhas "
           "têm `qtd_infracoes` > 1 (R-21).", ""]
    md += tabela_md(["ano", "lidas nos CSVs", "rejeitadas", "linhas staging", "linhas DW",
                     "qtd staging", "qtd DW", "situação"], linhas)
    checar("Conciliação", "Infrações: linhas e qtd_infracoes por ano (staging → DW)", not erros,
           f"{fmt(tot[1])} linhas e {fmt(tot[3])} infrações no DW"
           + (f"; anos com diferença: {erros}" if erros else ""))
    return md, meses


# ---------------------------------------------------------------------------
# 2. integridade
# ---------------------------------------------------------------------------
def integridade(cur):
    md = ["## 2. Integridade", ""]

    restricoes = pg(cur, """
        SELECT c.conrelid::regclass::text, c.contype, c.conname, c.convalidated
        FROM pg_constraint c
        WHERE c.connamespace = 'dw'::regnamespace AND c.contype IN ('p', 'f')
        ORDER BY 2, 1, 3""")
    pks = [r for r in restricoes if r[1] == "p"]
    fks = [r for r in restricoes if r[1] == "f"]
    fks_validas = [r for r in fks if r[3]]
    md += ["### Restrições no banco", "",
           f"- Chaves primárias: {len(pks)} (9 dimensões + F_ACIDENTE; a F_INFRACAO não tem "
           "identificador do auto antes de 2019).",
           f"- Chaves estrangeiras: {len(fks)}, todas validadas pelo PostgreSQL: "
           f"{fmt(len(fks_validas) == len(fks))}. Uma FK validada garante que **nenhuma** linha de "
           "fato aponta para uma dimensão inexistente.", ""]
    md += tabela_md(["tabela", "chave estrangeira", "validada"], [[r[0], r[2], r[3]] for r in fks])
    checar("Integridade", "Chaves primárias", len(pks) == 10, f"{len(pks)} de 10")
    checar("Integridade", "Chaves estrangeiras validadas", len(fks) == 13 and len(fks_validas) == 13,
           f"{len(fks_validas)} de 13")

    # membro -1 em cada dimensão + linhas por dimensão
    linhas = []
    sem_membro = []
    for dim, sk in DIMENSOES.items():
        n, tem = pg1(cur, f"SELECT count(*), bool_or({sk} = -1) FROM dw.{dim}")
        linhas.append([dim, int(n), bool(tem)])
        if not tem:
            sem_membro.append(dim)
    md += ["### Dimensões", ""]
    md += tabela_md(["dimensão", "linhas (com o -1)", "tem membro -1"], linhas)
    checar("Integridade", "Membro -1 (\"Não informado\") em todas as dimensões", not sem_membro,
           "9 de 9" if not sem_membro else f"faltando em {sem_membro}")

    # % de fatos no membro -1
    for fato, chaves in (("f_acidente", CHAVES_ACID), ("f_infracao", CHAVES_INFR)):
        partes = ", ".join(f"count(*) FILTER (WHERE {k} = -1)" for k in chaves)
        total, *contagens = pg1(cur, f"SELECT count(*), {partes} FROM dw.{fato}")
        linhas = []
        for k, c in zip(chaves, contagens):
            pct = 100.0 * c / total if total else 0.0
            situacao = "OK" if pct <= LIMITE_ATENCAO_NI else "ATENÇÃO"
            linhas.append([k, int(c), pct, situacao])
            if pct > LIMITE_ATENCAO_NI:
                motivo = NI_EXPLICADO.get((fato, k), "")
                checar("Integridade", f"{fato}.{k} no membro -1", False,
                       f"{pct:.2f}% das linhas (acima de {LIMITE_ATENCAO_NI:.0f}%)".replace(".", ",")
                       + (f"; {motivo}" if motivo else ""),
                       so_atencao=True)
        md += [f"### {fato.upper()}: linhas no membro -1 (\"Não informado\")", ""]
        md += tabela_md(["chave", "linhas em -1", "% do total", "situação"], linhas)
        altas = [l for l in linhas if l[3] != "OK"]
        if not altas:
            checar("Integridade", f"{fato}: chaves no membro -1", True,
                   f"todas abaixo de {LIMITE_ATENCAO_NI:.0f}%")

    # detalhe do sk_veiculo por ano, para explicar o % alto
    anos = pg(cur, """SELECT sk_tempo / 10000, count(*),
                             count(*) FILTER (WHERE sk_veiculo = -1),
                             count(*) FILTER (WHERE sk_veiculo = -1 AND flag_com_abordagem = 0)
                      FROM dw.f_infracao GROUP BY 1 ORDER BY 1""")
    md += ["F_INFRACAO.sk_veiculo no membro -1, por ano. A espécie do veículo vem vazia na própria "
           "fonte, quase sempre em autuações sem abordagem (radar), em que o veículo não foi "
           "identificado. Limitação investigada e documentada como **F-04** em "
           "`documentacao/regras_transformacao.md`.", ""]
    md += tabela_md(["ano", "linhas", "sk_veiculo = -1", "%", "% dos -1 sem abordagem"],
                    [[str(a), int(n), int(c), 100.0 * c / n, 100.0 * r / c if c else 0.0]
                     for a, n, c, r in anos])
    return md


# ---------------------------------------------------------------------------
# 3. coerência
# ---------------------------------------------------------------------------
def coerencia(cur, meses_infr):
    md = ["## 3. Coerência dos dados", ""]
    linhas = []

    def registra(nome, ok, resultado, so_atencao=False):
        checar("Coerência", nome, ok, resultado, so_atencao)
        linhas.append([nome, resultado, "OK" if ok else ("ATENÇÃO" if so_atencao else "FALHA")])

    # calendário
    n, dmin, dmax, dist = pg1(cur, """SELECT count(*), min(data), max(data), max(data) - min(data) + 1
                                      FROM dw.d_tempo WHERE sk_tempo <> -1""")
    registra("D_TEMPO cobre 01/01/2015 a 31/12/2025 sem buracos",
             str(dmin) == "2015-01-01" and str(dmax) == "2025-12-31" and n == dist,
             f"{fmt(int(n))} dias, de {dmin} a {dmax}")
    n = pg1(cur, "SELECT count(*) FROM dw.d_tempo WHERE sk_tempo <> -1 "
                 "AND sk_tempo <> CAST(to_char(data, 'YYYYMMDD') AS INTEGER)")[0]
    registra("D_TEMPO: sk_tempo = AAAAMMDD da data", n == 0, f"{n} divergências")
    n = pg1(cur, "SELECT count(*) FROM dw.d_hora WHERE sk_hora <> -1 AND (hora < 0 OR hora > 23 OR sk_hora <> hora)")[0]
    registra("D_HORA: horas de 0 a 23, sk_hora = hora", n == 0, f"{n} divergências")

    # acidentes
    a = pg1(cur, f"""
        SELECT count(*) FILTER (WHERE sk_tempo = -1),
               count(*) FILTER (WHERE {' OR '.join(f'{m} < 0' for m in MEDIDAS_ACID)}),
               count(*) FILTER (WHERE flag_com_vitima <> (mortos + feridos_graves + feridos_leves > 0)::int
                                   OR flag_grave <> (mortos + feridos_graves > 0)::int
                                   OR flag_fatal <> (mortos > 0)::int),
               count(*) FILTER (WHERE latitude IS NOT NULL
                                  AND (latitude NOT BETWEEN -34 AND 6 OR longitude NOT BETWEEN -74 AND -28)),
               count(*) FILTER (WHERE latitude IS NULL),
               count(*) FILTER (WHERE pessoas < mortos + feridos_graves + feridos_leves),
               count(*)
        FROM dw.f_acidente""")
    sem_data, negativos, flags, fora_br, sem_coord, pessoas_menor, total = a
    registra("F_ACIDENTE: todas as linhas com data válida (sk_tempo ≠ -1)", sem_data == 0, f"{sem_data} sem data")
    registra("F_ACIDENTE: nenhuma medida negativa", negativos == 0, f"{negativos} linhas")
    registra("F_ACIDENTE: flags coerentes com as contagens de vítimas (R-30)", flags == 0, f"{flags} divergências")
    registra("F_ACIDENTE: coordenadas dentro da caixa do Brasil (R-29)", fora_br == 0, f"{fora_br} fora")
    registra("F_ACIDENTE: acidentes sem coordenadas", True,
             f"{fmt(int(sem_coord))} ({fmt(100.0 * sem_coord / total)}%), informativo: "
             "a fonte só traz coordenadas a partir de 2017 (R-29)")
    registra("F_ACIDENTE: pessoas ≥ mortos + feridos", pessoas_menor == 0,
             f"{fmt(int(pessoas_menor))} linhas com menos pessoas que vítimas"
             + (" (dado da fonte, mantido)" if pessoas_menor else ""),
             so_atencao=True)

    meses_acid = {f"{int(m) // 100}-{int(m) % 100:02d}" for (m,) in pg(cur,
                  "SELECT DISTINCT sk_tempo / 100 FROM dw.f_acidente WHERE sk_tempo <> -1")}

    # infrações
    i = pg1(cur, """
        SELECT count(*) FILTER (WHERE sk_tempo = -1),
               count(*) FILTER (WHERE qtd_infracoes < 1),
               count(*) FILTER (WHERE flag_radar = 1 AND flag_com_abordagem = 1),
               count(*) FILTER (WHERE flag_radar NOT IN (0, 1) OR flag_com_abordagem NOT IN (0, 1))
        FROM dw.f_infracao""")
    registra("F_INFRACAO: todas as linhas com data válida (sk_tempo ≠ -1)", i[0] == 0, f"{i[0]} sem data")
    registra("F_INFRACAO: qtd_infracoes ≥ 1", i[1] == 0, f"{i[1]} linhas")
    registra("F_INFRACAO: flags 0/1 e radar nunca com abordagem (R-28)", i[2] == 0 and i[3] == 0,
             f"{i[2] + i[3]} divergências")
    meses_infr = {f"{int(m) // 100}-{int(m) % 100:02d}" for m, *_ in meses_infr if int(m) > 0}

    todos = {f"{a}-{m:02d}" for a in ANOS for m in range(1, 13)}
    for base, presentes in (("acidentes", meses_acid), ("infracoes", meses_infr)):
        vazios = sorted(todos - presentes)
        esperados = MESES_SEM_DADOS_ESPERADOS[base]
        registra(f"{NOME_BASE[base]}: meses sem dados",
                 set(vazios) == esperados,
                 (", ".join(vazios) if vazios else "nenhum")
                 + (" (esperado: limitação da fonte F-01)" if vazios and set(vazios) == esperados else ""))

    md += tabela_md(["verificação", "resultado", "situação"], linhas)
    return md


# ---------------------------------------------------------------------------
# 4. consultas de exemplo
# ---------------------------------------------------------------------------
SQL_TRECHOS = """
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
LIMIT 10;"""

SQL_ANOS = """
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
ORDER BY a.ano;"""

SQL_FAIXAS = """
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
ORDER BY a.faixa_ordem;"""


def consultas(cur):
    md = ["## 4. Consultas de exemplo", "",
          "Consultas típicas de BI rodadas direto no DW. As que cruzam acidentes e infrações usam "
          "**drill-across**: cada fato é agregada pela dimensão conformada (D_TEMPO, D_HORA ou "
          "D_TRECHO) e só então os resultados são unidos. Assim nenhuma fato multiplica as linhas "
          "da outra.", ""]
    for titulo, sql, cab in (
            ("4.1 Série anual: acidentes, mortos e infrações", SQL_ANOS,
             ["ano", "acidentes", "mortos", "infrações", "infrações por acidente"]),
            ("4.2 Os 10 trechos de 10 km com mais mortes e a fiscalização no mesmo trecho", SQL_TRECHOS,
             ["trecho", "acidentes", "mortos", "infrações", "% radar"]),
            ("4.3 Faixa horária: onde estão os acidentes graves e as infrações", SQL_FAIXAS,
             ["faixa horária", "% dos acidentes graves", "% das infrações"])):
        t0 = time.time()
        # Decimal (numeric do PostgreSQL) é mantido: fmt respeita as casas do round() da consulta
        linhas = [[str(v) if i == 0 else v for i, v in enumerate(l)] for l in pg(cur, sql)]
        print(f"    {titulo} · {time.time() - t0:.0f}s", flush=True)
        md += [f"### {titulo}", "", "```sql" + sql + "\n```", ""]
        md += tabela_md(cab, linhas)
    return md


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Validação do DW no PostgreSQL")
    ap.add_argument("--host", default=os.environ.get("PGHOST", "localhost"))
    ap.add_argument("--porta", default=os.environ.get("PGPORT", "5432"))
    ap.add_argument("--usuario", default=os.environ.get("PGUSER", "postgres"))
    ap.add_argument("--banco", default=os.environ.get("PGDATABASE", "dw_prf"))
    args = ap.parse_args()

    inicio = time.time()
    print(f"Conectando em {args.usuario}@{args.host}:{args.porta}/{args.banco} (somente leitura)...")
    try:
        con = psycopg.connect(host=args.host, port=args.porta, user=args.usuario, dbname=args.banco)
    except psycopg.OperationalError as e:
        sys.exit(f"ERRO de conexão: {e}\n"
                 "Confira se o serviço do PostgreSQL está rodando, se o passo 05 já foi executado "
                 "e se a senha está no pgpass.conf ou na variável PGPASSWORD.")
    con.read_only = True                        # nenhuma alteração possível no banco
    duck = duckdb.connect()

    md = ["# Relatório de validação do Data Warehouse", "",
          f"Gerado por `etl/06_validacao.py` em {time.strftime('%Y-%m-%d %H:%M')}, "
          f"consultando o banco `{args.banco}` (schema `dw`) no PostgreSQL.", ""]
    try:
        with con, con.cursor() as cur:
            cur.execute("SET statement_timeout = 0")
            versao = pg1(cur, "SHOW server_version")[0]
            md[2] = md[2][:-1] + f" {versao}."
            print("1. Conciliação fonte → DW...", flush=True)
            parte1, meses_infr = conciliacao(cur, duck)
            print("2. Integridade...", flush=True)
            parte2 = integridade(cur)
            print("3. Coerência...", flush=True)
            parte3 = coerencia(cur, meses_infr)
            print("4. Consultas de exemplo...", flush=True)
            parte4 = consultas(cur)
    finally:
        duck.close()
        con.close()

    n = {s: sum(1 for v in verificacoes if v[3] == s) for s in ("OK", "ATENÇÃO", "FALHA")}
    resumo = ["## Resumo", "",
              f"**{len(verificacoes)} verificações: {n['OK']} OK, {n['ATENÇÃO']} ATENÇÃO, {n['FALHA']} FALHA.**",
              "", "ATENÇÃO é informativo: indica uma característica dos dados da fonte, já documentada, "
              "que não impede o uso do DW.", ""]
    resumo += tabela_md(["seção", "verificação", "resultado", "situação"], verificacoes)
    RELATORIO.write_text("\n".join(md + resumo + parte1 + parte2 + parte3 + parte4) + "\n", encoding="utf-8")

    print(f"\n{len(verificacoes)} verificações: {n['OK']} OK · {n['ATENÇÃO']} ATENÇÃO · {n['FALHA']} FALHA "
          f"· {time.time() - inicio:.0f}s")
    print(f"Relatório: {comum.rel(RELATORIO)}")
    if n["FALHA"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
