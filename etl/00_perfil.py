"""
00_perfil.py - Perfil dos dados brutos (SOMENTE LEITURA)

Objetivo
    Antes de escrever o ETL, descobrir como os arquivos brutos realmente são:
    quais layouts existem, quais colunas cada layout tem, encoding, separador,
    nulos, valores distintos e formatos de campos-chave (BR, km, data, hora, qtd).

O que o script faz
    1. Lista todos os CSV em dados/brutos/acidentes/extraidos e
       dados/brutos/infracoes/extraidos/<ano>/.
    2. Para cada arquivo, varre o conteúdo inteiro para detectar o encoding
       (utf-8, latin-1 ou cp1252) e lê o começo (8 MB) para separador e
       cabeçalho. Arquivos com o mesmo cabeçalho formam um "layout".
       Arquivos cp1252 são copiados para UTF-8 numa pasta temporária (o DuckDB
       não lê cp1252 sem extensão); a cópia é apagada ao fim de cada grupo.
    3. Para cada grupo (base + layout + encoding + separador), usa o DuckDB
       para varrer os arquivos e calcular:
         - resumo por coluna (linhas, % nulos, distintos aprox., mín., máx.)
         - valores mais frequentes das colunas categóricas
         - padrões de formato das colunas de data/hora/BR/km/qtd
           (ex.: "434,4" vira o padrão "N,N"; "040" vira "N")
         - linhas por arquivo e linhas rejeitadas (mal formadas)
    4. Grava tudo em documentacao/perfil/ (CSV + um layouts.md legível).

O que o script NÃO faz
    Não altera, move ou apaga nenhum arquivo bruto. Não acessa a internet.
    Não grava nada no banco de dados.

Uso
    python etl/00_perfil.py               # todos os arquivos (pode levar vários minutos)
    python etl/00_perfil.py --amostra 1   # só 1 arquivo por base/ano (teste rápido)
"""

import argparse
import codecs
import csv
import re
import tempfile
import time
import unicodedata
from pathlib import Path

import duckdb

# --------------------------------------------------------------------------
# Configuração
# --------------------------------------------------------------------------
RAIZ = Path(__file__).resolve().parents[1]          # pasta do projeto
BRUTOS = RAIZ / "dados" / "brutos"
SAIDA = RAIZ / "documentacao" / "perfil"

AMOSTRA_BYTES = 8 * 1024 * 1024   # quanto ler de cada arquivo para detectar separador/cabeçalho
BLOCO_BYTES = 16 * 1024 * 1024    # tamanho do bloco ao varrer/converter o arquivo inteiro
BYTES_C1 = re.compile(rb"[\x80-\x9f]")               # só existem como caractere no cp1252
INDEFINIDOS_CP1252 = (b"\x81", b"\x8d", b"\x8f", b"\x90", b"\x9d")
LIMITE_CATEGORICA = 150           # colunas com até N valores distintos têm os valores listados
TOP_VALORES = 60                  # quantos valores mais frequentes guardar por coluna

# colunas cujo FORMATO interessa (data, hora, BR, km, coordenadas, quantidade)
COLS_FORMATO = re.compile(r"(^|_)(km|br|hora|horario|data|dat|latitude|longitude|qtd)(_|$)")


# --------------------------------------------------------------------------
# Funções auxiliares
# --------------------------------------------------------------------------
def normalizar_nome(nome: str) -> str:
    """'Número do Auto' -> 'numero_do_auto'. Usado para comparar cabeçalhos entre anos."""
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()


def detectar_encoding(caminho: Path) -> str:
    """Varre o arquivo INTEIRO e decide entre 'utf-8', 'latin-1' e 'cp1252'.

    - utf-8:   o arquivo todo decodifica como UTF-8.
    - cp1252:  não é UTF-8 e tem bytes 0x80-0x9F. No Windows-1252 eles são
               caracteres (ex.: 0x95 = '•'); no latin-1 são controles, e o
               DuckDB recusa o arquivo ao ler como latin-1.
    - latin-1: não é UTF-8 e não tem nenhum byte 0x80-0x9F.
    """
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
                break                                  # já sabemos a resposta
    if eh_utf8:
        try:
            decodificador.decode(b"", final=True)
            return "utf-8"
        except UnicodeDecodeError:
            pass
    return "cp1252" if tem_c1 else "latin-1"


def converter_para_utf8(origem: Path, destino: Path) -> int:
    """Copia um arquivo cp1252 para UTF-8. Devolve quantos bytes não definidos no
    cp1252 (0x81, 0x8D, 0x8F, 0x90, 0x9D) foram trocados por '�'."""
    trocados = 0
    with open(origem, "rb") as fin, open(destino, "w", encoding="utf-8", newline="") as fout:
        while bloco := fin.read(BLOCO_BYTES):
            trocados += sum(bloco.count(b) for b in INDEFINIDOS_CP1252)
            fout.write(bloco.decode("cp1252", errors="replace"))
    return trocados


def detectar_formato(caminho: Path):
    """Devolve (encoding, separador, lista de colunas originais)."""
    encoding = detectar_encoding(caminho)
    with open(caminho, "rb") as f:
        amostra = f.read(AMOSTRA_BYTES)
    if amostra.startswith(b"\xef\xbb\xbf"):          # BOM do UTF-8
        amostra = amostra[3:]
    corte = amostra.rfind(b"\n")                      # não cortar um caractere ao meio
    if corte > 0:
        amostra = amostra[:corte]
    texto = amostra.decode(encoding, errors="replace")
    cabecalho = texto.split("\n", 1)[0].rstrip("\r")
    separador = ";" if cabecalho.count(";") > cabecalho.count(",") else ","
    colunas = next(csv.reader([cabecalho], delimiter=separador))
    return encoding, separador, colunas


def nomes_unicos(colunas):
    """Normaliza os nomes e evita duplicados (coluna, coluna_2, ...)."""
    vistos, saida = {}, []
    for c in colunas:
        n = normalizar_nome(c) or "sem_nome"
        vistos[n] = vistos.get(n, 0) + 1
        saida.append(n if vistos[n] == 1 else f"{n}_{vistos[n]}")
    return saida


def listar_arquivos(amostra):
    """Devolve [(base, ano, caminho)]. Com --amostra N, pega só N arquivos por base/ano."""
    candidatos = [("acidentes", p) for p in sorted((BRUTOS / "acidentes" / "extraidos").glob("*.csv"))]
    candidatos += [("infracoes", p) for p in sorted((BRUTOS / "infracoes" / "extraidos").rglob("*.csv"))]
    saida, contagem = [], {}
    for base, p in candidatos:
        m = re.search(r"(20\d\d)", str(p.relative_to(BRUTOS)))
        ano = int(m.group(1)) if m else 0
        chave = (base, ano)
        contagem[chave] = contagem.get(chave, 0) + 1
        if amostra and contagem[chave] > amostra:
            continue
        saida.append((base, ano, p))
    return saida


def sql_str(texto: str) -> str:
    return "'" + texto.replace("'", "''") + "'"


def fonte(arquivos, encoding, separador, nomes, extra=""):
    """Monta a chamada read_csv do DuckDB: tudo como texto, nomes padronizados."""
    lista = ", ".join(sql_str(str(a).replace("\\", "/")) for a in arquivos)
    cols = ", ".join(sql_str(n) for n in nomes)
    return (f"read_csv([{lista}], delim={sql_str(separador)}, header=true, "
            f"encoding={sql_str(encoding)}, names=[{cols}], all_varchar=true, "
            f"quote='\"', null_padding=true, ignore_errors=true{extra})")


def lista_cols(nomes):
    return ", ".join(f'"{n}"' for n in nomes)


def gravar_csv(nome, cabecalho, linhas):
    caminho = SAIDA / nome
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig: abre certo no Excel
        w = csv.writer(f, delimiter=";")
        w.writerow(cabecalho)
        w.writerows(linhas)
    print(f"  gravado: {caminho.relative_to(RAIZ)}")


def varrer_grupo(con, i, base, layout, anos, nomes, arquivos, origem, encoding, separador,
                 resumo, frequentes, formatos, contagens, rejeitadas):
    """Calcula resumo, valores frequentes, formatos e contagens de um grupo de arquivos."""
    src = fonte(arquivos, encoding, separador, nomes)

    # 2a. resumo por coluna
    res = con.execute(f"SUMMARIZE SELECT * FROM {src}")
    cols = [d[0] for d in res.description]
    aprox = {}
    for r in res.fetchall():
        d = dict(zip(cols, r))
        aprox[d["column_name"]] = d["approx_unique"] or 0
        resumo.append([base, layout, anos, d["column_name"], d["count"], d["null_percentage"],
                       d["approx_unique"], d["min"], d["max"]])

    # 2b. valores mais frequentes das colunas categóricas (poucos distintos)
    categoricas = [n for n in nomes if 0 < aprox.get(n, 0) <= LIMITE_CATEGORICA]
    if categoricas:
        q = f"""
            SELECT coluna, valor, count(*) AS qtd
            FROM (UNPIVOT (SELECT {lista_cols(categoricas)} FROM {src})
                  ON COLUMNS(*) INTO NAME coluna VALUE valor)
            GROUP BY coluna, valor
            QUALIFY row_number() OVER (PARTITION BY coluna ORDER BY qtd DESC) <= {TOP_VALORES}
            ORDER BY coluna, qtd DESC"""
        for coluna, valor, qtd in con.execute(q).fetchall():
            frequentes.append([base, layout, anos, coluna, valor, qtd])

    # 2c. padrões de formato (dígitos viram N): revela vírgula x ponto, zeros à esquerda etc.
    cols_formato = [n for n in nomes if COLS_FORMATO.search(n)]
    if cols_formato:
        q = f"""
            SELECT coluna,
                   CASE WHEN valor = '' THEN '<vazio>'
                        ELSE regexp_replace(valor, '[0-9]+', 'N', 'g') END AS padrao,
                   count(*) AS qtd, any_value(valor) AS exemplo
            FROM (UNPIVOT (SELECT {lista_cols(cols_formato)} FROM {src})
                  ON COLUMNS(*) INTO NAME coluna VALUE valor)
            GROUP BY coluna, padrao
            QUALIFY row_number() OVER (PARTITION BY coluna ORDER BY qtd DESC) <= 30
            ORDER BY coluna, qtd DESC"""
        for coluna, padrao, qtd, exemplo in con.execute(q).fetchall():
            formatos.append([base, layout, anos, coluna, padrao, qtd, exemplo])

    # 2d. linhas por arquivo + linhas rejeitadas (mal formadas)
    rej_e, rej_s = f"rej_erros_{i}", f"rej_scans_{i}"
    src_rej = fonte(arquivos, encoding, separador, nomes,
                    extra=f", filename=true, store_rejects=true, "
                          f"rejects_table='{rej_e}', rejects_scan='{rej_s}'")
    for arq, n in con.execute(f"SELECT filename, count(*) FROM {src_rej} GROUP BY 1").fetchall():
        real = Path(arq).resolve()
        contagens[origem.get(real, real)] = n
    try:
        q = f"""SELECT s.file_path, e.error_type, count(*), any_value(e.error_message)
                FROM {rej_e} e JOIN {rej_s} s USING (scan_id, file_id) GROUP BY ALL"""
        for arq, tipo, n, msg in con.execute(q).fetchall():
            real = Path(arq).resolve()
            rejeitadas.append([base, layout, str(origem.get(real, real)), tipo, n, (msg or "")[:300]])
    except duckdb.Error as e:
        print(f"    aviso: não foi possível ler as linhas rejeitadas ({e})")


# --------------------------------------------------------------------------
# Programa principal
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Perfil dos dados brutos (somente leitura)")
    ap.add_argument("--amostra", type=int, default=0,
                    help="quantos arquivos por base/ano analisar (0 = todos)")
    args = ap.parse_args()

    SAIDA.mkdir(parents=True, exist_ok=True)
    inicio = time.time()

    # ---- Etapa 1: detectar formato de cada arquivo e agrupar por layout ----
    print("[1/2] Detectando formato dos arquivos...")
    arquivos = listar_arquivos(args.amostra)
    layouts = {}       # (base, assinatura das colunas) -> id do layout
    grupos = {}        # (base, layout, encoding, separador) -> dados do grupo
    linhas_arquivos = []
    for base, ano, p in arquivos:
        encoding, separador, colunas = detectar_formato(p)
        nomes = nomes_unicos(colunas)
        assinatura = (base, tuple(nomes))
        if assinatura not in layouts:
            n = sum(1 for b, _ in layouts if b == base) + 1
            layouts[assinatura] = f"{base}_L{n}"
        layout = layouts[assinatura]
        chave = (base, layout, encoding, separador)
        g = grupos.setdefault(chave, {"arquivos": [], "anos": set(), "nomes": nomes, "originais": colunas})
        g["arquivos"].append(p)
        g["anos"].add(ano)
        linhas_arquivos.append([base, ano, str(p.relative_to(RAIZ)), layout, encoding,
                                separador, len(colunas), round(p.stat().st_size / 1024 ** 2, 1)])
    print(f"  {len(arquivos)} arquivos, {len(layouts)} layouts, {len(grupos)} grupos de leitura")

    # ---- Etapa 2: varrer cada grupo com o DuckDB ----
    print("[2/2] Varrendo os arquivos com o DuckDB...")
    con = duckdb.connect()   # banco em memória; nada é gravado em disco
    resumo, frequentes, formatos, contagens, rejeitadas = [], [], [], {}, []

    for i, ((base, layout, encoding, separador), g) in enumerate(sorted(grupos.items()), 1):
        t0 = time.time()
        anos = f"{min(g['anos'])}-{max(g['anos'])}"
        print(f"  ({i}/{len(grupos)}) {layout} [{encoding}, '{separador}'] anos {anos}, "
              f"{len(g['arquivos'])} arquivo(s)...")
        nomes = g["nomes"]
        with tempfile.TemporaryDirectory(prefix="perfil_utf8_") as tmp:
            # cp1252 -> cópia UTF-8 temporária; 'origem' leva o caminho lido de volta ao bruto
            if encoding == "cp1252":
                lidos, origem = [], {}
                for j, arq in enumerate(g["arquivos"]):
                    destino = Path(tmp) / f"{j:03d}_{arq.name}"
                    trocados = converter_para_utf8(arq, destino)
                    print(f"    convertido cp1252 -> utf-8: {arq.relative_to(RAIZ)}"
                          + (f" ({trocados} byte(s) indefinido(s) trocado(s) por '�')" if trocados else ""))
                    lidos.append(destino)
                    origem[destino.resolve()] = arq.resolve()
                enc_leitura = "utf-8"
            else:
                lidos, origem, enc_leitura = g["arquivos"], {}, encoding
            varrer_grupo(con, i, base, layout, anos, nomes, lidos, origem, enc_leitura, separador,
                         resumo, frequentes, formatos, contagens, rejeitadas)
        print(f"    ok em {time.time() - t0:.0f}s")

    # ---- Gravação dos resultados ----
    print("Gravando resultados...")
    for la in linhas_arquivos:
        la.append(contagens.get((RAIZ / la[2]).resolve(), ""))
    gravar_csv("arquivos.csv", ["base", "ano", "arquivo", "layout", "encoding", "separador",
                                "n_colunas", "tamanho_mb", "linhas"], linhas_arquivos)
    gravar_csv("resumo_colunas.csv", ["base", "layout", "anos", "coluna", "linhas", "pct_nulos",
                                      "distintos_aprox", "minimo", "maximo"], resumo)
    gravar_csv("valores_frequentes.csv", ["base", "layout", "anos", "coluna", "valor", "qtd"], frequentes)
    gravar_csv("padroes_formato.csv", ["base", "layout", "anos", "coluna", "padrao", "qtd", "exemplo"], formatos)
    gravar_csv("linhas_rejeitadas.csv", ["base", "layout", "arquivo", "tipo_erro", "qtd", "mensagem"], rejeitadas)

    # layouts.md: quais colunas existem em cada layout (matriz de presença)
    md = ["# Layouts dos arquivos brutos", "",
          f"Gerado por `etl/00_perfil.py` em {time.strftime('%Y-%m-%d %H:%M')}.", ""]
    for base in ("acidentes", "infracoes"):
        ids = [(lid, sig) for sig, lid in layouts.items() if sig[0] == base]
        if not ids:
            continue
        md += [f"## {base}", ""]
        for lid, _ in ids:
            anos = sorted({a for (b, l, _, _), g in grupos.items() if l == lid for a in g["anos"]})
            encs = sorted({f"{e} '{s}'" for (b, l, e, s) in grupos if l == lid})
            md.append(f"- **{lid}**: anos {', '.join(map(str, anos))} · {'; '.join(encs)}")
        todas = []
        for _, sig in ids:
            for n in sig[1]:
                if n not in todas:
                    todas.append(n)
        md += ["", "| coluna | " + " | ".join(l for l, _ in ids) + " |",
               "|---|" + "---|" * len(ids)]
        for n in todas:
            md.append(f"| {n} | " + " | ".join("✓" if n in sig[1] else "" for _, sig in ids) + " |")
        md.append("")
    (SAIDA / "layouts.md").write_text("\n".join(md), encoding="utf-8")
    print(f"  gravado: {(SAIDA / 'layouts.md').relative_to(RAIZ)}")

    total = sum(v for v in contagens.values())
    print(f"\nConcluído em {time.time() - inicio:.0f}s · {total:,} linhas lidas · "
          f"{sum(r[4] for r in rejeitadas):,} linhas rejeitadas".replace(",", "."))


if __name__ == "__main__":
    main()
