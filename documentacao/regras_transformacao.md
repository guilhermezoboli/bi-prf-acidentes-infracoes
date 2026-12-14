# Regras de transformação do ETL

Especificação das regras de limpeza e padronização aplicadas pelo ETL. Cada regra
tem um identificador (`R-xx`), o problema encontrado nos dados brutos, a regra
adotada e um exemplo antes → depois.

- **Fonte das evidências:** perfil completo gerado por `etl/00_perfil.py` em
  2026-11-23 (144 arquivos, 70.387.577 linhas lidas, 1 linha rejeitada). Os
  números citados vêm de `documentacao/perfil/`.
- **Modelo de destino:** `documentacao/modelo_estrela_v2.png`, com 2 fatos
  (F_ACIDENTE, F_INFRACAO) e 9 dimensões.
- **Situação:** todas as regras estão decididas. Veja a seção "Decisões
  tomadas" no fim do documento.

---

## 1. Visão geral das fontes

### 1.1 Acidentes (datatran): 11 arquivos, 1 por ano

| Layout | Anos | Encoding | Sep. | Diferenças |
|---|---|---|---|---|
| acidentes_L1 | 2015 | latin-1 | `;` | coluna `ano` a mais; km com **ponto** |
| acidentes_L2 | 2016 | latin-1 | `;` | data **`DD/MM/AA`**; km com vírgula |
| acidentes_L3 | 2017–2025 | latin-1 | `;` | + latitude, longitude, regional, delegacia, uop; **novo vocabulário** de causa e tipo |

### 1.2 Infrações: 133 arquivos, mensais

| Layout | Período | Encoding | Sep. | Diferenças |
|---|---|---|---|---|
| infracoes_L1 | 2015–2016 | utf-8 | `,` | nomes antigos (`dat_infracao`…); **sem código da infração**; hora `HH:MM:SS` |
| infracoes_L2 | 2017–2018 | latin-1 | `,` | + `cod_infracao`; texto `NA` usado como nulo |
| infracoes_L3 | 2019 | utf-8 | `;` | nomes novos; hora só inteira (0–23); BR com zero à esquerda |
| infracoes_L4 | jan/2020 | latin-1 | `;` | + `qtd_infracoes` |
| infracoes_L5 | fev/2020–2021 | latin-1 | `;` | **sem `uf_placa`** |
| infracoes_L6 | 2022–2025 | latin-1 / **cp1252** | `;` | + tipo e modelo do veículo |

### 1.3 Problemas da própria fonte (documentar, não corrigir)

| Id | Problema | Tratamento |
|---|---|---|
| F-01 | **Junho de 2024 não existe** nas infrações. O zip oficial não tem esse arquivo, e os dados vão de 31/05/2024 a 01/07/2024. | Limitação registrada no README e na apresentação. Os indicadores mensais de 2024 devem sinalizar o mês vazio. |
| F-02 | Dezembro de 2024 vem dividido em `12a` (dias 1–15) e `12b` (dias 16–31). | Os dois arquivos são lidos. Foi verificado que não há auto repetido entre eles. |
| F-03 | 1 linha de `infraçoes2024_12b.csv` tem aspas sem fechamento. | A linha vai para `dados/rejeitados/`, com o motivo. |
| F-04 | **Espécie do veículo ausente em 24,55% das infrações** (17,07 milhões de linhas), quase todas de **radar em 2015–2021**. Ver o detalhamento abaixo. | Não há como recuperar o dado. As linhas vão para `sk_veiculo = -1` ("Não informado") e a limitação fica registrada no README e na apresentação. |

**F-04 em detalhe: espécie do veículo ausente**

*Investigação feita em 2026-11-26 para descartar um erro do ETL:*

1. **O ETL lê a coluna certa em todos os layouts:** `especie` (L1–L2) e
   `descricao_especie_veiculo` (L3–L6).
2. **A D_VEICULO não perde valores.** Ela é montada com todos os valores
   distintos do staging, então só uma espécie nula cai em `-1`.
3. **Os nulos do staging são exatamente os vazios dos brutos.** A fonte marca
   a falta do dado de formas diferentes, e a R-05 converte todas em NULL:

   | período | marca de "vazio" na fonte | linhas sem espécie |
   |---|---|---|
   | 2015–2016 | campo em branco | 2.279.976 |
   | 2017–2018 | campo em branco | 6.702.368 |
   | 2019 | `-1` | 3.027.027 |
   | 2020–2021 | `'-1` e `NA` | 4.590.942 |
   | 2022–2025 | `Não informado`, `'-1`, `Não encontrado`, `NA` | 472.854 |

4. **Até 2021, os vazios são 100% autuações sem abordagem (`S`, radar).**
   Nenhuma autuação com abordagem fica sem espécie nesses anos:

   | ano | % das linhas sem espécie | % dos radares sem espécie | % das abordagens sem espécie |
   |---|---|---|---|
   | 2015 | 19,88 | 26,2 | 0,00 |
   | 2016 | 21,57 | 27,4 | 0,00 |
   | 2017 | 31,36 | 40,9 | 0,00 |
   | 2018 | 65,44 | 80,0 | 0,00 |
   | 2019 | 52,72 | 73,4 | 0,00 |
   | 2020 | 46,11 | 64,7 | 0,00 |
   | 2021 | 42,00 | 59,9 | 0,00 |
   | 2022 | 5,08 | 3,9 | 6,35 |
   | 2023 | 1,35 | 0,8 | 2,59 |
   | 2024 | 0,58 | 0,6 | 0,56 |
   | 2025 | 1,30 | 1,6 | 0,00 |

5. **Na amostra de abr/2018, a marca também falta em 93% das linhas sem
   espécie** (345.036 de 371.850). O veículo como um todo não foi
   identificado, não só a espécie.

*Interpretação:* no radar só a placa é capturada, e o tipo do veículo depende
do cruzamento com o cadastro, que não aparece na publicação. Na abordagem, o
agente vê o veículo.

*Conclusão:* é uma **limitação da fonte, não um erro do ETL**.

*Implicações para a análise:*
- Não comparar "infrações por espécie de veículo" entre anos de 2015 a 2021
  sem mostrar "Não informado" como categoria. A queda de 2018 é falta de dado.
- Uma análise por veículo restrita às **autuações com abordagem**
  (`flag_com_abordagem = 1`) fica praticamente completa em todos os anos.
- Local, data, hora, tipo de infração e radar × abordagem **não são
  afetados**, e a pergunta central não depende do veículo.

---

## 2. Leitura e encoding

**R-01. Detecção de encoding pelo arquivo inteiro**
- *Problema:* o encoding muda entre anos e até entre meses do mesmo ano. O
  arquivo de jan/2025 tem um byte `0x95` ("•", Windows-1252) que o DuckDB
  recusa ao ler como latin-1.
- *Regra:* o arquivo inteiro é varrido. Se for UTF-8 válido, é `utf-8`. Se não
  for e tiver bytes `0x80–0x9F`, é `cp1252`. Nos outros casos, é `latin-1`.
- *Exemplo:* `infraçoes2025_01.csv` é detectado como `cp1252`.

**R-02. Conversão cp1252 → UTF-8**
- *Regra:* arquivos `cp1252` são copiados para UTF-8 numa pasta temporária
  antes da leitura pelo DuckDB. O arquivo bruto **nunca é alterado**.
- *Exemplo:* `LOGAN PRIVILEGE 1<0x95>6` → `LOGAN PRIVILEGE 1•6`.

**R-03. Tudo lido como texto**
- *Regra:* todas as colunas são lidas como `VARCHAR`, e os tipos são
  convertidos depois com regras explícitas. Assim uma conversão errada não
  derruba a carga em silêncio.

**R-04. Unificação dos nomes de colunas**
- *Regra:* os nomes são normalizados (sem acento, minúsculas, `_`) e depois
  mapeados para um nome canônico por layout.

| Canônico | L1/L2 (2015–18) | L3–L6 (2019+) |
|---|---|---|
| `num_auto` | — | `numero_do_auto` |
| `data` | `dat_infracao` | `data_da_infracao_dd_mm_aaaa` |
| `hora` | `hora` | `hora_infracao` |
| `uf` | `uf_infracao` | `uf_infracao` |
| `br` | `num_br_infracao` | `br_infracao` |
| `km` | `num_km_infracao` | `km_infracao` |
| `municipio` | `nom_municipio` | `municipio` |
| `cod_infracao` | `cod_infracao` (só L2) | `codigo_da_infracao` |
| `desc_infracao` | `descricao_abreviada` | `descricao_abreviada_infracao` |
| `enquadramento` | `enquadramento` | `enquadramento_da_infracao` |
| `especie_veiculo` | `especie` | `descricao_especie_veiculo` |
| `qtd_infracoes` | — | `qtd_infracoes` (L4+) |

**R-05. Textos que significam "nulo"**
- *Problema:* além de campos vazios, os arquivos usam `NA` (2017–18, também em
  2020–21 e em `classificacao_acidente`), `-1`, `'-1` e `Não informado`.
- *Regra:* `''`, `NA`, `N/A`, `N/I`, `-1`, `'-1`, `(null)`, `Não informado`,
  `NAO ENCONTRADO`, `Ignorado` e `Ignorada` viram `NULL` no staging. Nas dimensões, `NULL` aponta
  para o membro `-1 = Não informado`.
- *Exemplo:* espécie `'-1` → NULL → `sk_veiculo = -1`.

---

## 3. Data e hora (D_TEMPO, D_HORA)

**R-06. Datas**
- *Problema:* existem dois formatos. Acidentes de 2016 usam `DD/MM/AA`. Todo o
  resto usa `AAAA-MM-DD`, inclusive nas infrações de 2019+, cuja coluna se
  chama "DD/MM/AAAA" mas está em formato ISO.
- *Regra:* o formato é detectado pelo padrão (`N/N/N` ou `N-N-N`). Ano com 2
  dígitos recebe 2000 somado. A chave é `sk_tempo = AAAAMMDD`.
- *Exemplo:* `17/10/16` → `2016-10-17` → `20161017`.

**R-07. Data fora do arquivo**
- *Regra:* registros com data fora de 2015–2025, ou que não pertencem ao
  ano/mês do arquivo, ficam no DW, mas são contados no relatório de validação.
  A data do registro prevalece sobre o arquivo.

**R-08. Hora**
- *Problema:* acidentes e infrações de 2015–18 trazem `HH:MM:SS`. Infrações de
  2019+ trazem só a hora inteira (`0`–`23`).
- *Regra:* para todos os anos fica só a hora, de 0 a 23, com `sk_hora = hora`.
  A hora cheia é o único grão comum às duas bases.
- *Exemplo:* `14:40:00` → `14`; `7` → `7`.

**R-09. Atributos gerados de D_TEMPO e D_HORA** (decididos em 2026-11-16)
- Feriados nacionais, Carnaval e Corpus Christi, na coluna `tipo_feriado`.
- Período da pandemia por ano: 2015–19 = pré, 2020–21 = pandemia,
  2022–25 = pós.
- Faixas de 6 h: madrugada 0–5, manhã 6–11, tarde 12–17, noite 18–23.

---

## 4. Localização (D_TRECHO, D_MUNICIPIO), dimensões conformadas

As duas bases passam pela **mesma função de limpeza**. É isso que garante que
os códigos de trecho e município coincidam no drill-across.

**R-10. UF**
- *Regra:* maiúsculas, sem espaços. Só as 27 UFs válidas. Fora disso o valor
  vira NULL.

**R-11. BR**
- *Problema:* acidentes usam `101`, e infrações de 2019+ usam `010` (zero à
  esquerda).
- *Regra:* conversão para inteiro. `0` ou valor não numérico vira NULL.
- *Exemplo:* `010` → `10`; `101` → `101`.

**R-12. km**
- *Problema:* nos acidentes o km é decimal, com ponto em 2015 (`542.1`) e
  vírgula em 2016+ (`423,9`). Nas infrações é sempre inteiro.
- *Regra:* troca `,` por `.` e converte para decimal. O trecho é
  `trecho_ini = floor(km / 10) * 10`, com segmentos de 10 km.
- *Exemplo:* `423,9` → `423.9` → trecho `420–430`.

**R-13. Trecho sem km válido** (decidido em 2026-11-16)
- *Regra:* com UF e BR válidas mas km inválido, o registro vai para o membro
  "km não informado" daquela UF+BR. Sem UF ou BR válidas, `sk_trecho = -1`.

**R-14. Município**
- *Situação:* as duas bases já trazem nomes em maiúsculas e sem acento
  (`ABADIA DE GOIAS`).
- *Problema encontrado ao montar a D_MUNICIPIO:* as infrações grafam o mesmo
  município de formas diferentes, por exemplo `SAO MIGUEL D'OESTE`,
  `SAO MIGUEL DO OESTE` e `SAO MIGUEL DOESTE`; `PEIXE-BOI` e `PEIXE BOI`;
  `ELDORADO DO CARAJAS` e `ELDORADO DOS CARAJAS`.
- *Regra:*
  - `trim`, maiúsculas, sem acento, espaços repetidos reduzidos a um;
  - sem apóstrofo, e hífen vira espaço;
  - `D'OESTE`, `DOESTE` e `DO OESTE` viram `DO OESTE`;
  - `DOS CARAJAS` vira `DO CARAJAS`.
- A chave natural é **UF + nome**, porque há nomes repetidos entre estados.
- *Exemplo:* `São Miguel d'Oeste` → `SAO MIGUEL DO OESTE`.
- *Resultado da medição (base completa, 2026-11-23):* depois da regra, só 186
  acidentes (0,02%), em 105 municípios, ficam em municípios que não aparecem
  nas infrações. São municípios pequenos sem nenhuma autuação no período, e
  não erros de grafia. Por isso não foi criada uma tabela de correspondência.
  Detalhes em `documentacao/relatorio_dimensoes.md`.

---

## 5. Dimensões exclusivas de acidentes

**R-15. Mudança de vocabulário em 2017**
- *Problema:* em 2017 a PRF passou a usar outra lista de causas e tipos de
  acidente. Exemplos:
  - causa "Falta de atenção" (2015–16) virou "Falta de Atenção à Condução";
  - tipo "Saída de Pista" virou "Saída de leito carroçável";
  - tipo "Atropelamento de pessoa" virou "Atropelamento de Pedestre".
- *Implementação:* o de-para fica em `etl/mapeamentos/grupos.csv`, com padrões
  de texto em ordem: a primeira regra que casar define o grupo. As 95 causas
  caem em 12 grupos e os 27 tipos em 11. A mesma técnica agrupa o clima da
  D_CONDICAO e as infrações por artigo do CTB.
- *Regra (decidida em 2026-11-23):* manter a descrição original em D_CAUSA e D_TIPO_ACIDENTE, com uma
  coluna `vocabulario` (`2015–2016` / `2017+`). Para comparar os 11 anos, criar
  uma coluna `grupo`, com um mapeamento manual curto para as categorias mais
  frequentes.

**R-16. Padronização de grafia (D_CONDICAO)**
- *Problema:* a mesma categoria aparece com grafias diferentes: `Ceu Claro` /
  `Céu Claro`, `Plena noite` / `Plena Noite`, `Nevoeiro/neblina` /
  `Nevoeiro/Neblina`.
- *Regra:* tirar espaços das pontas e escrever a primeira letra maiúscula e o
  resto minúsculo. `Ignorado`/`Ignorada` viram NULL (R-05).

**R-16b. D_CONDICAO como dimensão "junk"**
- *Regra:* em vez de uma dimensão para cada atributo, a D_CONDICAO guarda as
  combinações que de fato ocorrem de:
  - clima agrupado: Céu claro ou sol, Nublado, Chuva, Nevoeiro ou neblina,
    Outras;
  - fase do dia;
  - traçado simplificado;
  - tipo de pista.
- *Traçado simplificado:* a partir de 2017 o traçado combina vários valores,
  com 1.330 combinações como `Reta;declive`. Se contém "curva", vira `Curva`.
  Se não, mas contém "reta", vira `Reta`. Nos demais casos, `Outros`.
- Atributo ausente vira "Não informado" dentro da combinação. A combinação toda
  "Não informado" é o membro `-1`.
- *Resultado:* 221 combinações + `-1`.

**R-17. Uso do solo**
- *Problema:* 2015–16 usa `Urbano` / `Rural`. 2017+ usa `Sim` / `Não`, em que
  "Sim" quer dizer área urbana.
- *Regra:* `Sim` → `Urbano`; `Não` → `Rural`.

**R-18. Medidas de F_ACIDENTE**
- *Regra:* `pessoas`, `mortos`, `feridos_leves`, `feridos_graves`, `ilesos`,
  `ignorados`, `feridos` e `veiculos` são convertidas para inteiro. Valor
  ausente vira 0, e a quantidade de casos assim é registrada na validação.
- *Grão:* 1 linha por acidente (`id` do datatran).

**R-26. `id` de acidente repetido** (encontrado no staging em 2026-11-23)
- *Problema:* dos 851.237 registros, 5 `id` aparecem duas vezes. Há dois casos:
  - **4 casos (2015–16):** o mesmo acidente (mesma data, hora, local e
    vítimas) aparece em duas linhas que diferem só numa condição. Por exemplo,
    o `id` 83354362 aparece uma vez com `Nublado` e outra com `Ceu claro`.
  - **1 caso (`id` 36727):** são dois acidentes diferentes, um em 2016 (RJ) e
    outro em 2017 (PE), que receberam o mesmo número.
- *Regra:* a chave natural do acidente é **`id_acidente` + ano**. Dentro do
  mesmo ano fica 1 linha por `id`, escolhida de forma determinística (a
  primeira em ordem alfabética das colunas descritivas). A duplicata descartada
  vai para `dados/rejeitados/` com o motivo `id duplicado`. A regra é aplicada
  na carga da F_ACIDENTE, e o staging guarda os dados como vieram.
- *Efeito:* 4 linhas a menos na fato (851.237 → 851.233). Uma das duplicatas
  descartadas tinha 1 morto, por isso o total de mortos de 2015 cai de 6.867
  para 6.866 na fato. As 4 linhas ficam em
  `dados/rejeitados/acidentes_id_duplicado.csv`.

**R-30. Flags de gravidade da F_ACIDENTE**
- *Regra:* as flags são calculadas a partir das contagens de vítimas, e não do
  texto `classificacao_acidente`, que tem 3.195 nulos.
  - `flag_com_vitima = 1` quando mortos + feridos graves + feridos leves > 0;
  - `flag_grave = 1` quando mortos + feridos graves > 0;
  - `flag_fatal = 1` quando mortos > 0.
- *Conferência:* a soma de `flag_fatal` (54.440) é igual ao número de acidentes
  classificados "Com vítimas fatais" (54.440). A soma de `flag_com_vitima`
  (628.857) difere em só 5 do total "Com vítimas feridas" + "fatais"
  (628.852).
- As flags valem 0/1 justamente para serem somadas. Por exemplo,
  `SUM(flag_fatal)` dá o número de acidentes fatais.

**R-31. Lookup das chaves substitutas nas fatos**
- *Regra:* a fato recalcula a chave natural de cada dimensão com as **mesmas
  macros SQL** do `03_dimensoes.py` (`etl/comum.py`) e faz um LEFT JOIN. O que
  não casar recebe `-1`.
  - `sk_tempo` (AAAAMMDD) e `sk_hora` (hora) são calculadas direto, sem join.
- *Conferência automática* em `documentacao/relatorio_fatos.md`:
  - linhas e totais por ano, staging × fato;
  - % de linhas em `-1` por chave;
  - integridade referencial (toda sk da fato existe na dimensão).
- *Resultado:* nenhuma chave órfã. Os principais casos de `-1` são:
  - espécie do veículo em 24,55% das infrações (R-20, limitação da fonte F-04);
  - trecho em 0,17% dos acidentes (BR nula).

---

## 6. Dimensões exclusivas de infrações

**R-19. D_INFRACAO: código e descrição**
- *Problema:*
  - 2015–16 não tem código da infração.
  - Em 2022–25 há mais descrições do que códigos (447 × 399), porque o texto de
    algumas infrações mudou ao longo do tempo.
- *Regra (alinhada ao modelo v2):*
  - O grão da D_INFRACAO é **enquadramento + descrição**. Essa chave existe em
    todos os anos, inclusive em 2015–16, que não têm código.
  - O código entra como atributo: o código mais frequente daquele par, ou
    vazio para os 46 pares que só existem em 2015–16.
  - O enquadramento é padronizado antes (R-27).
  - `grupo_infracao` vem do de-para em `etl/mapeamentos/grupos.csv`, pelo
    artigo do CTB. Por exemplo, art. 218 = Velocidade.
  - Linhas sem enquadramento ou descrição vão para `sk_infracao = -1`.

**R-20. D_VEICULO: só espécie**
- *Problema:*
  - O modelo do veículo tem mais de 40 mil valores sujos.
  - Em 2017–18 a marca vem como `MARCA/MODELO`.
  - De 2015 a 2021, de 20% a 65% das espécies vêm vazias ou como `-1`,
    quase todas em autuações de radar (F-04).
  - Há grafias com e sem acento (`TRAÇÃO` / `TRACAO`, `COLEÇÃO` / `COLECAO`).
- *Regra:* D_VEICULO usa só a **espécie** (Passageiro, Carga, Misto, Tração,
  Especial, Coleção, Competição). A grafia é padronizada sem acento e depois
  exibida com acento. Marca, modelo e tipo (este só existe em 2022+) ficam fora
  do modelo.
- *Exemplo:* `TRACAO` e `TRAÇÃO` → `Tração`.

**R-21. Medida de F_INFRACAO**
- *Problema:* `qtd_infracoes` só existe a partir de 2020. Nos dados que a têm,
  ela vale `1` em todas as linhas, exceto 3 linhas com `2`.
- *Regra:* o grão é **1 linha por auto**. Até 2019, `qtd_infracoes = 1`.
  Depois, usa-se o valor do arquivo.

**R-22. Colunas descartadas**
- `uf_placa`: lixo (`-1`, `'-1`, até 92 valores distintos) e ausente em
  fev/2020–2021.
- Também ficam fora: assinatura do auto, veículo estrangeiro, sentido de
  tráfego, medições (velocidade medida e considerada, excesso), datas de
  vigência, e regional, delegacia e uop dos acidentes. Nenhum desses campos
  está no modelo v2.
- **Ficam no staging** (o modelo v2 usa): latitude e longitude dos acidentes,
  como dimensões degeneradas da F_ACIDENTE (R-29), e o indicador de abordagem
  das infrações, para `flag_com_abordagem` e `flag_radar` (R-28).

**R-27. Enquadramento padronizado**
- *Problema:* o mesmo artigo do CTB vem escrito de vários jeitos, por exemplo
  `218 I`, `art. 218, I`, `230 * V` e `230, XXIII`. Sem tratamento, a
  D_INFRACAO teria linhas repetidas.
- *Regra:* tirar o prefixo `art.`, trocar `,` e `*` por espaço, reduzir os
  espaços e passar para maiúsculas.
- *Exemplo:* `art. 218, I` → `218 I`; `230 * V` → `230 V`.

**R-28. Abordagem**
- *Problema:* o indicador vale `S` ou `C`. Pelos dados, 99,8% das infrações de
  velocidade (art. 218, quase sempre radar) são `S`. Portanto `S` = **sem
  abordagem** e `C` = **com abordagem** do condutor.
- *Regra:* manter `S`/`C`, e qualquer outro valor vira NULL. Na fato:
  - `flag_com_abordagem = 1` quando o valor é `C`;
  - `flag_radar = 1` quando é infração de velocidade (art. 218) **e** `S`.

**R-29. Coordenadas dos acidentes**
- *Regra:* trocar a vírgula por ponto e converter para número. Valores fora da
  caixa do Brasil (latitude −34 a 6, longitude −74 a −28) e latitude 0 viram
  NULL.
- *Exemplo:* `-14,25628632` → `-14.25628632`; longitude `315,34` → NULL.
- Só existem a partir de 2017.

---

## 7. Registro e validação

**R-23. Rastreabilidade**
- Cada linha do staging guarda o `arquivo_origem` e o `layout`.

**R-24. Rejeitados**
- As linhas que não puderam ser lidas, ou que ficaram sem chave obrigatória
  (`id` do acidente, data), vão para `dados/rejeitados/<base>.csv`, com a
  coluna `motivo`.

**R-25. Validação após a carga**
- Linhas por ano: brutos × staging × fato. A diferença tem que ser explicada
  por rejeitados.
- Soma de mortos e feridos por ano: brutos × F_ACIDENTE.
- Nenhuma chave estrangeira órfã e nenhuma chave substituta duplicada.
- Percentual de registros que caíram em `-1` em cada dimensão.

---

## Decisões tomadas (2026-11-23)

| Regra | Decisão |
|---|---|
| R-14 | Medir no staging quantos pares UF+município aparecem só em uma das bases. Se forem poucos, apenas documentar. Se forem muitos, criar uma tabela de correspondência de grafias. |
| R-15 | Manter a descrição original e criar a coluna `grupo`, com um mapeamento manual curto das categorias principais dos dois vocabulários. O mapeamento fica num CSV versionado em `etl/mapeamentos/`. |
| F-01 | Procurar o arquivo de jun/2024 no portal de dados abertos da PRF. Se não existir, documentar como limitação da fonte. |
| F-04 (2026-11-26) | Espécie do veículo ausente investigada: os vazios vêm da fonte (sobretudo radar em 2015–2021). Fica documentada como limitação, sem correção no ETL. |
