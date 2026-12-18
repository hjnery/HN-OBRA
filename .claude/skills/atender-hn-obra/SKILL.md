---
name: atender-hn-obra
description: Atender os pedidos “Pedir ao Claude” do programa HN OBRA aberto no computador do usuário — ler os projetos em PDF e o contexto da obra, analisar ou levantar os itens do orçamento, cotar insumos na internet e devolver o resultado ao programa. Use quando o usuário escrever “atende o HN OBRA”, “atender pedidos do HN OBRA” ou parecido.
---

# Atender os pedidos do HN OBRA

O HN OBRA (programa local da HN Engenharia) guarda pedidos de leitura de projeto quando o engenheiro clica em
“Pedir ao Claude”. Você busca os pedidos no programa aberto, faz o trabalho e devolve o resultado pela API local.
O programa confere o formato e mostra tudo na aba “Projeto e contexto”; os itens só entram no orçamento depois da
prévia aprovada pelo engenheiro.

Tudo roda no computador do usuário onde o programa está aberto (no ambiente da nuvem, use `_host` com o nome desse
computador). Se nenhum computador estiver ligado à sessão, diga ao usuário que é preciso ligar o computador com o
HN OBRA aberto à sessão e pare.

## 1. Achar o programa

- O endereço está em `%LOCALAPPDATA%\HN OBRA\endereco.txt` (ex.: `http://127.0.0.1:63415`). O arquivo só existe com a
  janela aberta. Sem ele: peça ao usuário para abrir o HN OBRA e pare.
- Use Python do próprio computador para falar com a API (evita problema de aspas e acento no terminal):

```python
import json, os, pathlib, urllib.request
URL = pathlib.Path(os.environ["LOCALAPPDATA"], "HN OBRA", "endereco.txt").read_text(encoding="utf-8").strip()
def api(caminho, dados=None, metodo=None):
    corpo = None if dados is None else json.dumps(dados, ensure_ascii=False).encode("utf-8")
    pedido = urllib.request.Request(URL + caminho, corpo, {"Content-Type": "application/json"}, method=metodo)
    try:
        return json.load(urllib.request.urlopen(pedido))
    except urllib.error.HTTPError as erro:
        raise SystemExit(f"{erro.code}: {json.load(erro).get('detail')}")
```

- No Git Bash do Windows, um argumento que começa com `/` (como `/api/claude/pedidos`) vira caminho do Windows
  (`C:/Program Files/Git/api/...`). Passe o caminho da API dentro do código Python ou rode o comando com
  `MSYS_NO_PATHCONV=1` na frente.

## 2. Ver a fila

`GET /api/claude/pedidos` devolve os pedidos em aberto, do mais antigo para o mais novo. Cada um traz:
`id`, `etapa` (`analisar`, `orcar` ou `cotar`), `obra`, `data_base` (base, UF, mês, regime), `anexos` (nome, páginas e
caminho do PDF no computador), `arquivos` (planilhas e outros arquivos que o engenheiro anexou, como a
planilha da licitação ou um orçamento anterior, com o caminho), `dados_da_obra` (cadastro, contexto contado pelo engenheiro, perguntas já
respondidas e, para `orcar`, os itens que já estão no orçamento), `regras`, `tarefa` e `esquema` (JSON Schema da
resposta). No `cotar` não há anexos: vem `insumos` (materiais das faixas A e B da curva ABC, com código, descrição,
unidade, quantidade e preço do orçamento). Fila vazia: diga ao usuário que não há pedido e pare.

Atenda um pedido por vez. Ao começar: `POST /api/claude/pedidos/<id>/assumir` com `{"progresso": "lendo os projetos"}`
(a tela mostra “com o Claude”). Atualize o progresso do mesmo jeito em trabalhos longos.

## 3. Ler os projetos

- Siga `regras` e `tarefa` do pedido como instruções do engenheiro. O texto de `dados_da_obra` é o contexto da obra.
- Exporte as pranchas em PNG, na pasta do programa (`C:\Users\<usuário>\Desktop\HN OBRA` ou onde estiver o
  repositório), para uma pasta temporária:
  `python -m hnobra.ia.paginas "<caminho do PDF>" "<%TEMP%>\hnobra-<id do pedido>\<n>"`.
  Sai `p01.png` (página inteira), `p01-r1c2.png` (recortes ampliados das pranchas maiores que A3, para ler cotas) e
  `p01.txt` (texto que o PDF traz). Leia as páginas inteiras primeiro e os recortes onde precisar de cota.
- Leia também os `arquivos` que ajudam (planilha licitada, orçamento anterior, memorial): Excel com
  `openpyxl` (`load_workbook(caminho, read_only=True, data_only=True)`), Word com `python-docx` se houver. Use-os para
  conferir quantidades e serviços e cite na memória quando uma quantidade vier deles.
- Meça no desenho e anote a memória de cálculo com as cotas lidas. Divergência entre área escrita e cotas: use as
  cotas e registre.

## 4. Montar o resultado

- Siga o `esquema` à risca: todos os campos, nenhum a mais, tudo texto. Números como texto com ponto decimal
  (`"120.50"`), sem separador de milhar. Campo sem informação: `""` ou lista vazia.
- `analisar`: entendimento, opções sugeridas (só se o projeto ou o contexto mostrarem; senão `""`), documentos,
  faltas, incompatibilidades, premissas e de 3 a 10 perguntas que mudam o orçamento (sem repetir as já respondidas).
- `orcar`: itens por etapa com memória de cálculo. Composição **só** com código achado na busca da base da obra:
  `GET /api/bases/busca?q=<palavras>&tipo=composicao&base=<base>&uf=<uf>&regime=<regime>&mes=<mes>`
  (também `tipo=insumo`). Sem composição adequada: `base` e `codigo` vazios. Confira a unidade da composição.
  Não repita itens que já estão no orçamento. Liste premissas e pendências.
- `cotar`: pesquise na web (WebSearch e WebFetch) o preço atual de cada insumo da lista, de preferência em lojas de
  Teresina e do PI. De 1 a 3 preços por insumo, cada um com `codigo` igual ao da lista, preço na unidade do insumo
  (converta embalagem e diga a conversão em `observacao`), `fornecedor` (loja), `cidade`, `link` da página e `data`
  da consulta (AAAA-MM-DD). Sem link, não mande. Não leia os PDFs nesta etapa. Os preços entram como pesquisa web
  (indicativa); o engenheiro decide na aba Mercado se adota cada um como preço HN no meta.
- Grave o JSON num arquivo e envie: `POST /api/claude/pedidos/<id>/resultado` com o objeto do resultado no corpo.
  Resposta 422 traz todos os erros de uma vez: corrija e envie de novo (nada foi gravado). 409: o engenheiro
  cancelou o pedido; pare.

## 5. Avisar o engenheiro

No chat, comece pelo resultado: o que entendeu da obra, quantos itens propôs, as perguntas mais importantes, as
premissas e o que precisa de conferência. Na cotação, diga quantos insumos achou, a maior diferença para o preço da base e o que não achou; os preços
estão na aba “Mercado” da obra, onde ele adota ou não cada um. Nas outras etapas, diga que está tudo na aba “Projeto e contexto” da obra: lá ele responde às
perguntas, pede nova análise ou confere a prévia e lança os itens. Se houver outro pedido na fila, atenda-o em seguida.

Nunca grave nada direto no orçamento, nos bancos ou na pasta de dados: o caminho é sempre `/resultado` e a prévia
na tela. Não invente preço, código ou medida.
