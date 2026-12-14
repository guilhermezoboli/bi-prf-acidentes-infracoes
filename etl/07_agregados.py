"""
07_agregados.py - Tabelas agregadas para os dashboards do Power BI

Entrada   banco PostgreSQL dw_prf, schema dw   (carregado pelo passo 05)
Saída     3 tabelas novas no schema dw (as fatos e dimensões não são alteradas)

Por que existe
    A F_INFRACAO tem 69,5 milhões de linhas: pesada demais para importar no
    Power BI. Os dashboards só precisam das infrações somadas por trecho e
    período, então este passo grava essas somas em tabelas pequenas. O mapa de
    bolhas por trecho precisa de uma coordenada por trecho, que também é
    calculada aqui.

Tabelas criadas
    dw.a_infracao_trecho_mes   grão: trecho × mês
        sk_trecho, sk_tempo (1º dia do mês, AAAAMM01), qtd_infracoes,
        qtd_com_abordagem, qtd_radar
        -> páginas "Trechos críticos", "Risco × Fiscalização" e "Quando"

    dw.a_infracao_trecho_grupo grão: trecho × ano × grupo de infração
        sk_trecho, sk_tempo (1º de janeiro, AAAA0101), grupo_infracao, qtd_infracoes
        -> barras "tipos de infração nos trechos críticos"

    dw.a_trecho_geo            grão: trecho
        sk_trecho, latitude, longitude, n_pontos
        Coordenada = MEDIANA das coordenadas dos acidentes do trecho (2017+,
        que é quando o datatran passou a ter lat/long). Só entram pontos dentro
        do retângulo do Brasil. A mediana ignora pontos isolados com
        coordenada errada.
        -> mapa de bolhas

Por que sk_tempo é o 1º dia do mês/ano
    Assim as agregadas se ligam à MESMA dimensão Tempo das fatos e os filtros
    de Ano/Mês do Power BI funcionam nelas. Atenção: filtros por dia da semana
    ou feriado NÃO fazem sentido nessas tabelas (o dia é sempre o 1º).

Conferências (o passo falha se alguma não bater)
    - soma de qtd_infracoes nas duas agregadas = soma na F_INFRACAO
    - nenhuma sk_tempo das agregadas fora da D_TEMPO (garantido pela FK)
    - coordenadas dentro do Brasil

Tudo roda numa única transação: erro -> ROLLBACK, nada muda no banco.
Conexão igual à do 05_carga.py (senha em PGPASSWORD ou pgpass.conf).

Uso
    python etl/07_agregados.py
    python etl/07_agregados.py --banco dw_prf --usuario postgres --host localhost --porta 5432
"""

import argparse
import os
import sys
import time

try:
    import psycopg
except ImportError:
    sys.exit("ERRO: o pacote psycopg não está instalado no ambiente. Rode:\n"
             "  .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt")

# retângulo do Brasil (mesmo critério da verificação de coordenadas do 06)
LAT_MIN, LAT_MAX = -34.0, 5.5
LON_MIN, LON_MAX = -74.0, -34.5

SQL_CRIAR = f"""
DROP TABLE IF EXISTS dw.a_infracao_trecho_mes, dw.a_infracao_trecho_grupo, dw.a_trecho_geo;

-- 1) infrações por trecho × mês
CREATE TABLE dw.a_infracao_trecho_mes AS
SELECT f.sk_trecho,
       CASE WHEN f.sk_tempo < 0 THEN f.sk_tempo
            ELSE (f.sk_tempo / 100) * 100 + 1 END AS sk_tempo,   -- AAAAMMDD -> AAAAMM01 (-1 fica -1)
       sum(f.qtd_infracoes)::bigint           AS qtd_infracoes,
       sum(f.qtd_infracoes * f.flag_com_abordagem)::bigint AS qtd_com_abordagem,
       sum(f.qtd_infracoes * f.flag_radar)::bigint         AS qtd_radar
FROM dw.f_infracao f
GROUP BY 1, 2;

-- 2) infrações por trecho × ano × grupo de infração
CREATE TABLE dw.a_infracao_trecho_grupo AS
SELECT f.sk_trecho,
       CASE WHEN f.sk_tempo < 0 THEN f.sk_tempo
            ELSE (f.sk_tempo / 10000) * 10000 + 101 END AS sk_tempo,  -- AAAAMMDD -> AAAA0101
       coalesce(i.grupo_infracao, 'Não informado') AS grupo_infracao,
       sum(f.qtd_infracoes)::bigint           AS qtd_infracoes
FROM dw.f_infracao f
JOIN dw.d_infracao i ON i.sk_infracao = f.sk_infracao
GROUP BY 1, 2, 3;

-- 3) coordenada de cada trecho (mediana dos acidentes com lat/long válida)
CREATE TABLE dw.a_trecho_geo AS
SELECT a.sk_trecho,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY a.latitude)  AS latitude,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY a.longitude) AS longitude,
       count(*)::integer                                        AS n_pontos
FROM dw.f_acidente a
JOIN dw.d_trecho t ON t.sk_trecho = a.sk_trecho
WHERE a.latitude  BETWEEN {LAT_MIN} AND {LAT_MAX}
  AND a.longitude BETWEEN {LON_MIN} AND {LON_MAX}
  AND t.km_inicio IS NOT NULL            -- trecho "km não informado" não tem posição
  AND a.sk_trecho <> -1
GROUP BY 1;

-- chaves, ligações com as dimensões e índices
ALTER TABLE dw.a_infracao_trecho_mes
    ADD PRIMARY KEY (sk_trecho, sk_tempo),
    ADD CONSTRAINT fk_aitm_trecho FOREIGN KEY (sk_trecho) REFERENCES dw.d_trecho (sk_trecho),
    ADD CONSTRAINT fk_aitm_tempo  FOREIGN KEY (sk_tempo)  REFERENCES dw.d_tempo (sk_tempo);

ALTER TABLE dw.a_infracao_trecho_grupo
    ADD PRIMARY KEY (sk_trecho, sk_tempo, grupo_infracao),
    ADD CONSTRAINT fk_aitg_trecho FOREIGN KEY (sk_trecho) REFERENCES dw.d_trecho (sk_trecho),
    ADD CONSTRAINT fk_aitg_tempo  FOREIGN KEY (sk_tempo)  REFERENCES dw.d_tempo (sk_tempo);

ALTER TABLE dw.a_trecho_geo
    ADD PRIMARY KEY (sk_trecho),
    ADD CONSTRAINT fk_atg_trecho FOREIGN KEY (sk_trecho) REFERENCES dw.d_trecho (sk_trecho);

COMMENT ON TABLE dw.a_infracao_trecho_mes   IS 'Agregada: infrações por trecho x mês (sk_tempo = 1º dia do mês). Gerada por etl/07_agregados.py';
COMMENT ON TABLE dw.a_infracao_trecho_grupo IS 'Agregada: infrações por trecho x ano x grupo (sk_tempo = 1º de janeiro). Gerada por etl/07_agregados.py';
COMMENT ON TABLE dw.a_trecho_geo            IS 'Coordenada mediana de cada trecho (acidentes 2017+). Gerada por etl/07_agregados.py';

ANALYZE dw.a_infracao_trecho_mes, dw.a_infracao_trecho_grupo, dw.a_trecho_geo;
"""


def fmt(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def main():
    ap = argparse.ArgumentParser(description="Tabelas agregadas para o Power BI")
    ap.add_argument("--host", default=os.environ.get("PGHOST", "localhost"))
    ap.add_argument("--porta", default=os.environ.get("PGPORT", "5432"))
    ap.add_argument("--usuario", default=os.environ.get("PGUSER", "postgres"))
    ap.add_argument("--banco", default=os.environ.get("PGDATABASE", "dw_prf"))
    args = ap.parse_args()

    inicio = time.time()
    print(f"Conectando em {args.usuario}@{args.host}:{args.porta}/{args.banco}...")
    try:
        con = psycopg.connect(host=args.host, port=args.porta, user=args.usuario, dbname=args.banco)
    except psycopg.OperationalError as e:
        sys.exit(f"ERRO de conexão: {e}\n"
                 "Confira se o serviço do PostgreSQL está rodando e se a senha está no pgpass.conf "
                 "ou na variável PGPASSWORD.")

    try:
        with con:                                   # transação única; erro -> ROLLBACK
            cur = con.cursor()
            cur.execute("SET work_mem = '512MB'")
            print("Somando as infrações e calculando as coordenadas "
                  "(lê 69,5 mi linhas: pode levar alguns minutos)...", flush=True)
            cur.execute(SQL_CRIAR)
            print(f"  tabelas criadas · {time.time() - inicio:.0f}s", flush=True)

            print("Conferindo...")
            total_fato = cur.execute("SELECT coalesce(sum(qtd_infracoes), 0) FROM dw.f_infracao").fetchone()[0]
            problemas = []
            for tabela in ("a_infracao_trecho_mes", "a_infracao_trecho_grupo"):
                linhas, soma = cur.execute(
                    f"SELECT count(*), coalesce(sum(qtd_infracoes), 0) FROM dw.{tabela}").fetchone()
                ok = soma == total_fato
                print(f"  {tabela:26} {fmt(linhas):>10} linhas · {fmt(soma)} infrações · "
                      f"{'ok' if ok else 'DIFERENTE da F_INFRACAO (' + fmt(total_fato) + ')'}")
                if not ok:
                    problemas.append(tabela)

            n_geo, n_trechos = cur.execute("""
                SELECT (SELECT count(*) FROM dw.a_trecho_geo),
                       (SELECT count(DISTINCT a.sk_trecho)
                          FROM dw.f_acidente a JOIN dw.d_trecho t USING (sk_trecho)
                         WHERE t.km_inicio IS NOT NULL AND a.sk_trecho <> -1)""").fetchone()
            print(f"  a_trecho_geo               {fmt(n_geo):>10} trechos com coordenada, "
                  f"de {fmt(n_trechos)} trechos com km e acidente "
                  f"({100 * n_geo / max(n_trechos, 1):.1f}%)")

            # trechos cujo ponto mediano ficou longe da própria UF não são detectáveis
            # sem um mapa das UFs; aqui só mostramos os 5 maiores para conferência visual
            print("  5 trechos com mais pontos (confira no mapa se a posição faz sentido):")
            for label, lat, lon, n in cur.execute("""
                    SELECT t.trecho_label, g.latitude, g.longitude, g.n_pontos
                    FROM dw.a_trecho_geo g JOIN dw.d_trecho t USING (sk_trecho)
                    ORDER BY g.n_pontos DESC LIMIT 5""").fetchall():
                print(f"    {label:28} lat {lat:9.4f}  lon {lon:9.4f}  ({fmt(n)} acidentes)")

            if problemas:
                raise RuntimeError("a soma das infrações não bateu em: " + ", ".join(problemas))
            print("Confirmando a transação (COMMIT)...")
        print(f"\nAgregadas prontas em {time.time() - inicio:.0f}s.")
    except Exception as e:
        print(f"\nERRO: {e}\nNada foi gravado (ROLLBACK).")
        sys.exit(1)
    finally:
        con.close()


if __name__ == "__main__":
    main()
