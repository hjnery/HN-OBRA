# Registro de decisões

| Data | Decisão | Motivo |
| --- | --- | --- |
| 16/12/2026 | Python + FastAPI local + interface React/Vite em janela pywebview | Mesma interface serve à futura versão web |
| 16/12/2026 | Dois bancos SQLite: `bases.sqlite` e `obras.sqlite` | Bases oficiais grandes e imutáveis separadas dos dados da HN |
| 16/12/2026 | Dinheiro em `Decimal`; arredondamento centralizado em `hnobra.nucleo.dinheiro` | Total tem de bater com a base oficial ao centavo |
| 16/12/2026 | pywebview como dependência opcional (`[desktop]`) | Testes e CI rodam sem interface gráfica |
| 16/12/2026 | Interface com estilo próprio, fora dos tokens HN; fontes do sistema | Pedido do usuário; janela desktop funciona offline. PDFs ao cliente seguem o padrão HN |
| 16/12/2026 | Regra SINAPI: cada item = coeficiente × preço truncado em 2 casas; custo = soma | Confirmada em 8.550 de 8.550 composições com custo do SINAPI-PI 11/2026, nos três regimes |
| 16/12/2026 | Insumo sem coleta na UF usa o preço de SP, marcado como `atribuido_sp` | É o que a Caixa faz (%AS); sem isso 2.171 composições do PI não fechavam |
| 16/12/2026 | Composição com custo publicado zero/hífen fica fora da conferência (sem dados) | A Caixa não publica custo quando falta preço de algum item |
| 16/12/2026 | Amostra de testes reduzida (`tests/amostras`) gerada do pacote real por `ferramentas/gerar_amostra_sinapi.py`; teste do pacote completo roda com `HNOBRA_SINAPI_ZIP` | Repositório leve e testes com o layout real |
| 16/12/2026 | Endereço de download do SINAPI em `MODELO_URL_SINAPI`, a confirmar com link copiado do site | Não foi possível acessar o site da Caixa daqui; app cai no ZIP manual se falhar |
| 16/12/2026 | Aba fixa "Dicas do assistente", alimentada por `hnobra/dicas.json` + `dicas.json` na pasta de dados | Pedido do usuário; o assistente pode enviar dicas novas sem mexer no código |
| 16/12/2026 | Só tema claro (sem modo escuro) | Pedido do usuário |
| 17/12/2026 | Planilha do orçamento em tabela própria (React), sem AG Grid | A árvore da EAP (etapa → item) só existe no AG Grid pago; a tabela própria dá edição na célula, arrastar e teclado, sem dependência |
| 17/12/2026 | Numeração da EAP nunca é gravada; é calculada ao ler, a partir de `pai` e `ordem` | Não há como ficar desatualizada ao inserir, mover ou excluir |
| 17/12/2026 | Arredondamento do orçamento por obra: arredondar em 2 casas (padrão) ou truncar; preço unitário = custo × (1 + BDI) em 2 casas; total = quantidade × preço em 2 casas; etapa = multiplicador × soma | Alguns órgãos exigem truncar; a mesma regra está nas fórmulas do Excel e é testada contra o programa |
| 17/12/2026 | Custo unitário repartido em material, mão de obra e equipamento abrindo a composição até os insumos; “encargos complementares” contam como mão de obra; o material recebe o resto para fechar com o custo publicado | Bate com o % de mão de obra publicado pela Caixa (63,15% na 103328, 4,42% na 94971, 31,68% na 104658) |
| 17/12/2026 | Encargos sociais (horista e mensalista) são informados pelo usuário e só aparecem nos relatórios | O pacote do SINAPI não traz o quadro de encargos; ele sai num PDF à parte por UF |
| 17/12/2026 | BDI inicial com os valores médios do Acórdão TCU 2622/2013 e ISS e CPRB zerados; faixas (1º e 3º quartis) transcritas do acórdão para edifícios, rodovias e fornecimento | Tributos dependem do município e do regime; as faixas devem ser conferidas com o acórdão antes do primeiro uso em licitação |
| 17/12/2026 | Curva ABC: faixa pelo % acumulado depois de somar o item; o primeiro item é sempre A | Regra da especificação (A até 80%), sem deixar a curva sem faixa A quando um item sozinho passa do limite |
| 17/12/2026 | Mudar a data-base (mês ou regime) emite revisão antes, se houver alteração pendente, e outra depois; item sem preço na nova referência mantém o preço antigo e é listado | A revisão anterior nunca é alterada e nada muda em silêncio |
| 17/12/2026 | Nesta fase todo item vem de composição ou insumo da base oficial; preço digitado e composição própria entram na Fase 3 | Todo preço precisa de origem; as fontes de mercado e as composições HN são da Fase 3 |
| 17/12/2026 | Desfazer cobre a exclusão de itens e etapas (aviso com “Desfazer” e Ctrl+Z); desfazer geral, colar do Excel, edição de várias linhas e Ctrl+K ficam pendentes | Entregar a Fase 2 usável; o histórico de alterações já registra tudo para o desfazer geral |
| 17/12/2026 | Orçamento de 3.030 linhas: o servidor recalcula e devolve tudo em cerca de 0,2 s por edição; a célula mostra o valor na hora e só as linhas alteradas são redesenhadas | Meta de 100 ms da especificação atendida na percepção; resposta parcial do servidor fica como melhoria se a obra-piloto pedir |
| 17/12/2026 | Auditoria de usabilidade da Fase 2: barra lateral só com ícones dentro da obra, abas de fases futuras recolhidas, quantidade editável com um clique ou digitando, lançamento de itens todo pelo teclado, aviso de salvo, itens sem quantidade sinalizados | Pedido do usuário: interface livre, pensada para quem orça todo dia |
