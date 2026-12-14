"""
01_verificar_fontes.py - Manifesto e verificação dos arquivos brutos

Objetivo
    Garantir a reprodutibilidade (opção B): os brutos são baixados à mão do
    portal da PRF, e este script confere se estão todos presentes e íntegros
    antes de o ETL rodar.

Arquivos de manifesto (ficam em dados/, vão para o GitHub)
    fontes.csv     1 linha por arquivo compactado baixado (zip/rar):
                   base, ano, arquivo, url, sha256, tamanho_bytes
    extraidos.csv  1 linha por CSV extraído:
                   base, ano, arquivo, tamanho_bytes

Modos de uso
    python etl/01_verificar_fontes.py --gerar
        Cria os dois manifestos a partir dos arquivos que estão hoje na pasta
        (calcula o SHA-256 de cada zip/rar). Se fontes.csv já existir, as URLs
        preenchidas à mão são mantidas. Rodar só quando os brutos mudarem.

    python etl/01_verificar_fontes.py
        Verifica os brutos contra os manifestos. Para cada arquivo listado,
        confere se existe, o tamanho e (nos compactados) o SHA-256. Também
        avisa sobre arquivos que estão na pasta mas não estão no manifesto.
        Termina com código 0 se estiver tudo certo e 1 se houver problema.
        É este modo que o pipeline (run_etl.py) vai chamar no início.

    python etl/01_verificar_fontes.py --rapido
        Igual ao anterior, mas sem calcular o SHA-256 (só presença e tamanho).

O que o script NÃO faz
    Não baixa, extrai, altera nem apaga arquivos brutos. Não acessa a internet.
"""

import argparse
import csv
import hashlib
import re
import sys
import time
from pathlib import Path

# --------------------------------------------------------------------------
# Configuração
# --------------------------------------------------------------------------
RAIZ = Path(__file__).resolve().parents[1]
DADOS = RAIZ / "dados"
BRUTOS = DADOS / "brutos"
MANIFESTO_FONTES = DADOS / "fontes.csv"
MANIFESTO_EXTRAIDOS = DADOS / "extraidos.csv"

# página de onde os arquivos foram baixados (vale para todos se a URL
# específica de cada arquivo não for preenchida à mão no fontes.csv)
PAGINA_PRF = "https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf"

BASES = ("acidentes", "infracoes")
EXT_COMPACTADOS = {".zip", ".rar"}
BLOCO = 16 * 1024 * 1024

CAMPOS_FONTES = ["base", "ano", "arquivo", "url", "sha256", "tamanho_bytes"]
CAMPOS_EXTRAIDOS = ["base", "ano", "arquivo", "tamanho_bytes"]


# --------------------------------------------------------------------------
# Funções auxiliares
# --------------------------------------------------------------------------
def ano_do_caminho(caminho: Path) -> str:
    m = re.search(r"(20\d\d)", str(caminho.relative_to(BRUTOS)))
    return m.group(1) if m else ""


def rel(caminho: Path) -> str:
    """Caminho relativo à pasta do projeto, sempre com '/' (igual no Windows e Linux)."""
    return caminho.relative_to(RAIZ).as_posix()


def sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while bloco := f.read(BLOCO):
            h.update(bloco)
    return h.hexdigest()


def listar_compactados():
    for base in BASES:
        for p in sorted((BRUTOS / base / "zips").glob("*")):
            if p.is_file() and p.suffix.lower() in EXT_COMPACTADOS:
                yield base, p


def listar_extraidos():
    for base in BASES:
        for p in sorted((BRUTOS / base / "extraidos").rglob("*.csv")):
            yield base, p


def ler_manifesto(caminho: Path):
    with open(caminho, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def gravar_manifesto(caminho: Path, campos, linhas):
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    print(f"  gravado: {rel(caminho)} ({len(linhas)} linhas)")


# --------------------------------------------------------------------------
# Modo --gerar
# --------------------------------------------------------------------------
def gerar():
    urls_antigas = {}
    if MANIFESTO_FONTES.exists():
        urls_antigas = {l["arquivo"]: l["url"] for l in ler_manifesto(MANIFESTO_FONTES)}
        print(f"  {rel(MANIFESTO_FONTES)} já existe: URLs preenchidas serão mantidas")

    print("Calculando SHA-256 dos arquivos compactados...")
    fontes = []
    for base, p in listar_compactados():
        t0 = time.time()
        fontes.append({
            "base": base, "ano": ano_do_caminho(p), "arquivo": rel(p),
            "url": urls_antigas.get(rel(p)) or PAGINA_PRF,
            "sha256": sha256(p), "tamanho_bytes": p.stat().st_size,
        })
        print(f"    {rel(p)}  ({time.time() - t0:.1f}s)")

    extraidos = [{"base": base, "ano": ano_do_caminho(p), "arquivo": rel(p),
                  "tamanho_bytes": p.stat().st_size}
                 for base, p in listar_extraidos()]

    gravar_manifesto(MANIFESTO_FONTES, CAMPOS_FONTES, fontes)
    gravar_manifesto(MANIFESTO_EXTRAIDOS, CAMPOS_EXTRAIDOS, extraidos)
    return 0


# --------------------------------------------------------------------------
# Modo verificação (padrão)
# --------------------------------------------------------------------------
def verificar(rapido: bool):
    for m in (MANIFESTO_FONTES, MANIFESTO_EXTRAIDOS):
        if not m.exists():
            print(f"ERRO: manifesto {rel(m)} não encontrado. Rode com --gerar primeiro.")
            return 1

    problemas, avisos = [], []

    def conferir(linhas, com_hash):
        for l in linhas:
            p = RAIZ / l["arquivo"]
            if not p.exists():
                problemas.append(f"FALTANDO       {l['arquivo']}")
                continue
            if p.stat().st_size != int(l["tamanho_bytes"]):
                problemas.append(f"TAMANHO        {l['arquivo']} "
                                 f"(esperado {l['tamanho_bytes']}, atual {p.stat().st_size})")
                continue
            if com_hash and not rapido and sha256(p) != l["sha256"]:
                problemas.append(f"HASH DIFERENTE {l['arquivo']}")

    fontes = ler_manifesto(MANIFESTO_FONTES)
    extraidos = ler_manifesto(MANIFESTO_EXTRAIDOS)

    print(f"Conferindo {len(fontes)} arquivos compactados"
          + (" (sem SHA-256)..." if rapido else " (com SHA-256, pode levar alguns minutos)..."))
    conferir(fontes, com_hash=True)
    print(f"Conferindo {len(extraidos)} CSVs extraídos (presença e tamanho)...")
    conferir(extraidos, com_hash=False)

    # arquivos presentes na pasta mas fora do manifesto (não bloqueiam, só avisam)
    no_manifesto = {l["arquivo"] for l in fontes} | {l["arquivo"] for l in extraidos}
    for _, p in list(listar_compactados()) + list(listar_extraidos()):
        if rel(p) not in no_manifesto:
            avisos.append(f"FORA DO MANIFESTO {rel(p)}")

    # resumo por base/ano: quantos CSVs extraídos existem
    contagem = {}
    for l in extraidos:
        contagem[(l["base"], l["ano"])] = contagem.get((l["base"], l["ano"]), 0) + 1
    print("\nCSVs extraídos por base/ano (manifesto):")
    for (base, ano), n in sorted(contagem.items()):
        print(f"  {base:10} {ano}  {n:2d} arquivo(s)")

    for a in avisos:
        print(f"  aviso: {a}")
    if problemas:
        print(f"\n{len(problemas)} PROBLEMA(S) ENCONTRADO(S):")
        for pr in problemas:
            print(f"  {pr}")
        print("\nO ETL não deve rodar até os brutos serem corrigidos (veja dados/fontes.csv).")
        return 1
    print("\nOK: todos os arquivos brutos conferem com o manifesto.")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Manifesto e verificação dos arquivos brutos")
    ap.add_argument("--gerar", action="store_true", help="cria/atualiza os manifestos")
    ap.add_argument("--rapido", action="store_true", help="verifica sem calcular SHA-256")
    args = ap.parse_args()
    inicio = time.time()
    codigo = gerar() if args.gerar else verificar(args.rapido)
    print(f"Concluído em {time.time() - inicio:.0f}s")
    sys.exit(codigo)


if __name__ == "__main__":
    main()
