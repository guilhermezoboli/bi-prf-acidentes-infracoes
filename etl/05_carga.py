"""
05_carga.py - Carga do Data Warehouse no PostgreSQL

Entrada   dados/intermediarios/dw/*.parquet   (dimensões e fatos, passos 03 e 04)
          data_warehouse/01_criar_tabelas.sql  (schema dw + tabelas + PK)
          data_warehouse/02_chaves_indices.sql (FK + índices + ANALYZE)
Saída     banco PostgreSQL (padrão: dw_prf), schema dw

Como funciona
    1. Cria o banco, se ainda não existir.
    2. Numa ÚNICA transação:
         a. executa 01_criar_tabelas.sql (apaga e recria as tabelas: carga completa);
         b. para cada tabela, o DuckDB converte o Parquet num CSV temporário e o
            CSV é enviado com COPY ... FROM STDIN (a forma mais rápida de inserir
            no PostgreSQL);
         c. confere se o número de linhas no banco é igual ao do Parquet;
         d. executa 02_chaves_indices.sql. Se alguma fato apontar para uma
            dimensão inexistente, a FK falha.
       Qualquer erro desfaz tudo (ROLLBACK): o DW anterior continua intacto.

Conexão
    Host, porta, usuário e banco vêm dos parâmetros abaixo (ou das variáveis
    de ambiente PGHOST, PGPORT, PGUSER, PGDATABASE). A SENHA NÃO fica no
    código: o driver lê do arquivo %APPDATA%\\postgresql\\pgpass.conf ou da
    variável de ambiente PGPASSWORD.

Uso
    python etl/05_carga.py
    python etl/05_carga.py --banco dw_prf --usuario postgres --host localhost --porta 5432
"""

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import duckdb

import comum
from comum import sql_str

try:
    import psycopg
    from psycopg import sql as pgsql
except ImportError:
    sys.exit("ERRO: o pacote psycopg não está instalado no ambiente. Rode:\n"
             "  .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt")

PASTA_DDL = comum.RAIZ / "data_warehouse"

# ordem de carga: dimensões antes das fatos
TABELAS = ["d_tempo", "d_hora", "d_trecho", "d_municipio", "d_causa", "d_tipo_acidente",
           "d_condicao", "d_infracao", "d_veiculo", "f_acidente", "f_infracao"]

BLOCO = 8 * 1024 * 1024


def conectar(args, banco, **kw):
    return psycopg.connect(host=args.host, port=args.porta, user=args.usuario, dbname=banco, **kw)


def criar_banco(args):
    """Cria o banco do DW se ele ainda não existir (conectando ao banco 'postgres')."""
    with conectar(args, "postgres", autocommit=True) as con:
        existe = con.execute("SELECT 1 FROM pg_database WHERE datname = %s", [args.banco]).fetchone()
        if existe:
            print(f"  banco {args.banco} já existe")
        else:
            con.execute(pgsql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0")
                        .format(pgsql.Identifier(args.banco)))
            print(f"  banco {args.banco} criado")


def carregar_tabela(duck, cur, tabela, tmp: Path):
    """Parquet -> CSV temporário (DuckDB) -> COPY FROM STDIN (PostgreSQL)."""
    t0 = time.time()
    parquet = comum.DW / f"{tabela}.parquet"
    if not parquet.exists():
        raise FileNotFoundError(f"{comum.rel(parquet)} não existe: rode os passos 03 e 04 antes")
    origem = f"read_parquet({sql_str(parquet.as_posix())})"
    colunas = [d[0] for d in duck.execute(f"SELECT * FROM {origem} LIMIT 0").description]
    n_parquet = duck.execute(f"SELECT count(*) FROM {origem}").fetchall()[0][0]

    csv_tmp = tmp / f"{tabela}.csv"
    duck.execute(f"COPY (SELECT * FROM {origem}) TO {sql_str(csv_tmp.as_posix())} (HEADER, DELIMITER ',')")

    comando = pgsql.SQL("COPY dw.{} ({}) FROM STDIN (FORMAT csv, HEADER true)").format(
        pgsql.Identifier(tabela), pgsql.SQL(", ").join(pgsql.Identifier(c) for c in colunas))
    with open(csv_tmp, "rb") as f, cur.copy(comando) as copia:
        while bloco := f.read(BLOCO):
            copia.write(bloco)
    csv_tmp.unlink()

    n_banco = cur.execute(pgsql.SQL("SELECT count(*) FROM dw.{}").format(pgsql.Identifier(tabela))).fetchone()[0]
    situacao = "ok" if n_banco == n_parquet else "DIFERENTE"
    print(f"  {tabela:16} {n_banco:>12,} linhas · {situacao} · {time.time() - t0:.0f}s".replace(",", "."),
          flush=True)
    if n_banco != n_parquet:
        raise RuntimeError(f"{tabela}: {n_parquet} linhas no Parquet e {n_banco} no banco")
    return n_banco


def main():
    ap = argparse.ArgumentParser(description="Carga do DW no PostgreSQL")
    ap.add_argument("--host", default=os.environ.get("PGHOST", "localhost"))
    ap.add_argument("--porta", default=os.environ.get("PGPORT", "5432"))
    ap.add_argument("--usuario", default=os.environ.get("PGUSER", "postgres"))
    ap.add_argument("--banco", default=os.environ.get("PGDATABASE", "dw_prf"))
    args = ap.parse_args()

    inicio = time.time()
    print(f"Conectando em {args.usuario}@{args.host}:{args.porta}...")
    try:
        criar_banco(args)
    except psycopg.OperationalError as e:
        sys.exit(f"ERRO de conexão: {e}\n"
                 "Confira se o serviço do PostgreSQL está rodando e se a senha está no pgpass.conf "
                 "ou na variável PGPASSWORD.")

    tmp = Path(tempfile.mkdtemp(prefix="carga_"))
    duck = duckdb.connect()
    try:
        with conectar(args, args.banco) as con:          # transação única; erro -> ROLLBACK
            with con.cursor() as cur:
                cur.execute("SET maintenance_work_mem = '512MB'")
                print("Criando tabelas (01_criar_tabelas.sql)...")
                cur.execute((PASTA_DDL / "01_criar_tabelas.sql").read_text(encoding="utf-8"))

                print("Carregando dados...")
                total = sum(carregar_tabela(duck, cur, t, tmp) for t in TABELAS)

                print("Criando chaves estrangeiras e índices (02_chaves_indices.sql)...", flush=True)
                t0 = time.time()
                cur.execute((PASTA_DDL / "02_chaves_indices.sql").read_text(encoding="utf-8"))
                print(f"  ok · {time.time() - t0:.0f}s")
            print("Confirmando a transação (COMMIT)...")
        print(f"\nDW carregado: {total:,} linhas em {len(TABELAS)} tabelas · "
              f"{time.time() - inicio:.0f}s".replace(",", "."))
    except Exception as e:
        print(f"\nERRO: {e}\nNada foi gravado (ROLLBACK). O DW anterior, se existia, continua igual.")
        sys.exit(1)
    finally:
        duck.close()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
