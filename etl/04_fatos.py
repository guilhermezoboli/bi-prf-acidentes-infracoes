"""
04_fatos.py - Construção das tabelas fato F_ACIDENTE e F_INFRACAO

Entrada   dados/intermediarios/{acidentes,infracoes}/*.parquet   (staging, 02_staging.py)
          dados/intermediarios/dw/d_*.parquet                   (dimensões, 03_dimensoes.py)
Saída     dados/intermediarios/dw/f_acidente.parquet
          dados/intermediarios/dw/f_infracao.parquet
          dados/rejeitados/acidentes_id_duplicado.csv           (R-26)
          documentacao/relatorio_fatos.md                       (contagens e checagens)

Como a chave substituta (sk) de cada linha é encontrada
    Para cada dimensão, a fato recalcula a chave natural com as MESMAS
    expressões usadas no 03_dimensoes.py (macros de comum.macros_dw()) e faz um
    LEFT JOIN com a dimensão. O que não casar recebe sk = -1 ("Não informado").
    D_TEMPO e D_HORA não precisam de join: sk_tempo = AAAAMMDD e sk_hora = hora.

F_ACIDENTE (grão: 1 acidente)
    chaves     sk_tempo, sk_hora, sk_trecho, sk_municipio, sk_causa,
               sk_tipo_acidente, sk_condicao
    degeneradas id_acidente, latitude, longitude
    medidas    pessoas, mortos, feridos_graves, feridos_leves, veiculos (nulo -> 0, R-18)
               flag_com_vitima, flag_grave, flag_fatal (0/1, R-30)
    R-26       1 linha por id_acidente + ano; duplicatas vão para rejeitados

F_INFRACAO (grão: 1 linha da fonte, ~1 auto)
    chaves     sk_tempo, sk_hora, sk_trecho, sk_municipio, sk_infracao, sk_veiculo
    medidas    qtd_infracoes
               flag_com_abordagem (abordagem = 'C'), flag_radar (velocidade + 'S') (R-28)

Uso
    python etl/04_fatos.py                     # as duas fatos
    python etl/04_fatos.py --fato acidente     # só uma
"""

import argparse
import shutil
import tempfile
import time
from pathlib import Path

import duckdb

import comum
from comum import sql_str

DIMENSOES = ["d_trecho", "d_municipio", "d_causa", "d_tipo_acidente", "d_condicao",
             "d_infracao", "d_veiculo"]

# chave de tempo: AAAAMMDD dentro de 2015-2025; fora disso, -1
SK_TEMPO = """CASE WHEN year(s.data) BETWEEN 2015 AND 2025
                   THEN CAST(strftime(s.data, '%Y%m%d') AS INTEGER) ELSE -1 END"""

# lookups comuns às duas fatos (dimensões conformadas)
JOIN_CONFORMADAS = """
LEFT JOIN d_trecho tr
       ON tr.uf = s.uf AND tr.br = s.br
      AND tr.km_inicio IS NOT DISTINCT FROM trecho_ini(s.km)
LEFT JOIN d_municipio mu
       ON mu.uf = s.uf AND mu.municipio = s.municipio"""

F_ACIDENTE = f"""
WITH s AS (
    -- R-26: 1 linha por id + ano; a escolha entre duplicatas é determinística
    SELECT * FROM acid
    QUALIFY row_number() OVER (
        PARTITION BY id_acidente, year(data)
        ORDER BY causa_acidente, tipo_acidente, condicao_meteorologica, fase_dia,
                 tracado_via, tipo_pista, uso_solo, sentido_via, arquivo_origem) = 1)
SELECT
    {SK_TEMPO}                                   AS sk_tempo,
    coalesce(s.hora, -1)                         AS sk_hora,
    CAST(coalesce(tr.sk_trecho, -1) AS INTEGER)       AS sk_trecho,
    CAST(coalesce(mu.sk_municipio, -1) AS INTEGER)    AS sk_municipio,
    CAST(coalesce(ca.sk_causa, -1) AS INTEGER)        AS sk_causa,
    CAST(coalesce(ti.sk_tipo_acidente, -1) AS INTEGER) AS sk_tipo_acidente,
    CAST(coalesce(co.sk_condicao, -1) AS INTEGER)     AS sk_condicao,
    s.id_acidente,
    s.latitude,
    s.longitude,
    coalesce(s.pessoas, 0)                       AS pessoas,
    coalesce(s.mortos, 0)                        AS mortos,
    coalesce(s.feridos_graves, 0)                AS feridos_graves,
    coalesce(s.feridos_leves, 0)                 AS feridos_leves,
    coalesce(s.veiculos, 0)                      AS veiculos,
    -- R-30: flags derivadas das contagens de vítimas
    CASE WHEN coalesce(s.mortos, 0) + coalesce(s.feridos_graves, 0)
              + coalesce(s.feridos_leves, 0) > 0 THEN 1 ELSE 0 END          AS flag_com_vitima,
    CASE WHEN coalesce(s.mortos, 0) + coalesce(s.feridos_graves, 0) > 0
         THEN 1 ELSE 0 END                                                  AS flag_grave,
    CASE WHEN coalesce(s.mortos, 0) > 0 THEN 1 ELSE 0 END                    AS flag_fatal
FROM s
{JOIN_CONFORMADAS}
LEFT JOIN d_causa ca         ON ca.causa_acidente = s.causa_acidente
LEFT JOIN d_tipo_acidente ti ON ti.tipo_acidente = s.tipo_acidente
LEFT JOIN d_condicao co
       ON co.condicao_meteorologica = ni(grupo_condicao(s.condicao_meteorologica))
      AND co.fase_dia             = ni(s.fase_dia)
      AND co.tracado_simplificado = ni(tracado_simplificado(s.tracado_via))
      AND co.tipo_pista           = ni(s.tipo_pista)"""

ACIDENTES_DUPLICADOS = """
SELECT *, 'id duplicado no mesmo ano (R-26)' AS motivo FROM acid
QUALIFY row_number() OVER (
    PARTITION BY id_acidente, year(data)
    ORDER BY causa_acidente, tipo_acidente, condicao_meteorologica, fase_dia,
             tracado_via, tipo_pista, uso_solo, sentido_via, arquivo_origem) > 1"""

F_INFRACAO = f"""
SELECT
    {SK_TEMPO}                                   AS sk_tempo,
    coalesce(s.hora, -1)                         AS sk_hora,
    CAST(coalesce(tr.sk_trecho, -1) AS INTEGER)       AS sk_trecho,
    CAST(coalesce(mu.sk_municipio, -1) AS INTEGER)    AS sk_municipio,
    CAST(coalesce(inf.sk_infracao, -1) AS INTEGER)    AS sk_infracao,
    CAST(coalesce(ve.sk_veiculo, -1) AS INTEGER)      AS sk_veiculo,
    s.qtd_infracoes,
    CASE WHEN s.abordagem = 'C' THEN 1 ELSE 0 END                            AS flag_com_abordagem,
    -- R-28: radar = infração de velocidade sem abordagem do condutor
    CASE WHEN inf.grupo_infracao = 'Velocidade' AND s.abordagem = 'S'
         THEN 1 ELSE 0 END                                                  AS flag_radar
FROM infr s
{JOIN_CONFORMADAS}
LEFT JOIN d_infracao inf
       ON inf.enquadramento = s.enquadramento AND inf.descricao_infracao = s.desc_infracao
LEFT JOIN d_veiculo ve ON ve.especie_chave = s.especie_veiculo"""

FATOS = {
    "acidente": ("f_acidente", F_ACIDENTE,
                 ["sk_trecho", "sk_municipio", "sk_causa", "sk_tipo_acidente", "sk_condicao",
                  "sk_tempo", "sk_hora"]),
    "infracao": ("f_infracao", F_INFRACAO,
                 ["sk_trecho", "sk_municipio", "sk_infracao", "sk_veiculo", "sk_tempo", "sk_hora"]),
}


# --------------------------------------------------------------------------
# Relatório (documentacao/relatorio_fatos.md)
# --------------------------------------------------------------------------
def fmt(v):
    if isinstance(v, int):
        return f"{v:,}".replace(",", ".")
    if isinstance(v, float):
        return f"{v:.2f}".replace(".", ",")
    return "" if v is None else str(v)


def tabela_md(cabecalho, linhas):
    md = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    md += ["| " + " | ".join(fmt(v) for v in l) + " |" for l in linhas]
    return md


def secao_fato(con, nome, chaves, origem):
    f = sql_str((comum.DW / f"{nome}.parquet").as_posix())
    md = [f"## {nome.upper()}", ""]

    # linhas por ano: staging x fato
    if nome == "f_acidente":
        q = f"""SELECT CAST(a.ano AS VARCHAR), a.n, f.n, a.n - f.n, a.mortos, f.mortos FROM
                (SELECT year(data) ano, count(*) n, sum(coalesce(mortos, 0)) mortos FROM {origem} GROUP BY 1) a
                JOIN (SELECT sk_tempo // 10000 ano, count(*) n, sum(mortos) mortos FROM read_parquet({f}) GROUP BY 1) f
                USING (ano) ORDER BY 1"""
        md += tabela_md(["ano", "linhas staging", "linhas fato", "diferença", "mortos staging", "mortos fato"],
                        con.execute(q).fetchall())
    else:
        q = f"""SELECT CAST(a.ano AS VARCHAR), a.n, f.n, a.n - f.n, a.qtd, f.qtd, f.radar, f.abordagem FROM
                (SELECT year(data) ano, count(*) n, sum(qtd_infracoes) qtd FROM {origem} GROUP BY 1) a
                JOIN (SELECT sk_tempo // 10000 ano, count(*) n, sum(qtd_infracoes) qtd,
                             sum(flag_radar) radar, sum(flag_com_abordagem) abordagem
                      FROM read_parquet({f}) GROUP BY 1) f
                USING (ano) ORDER BY 1"""
        md += tabela_md(["ano", "linhas staging", "linhas fato", "diferença", "qtd staging", "qtd fato",
                         "flag_radar", "flag_com_abordagem"],
                        [[int(v) if isinstance(v, (int, float)) and float(v).is_integer() else v for v in l]
                         for l in con.execute(q).fetchall()])

    # % de linhas que caíram no membro -1 de cada chave
    md += ["", "Linhas que caíram no membro -1 (\"Não informado\"):", ""]
    partes = ", ".join(f"count(*) FILTER (WHERE {c} = -1)" for c in chaves)
    total, *contagens = con.execute(f"SELECT count(*), {partes} FROM read_parquet({f})").fetchall()[0]
    md += tabela_md(["chave", "linhas em -1", "% do total"],
                    [[c, n, 100.0 * n / total] for c, n in zip(chaves, contagens)])

    # integridade: toda sk da fato existe na dimensão
    dims = {"sk_tempo": "d_tempo", "sk_hora": "d_hora", "sk_trecho": "d_trecho",
            "sk_municipio": "d_municipio", "sk_causa": "d_causa", "sk_tipo_acidente": "d_tipo_acidente",
            "sk_condicao": "d_condicao", "sk_infracao": "d_infracao", "sk_veiculo": "d_veiculo"}
    orfas = []
    for c in chaves:
        n = con.execute(f"SELECT count(*) FROM read_parquet({f}) x "
                        f"WHERE NOT EXISTS (SELECT 1 FROM {dims[c]} d WHERE d.{c} = x.{c})").fetchall()[0][0]
        orfas.append([c, dims[c], n])
    md += ["", "Integridade referencial (deve ser 0 em todas):", ""]
    md += tabela_md(["chave", "dimensão", "linhas sem correspondência"], orfas)
    return md, sum(o[2] for o in orfas)


def main():
    ap = argparse.ArgumentParser(description="Construção das tabelas fato")
    ap.add_argument("--fato", choices=["acidente", "infracao", "todas"], default="todas")
    args = ap.parse_args()
    fatos = list(FATOS) if args.fato == "todas" else [args.fato]

    inicio = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="fatos_"))
    con = duckdb.connect()
    con.execute(f"SET temp_directory = {sql_str((tmp / 'duckdb').as_posix())}")
    con.execute("SET preserve_insertion_order = false")      # menos memória em tabelas grandes
    con.execute(comum.macros_dw())
    for base, apelido in (("acidentes", "acid"), ("infracoes", "infr")):
        origem = (comum.INTERMEDIARIOS / base).as_posix() + "/*.parquet"
        con.execute(f"CREATE TEMP VIEW {apelido} AS SELECT * FROM read_parquet({sql_str(origem)})")
    for d in ["d_tempo", "d_hora"] + DIMENSOES:
        con.execute(f"CREATE TEMP TABLE {d} AS SELECT * FROM "
                    f"read_parquet({sql_str((comum.DW / f'{d}.parquet').as_posix())})")

    md = ["# Relatório das tabelas fato", "",
          f"Gerado por `etl/04_fatos.py` em {time.strftime('%Y-%m-%d %H:%M')}.", ""]
    problemas = 0
    try:
        for fato in fatos:
            nome, sql, chaves = FATOS[fato]
            t0 = time.time()
            print(f"  {nome}...", flush=True)
            destino = comum.DW / f"{nome}.parquet"
            con.execute(f"COPY ({sql}) TO {sql_str(destino.as_posix())} (FORMAT parquet, COMPRESSION zstd)")
            n = con.execute(f"SELECT count(*) FROM read_parquet({sql_str(destino.as_posix())})").fetchall()[0][0]
            print(f"    {n:,} linhas · {time.time() - t0:.0f}s".replace(",", "."), flush=True)

            if fato == "acidente":
                rej = comum.REJEITADOS / "acidentes_id_duplicado.csv"
                rej.unlink(missing_ok=True)
                ndup = con.execute(f"SELECT count(*) FROM ({ACIDENTES_DUPLICADOS})").fetchall()[0][0]
                if ndup:
                    comum.REJEITADOS.mkdir(parents=True, exist_ok=True)
                    con.execute(f"COPY ({ACIDENTES_DUPLICADOS}) TO {sql_str(rej.as_posix())} "
                                f"(HEADER, DELIMITER ';')")
                print(f"    {ndup} duplicata(s) de id descartada(s) (R-26)")

            parte, orfas = secao_fato(con, nome, chaves, "acid" if fato == "acidente" else "infr")
            md += parte + [""]
            problemas += orfas
    finally:
        con.close()
        shutil.rmtree(tmp, ignore_errors=True)

    destino = comum.RAIZ / "documentacao" / "relatorio_fatos.md"
    destino.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"  gravado: {comum.rel(destino)}")
    if problemas:
        print(f"ATENÇÃO: {problemas} linha(s) com chave sem correspondência na dimensão (ver relatório)")
    print(f"\nConcluído em {time.time() - inicio:.0f}s")


if __name__ == "__main__":
    main()
