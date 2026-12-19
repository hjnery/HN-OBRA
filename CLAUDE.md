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
- A aba "Dicas do assistente" fica sempre presente (recolhível), no rodapé da tela (19/12/2026). Dicas em `hnobra/dicas.json` e, as enviadas
  pelo assistente, em `dicas.json` na pasta de dados. Toda tela nova ganha dicas próprias.
- Relatórios em PDF para o cliente continuam no padrão HN (tokens v3.3 do Google Drive).
- Nome nos textos: "HN Engenharia". Lajes nervuradas = "lajes treliçadas".
- Testes de interface no Google Chrome.

## Estrutura

- `hnobra/nucleo/` regras de cálculo puras (sem banco, sem interface): dinheiro, composição, orçamento, BDI, EAP, ABC, revisão, mercado, margem, conferência,
  `sicro.py` (regra de custo do SICRO), `codigos.py` (código como cada base escreve), `cpm.py` (caminho crítico), `sequencia.py` (ligações pela lógica da obra ao gerar o cronograma), `calendario.py` (jornada, feriados,
  chuva), `fisico.py` (duração pela mão de obra, distribuição no centavo, períodos), `equipe.py` (função, pessoas por dia), `suprimentos.py` (pedidos pela janela de
  consumo, lote, famílias de material), `pacote.py` (validação do pacote de troca), `colar.py` (leitura do texto colado do Excel), `planilha.py` (planilha de terceiros: etapas, itens e mapa de colunas), `resumo.py` (lucro previsto e lucro desejado), `acompanhamento.py` (valor agregado: IDP, IDC, custo final previsto), `curto_prazo.py` (semanas, PPC, prontidão), `aprendizado.py` (produtividade medida pelas tarefas concluídas) e `base_hn.py` (custo da mão de obra da HN, preço vigente e produtividade da Base HN)
- `hnobra/importadores/` um módulo por base (`sinapi.py`, `sicro.py`) e `planilha.py` (outras bases pelo modelo HN); amostras de teste em `tests/amostras/`
- `hnobra/dados/` banco SQLite, esquema e migrações (`bases.py` preços oficiais, `obras.py` obras e orçamentos,
  `precos.py` composições HN, troca em lote e conferência, `mercado.py` preços de mercado, fornecedores e CUB,
  `planejamento.py` cronograma, calendário, linha de base e físico-financeiro, `suprimentos.py` plano de compras e
  contratações, `avisos.py` pendências e resumo semanal, `backup.py` cópias e restauração, `troca.py` pacote do
  assistente, `configuracao.py` ajustes gerais, limites de alerta e faixas de BDI, `contexto.py` contexto da obra, projetos em PDF e outros arquivos, `planilhas.py` planilha anexada: ler, comparar e levar ao orçamento,
  `resumo.py` aba Resumo, `base_hn.py` Base HN: preços que a HN paga por UF, mão de obra, empreitada e produtividade, `acompanhamento.py` medições, gastos reais, previsto × real e reprogramação, `curto_prazo.py` plano de 6 semanas com restrições, plano da semana, PPC e planilha do encarregado, `painel.py` sinais de prazo, custo e compras, `msproject.py` exportar e importar XML do MS Project, `modelos.py` modelo de sequência a partir de uma obra, `linha_balanco.py` linha de balanço por local, `aprendizado.py` sugestões de produtividade a partir da obra, `fotos.py` fotos da obra para o relatório de andamento)
- `hnobra/ia/` leitura dos projetos com IA (Claude pela API da Anthropic): `chave.py` (chave fora do backup), `paginas.py`
  (PDF em imagens e texto), `leitura.py` (análise e itens, em segundo plano), `pedidos.py` (“Pedir ao Claude”: fila atendida pelo Claude do app,
  sem API) e `instrucoes.py`; a etapa `cotar` (preços na internet) só existe pelo Pedir ao Claude; testes com cliente falso
- `.claude/skills/atender-hn-obra/` roteiro do Claude para atender os pedidos (“atende o HN OBRA”)
- `hnobra/api/` FastAPI local (127.0.0.1)
- `hnobra/relatorios/` Excel e PDF (`pdf.py` no padrão HN, com logo e fontes em `recursos/`; `apresentacao.py` decide o que o orçamento exportado mostra)
- `hnobra/desktop.py` janela desktop (pywebview); `hnobra/ditado.py` botão Gravar (ditado do Windows)
- `interface/` React + TypeScript + Vite
- `assistente/skills/` skill do assistente (orçamentista e planejador) usada no Projeto "HN OBRA" do Claude
- `instalador/` PyInstaller para Windows (`gerar.bat`); conferido no Windows em 18/12/2026
- `ferramentas/` scripts de apoio (ex.: gerar a amostra de testes do SINAPI)
- `tests/` pytest

## Situação

Fases 0 a 6 implementadas, mais Resumo da obra, contexto, projetos anexados e leitura com IA (18/12/2026). Aceite técnico no Windows feito em 18/12/2026 (testes, janela, instalador, PDF). Falta o
aceite da v1 pelo usuário: obra-piloto real orçada e planejada de ponta a ponta e backup restaurado em outro computador.
Pendências assumidas estão em `docs/decisoes.md` (desfazer geral do orçamento, edição de várias linhas, troca por
outra base sem tela, orçamento com duas bases, conferir faixas de BDI com o acórdão e feriados municipais,
notificação do Windows, nota fiscal no pacote de troca, tela para modelos de EAP, aprendizado dos parâmetros de compra).

Datas, folgas e valores das tarefas nunca são gravados: `planejamento.plano()` calcula ao ler. O mesmo vale para os
pedidos sugeridos e os avisos (`suprimentos.plano()`, `avisos.listar()`); gravam-se só os pedidos feitos. O Gantt é SVG próprio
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
