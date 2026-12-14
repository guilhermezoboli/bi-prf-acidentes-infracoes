"""
03_dimensoes.py - Construção das 9 dimensões do modelo estrela v2

Entrada   dados/intermediarios/{acidentes,infracoes}/*.parquet  (saída do 02_staging.py)
Saída     dados/intermediarios/dw/d_*.parquet                   (uma por dimensão)
          documentacao/relatorio_dimensoes.md                   (contagens e checagens)

Dimensões
    Conformadas (usadas pelas 2 fatos)
        D_TEMPO      gerada: 1 linha por dia de 2015-01-01 a 2025-12-31; sk = AAAAMMDD
        D_HORA       gerada: 24 horas; sk = hora
        D_TRECHO     união das 2 bases: UF + BR + trecho de 10 km (R-12, R-13)
        D_MUNICIPIO  união das 2 bases: UF + município (R-14)
    Exclusivas de acidentes
        D_CAUSA, D_TIPO_ACIDENTE  descrição original + grupo (de-para em etl/mapeamentos/grupos.csv, R-15)
        D_CONDICAO   dimensão "junk": combinações de clima agrupado, fase do dia,
                     traçado simplificado e tipo de pista
    Exclusivas de infrações
        D_INFRACAO   enquadramento + descrição (R-19) + grupo
        D_VEICULO    espécie do veículo (R-20)

Regras gerais
    - Toda dimensão tem o membro sk = -1 "Não informado".
    - sk_tempo = AAAAMMDD e sk_hora = hora; as demais sk são sequenciais, na
      ordem da chave natural. Como a carga é completa (truncate + reload), a
      numeração é recalculada a cada execução, sempre do mesmo jeito.
    - As chaves naturais são calculadas com as macros de comum.macros_dw(),
      as mesmas que o 04_fatos.py usa para achar a sk de cada linha da fato.

Uso
    python etl/03_dimensoes.py
"""

import datetime as dt
import time

import duckdb

import comum
from comum import sql_str

ANO_INI, ANO_FIM = 2015, 2025

REGIOES = {
    "Norte": ["AC", "AM", "AP", "PA", "RO", "RR", "TO"],
    "Nordeste": ["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"],
    "Centro-Oeste": ["DF", "GO", "MS", "MT"],
    "Sudeste": ["ES", "MG", "RJ", "SP"],
    "Sul": ["PR", "RS", "SC"],
}

# espécie normalizada (staging, sem acento) -> nome de exibição
ESPECIES = {"PASSAGEIRO": "Passageiro", "CARGA": "Carga", "MISTO": "Misto",
            "TRACAO": "Tração", "ESPECIAL": "Especial", "COLECAO": "Coleção",
            "COMPETICAO": "Competição", "CORRIDA": "Corrida"}


# --------------------------------------------------------------------------
# Feriados (R-09): nacionais + Carnaval e Corpus Christi (pontos facultativos)
# --------------------------------------------------------------------------
def pascoa(ano: int) -> dt.date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(ano, mes, dia)


def feriados():
    saida = []
    for ano in range(ANO_INI, ANO_FIM + 1):
        fixos = [(1, 1, "Confraternização Universal"), (4, 21, "Tiradentes"),
                 (5, 1, "Dia do Trabalho"), (9, 7, "Independência do Brasil"),
                 (10, 12, "Nossa Senhora Aparecida"), (11, 2, "Finados"),
                 (11, 15, "Proclamação da República"), (12, 25, "Natal")]
        if ano >= 2024:                                   # Lei 14.759/2023
            fixos.append((11, 20, "Dia Nacional de Zumbi e da Consciência Negra"))
        for mes, dia, nome in fixos:
            saida.append((dt.date(ano, mes, dia), nome, "Nacional"))
        p = pascoa(ano)
        saida += [(p - dt.timedelta(days=2), "Sexta-feira Santa", "Nacional"),
                  (p - dt.timedelta(days=48), "Carnaval (segunda-feira)", "Ponto facultativo"),
                  (p - dt.timedelta(days=47), "Carnaval (terça-feira)", "Ponto facultativo"),
                  (p + dt.timedelta(days=60), "Corpus Christi", "Ponto facultativo")]
    return saida


# --------------------------------------------------------------------------
# SQL de cada dimensão (a linha -1 é acrescentada por salvar())
# --------------------------------------------------------------------------
D_TEMPO = f"""
WITH dias AS (
    SELECT CAST(d AS DATE) AS data
    FROM generate_series(DATE '{ANO_INI}-01-01', DATE '{ANO_FIM}-12-31', INTERVAL 1 DAY) t(d))
SELECT CAST(strftime(data, '%Y%m%d') AS INTEGER)                        AS sk_tempo,
       data,
       day(data)                                                       AS dia,
       ['Domingo','Segunda-feira','Terça-feira','Quarta-feira','Quinta-feira',
        'Sexta-feira','Sábado'][dayofweek(data) + 1]                    AS dia_semana,
       isodow(data)                                                    AS dia_semana_num,
       month(data)                                                     AS mes,
       ['Janeiro','Fevereiro','Março','Abril','Maio','Junho','Julho','Agosto',
        'Setembro','Outubro','Novembro','Dezembro'][month(data)]       AS nome_mes,
       quarter(data)                                                   AS trimestre,
       CASE WHEN month(data) <= 6 THEN 1 ELSE 2 END                    AS semestre,
       year(data)                                                      AS ano,
       CASE WHEN isodow(data) >= 6 THEN 'S' ELSE 'N' END               AS fim_de_semana,
       CASE WHEN f.data IS NULL THEN 'N' ELSE 'S' END                  AS feriado,
       coalesce(f.nome, '-')                                           AS nome_feriado,
       coalesce(f.tipo, '-')                                           AS tipo_feriado,
       CASE WHEN year(data) <= 2019 THEN 'Pré-pandemia'
            WHEN year(data) <= 2021 THEN 'Pandemia'
            ELSE 'Pós-pandemia' END                                    AS periodo
FROM dias LEFT JOIN feriados f USING (data)
ORDER BY data"""

D_HORA = """
SELECT h AS sk_hora, h AS hora,
       CASE WHEN h < 6 THEN 'Madrugada' WHEN h < 12 THEN 'Manhã'
            WHEN h < 18 THEN 'Tarde' ELSE 'Noite' END AS faixa_horaria,
       h // 6 + 1 AS faixa_ordem
FROM generate_series(0, 23) t(h)"""

REGIAO_SQL = "CASE " + " ".join(
    f"WHEN uf IN ({', '.join(sql_str(u) for u in ufs)}) THEN {sql_str(r)}"
    for r, ufs in REGIOES.items()) + " END"

D_TRECHO = f"""
WITH t AS (
    SELECT DISTINCT uf, br, trecho_ini(km) AS km_inicio FROM acid WHERE uf IS NOT NULL AND br IS NOT NULL
    UNION
    SELECT DISTINCT uf, br, trecho_ini(km) AS km_inicio FROM infr WHERE uf IS NOT NULL AND br IS NOT NULL)
SELECT row_number() OVER (ORDER BY uf, br, km_inicio NULLS FIRST) AS sk_trecho,
       {REGIAO_SQL} AS regiao, uf, br, km_inicio,
       km_inicio + 10 AS km_fim,
       'BR-' || lpad(CAST(br AS VARCHAR), 3, '0') || '/' || uf ||
       CASE WHEN km_inicio IS NULL THEN ' km não informado'
            ELSE ' km ' || km_inicio || '–' || (km_inicio + 10) END AS trecho_label
FROM t"""

D_MUNICIPIO = """
WITH m AS (
    SELECT DISTINCT uf, municipio FROM acid WHERE uf IS NOT NULL AND municipio IS NOT NULL
    UNION
    SELECT DISTINCT uf, municipio FROM infr WHERE uf IS NOT NULL AND municipio IS NOT NULL)
SELECT row_number() OVER (ORDER BY uf, municipio) AS sk_municipio, uf, municipio,
       municipio || ', ' || uf || ', Brasil' AS local_mapa
FROM m"""


def d_descricao(coluna, grupo, sk):
    """D_CAUSA / D_TIPO_ACIDENTE: descrição original + grupo + vocabulário (R-15)."""
    return f"""
SELECT row_number() OVER (ORDER BY {coluna}) AS {sk},
       {coluna}, grupo_{grupo}({coluna}) AS grupo_{grupo},
       CASE WHEN max(year(data)) <= 2016 THEN '2015–2016'
            WHEN min(year(data)) >= 2017 THEN '2017+'
            ELSE '2015–2025' END AS vocabulario
FROM acid WHERE {coluna} IS NOT NULL
GROUP BY {coluna}"""


D_CONDICAO = """
WITH c AS (
    SELECT DISTINCT ni(grupo_condicao(condicao_meteorologica)) AS condicao_meteorologica,
                    ni(fase_dia)                               AS fase_dia,
                    ni(tracado_simplificado(tracado_via))      AS tracado_simplificado,
                    ni(tipo_pista)                             AS tipo_pista
    FROM acid)
SELECT row_number() OVER (ORDER BY condicao_meteorologica, fase_dia,
                                   tracado_simplificado, tipo_pista) AS sk_condicao, *
FROM c
WHERE NOT (condicao_meteorologica = 'Não informado' AND fase_dia = 'Não informado'
           AND tracado_simplificado = 'Não informado' AND tipo_pista = 'Não informado')"""

D_INFRACAO = """
WITH i AS (
    SELECT enquadramento, desc_infracao AS descricao_infracao,
           mode(cod_infracao) AS cod_infracao,
           min(year(data)) AS ano_inicio, max(year(data)) AS ano_fim
    FROM infr WHERE enquadramento IS NOT NULL AND desc_infracao IS NOT NULL
    GROUP BY ALL)
SELECT row_number() OVER (ORDER BY enquadramento, descricao_infracao) AS sk_infracao,
       enquadramento, descricao_infracao, cod_infracao,
       grupo_infracao(enquadramento) AS grupo_infracao, ano_inicio, ano_fim
FROM i"""

ESPECIE_SQL = "CASE especie_veiculo " + " ".join(
    f"WHEN {sql_str(k)} THEN {sql_str(v)}" for k, v in ESPECIES.items()) + \
    " ELSE upper(left(especie_veiculo, 1)) || lower(substr(especie_veiculo, 2)) END"

D_VEICULO = f"""
SELECT row_number() OVER (ORDER BY especie_veiculo) AS sk_veiculo,
       especie_veiculo AS especie_chave, {ESPECIE_SQL} AS especie_veiculo
FROM (SELECT DISTINCT especie_veiculo FROM infr WHERE especie_veiculo IS NOT NULL)"""

# membro -1 de cada dimensão: valores para as colunas de texto; as demais ficam NULL
DIMENSOES = [
    ("d_tempo",          D_TEMPO,      "sk_tempo"),
    ("d_hora",           D_HORA,       "sk_hora"),
    ("d_trecho",         D_TRECHO,     "sk_trecho"),
    ("d_municipio",      D_MUNICIPIO,  "sk_municipio"),
    ("d_causa",          d_descricao("causa_acidente", "causa", "sk_causa"), "sk_causa"),
    ("d_tipo_acidente",  d_descricao("tipo_acidente", "tipo", "sk_tipo_acidente"), "sk_tipo_acidente"),
    ("d_condicao",       D_CONDICAO,   "sk_condicao"),
    ("d_infracao",       D_INFRACAO,   "sk_infracao"),
    ("d_veiculo",        D_VEICULO,    "sk_veiculo"),
]


def salvar(con, nome, sql, sk):
    """Cria a tabela, acrescenta o membro -1 e grava o Parquet."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE {nome} AS {sql}")
    con.execute(f"ALTER TABLE {nome} ALTER {sk} TYPE INTEGER")   # sk sempre INTEGER (igual ao DDL)
    tipos = con.execute(f"DESCRIBE {nome}").fetchall()
    valores = []
    for coluna, tipo, *_ in tipos:
        if coluna == sk:
            valores.append("-1")
        elif tipo == "VARCHAR":
            valores.append("'Não informado'")
        else:
            valores.append(f"CAST(NULL AS {tipo})")
    con.execute(f"INSERT INTO {nome} VALUES ({', '.join(valores)})")
    destino = comum.DW / f"{nome}.parquet"
    con.execute(f"COPY (SELECT * FROM {nome} ORDER BY {sk}) TO {sql_str(destino.as_posix())} "
                f"(FORMAT parquet, COMPRESSION zstd)")
    n = con.execute(f"SELECT count(*) FROM {nome}").fetchall()[0][0]
    print(f"  {nome:16} {n:>7,} linhas (com o -1)".replace(",", "."))
    return n


# --------------------------------------------------------------------------
# Relatório (documentacao/relatorio_dimensoes.md)
# --------------------------------------------------------------------------
def tabela_md(cabecalho, linhas):
    md = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    for l in linhas:
        md.append("| " + " | ".join("" if v is None else f"{v:,}".replace(",", ".")
                                     if isinstance(v, int) else str(v) for v in l) + " |")
    return md


def relatorio(con, contagens):
    md = ["# Relatório das dimensões", "",
          f"Gerado por `etl/03_dimensoes.py` em {time.strftime('%Y-%m-%d %H:%M')}.", "",
          "## Linhas por dimensão (incluindo o membro -1)", ""]
    md += tabela_md(["dimensão", "linhas"], contagens)

    # R-14: municípios e trechos presentes em uma só base
    comparacoes = (
        ("Municípios (UF + município)", "uf, municipio", "uf, municipio", "municipio IS NOT NULL"),
        ("Trechos (UF + BR + km_inicio)", "uf, br, trecho_ini(km) AS ini", "uf, br, ini", "br IS NOT NULL"),
    )
    for titulo, colunas, juncao, filtro in comparacoes:
        q = f"""
        WITH a AS (SELECT {colunas}, count(*) AS n FROM acid
                   WHERE uf IS NOT NULL AND {filtro} GROUP BY ALL),
             i AS (SELECT {colunas}, sum(qtd_infracoes) AS n FROM infr
                   WHERE uf IS NOT NULL AND {filtro} GROUP BY ALL),
             j AS (SELECT a.n AS na, i.n AS ni FROM a FULL JOIN i USING ({juncao}))
        SELECT CASE WHEN na IS NOT NULL AND ni IS NOT NULL THEN 'nas duas bases'
                    WHEN na IS NOT NULL THEN 'só em acidentes' ELSE 'só em infrações' END,
               count(*), CAST(coalesce(sum(na), 0) AS BIGINT), CAST(coalesce(sum(ni), 0) AS BIGINT)
        FROM j GROUP BY 1 ORDER BY 1"""
        md += ["", f"## {titulo}: presença nas bases (R-14)", ""]
        md += tabela_md(["presença", "itens", "acidentes", "infrações"], con.execute(q).fetchall())

    md += ["", "Municípios só em acidentes com mais acidentes (candidatos a diferença de grafia):", ""]
    md += tabela_md(["UF", "município", "acidentes"], con.execute("""
        SELECT a.uf, a.municipio, count(*) n FROM acid a
        WHERE a.municipio IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM d_municipio_infr d WHERE d.uf = a.uf AND d.municipio = a.municipio)
        GROUP BY ALL ORDER BY n DESC LIMIT 15""").fetchall())

    # distribuição dos grupos (de-para manual)
    for titulo, q in (
        ("Grupos de causa (D_CAUSA)",
         "SELECT grupo_causa(causa_acidente), count(DISTINCT causa_acidente), count(*) FROM acid GROUP BY 1 ORDER BY 3 DESC"),
        ("Grupos de tipo de acidente (D_TIPO_ACIDENTE)",
         "SELECT grupo_tipo(tipo_acidente), count(DISTINCT tipo_acidente), count(*) FROM acid GROUP BY 1 ORDER BY 3 DESC"),
        ("Grupos de infração (D_INFRACAO)",
         "SELECT grupo_infracao(enquadramento), count(DISTINCT enquadramento), CAST(sum(qtd_infracoes) AS BIGINT) "
         "FROM infr GROUP BY 1 ORDER BY 3 DESC"),
    ):
        md += ["", f"## {titulo}", ""]
        md += tabela_md(["grupo", "valores distintos", "registros"], con.execute(q).fetchall())

    destino = comum.RAIZ / "documentacao" / "relatorio_dimensoes.md"
    destino.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"  gravado: {comum.rel(destino)}")


def main():
    inicio = time.time()
    comum.DW.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(comum.macros_dw())
    for base, apelido in (("acidentes", "acid"), ("infracoes", "infr")):
        origem = (comum.INTERMEDIARIOS / base).as_posix() + "/*.parquet"
        con.execute(f"CREATE OR REPLACE TEMP VIEW {apelido} AS SELECT * FROM read_parquet({sql_str(origem)})")
    con.execute("CREATE TEMP TABLE feriados (data DATE, nome VARCHAR, tipo VARCHAR)")
    con.execute("INSERT INTO feriados VALUES " + ", ".join(
        f"(DATE '{d.isoformat()}', {sql_str(n)}, {sql_str(t)})" for d, n, t in feriados()))

    print("Construindo dimensões...")
    contagens = [(nome, salvar(con, nome, sql, sk)) for nome, sql, sk in DIMENSOES]

    print("Gerando relatório...")
    con.execute("CREATE TEMP TABLE d_municipio_infr AS SELECT DISTINCT uf, municipio FROM infr")
    relatorio(con, contagens)
    print(f"\nConcluído em {time.time() - inicio:.0f}s")


if __name__ == "__main__":
    main()
