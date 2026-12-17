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

## Interface

- O usuário liberou a interface do padrão visual HN (16/12/2026): escolha o que for melhor para uso intenso
  em tabelas. Estilo atual em `interface/src/app.css` (fontes do sistema, funciona offline).
- Só tema claro; não criar modo escuro.
- Estados sempre com cor + forma (verde círculo, amarelo triângulo, vermelho quadrado).
- A aba "Dicas do assistente" fica sempre presente (recolhível). Dicas em `hnobra/dicas.json` e, as enviadas
  pelo assistente, em `dicas.json` na pasta de dados. Toda tela nova ganha dicas próprias.
- Relatórios em PDF para o cliente continuam no padrão HN (tokens v3.3 do Google Drive).
- Nome nos textos: "HN Engenharia". Lajes nervuradas = "lajes treliçadas".
- Testes de interface no Google Chrome.

## Estrutura

- `hnobra/nucleo/` regras de cálculo puras (sem banco, sem interface): dinheiro, composição, orçamento, BDI, EAP, ABC, revisão, mercado, margem, conferência,
  `sicro.py` (regra de custo do SICRO), `codigos.py` (código como cada base escreve), `cpm.py` (caminho crítico), `calendario.py` (jornada, feriados,
  chuva) e `fisico.py` (duração pela mão de obra, distribuição no centavo, períodos)
- `hnobra/importadores/` um módulo por base (`sinapi.py`, `sicro.py`); amostras de teste em `tests/amostras/`
- `hnobra/dados/` banco SQLite, esquema e migrações (`bases.py` preços oficiais, `obras.py` obras e orçamentos,
  `precos.py` composições HN, troca em lote e conferência, `mercado.py` preços de mercado, fornecedores e CUB,
  `planejamento.py` cronograma, calendário, linha de base e físico-financeiro)
- `hnobra/api/` FastAPI local (127.0.0.1)
- `hnobra/relatorios/` Excel e PDF (`pdf.py` no padrão HN, com logo e fontes em `recursos/`)
- `hnobra/desktop.py` janela desktop (pywebview)
- `interface/` React + TypeScript + Vite
- `assistente/skills/` skill do assistente (orçamentista e planejador) usada no Projeto "HN OBRA" do Claude
- `ferramentas/` scripts de apoio (ex.: gerar a amostra de testes do SINAPI)
- `tests/` pytest

## Situação

Fases 0, 1, 2, 3, 4 e 5 concluídas. Próxima: Fase 6 (suprimentos, pacote de troca com o assistente, configurações).
Pendências assumidas estão em `docs/decisoes.md` (desfazer geral, colar do Excel, Ctrl+K, troca por outra base
sem tela, limites de mercado sem tela de configuração, orçamento com duas bases, aquisição de ligante betuminoso,
modelos de sequência por tipologia, defasagem em dias corridos, conferir feriados municipais).

Datas, folgas e valores das tarefas nunca são gravados: `planejamento.plano()` calcula ao ler. O Gantt é SVG próprio
em `interface/src/obra/Planejamento.tsx`.

Código de insumo só identifica o material junto com a base (SINAPI 20191 ≠ SICRO M0191): tabela nova que guarde
código de insumo guarda também a base.

## Comandos

```bash
pip install -e ".[dev]"          # núcleo, API e testes
pip install -e ".[desktop]"      # janela desktop (Windows)
npm --prefix interface install
npm --prefix interface run build # gera interface/dist, servida pela API
pytest
HNOBRA_SINAPI_ZIP=<pacote real.zip> pytest -k completo   # confere o pacote inteiro da Caixa
HNOBRA_SICRO_PACOTE=<uf-mm-aaaa.7z> pytest -k completo   # confere o pacote inteiro do DNIT
python -m hnobra.desktop         # abre o programa
npm --prefix interface run dev   # interface em modo desenvolvimento (abrir no Chrome)
```
