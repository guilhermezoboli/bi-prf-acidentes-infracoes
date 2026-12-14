"""
02_staging.py - Leitura padronizada dos brutos -> Parquet (camada de staging)

Objetivo
    Ler todos os layouts de acidentes e infrações, aplicar as regras de
    padronização de documentacao/regras_transformacao.md e gravar uma tabela
    única por base e ano, com nomes e tipos iguais em todos os anos.

Regras aplicadas aqui (ver regras_transformacao.md)
    R-01/R-02  encoding detectado pelo arquivo inteiro; cp1252 -> cópia UTF-8 temporária
    R-03       tudo lido como texto e convertido por regras explícitas (macros SQL abaixo)
    R-04       nomes de coluna de cada layout -> nome canônico (ACIDENTES / INFRACOES)
    R-05       textos que significam nulo -> NULL (macro nulo)
    R-06/R-08  data em DATE (ISO ou DD/MM/AA); hora como inteiro 0-23
    R-10..R-12 UF válida; BR inteiro; km decimal (vírgula ou ponto)
    R-14       município em maiúsculas, sem acento, sem espaços repetidos
    R-16/R-17  categorias com 1ª letra maiúscula; uso do solo Sim/Não -> Urbano/Rural
    R-20       espécie do veículo em maiúsculas sem acento
    R-21       qtd_infracoes = 1 quando a coluna não existe (até 2019)
    R-27..R-29 enquadramento padronizado; abordagem S/C; latitude/longitude numéricas
    R-23       cada linha guarda arquivo_origem e layout
    R-24       linhas sem data (ou acidente sem id) vão para dados/rejeitados/

Saídas (todas recriadas a cada execução, para os anos processados)
    dados/intermediarios/<base>/<base>_<ano>.parquet   linhas válidas
    dados/rejeitados/<base>_<ano>_regras.csv           linhas que falharam numa regra (+ motivo)
    dados/rejeitados/<base>_<ano>_leitura.csv          linhas mal formadas no CSV (DuckDB)
    dados/intermediarios/resumo_staging.csv            contagens por arquivo (usado na validação)

Uso
    python etl/02_staging.py                         # tudo (vários minutos)
    python etl/02_staging.py --base acidentes        # só uma base
    python etl/02_staging.py --base infracoes --anos 2024 2025
"""

import argparse
import csv
import shutil
import tempfile
import time
from pathlib import Path

import duckdb

import comum
from comum import sql_str

# --------------------------------------------------------------------------
# Mapeamento canônico (R-04): nome final -> (nomes possíveis nos layouts, regra)
# O primeiro nome que existir no layout é usado; se nenhum existir, a coluna
# entra como NULL (ou 1, no caso de qtd_infracoes).
# --------------------------------------------------------------------------
ACIDENTES = [
    ("id_acidente",            ["id"],                     "p_id"),
    ("data",                   ["data_inversa"],           "p_data"),
    ("hora",                   ["horario"],                "p_hora"),
    ("uf",                     ["uf"],                     "p_uf"),
    ("br",                     ["br"],                     "p_br"),
    ("km",                     ["km"],                     "p_km"),
    ("municipio",              ["municipio"],              "p_municipio"),
    ("causa_acidente",         ["causa_acidente"],         "p_categoria"),
    ("tipo_acidente",          ["tipo_acidente"],          "p_categoria"),
    ("classificacao_acidente", ["classificacao_acidente"], "p_categoria"),
    ("fase_dia",               ["fase_dia"],               "p_categoria"),
    ("sentido_via",            ["sentido_via"],            "p_categoria"),
    ("condicao_meteorologica", ["condicao_metereologica"], "p_categoria"),
    ("tipo_pista",             ["tipo_pista"],             "p_categoria"),
    ("tracado_via",            ["tracado_via"],            "p_categoria"),
    ("uso_solo",               ["uso_solo"],               "p_uso_solo"),
    ("pessoas",                ["pessoas"],                "p_inteiro"),
    ("mortos",                 ["mortos"],                 "p_inteiro"),
    ("feridos_leves",          ["feridos_leves"],          "p_inteiro"),
    ("feridos_graves",         ["feridos_graves"],         "p_inteiro"),
    ("ilesos",                 ["ilesos"],                 "p_inteiro"),
    ("ignorados",              ["ignorados"],              "p_inteiro"),
    ("feridos",                ["feridos"],                "p_inteiro"),
    ("veiculos",               ["veiculos"],               "p_inteiro"),
    ("latitude",               ["latitude"],               "p_latitude"),
    ("longitude",              ["longitude"],              "p_longitude"),
]

INFRACOES = [
    ("num_auto",        ["numero_do_auto"],                                   "p_texto"),
    ("data",            ["dat_infracao", "data_da_infracao_dd_mm_aaaa"],      "p_data"),
    ("hora",            ["hora", "hora_infracao"],                            "p_hora"),
    ("uf",              ["uf_infracao"],                                      "p_uf"),
    ("br",              ["num_br_infracao", "br_infracao"],                   "p_br"),
    ("km",              ["num_km_infracao", "km_infracao"],                   "p_km"),
    ("municipio",       ["nom_municipio", "municipio"],                       "p_municipio"),
    ("cod_infracao",    ["cod_infracao", "codigo_da_infracao"],               "p_texto"),
    ("desc_infracao",   ["descricao_abreviada", "descricao_abreviada_infracao"], "p_texto"),
    ("enquadramento",   ["enquadramento", "enquadramento_da_infracao"],       "p_enquadramento"),
    ("especie_veiculo", ["especie", "descricao_especie_veiculo"],             "p_especie"),
    ("abordagem",       ["tip_abordagem", "indicador_de_abordagem"],          "p_abordagem"),
    ("qtd_infracoes",   ["qtd_infracoes"],                                    "p_qtd"),
]

BASES = {"acidentes": ACIDENTES, "infracoes": INFRACOES}

# --------------------------------------------------------------------------
# Regras de padronização como macros SQL do DuckDB (R-05 a R-21)
# --------------------------------------------------------------------------
UFS = ("AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA",
       "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO")

NULOS = ("", "NA", "N/A", "N/I", "-1", "'-1", "(NULL)", "NULL",
         "NAO INFORMADO", "NAO ENCONTRADO", "IGNORADO", "IGNORADA")

MACROS = f"""
-- R-05: textos que significam "não informado" viram NULL; demais valores sem espaços nas pontas
CREATE OR REPLACE TEMP MACRO nulo(x) AS
    CASE WHEN x IS NULL OR upper(strip_accents(trim(x))) IN ({", ".join(sql_str(v) for v in NULOS)})
         THEN NULL ELSE trim(x) END;

-- texto livre: nulo + espaços repetidos reduzidos a um
CREATE OR REPLACE TEMP MACRO p_texto(x) AS regexp_replace(nulo(x), '\\s+', ' ', 'g');

-- número genérico: aceita '12', '12.0', '12,0'
CREATE OR REPLACE TEMP MACRO p_numero(x) AS try_cast(replace(nulo(x), ',', '.') AS DOUBLE);
CREATE OR REPLACE TEMP MACRO p_inteiro(x) AS try_cast(p_numero(x) AS INTEGER);
CREATE OR REPLACE TEMP MACRO p_id(x) AS try_cast(p_numero(x) AS BIGINT);

-- R-06: data ISO (AAAA-MM-DD) ou DD/MM/AAAA ou DD/MM/AA (acidentes 2016)
CREATE OR REPLACE TEMP MACRO p_data(x) AS CAST(
    CASE WHEN nulo(x) LIKE '__/__/____' THEN try_strptime(nulo(x), '%d/%m/%Y')
         WHEN nulo(x) LIKE '__/__/__'   THEN try_strptime(nulo(x), '%d/%m/%y')
         ELSE try_cast(left(nulo(x), 10) AS DATE) END AS DATE);

-- R-08: hora cheia 0-23, de 'HH:MM:SS' ou de 'H'
CREATE OR REPLACE TEMP MACRO p_hora(x) AS
    CASE WHEN try_cast(split_part(nulo(x), ':', 1) AS INTEGER) BETWEEN 0 AND 23
         THEN try_cast(split_part(nulo(x), ':', 1) AS INTEGER) END;

-- R-10: só as 27 UFs válidas
CREATE OR REPLACE TEMP MACRO p_uf(x) AS
    CASE WHEN upper(trim(x)) IN ({", ".join(sql_str(u) for u in UFS)}) THEN upper(trim(x)) END;

-- R-11: BR inteiro e positivo ('010' -> 10)
CREATE OR REPLACE TEMP MACRO p_br(x) AS CASE WHEN p_inteiro(x) > 0 THEN p_inteiro(x) END;

-- R-12: km decimal com 1 casa, vírgula ou ponto, não negativo
CREATE OR REPLACE TEMP MACRO p_km(x) AS
    CASE WHEN p_numero(x) >= 0 THEN CAST(round(p_numero(x), 1) AS DECIMAL(6, 1)) END;

-- R-14: município maiúsculo, sem acento, sem apóstrofo, hífen vira espaço, e grafias
-- variantes unificadas: D'OESTE / DOESTE / DO OESTE -> DO OESTE; DOS CARAJAS -> DO CARAJAS
CREATE OR REPLACE TEMP MACRO p_municipio(x) AS trim(regexp_replace(regexp_replace(regexp_replace(
    replace(replace(upper(strip_accents(p_texto(x))), '''', ''), '-', ' '),
    '\\bD(O )?OESTE\\b', 'DO OESTE', 'g'), '\\bDOS CARAJAS\\b', 'DO CARAJAS', 'g'), '\\s+', ' ', 'g'));

-- R-16: categoria com 1ª letra maiúscula e resto minúsculo ('Ceu Claro' = 'Céu claro' fica p/ D_CONDICAO)
CREATE OR REPLACE TEMP MACRO p_categoria(x) AS
    upper(left(p_texto(x), 1)) || lower(substr(p_texto(x), 2));

-- R-17: uso do solo 2017+ vem como Sim/Não (Sim = urbano)
CREATE OR REPLACE TEMP MACRO p_uso_solo(x) AS
    CASE p_categoria(x) WHEN 'Sim' THEN 'Urbano' WHEN 'Não' THEN 'Rural' ELSE p_categoria(x) END;

-- R-20: espécie em maiúsculas sem acento (TRAÇÃO = TRACAO)
CREATE OR REPLACE TEMP MACRO p_especie(x) AS upper(strip_accents(p_texto(x)));

-- R-21: quantidade de infrações; 1 quando ausente
CREATE OR REPLACE TEMP MACRO p_qtd(x) AS coalesce(p_inteiro(x), 1);

-- R-27: enquadramento no formato '218 I' ('art. 218, I' e '230 * V' viram '218 I' e '230 V')
CREATE OR REPLACE TEMP MACRO p_enquadramento(x) AS upper(trim(regexp_replace(regexp_replace(
    regexp_replace(lower(p_texto(x)), '^art\\.?\\s*', ''), '[,*]', ' ', 'g'), '\\s+', ' ', 'g')));

-- R-28: abordagem 'S' (sem abordagem, ex.: radar) ou 'C' (com abordagem); outros valores -> NULL
CREATE OR REPLACE TEMP MACRO p_abordagem(x) AS
    CASE WHEN upper(trim(x)) IN ('S', 'C') THEN upper(trim(x)) END;

-- R-29: coordenadas com vírgula -> número; fora da caixa do Brasil -> NULL
CREATE OR REPLACE TEMP MACRO p_latitude(x) AS
    CASE WHEN p_numero(x) BETWEEN -34 AND 6 AND p_numero(x) <> 0 THEN p_numero(x) END;
CREATE OR REPLACE TEMP MACRO p_longitude(x) AS
    CASE WHEN p_numero(x) BETWEEN -74 AND -28 THEN p_numero(x) END;
"""


# --------------------------------------------------------------------------
# Processamento de uma base/ano
# --------------------------------------------------------------------------
def montar_select(base, spec, nomes, lidos, encoding, separador, sufixo):
    """SELECT que lê um grupo de arquivos de mesmo layout e devolve as colunas canônicas."""
    lista = ", ".join(sql_str(Path(p).as_posix()) for p in lidos)
    cols = ", ".join(sql_str(n) for n in nomes)
    src = (f"read_csv([{lista}], delim={sql_str(separador)}, header=true, "
           f"encoding={sql_str(encoding)}, names=[{cols}], all_varchar=true, quote='\"', "
           f"null_padding=true, filename=true, store_rejects=true, "
           f"rejects_table='rej_e_{sufixo}', rejects_scan='rej_s_{sufixo}')")
    exprs = []
    for canonico, candidatos, regra in spec:
        coluna = next((c for c in candidatos if c in nomes), None)
        argumento = f'r."{coluna}"' if coluna else "CAST(NULL AS VARCHAR)"
        exprs.append(f"{regra}({argumento}) AS {canonico}")
    return (f"SELECT {', '.join(exprs)}, m.arquivo AS arquivo_origem, m.layout\n"
            f"FROM {src} r JOIN mapa m ON replace(r.filename, '\\', '/') = m.lido")


def processar(con, base, ano, arquivos, tmp: Path):
    spec = BASES[base]
    t0 = time.time()
    print(f"  {base} {ano}: {len(arquivos)} arquivo(s)", flush=True)

    # 1. formato de cada arquivo (R-01) e conversão cp1252 (R-02)
    grupos, mapa = {}, []
    for p in arquivos:
        encoding, separador, colunas = comum.detectar_formato(p)
        nomes = comum.nomes_unicos(colunas)
        lido, enc_leitura = p, encoding
        if encoding == "cp1252":
            lido, enc_leitura = tmp / f"{p.stem}_utf8.csv", "utf-8"
            trocados = comum.converter_para_utf8(p, lido)
            print(f"    cp1252 -> utf-8: {comum.rel(p)}"
                  + (f" ({trocados} byte(s) indefinido(s))" if trocados else ""))
        grupos.setdefault((tuple(nomes), enc_leitura, separador), []).append(lido)
        mapa.append((Path(lido).as_posix(), comum.rel(p), encoding, separador, comum.id_layout(nomes)))

    con.execute("CREATE OR REPLACE TEMP TABLE mapa "
                "(lido VARCHAR, arquivo VARCHAR, encoding VARCHAR, separador VARCHAR, layout VARCHAR)")
    con.execute("INSERT INTO mapa VALUES " +
                ", ".join("(" + ", ".join(sql_str(v) for v in linha) + ")" for linha in mapa))

    # 2. leitura de todos os grupos -> parquet temporário com a coluna 'motivo' (R-24)
    sufixos, selects = [], []
    for i, ((nomes, enc, sep), lidos) in enumerate(grupos.items()):
        sufixo = f"{base}_{ano}_{i}"
        sufixos.append(sufixo)
        selects.append(montar_select(base, spec, list(nomes), lidos, enc, sep, sufixo))
    regra_id = "WHEN id_acidente IS NULL THEN 'id do acidente inválido'" if base == "acidentes" else ""
    tudo = Path(tmp) / f"{base}_{ano}_tudo.parquet"
    con.execute(f"""
        COPY (
            SELECT *, CASE WHEN data IS NULL THEN 'data inválida' {regra_id} END AS motivo
            FROM ({' UNION ALL '.join(selects)})
        ) TO {sql_str(tudo.as_posix())} (FORMAT parquet)""")

    # 3. separa válidas e rejeitadas
    pasta = comum.INTERMEDIARIOS / base
    pasta.mkdir(parents=True, exist_ok=True)
    comum.REJEITADOS.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{base}_{ano}.parquet"
    con.execute(f"""COPY (SELECT * EXCLUDE (motivo) FROM read_parquet({sql_str(tudo.as_posix())})
                          WHERE motivo IS NULL)
                    TO {sql_str(destino.as_posix())} (FORMAT parquet, COMPRESSION zstd)""")

    rej_regras = comum.REJEITADOS / f"{base}_{ano}_regras.csv"
    rej_regras.unlink(missing_ok=True)
    n_regras = con.execute(f"SELECT count(*) FROM read_parquet({sql_str(tudo.as_posix())}) "
                           f"WHERE motivo IS NOT NULL").fetchall()[0][0]
    if n_regras:
        con.execute(f"""COPY (SELECT * FROM read_parquet({sql_str(tudo.as_posix())}) WHERE motivo IS NOT NULL)
                        TO {sql_str(rej_regras.as_posix())} (HEADER, DELIMITER ';')""")

    rej_leitura = comum.REJEITADOS / f"{base}_{ano}_leitura.csv"
    rej_leitura.unlink(missing_ok=True)
    q_leitura = " UNION ALL ".join(
        f"""SELECT m.arquivo, e.line AS linha, e.error_type AS tipo_erro,
                   e.error_message AS mensagem, e.csv_line AS conteudo
            FROM rej_e_{s} e JOIN rej_s_{s} sc USING (scan_id, file_id)
            JOIN mapa m ON replace(sc.file_path, '\\', '/') = m.lido"""
        for s in sufixos)
    leitura = con.execute(f"SELECT arquivo, count(*) FROM ({q_leitura}) GROUP BY 1").fetchall()
    if leitura:
        con.execute(f"COPY ({q_leitura}) TO {sql_str(rej_leitura.as_posix())} (HEADER, DELIMITER ';')")
    por_arquivo_leitura = dict(leitura)

    # 4. resumo por arquivo (usado depois na validação)
    resumo = con.execute(f"""
        SELECT m.arquivo, m.encoding, m.separador, m.layout,
               count(t.arquivo_origem)                                   AS linhas_lidas,
               count(t.arquivo_origem) FILTER (WHERE t.motivo IS NULL)    AS linhas_validas,
               count(t.arquivo_origem) FILTER (WHERE t.motivo IS NOT NULL) AS rejeitadas_regras,
               count(t.arquivo_origem) FILTER (WHERE year(t.data) <> {ano}) AS fora_do_ano
        FROM mapa m LEFT JOIN read_parquet({sql_str(tudo.as_posix())}) t ON t.arquivo_origem = m.arquivo
        GROUP BY ALL ORDER BY 1""").fetchall()
    linhas = []
    for arq, enc, sep, layout, lidas, validas, regras, fora in resumo:
        linhas.append([base, ano, arq, enc, sep, layout, lidas, validas, regras,
                       por_arquivo_leitura.get(arq, 0), fora])
    tudo.unlink()

    tot = [sum(l[i] for l in linhas) for i in (6, 7, 8, 9, 10)]
    print(f"    {tot[0]:,} lidas · {tot[1]:,} válidas · {tot[2]:,} rejeitadas (regras) · "
          f"{tot[3]:,} rejeitadas (leitura) · {tot[4]:,} fora do ano · {time.time() - t0:.0f}s"
          .replace(",", "."), flush=True)
    return linhas


# --------------------------------------------------------------------------
# Resumo geral (mantém as linhas de base/ano que não foram reprocessadas)
# --------------------------------------------------------------------------
CAMPOS_RESUMO = ["base", "ano", "arquivo", "encoding", "separador", "layout", "linhas_lidas",
                 "linhas_validas", "rejeitadas_regras", "rejeitadas_leitura", "fora_do_ano"]


def gravar_resumo(novas, processados):
    caminho = comum.INTERMEDIARIOS / "resumo_staging.csv"
    antigas = []
    if caminho.exists():
        with open(caminho, encoding="utf-8", newline="") as f:
            antigas = [[l[c] for c in CAMPOS_RESUMO] for l in csv.DictReader(f, delimiter=";")
                       if (l["base"], int(l["ano"])) not in processados]
    todas = sorted(antigas + novas, key=lambda l: (l[0], int(l[1]), l[2]))
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(CAMPOS_RESUMO)
        w.writerows(todas)
    print(f"  gravado: {comum.rel(caminho)}")


def main():
    ap = argparse.ArgumentParser(description="Staging: brutos -> Parquet padronizado")
    ap.add_argument("--base", choices=["acidentes", "infracoes", "todas"], default="todas")
    ap.add_argument("--anos", type=int, nargs="*", help="só estes anos (padrão: todos)")
    args = ap.parse_args()

    bases = list(BASES) if args.base == "todas" else [args.base]
    inicio = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="staging_"))
    con = duckdb.connect()                      # banco em memória
    con.execute(f"SET temp_directory = {sql_str((tmp / 'duckdb').as_posix())}")
    con.execute(MACROS)

    novas, processados = [], set()
    try:
        for base in bases:
            por_ano = {}
            for ano, p in comum.listar_csvs(base):
                if not args.anos or ano in args.anos:
                    por_ano.setdefault(ano, []).append(p)
            for ano, arquivos in sorted(por_ano.items()):
                novas += processar(con, base, ano, arquivos, tmp)
                processados.add((base, ano))
        gravar_resumo(novas, processados)
    finally:
        con.close()
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nConcluído em {time.time() - inicio:.0f}s")


if __name__ == "__main__":
    main()
