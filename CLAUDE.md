# HN OBRA — regras para o Claude Code

Programa interno da HN Engenharia para orçamento (bases oficiais + mercado), planejamento e suprimentos de obras.
A fonte da verdade é `docs/especificacao.md`. Leia-a antes de começar qualquer fase.

## Como trabalhar neste repositório

- Siga as fases da seção "Roadmap e fases de implementação" da especificação, em ordem. Não comece a fase
  seguinte sem os critérios da fase atual atendidos e os testes passando.
- Núcleo de cálculo com teste primeiro: escreva o teste, veja-o falhar, depois o código.
- Antes de dizer que algo está pronto, rode `pytest` e `npm --prefix interface run build` e leia o resultado.
- Toda decisão técnica que fuja da especificação vai para `docs/decisoes.md` (data, decisão, motivo).
- Mudanças pequenas e cirúrgicas; nada de refatorar o que não foi pedido.

## Regras de negócio que nunca podem ser quebradas

1. Dinheiro sempre em `decimal.Decimal`, nunca `float`. Arredondamento só por `hnobra.nucleo.dinheiro`.
2. Todo preço guarda a origem (base, UF, mês, regime, código) ou a fonte de mercado (fornecedor, data, documento).
3. A data-base de um orçamento nunca muda sozinha; atualizar gera nova revisão.
4. Orçamento de venda e orçamento meta são separados; compras, controle e aprendizado usam o meta.
5. Modo licitação: preço de referência segue o art. 23, § 2º, da Lei 14.133/2021; o app não troca preço
   oficial por mercado automaticamente.
6. Importador nunca faz importação parcial silenciosa: layout diferente = erro claro.
7. Parâmetros aprendidos só passam a valer com aprovação do usuário.
8. Toda tabela do banco tem `id` (UUID texto), `criado_em`, `alterado_em` e `excluido_em` (exclusão lógica).

## Padrão visual

- Tokens em `interface/src/estilos/hn-tokens.css` (HN Sistema v3.3). Nenhuma cor ou fonte fora deles.
- Programa gratuito/interno: cor de sinal petróleo. Topo sempre escuro, com a faixa HN.
- Archivo nos títulos, IBM Plex Sans no texto, IBM Plex Mono tabular nos números.
- Estados sempre com cor + forma (verde círculo, amarelo triângulo, vermelho quadrado).
- Logo: só os arquivos oficiais em `interface/public/marca/` (positivo e negativo). Nunca redesenhar.
- Nome nos textos: "HN Engenharia". Lajes nervuradas = "lajes treliçadas".
- Testes de interface no Google Chrome.

## Estrutura

- `hnobra/nucleo/` regras de cálculo puras (sem banco, sem interface)
- `hnobra/importadores/` um módulo por base; arquivos reais de teste em `amostras/`
- `hnobra/dados/` banco SQLite, esquema e migrações
- `hnobra/api/` FastAPI local (127.0.0.1)
- `hnobra/relatorios/` Excel e PDF
- `hnobra/desktop.py` janela desktop (pywebview)
- `interface/` React + TypeScript + Vite
- `tests/` pytest

## Comandos

```bash
pip install -e ".[dev]"          # núcleo, API e testes
pip install -e ".[desktop]"      # janela desktop (Windows)
npm --prefix interface install
npm --prefix interface run build # gera interface/dist, servida pela API
pytest
python -m hnobra.desktop         # abre o programa
npm --prefix interface run dev   # interface em modo desenvolvimento (abrir no Chrome)
```
