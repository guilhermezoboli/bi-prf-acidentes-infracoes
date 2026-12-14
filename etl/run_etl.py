"""
run_etl.py - Executa o pipeline completo do DW, do passo 01 ao 07, em sequência

Passos
    01  verificar fontes   confere se os CSVs brutos de dados/brutos/ batem com o manifesto (fontes.csv)
    02  staging            lê, padroniza e limpa os CSVs (regras R-01 a R-30)       -> Parquet
    03  dimensões          monta as 9 dimensões                                      -> Parquet
    04  fatos              monta F_ACIDENTE e F_INFRACAO com as chaves substitutas  -> Parquet
    05  carga              grava tudo no PostgreSQL (banco dw_prf, schema dw)
    06  validação          concilia fonte -> DW e gera documentacao/relatorio_validacao.md
    07  agregados          tabelas resumidas para o Power BI (infrações por trecho, coordenadas)

O passo 00 (perfil dos brutos) é exploratório e fica fora por padrão. Use --com-perfil
para incluí-lo.

Comportamento
    - Cada passo roda como um processo separado, com o mesmo Python deste script.
    - O pipeline para no primeiro passo que falhar (código de saída diferente de 0).
      No passo 06, isso acontece se alguma verificação der FALHA.
    - Antes de começar, se o 05 ou o 06 estiverem no intervalo, a conexão com o
      PostgreSQL é testada. Assim um problema de senha aparece logo, e não depois
      de vários minutos de processamento.
    - Toda a saída é mostrada na tela e gravada em dados/logs/run_etl_AAAAMMDD_HHMMSS.log.
    - Ao final, o resumo (passo, situação e duração) é gravado em
      documentacao/execucao_etl.md.

Reexecução
    Todos os passos recriam as próprias saídas, então rodar de novo produz o mesmo
    resultado a partir dos mesmos brutos.

Uso
    python etl/run_etl.py                       # passos 01 a 07
    python etl/run_etl.py --de 05               # retoma a partir da carga
    python etl/run_etl.py --de 03 --ate 04      # só dimensões e fatos
    python etl/run_etl.py --rapido              # passo 01 sem calcular SHA-256
    python etl/run_etl.py --com-perfil          # inclui o passo 00
    python etl/run_etl.py --listar              # só mostra os passos
    python etl/run_etl.py --banco dw_prf --usuario postgres --host localhost --porta 5432

A senha do PostgreSQL vem de PGPASSWORD ou do pgpass.conf, como no 05 e no 06.
"""

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ETL = Path(__file__).resolve().parent
RAIZ = ETL.parent
LOGS = RAIZ / "dados" / "logs"
RESUMO = RAIZ / "documentacao" / "execucao_etl.md"

PASSOS = [   # (número, nome, script)
    ("00", "perfil dos brutos", "00_perfil.py"),
    ("01", "verificar fontes", "01_verificar_fontes.py"),
    ("02", "staging", "02_staging.py"),
    ("03", "dimensões", "03_dimensoes.py"),
    ("04", "fatos", "04_fatos.py"),
    ("05", "carga no PostgreSQL", "05_carga.py"),
    ("06", "validação", "06_validacao.py"),
    ("07", "agregados (Power BI)", "07_agregados.py"),
]
USAM_BANCO = {"05", "06", "07"}


def duracao(segundos):
    m, s = divmod(int(round(segundos)), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


def testar_conexao(args):
    """Falha cedo se o banco não estiver acessível (o 05 e o 06 dependem dele)."""
    try:
        import psycopg
    except ImportError:
        return ("o pacote psycopg não está instalado. Rode:\n"
                "  .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt")
    try:
        # o banco "postgres" existe sempre: o dw_prf pode ainda não ter sido criado
        with psycopg.connect(host=args.host, port=args.porta, user=args.usuario,
                             dbname="postgres", connect_timeout=10):
            pass
    except psycopg.OperationalError as e:
        return (f"não foi possível conectar em {args.usuario}@{args.host}:{args.porta}.\n{e}\n"
                "Confira se o serviço do PostgreSQL está rodando e se a senha está na variável "
                "PGPASSWORD ou no pgpass.conf.")
    return None


def rodar(numero, nome, script, extras, log):
    """Roda um passo, mostrando e gravando a saída linha a linha. Devolve (código, segundos)."""
    cabecalho = f"\n{'=' * 70}\nPasso {numero} · {nome} · {script} {' '.join(extras)}\n{'=' * 70}"
    print(cabecalho, flush=True)
    log.write(cabecalho + "\n")

    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    t0 = time.time()
    proc = subprocess.Popen([sys.executable, str(ETL / script), *extras], cwd=RAIZ, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    for linha in proc.stdout:
        print(linha, end="", flush=True)
        log.write(linha)
    codigo = proc.wait()
    return codigo, time.time() - t0


def main():
    # a saída dos passos tem caracteres como "→". Num terminal que não seja UTF-8,
    # eles viram "?" em vez de derrubar o pipeline (o log é sempre gravado em UTF-8)
    sys.stdout.reconfigure(errors="replace")

    ap = argparse.ArgumentParser(description="Executa o pipeline do DW (passos 01 a 07)")
    ap.add_argument("--de", default="01", help="primeiro passo (padrão: 01)")
    ap.add_argument("--ate", default="07", help="último passo (padrão: 07)")
    ap.add_argument("--com-perfil", action="store_true", help="inclui o passo 00 (perfil)")
    ap.add_argument("--rapido", action="store_true", help="passo 01 sem calcular SHA-256")
    ap.add_argument("--listar", action="store_true", help="só mostra os passos e sai")
    ap.add_argument("--host", default=os.environ.get("PGHOST", "localhost"))
    ap.add_argument("--porta", default=os.environ.get("PGPORT", "5432"))
    ap.add_argument("--usuario", default=os.environ.get("PGUSER", "postgres"))
    ap.add_argument("--banco", default=os.environ.get("PGDATABASE", "dw_prf"))
    args = ap.parse_args()

    numeros = [p[0] for p in PASSOS]
    de, ate = args.de.zfill(2), args.ate.zfill(2)
    if de not in numeros or ate not in numeros or de > ate:
        sys.exit(f"ERRO: --de e --ate devem estar entre 00 e 07, com --de <= --ate "
                 f"(recebido: {args.de} a {args.ate}).")
    if args.com_perfil and de == "01":
        de = "00"
    selecionados = [p for p in PASSOS if de <= p[0] <= ate]

    print("Passos selecionados:")
    for numero, nome, script in selecionados:
        print(f"  {numero}  {nome:<22} etl/{script}")
    if args.listar:
        return

    conexao = ["--host", args.host, "--porta", args.porta,
               "--usuario", args.usuario, "--banco", args.banco]
    extras = {"01": ["--rapido"] if args.rapido else [], "05": conexao, "06": conexao, "07": conexao}

    if USAM_BANCO & {p[0] for p in selecionados}:
        print(f"\nTestando a conexão com o PostgreSQL ({args.usuario}@{args.host}:{args.porta})...")
        erro = testar_conexao(args)
        if erro:
            sys.exit(f"ERRO: {erro}")
        print("  conexão ok")

    LOGS.mkdir(parents=True, exist_ok=True)
    inicio = datetime.now()
    caminho_log = LOGS / f"run_etl_{inicio:%Y%m%d_%H%M%S}.log"
    resultados = []   # (número, nome, situação, segundos)
    t_total = time.time()

    with open(caminho_log, "w", encoding="utf-8") as log:
        log.write(f"run_etl.py iniciado em {inicio:%Y-%m-%d %H:%M:%S}\n"
                  f"Python: {sys.executable}\nPassos: {de} a {ate}\n")
        for numero, nome, script in selecionados:
            try:
                codigo, seg = rodar(numero, nome, script, extras.get(numero, []), log)
            except KeyboardInterrupt:
                resultados.append((numero, nome, "INTERROMPIDO", 0.0))
                print("\nInterrompido pelo usuário.")
                break
            situacao = "OK" if codigo == 0 else f"FALHA (código {codigo})"
            resultados.append((numero, nome, situacao, seg))
            print(f"\n>>> Passo {numero} · {situacao} · {duracao(seg)}", flush=True)
            if codigo != 0:
                break

        nao_rodados = [p for p in selecionados if p[0] not in {r[0] for r in resultados}]
        for numero, nome, _ in nao_rodados:
            resultados.append((numero, nome, "não executado", 0.0))

        total = time.time() - t_total
        sucesso = all(r[2] == "OK" for r in resultados)
        linhas = [f"| {n} | {nome} | {sit} | {duracao(s) if s else '—'} |"
                  for n, nome, sit, s in resultados]
        resumo = "\n".join([
            f"\n{'=' * 70}",
            f"Pipeline {'concluído com sucesso' if sucesso else 'interrompido'} · total {duracao(total)}",
            *[f"  {n}  {nome:<22} {sit:<22} {duracao(s) if s else '—'}" for n, nome, sit, s in resultados],
            f"Log: {caminho_log.relative_to(RAIZ).as_posix()}",
        ])
        print(resumo)
        log.write(resumo + "\n")

    RESUMO.write_text("\n".join([
        "# Última execução do pipeline",
        "",
        f"Gerado por `etl/run_etl.py` em {inicio:%Y-%m-%d %H:%M}. "
        f"Resultado: **{'sucesso' if sucesso else 'interrompido'}**, em {duracao(total)}.",
        "",
        "| passo | etapa | situação | duração |",
        "|---|---|---|---|",
        *linhas,
        "",
        f"Saída completa: `{caminho_log.relative_to(RAIZ).as_posix()}`.",
        "",
    ]), encoding="utf-8")

    if not sucesso:
        sys.exit(1)


if __name__ == "__main__":
    main()
