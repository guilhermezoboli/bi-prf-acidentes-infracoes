"""
comum.py - Funções compartilhadas pelos scripts do ETL

Detecção de encoding/separador/cabeçalho, conversão cp1252 -> UTF-8 e
normalização de nomes de colunas. Usado por 02_staging.py e pelos próximos
passos, para que todos leiam os brutos exatamente do mesmo jeito.
(00_perfil.py tem uma cópia destas funções porque foi escrito antes.)
"""

import codecs
import csv
import hashlib
import re
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DADOS = RAIZ / "dados"
BRUTOS = DADOS / "brutos"
INTERMEDIARIOS = DADOS / "intermediarios"
REJEITADOS = DADOS / "rejeitados"

AMOSTRA_BYTES = 8 * 1024 * 1024    # início do arquivo usado para separador/cabeçalho
BLOCO_BYTES = 16 * 1024 * 1024     # bloco ao varrer/converter o arquivo inteiro
BYTES_C1 = re.compile(rb"[\x80-\x9f]")
INDEFINIDOS_CP1252 = (b"\x81", b"\x8d", b"\x8f", b"\x90", b"\x9d")


def rel(caminho: Path) -> str:
    """Caminho relativo à pasta do projeto, sempre com '/'."""
    return Path(caminho).resolve().relative_to(RAIZ).as_posix()


def sql_str(texto) -> str:
    return "'" + str(texto).replace("'", "''") + "'"


def normalizar_nome(nome: str) -> str:
    """'Número do Auto' -> 'numero_do_auto'."""
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()


def nomes_unicos(colunas):
    """Normaliza os nomes e evita duplicados (coluna, coluna_2, ...)."""
    vistos, saida = {}, []
    for c in colunas:
        n = normalizar_nome(c) or "sem_nome"
        vistos[n] = vistos.get(n, 0) + 1
        saida.append(n if vistos[n] == 1 else f"{n}_{vistos[n]}")
    return saida


def id_layout(nomes) -> str:
    """Identificador estável de um layout: nº de colunas + hash curto dos nomes."""
    h = hashlib.md5("|".join(nomes).encode()).hexdigest()[:6]
    return f"{len(nomes)}c_{h}"


def detectar_encoding(caminho: Path) -> str:
    """Regra R-01: varre o arquivo inteiro e devolve 'utf-8', 'cp1252' ou 'latin-1'."""
    decodificador = codecs.getincrementaldecoder("utf-8")()
    eh_utf8, tem_c1 = True, False
    with open(caminho, "rb") as f:
        while bloco := f.read(BLOCO_BYTES):
            if eh_utf8:
                try:
                    decodificador.decode(bloco)
                except UnicodeDecodeError:
                    eh_utf8 = False
            if not tem_c1 and BYTES_C1.search(bloco):
                tem_c1 = True
            if not eh_utf8 and tem_c1:
                break
    if eh_utf8:
        try:
            decodificador.decode(b"", final=True)
            return "utf-8"
        except UnicodeDecodeError:
            pass
    return "cp1252" if tem_c1 else "latin-1"


def converter_para_utf8(origem: Path, destino: Path) -> int:
    """Regra R-02: copia um arquivo cp1252 para UTF-8 (o bruto não é tocado).
    Devolve quantos bytes indefinidos no cp1252 viraram '�'."""
    trocados = 0
    with open(origem, "rb") as fin, open(destino, "w", encoding="utf-8", newline="") as fout:
        while bloco := fin.read(BLOCO_BYTES):
            trocados += sum(bloco.count(b) for b in INDEFINIDOS_CP1252)
            fout.write(bloco.decode("cp1252", errors="replace"))
    return trocados


def detectar_formato(caminho: Path):
    """Devolve (encoding, separador, colunas originais do cabeçalho)."""
    encoding = detectar_encoding(caminho)
    with open(caminho, "rb") as f:
        amostra = f.read(AMOSTRA_BYTES)
    if amostra.startswith(b"\xef\xbb\xbf"):
        amostra = amostra[3:]
    corte = amostra.rfind(b"\n")
    if corte > 0:
        amostra = amostra[:corte]
    cabecalho = amostra.decode(encoding, errors="replace").split("\n", 1)[0].rstrip("\r")
    separador = ";" if cabecalho.count(";") > cabecalho.count(",") else ","
    colunas = next(csv.reader([cabecalho], delimiter=separador))
    return encoding, separador, colunas


MAPEAMENTOS = Path(__file__).resolve().parent / "mapeamentos"
DW = INTERMEDIARIOS / "dw"          # Parquets das dimensões e fatos, prontos para a carga


def macros_dw() -> str:
    """Macros SQL usadas igualmente por 03_dimensoes.py e 04_fatos.py.
    Dimensão e fato calculam a chave natural com as MESMAS expressões, por isso
    o lookup da chave substituta casa sempre."""
    grupos = {}
    with open(MAPEAMENTOS / "grupos.csv", encoding="utf-8", newline="") as f:
        for l in csv.DictReader(f, delimiter=";"):
            grupos.setdefault(l["dimensao"], []).append((int(l["ordem"]), l["padrao"], l["grupo"]))
    sql = ["""
-- chave de comparação: minúsculas e sem acento ('Céu claro' = 'Ceu claro')
CREATE OR REPLACE TEMP MACRO chave(x) AS lower(strip_accents(trim(x)));

-- R-12: início do trecho de 10 km
CREATE OR REPLACE TEMP MACRO trecho_ini(km) AS CAST(floor(km / 10) * 10 AS INTEGER);

-- D_CONDICAO: traçado simplificado (o traçado 2017+ combina valores, ex. 'Reta;declive')
CREATE OR REPLACE TEMP MACRO tracado_simplificado(x) AS
    CASE WHEN x IS NULL THEN NULL
         WHEN chave(x) LIKE '%curva%' THEN 'Curva'
         WHEN chave(x) LIKE '%reta%'  THEN 'Reta'
         ELSE 'Outros' END;

-- membros 'Não informado' dentro da dimensão junk
CREATE OR REPLACE TEMP MACRO ni(x) AS coalesce(x, 'Não informado');
"""]
    # R-15 e de-para manual: um macro grupo_<dimensao>(texto) por dimensão do grupos.csv
    for dim, regras in grupos.items():
        casos = "\n         ".join(
            f"WHEN regexp_matches(chave(x), {sql_str(p)}) THEN {sql_str(g)}"
            for _, p, g in sorted(regras))
        sql.append(f"CREATE OR REPLACE TEMP MACRO grupo_{dim}(x) AS\n"
                   f"    CASE WHEN x IS NULL THEN NULL\n         {casos} END;")
    return "\n".join(sql)


def ano_do_caminho(caminho: Path) -> int:
    m = re.search(r"(20\d\d)", rel(caminho))
    return int(m.group(1)) if m else 0


def listar_csvs(base: str):
    """[(ano, caminho)] dos CSVs extraídos de uma base, em ordem."""
    pasta = BRUTOS / base / "extraidos"
    return [(ano_do_caminho(p), p) for p in sorted(pasta.rglob("*.csv"))]
