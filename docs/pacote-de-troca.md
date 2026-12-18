# Pacote de troca com o assistente

Arquivo JSON com extensão `.hnobra.json`, versão 1. O assistente (Projeto "HN OBRA" do Claude) gera; o programa
confere e mostra a prévia na tela **Assistente** antes de gravar. O validador é `hnobra/nucleo/pacote.py`.

Regras que valem para todos os tipos:

- Arquivo fora do formato é recusado inteiro, com a lista de todos os erros (item e campo). Nada é importado.
- Arquivo válido sempre mostra a prévia linha a linha: **entra**, **muda**, **já existe**, **escolher** (precisa de
  decisão manual) ou **erro**. Só as linhas "entra" e "muda" são gravadas, e só depois de confirmar.
- Importar o mesmo pacote duas vezes não duplica nada.
- Números vão como texto decimal com ponto e sem separador de milhar (`"412.35"`), para não perder precisão.
- Campo que o programa não conhece é erro (evita campo digitado errado passar em silêncio).

## Envelope

```json
{
  "formato": "hnobra-pacote",
  "versao": 1,
  "tipo": "itens_orcamento | precos_mercado | modelo_sequencia | contexto_obra",
  "gerado_por": "assistente | app",
  "gerado_em": "2026-12-17T10:00:00-03:00",
  "obra": {"id": "uuid ou null", "nome": "texto"},
  "conteudo": []
}
```

`obra.id` é opcional: sem ele, a tela pede a obra que recebe os itens. `nota_fiscal` está previsto para a versão 2
e, por enquanto, é recusado com essa mensagem. `contexto_obra` é gerado pelo programa e não é importado.

## `itens_orcamento` — `conteudo` é uma lista de itens

```json
{
  "etapa": "03 Estrutura", "subetapa": "Lajes", "local": "Pavimento tipo",
  "descricao": "Alvenaria de vedação com bloco cerâmico 9x19x19 cm",
  "unidade": "m2", "quantidade": "412.35",
  "memoria": "Paredes do eixo A ao F, desconto de vãos > 2 m²",
  "composicao_sugerida": {"base": "SINAPI", "codigo": "103328"},
  "confianca": "alta | media | baixa",
  "observacoes": ""
}
```

- Obrigatórios: `etapa`, `descricao`, `unidade`, `quantidade` (maior que zero).
- O número no começo da etapa é ignorado ("03 Estrutura" = "Estrutura"); etapa ou subetapa que não existe é criada.
- `composicao_sugerida` pode ser `null`. Sem composição, com código que não existe na data-base do orçamento ou de
  outra base, a linha fica como "escolher": o engenheiro digita o código na prévia ou deixa de fora.
- O item entra com a descrição oficial da composição; a descrição e a memória do assistente vão para a memória de
  cálculo, marcadas como "pacote do assistente".
- Item com a mesma etapa, composição e quantidade já lançado aparece como "já existe".
- O destino é o orçamento de venda ou o meta, escolhido na tela.

## `precos_mercado` — `conteudo` é uma lista de preços

```json
{
  "base": "SINAPI", "codigo": "1379", "descricao": "Cimento CP II-32", "unidade": "KG", "preco": "0.72",
  "fonte": "web | cotacao | nf", "fornecedor": "", "documento": "",
  "link": "https://…", "data": "2026-12-10", "cidade": "Teresina", "observacoes": ""
}
```

- Obrigatórios: `descricao`, `unidade`, `preco`, `fonte`, `data` (não pode ser futura).
- `codigo` é o do insumo na base (`SICRO` aceita "M0191"); `null` registra o preço sem vínculo com insumo.
- Preço de fonte `web` (com link) já pode ser usado no orçamento; se o insumo tiver nota fiscal ou cotação, elas têm preferência na mediana.

## `modelo_sequencia` — `conteudo` é um objeto

```json
{
  "tipologia": "residencial | comercial | galpao | reforma | pavimentacao | outra",
  "nome": "Casa térrea",
  "atividades": [{"nome": "Estrutura"}, {"nome": "Alvenaria e revestimento"}, {"nome": "Cobertura"}],
  "dependencias": [
    {"de": "Estrutura", "para": "Alvenaria e revestimento", "tipo": "TI", "defasagem": 0},
    {"de": "Alvenaria e revestimento", "para": "Cobertura", "tipo": "TI", "defasagem": 2}
  ]
}
```

- `tipo`: TI, II, TT ou IT (padrão TI). `defasagem` em dias úteis, número inteiro.
- O modelo fica em Configurações e é escolhido ao gerar o cronograma ("Pelo modelo de sequência"). As atividades
  casam com as etapas (ou tarefas) da obra pelo nome; dentro de cada etapa as tarefas ficam em série. Atividade
  sem par na obra é avisada e ignorada.
- Modelo com o mesmo nome e tipologia substitui o anterior ("muda").

## `contexto_obra` — gerado pelo programa

Tela Assistente → "Baixar contexto". Traz a obra, os orçamentos de venda e meta (linhas, totais, data-base,
revisão), o cronograma (prazo, tarefas, críticas, avisos) e o plano de suprimentos resumido. Há uma cópia em Excel
para leitura. É o arquivo que o engenheiro anexa na conversa para o assistente revisar a obra.

## Resumo semanal

A cada abertura, o programa regrava `resumo-semanal.md` na pasta de backup (Google Drive): pendências, situação de
cada obra em andamento e compras dos próximos 14 dias. O assistente lê esse arquivo pelo Drive.
