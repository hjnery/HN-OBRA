# HN OBRA · Especificação técnica v1

HN Engenharia · Dec 16, 2026 · @Henrique Nery · Documento-guia para implementação no Claude Code

## Visão geral

O HN OBRA é o programa interno da HN Engenharia para orçar obras pelas bases oficiais, comparar com o mercado de Teresina e transformar o orçamento em planejamento, cronograma físico-financeiro e plano de compras. Ele roda no desktop (Windows), com banco local, e é construído no Claude Code a partir deste documento.

**Uso:** só interno, por um usuário (o engenheiro responsável). Identidade em petróleo (programa não pago).

**Tipos de obra:** edificações privadas, obras públicas (licitação), reformas e infraestrutura/pavimentação.

**Entradas de um orçamento:** projetos (PDF, DWG, pranchas TQS) analisados pelo assistente, descrição dos serviços ou planilha de quantitativos pronta.

**Fora do escopo da v1:** acompanhamento da obra (medições, notas fiscais, orçado × realizado), versão web e uso por várias pessoas ao mesmo tempo. Estão no roadmap.

### Glossário

| Termo | Significado no HN OBRA |
| --- | --- |
| Base | Tabela oficial de preços: SINAPI, SICRO, SEINFRA-CE, ORSE |
| Data-base | Mês e UF da base usada por um orçamento; fica congelada na obra |
| Orçamento de venda | Preço de referência ou de venda: bases oficiais + encargos + BDI |
| Orçamento meta | Custo que a HN pretende gastar de fato; comanda compras e controle |
| Composição | Serviço formado por insumos e coeficientes (oficial ou própria “HN”) |
| Local | Pavimento, bloco ou unidade; dimensão opcional do item, além da etapa |
| Revisão | Cópia congelada do orçamento (R00, R01…) com motivo e data |
| Plano de suprimentos | O que comprar ou contratar, quando, quanto e quanto ainda falta |
| Assistente | O Claude no Projeto “HN OBRA”, atuando como orçamentista e planejador sênior |

## Princípios e divisão de papéis

O app faz tudo que precisa ser exato e repetível; o assistente faz o que exige leitura e julgamento. Nenhuma conta do orçamento ou do cronograma depende da IA.

| Responsável | Faz |
| --- | --- |
| HN OBRA (app) | Importa e guarda as bases; calcula orçamento, encargos, BDI, curva ABC, caminho crítico, físico-financeiro e plano de suprimentos; guarda revisões; gera Excel e PDF; emite avisos |
| Assistente (Claude) | Define a tipologia; lê projetos, memoriais e planilhas; levanta quantitativos com memória de cálculo; propõe composições e sequência de execução; pesquisa preços de mercado; revisa o resultado; lê notas fiscais em foto ou PDF |
| Engenheiro (usuário) | Aprova composições, preços, parâmetros e revisões; decide o que vai ao cliente ou ao órgão |

Regras que valem em todo o programa:

1. **Rastreabilidade.** Todo preço guarda origem (base, UF, mês, desonerado ou não, código) ou fonte de mercado (fornecedor, data, cidade, documento).
2. **Data-base congelada.** Um orçamento nunca muda sozinho quando sai base nova; atualizar é uma ação explícita que gera nova revisão.
3. **Nada se perde.** Desfazer ilimitado na sessão, revisões congeladas e histórico de alterações com motivo.
4. **Venda e meta separados.** O orçamento de venda é o preço; o meta é o custo real da HN. Compras, controle e aprendizado usam o meta.
5. **Aprendizado com aprovação.** O app sugere parâmetros novos a partir das obras, com média, dispersão e número de obras; só passa a valer com aceite do engenheiro.
6. **Licitação segue a lei.** No modo licitação o preço de referência vem das bases oficiais na ordem legal; mercado é informativo ou cobre item sem referência.

## Arquitetura técnica

O cálculo fica em Python e a interface é web, aberta numa janela desktop; assim a mesma interface vira a versão web depois sem ser refeita. As bibliotecas abaixo são a recomendação inicial; o Claude Code pode trocar uma delas se justificar no registro de decisões do repositório.

| Camada | Escolha | Observação |
| --- | --- | --- |
| Núcleo de cálculo | Python 3.12, `decimal` para dinheiro | Sem `float` em valores monetários; arredondamento por base |
| Serviço local | FastAPI em 127.0.0.1, porta livre | Só aceita conexões da própria máquina |
| Interface | React + TypeScript + Vite | Tabelas com AG Grid Community (licença MIT); Gantt e Linha de Balanço desenhados em SVG próprio |
| Janela desktop | pywebview (WebView2 do Windows) | Abre a interface como programa, com ícone próprio |
| Banco | SQLite (modo WAL) | `bases.sqlite` (preços oficiais) e `obras.sqlite` (obras, mercado, parâmetros) |
| Planilhas | openpyxl | Excel com fórmulas vivas |
| PDF | WeasyPrint (HTML → PDF) | Mesmo CSS dos tokens HN |
| Empacotamento | PyInstaller + instalador | Executável único para Windows |
| Testes | pytest (núcleo) e Playwright (interface) | Ver critérios de aceite |

**Preparação para a versão web.** Toda tabela tem chave UUID, `criado_em`, `alterado_em` e `excluido_em` (exclusão lógica). Isso permite sincronizar desktop e web no futuro sem migração de dados.

**Pastas do repositório (sugestão):**

- `nucleo/` — regras de cálculo puras, sem banco nem interface (orçamento, BDI, ABC, CPM, suprimentos)
- `importadores/` — um módulo por base (SINAPI, SICRO, SEINFRA, ORSE), com testes em arquivos reais
- `dados/` — esquema do banco, migrações e repositórios
- `api/` — FastAPI
- `interface/` — React
- `relatorios/` — modelos de Excel e PDF
- `docs/` — esta especificação, registro de decisões e formato do pacote de troca

**Onde ficam os dados no PC:** `%LOCALAPPDATA%\HN OBRA\` (bancos, cache de downloads, logs). O usuário escolhe a pasta de backup no Google Drive na primeira execução.

## Bases de preços

O app trabalha com o Piauí por padrão e guarda todos os meses importados; outro estado só entra quando o usuário pede. SINAPI e SICRO entram na v1; SEINFRA-CE e ORSE na v1.5.

| Base | Uso | Periodicidade | Região padrão |
| --- | --- | --- | --- |
| SINAPI (Caixa/IBGE) | Edificações e reformas | Mensal | PI |
| SICRO (DNIT) | Infraestrutura de transportes, pavimentação | Trimestral, publicada com atraso | PI |
| SEINFRA-CE | Alternativa regional | Por versão de tabela | CE |
| ORSE | Alternativa regional | Mensal | SE |

### Atualização

1. Ao abrir, o app verifica se há mês novo publicado para cada base e cada UF acompanhada.
2. Havendo, mostra o aviso (“SINAPI 11/2026 disponível”) e só importa com o OK do usuário.
3. O download traz o pacote da fonte. No SINAPI, desde 2025 a Caixa publica os relatórios mensais em dois arquivos ZIP, e o Excel reúne insumos e composições de todas as UF; o importador grava só as UF acompanhadas e descarta o resto.
4. Importa desonerado e não desonerado, insumos, composições (analítico, com coeficientes), percentual de mão de obra, famílias e manutenções.
5. Se o download falhar ou o site mudar, o usuário aponta o ZIP baixado manualmente e o fluxo continua igual.
6. Conferência automática pós-importação: contagem de itens, ausência de preço zerado em composição ativa e uma amostra de composições recalculadas a partir dos insumos, comparadas com o custo publicado. Divergência acima de R$ 0,01 bloqueia a importação e gera relatório.

### Outros estados

- O usuário pede a UF e o mês; o app importa só aquele mês.
- Enquanto houver obra ativa naquela UF, o app passa a acompanhá-la nos meses seguintes.
- Ao encerrar a última obra da UF, o acompanhamento para; os meses já baixados ficam guardados.

### Importadores

- Um importador por base e por layout. Cada layout tem versão e testes com um arquivo real guardado em `importadores/amostras/`.
- Mudança de layout detectada (colunas ausentes ou renomeadas) gera erro claro, nunca importação parcial silenciosa.
- Os cadernos técnicos do SINAPI ficam ligados pelo código da composição (link ou PDF em cache), para abrir o critério de medição direto do item.
- Regra de arredondamento por base, configurável e testada (ex.: truncamento do SINAPI na composição).

## Obra e orçamento

Cada obra tem dois orçamentos ligados: o de venda (referência) e o meta (custo real HN), e cada um tem revisões congeladas. O meta nasce como cópia do de venda e recebe os ajustes de preço, perda, produtividade e equipe.

### Cadastro da obra

- Nome, cliente, endereço, município e UF, tipologia (residencial, comercial, galpão, reforma, pavimentação, outra), área construída, nº de pavimentos e unidades.
- Modo: **privado** ou **licitação** (muda regras de preço e relatórios).
- Data-base: base, UF, mês e regime de encargos (desonerado ou não, escolhido por obra; o app mostra o total nos dois para comparação).
- Locais (opcional): lista de pavimentos, blocos ou unidades, com repetição (ex.: “Tipo × 10”).
- Situação: em orçamento, contratada, em execução, encerrada (define o acompanhamento de UF).

### Estrutura do orçamento

- EAP em até 4 níveis (etapa, subetapa, grupo, item). **Numeração automática:** inserir, mover ou excluir renumera tudo; arrastar itens e subitens entre etapas.
- Cada item tem: código e fonte, descrição, unidade, quantidade, local (opcional), custo unitário (material, mão de obra, equipamento), BDI aplicável e memória de cálculo da quantidade.
- Quantidade por local: o item pode ter a quantidade distribuída entre locais; a soma é a quantidade total.
- Etapa multiplicada: uma etapa pode valer ×N (ex.: 10 casas iguais) sem duplicar itens.
- Modelos de EAP por tipologia, que o assistente propõe e o engenheiro revisa.

### Composições

- Oficiais: abertas no analítico, com coeficientes e preços da data-base.
- **Próprias “HN”:** criadas do zero ou copiadas de uma oficial, com origem registrada (“cópia de SINAPI 87878, coeficiente de perda alterado de X para Y, motivo”). No modo licitação, o app pede justificativa para cada composição própria.
- **Troca em lote:** substituir o preço de um insumo em todas as composições da obra, por outra base ou por cotação, com prévia do impacto no total.
- Busca por código, palavra e família, em todas as bases importadas, com filtro por base e UF.

### Encargos e BDI

- Encargos sociais da base (desonerado ou não), visíveis no relatório.
- BDI calculado pela fórmula do TCU (Acórdão 2622/2013): administração central, seguro e garantia, risco, despesas financeiras, lucro e tributos (PIS, COFINS, ISS do município, CPRB quando desonerado).
- BDI diferenciado para fornecimento de materiais e equipamentos relevantes.
- Alerta de cor e forma quando um componente ou o BDI final sai das faixas de referência. Em obra privada, o alerta é só informativo.

### Revisões e histórico

- “Emitir revisão” congela o orçamento (R00, R01…) com data, motivo e totais.
- Comparativo entre revisões: item a item, com diferença de quantidade, preço e total, e o motivo.
- Histórico de alterações entre revisões (quem, quando, o quê).
- Reajuste para nova data-base gera nova revisão, nunca altera a anterior.

### Curva ABC

- De serviços e de insumos, para venda e meta.
- Faixas padrão A = até 80% do custo acumulado, B = 80–95%, C = restante; limites configuráveis.

### Conferência contra a base oficial

- Relatório que recalcula cada item a partir da base e prova que o custo unitário bate com a referência publicada, apontando o que diverge e por quê (composição própria, preço trocado, arredondamento).
- Obrigatório antes de exportar o pacote de licitação.

## Mercado e regras de licitação

Toda obra tem a aba de mercado, que compara item a item o preço oficial com o preço praticado em Teresina (ou na cidade da obra). A pesquisa ativa se concentra na faixa A da curva ABC; os demais itens usam a base própria quando houver dado.

### Fontes de preço de mercado

| Fonte | Como entra | Peso |
| --- | --- | --- |
| Base própria HN | Notas fiscais e cotações das obras da HN, com data, fornecedor e cidade | Forte |
| Cotação de fornecedor local | Registrada no app; uma já permite usar o preço | Forte |
| Pesquisa web | Feita pelo assistente (pacote de troca ou "Pedir ao Claude") ou digitada, com link e data | Vale para o orçamento; sai da mediana quando há nota ou cotação |
| Índice regional (CUB Sinduscon-PI) | Checagem global do custo por m² | Referência de ordem de grandeza |

### O que a aba mostra

- Por item ou insumo: preço oficial, mediana de mercado, nº de fontes, data da fonte mais recente e diferença em %.
- Estado com cor e forma: verde até ±10%, amarelo de 10% a 25%, vermelho acima de 25% (limites configuráveis).
- Preço de mercado com mais de 6 meses aparece como desatualizado.
- Total da obra a preço oficial × a preço de mercado, e o custo por m² comparado ao CUB.

### Modo privado

- O engenheiro pode levar o preço de mercado para o orçamento de venda ou para o meta, item a item ou em lote, sempre com a fonte registrada.

### Modo licitação

- O preço de referência segue a ordem do art. 23, § 2º, da Lei 14.133/2021: SINAPI ou SICRO primeiro; depois pesquisa especializada, contratações similares e base de notas fiscais.
- A aba de mercado é informativa. Preço de mercado só entra em item sem referência oficial, com no mínimo 3 fontes documentadas no relatório de pesquisa de preços.
- O app bloqueia troca automática de preço oficial por mercado nesse modo.

## Planejamento

O cronograma nasce do orçamento meta: cada item vira tarefa, a produtividade das composições dá a duração e um modelo de sequência por tipologia dá as dependências. O engenheiro ajusta o rascunho em vez de montar do zero. Itens marcados \[v1.5\] ficam para a versão seguinte.

### Geração do cronograma

1. Agrupa itens do orçamento em tarefas (por subetapa × local, ou item a item, à escolha).
2. Calcula a duração pela mão de obra que comanda o serviço (ex.: pedreiro na alvenaria):

```latex
D = \frac{\sum (c_{MO} \cdot Q)}{n \cdot h}
```

onde c\_MO é o coeficiente da mão de obra principal (h/unidade), Q a quantidade, n o nº de profissionais da equipe definida pelo engenheiro e h as horas úteis por dia do calendário. A duração é arredondada para cima em dias e pode ser editada.

3. Aplica o modelo de sequência da tipologia (ex.: fundação → estrutura do pavimento → alvenaria do pavimento → instalações embutidas → reboco). Modelos são propostos pelo assistente e aprovados pelo engenheiro.
4. Calcula o caminho crítico e mostra o rascunho para revisão.

### Motor de cálculo

- Método do caminho crítico (CPM) com dependências TI, II, TT e IT (FS, SS, FF, SF) e defasagem positiva ou negativa em dias.
- Folga total e folga livre por tarefa; caminho crítico destacado.
- Restrições: “não iniciar antes de” e “data limite”, com aviso quando uma restrição rígida domina a lógica.
- Marcos (duração zero) e tarefas-resumo por etapa.
- Linha de base: salvar o plano aprovado para comparar depois.
- Detecção de ciclos (dependência circular) com mensagem clara, nunca laço infinito.

### Calendário

- Padrão: segunda a sexta 8 h, sábado 4 h (configurável por obra).
- Feriados nacionais, do Piauí e de Teresina pré-carregados; outros municípios cadastráveis.
- Período chuvoso (padrão janeiro a maio): fator de redução de produtividade só para tarefas externas (cobertura, fachada, terraplenagem, pavimentação), configurável.

### Tela

- Tabela tipo Excel à esquerda e Gantt à direita, sincronizados.
- Arrastar barra muda datas; arrastar de uma barra a outra cria dependência; tudo recalcula na hora; desfazer ilimitado.
- Zoom por dia, semana, mês.
- &#91;v1.5\] Linha de Balanço sobre os mesmos dados, usando os locais como eixo vertical.
- &#91;v1.5\] Histogramas de mão de obra e equipamentos, a partir dos coeficientes, com nivelamento de equipes.
- &#91;v1.5\] Cenários “e se”: duplicar o plano, mudar equipes ou prazo e comparar prazo, custo e desembolso lado a lado.
- &#91;v1.5\] Verificador de qualidade do cronograma (critérios do tipo DCMA): tarefas sem predecessora ou sucessora, restrições rígidas, defasagens negativas, folgas muito grandes, tarefas longas demais.
- &#91;v1.5\] Importar e exportar arquivo do MS Project (XML).

### Físico-financeiro

- Distribui o custo de cada tarefa nos períodos em que ela ocorre: linear por padrão; curvas “início carregado” e “fim carregado” opcionais.
- Período mensal, quinzenal ou semanal.
- Duas visões: venda (faturamento previsto ao cliente) e meta (desembolso da HN), com saldo acumulado.
- Curva S prevista; percentuais por etapa e por período.
- Mudou quantidade, preço, duração ou dependência: físico-financeiro, curva S e plano de suprimentos se refazem sozinhos.

## Suprimentos

O plano de suprimentos diz, para cada insumo e cada contratação, o que pedir, quando pedir, quanto pedir e quanto ainda falta, a partir do orçamento meta e do cronograma. Na v1 ele é o plano; na v2 passa a comparar com as compras reais e a aprender com elas.

### Cálculo da necessidade

1. Para cada tarefa, a quantidade de cada insumo de material é o coeficiente da composição × a quantidade do serviço × (1 + perda do insumo), distribuída ao longo da duração da tarefa.
2. Somando as tarefas, o app obtém a curva de consumo de cada insumo por semana.
3. A data do pedido = data em que o material precisa estar na obra − prazo de entrega − margem de segurança.
4. A quantidade do pedido cobre a janela de consumo definida para a família (ex.: 2 semanas), arredondada para o lote de compra (saco, barra de 12 m, milheiro, m³ de caminhão).
5. Resultado por insumo: lista de pedidos com data, quantidade, % do total e saldo a comprar.

**Exemplo:** cimento, 1.000 sacos na obra. Pedido 1: 200 sacos (20%), faltam 800. Pedido 2: 300 sacos (30%), faltam 500. O painel mostra sempre o total previsto, o já pedido, o saldo e a % que falta.

### Estratégia por curva ABC

| Faixa | Tratamento |
| --- | --- |
| A | Compra programada com antecedência maior, cotação com 3 fornecedores, negociação por volume e entregas parceladas |
| B | Compra por etapa da obra |
| C | Compras agrupadas por período (ex.: mensal) |

### Contratações

- Além dos insumos, o plano inclui empreiteiros e serviços: data de contratar = início da tarefa − antecedência de contratação − prazo de fabricação ou mobilização.
- Exemplos: esquadria sob medida (medir, fabricar, instalar), elevador, estrutura metálica, concreto usinado (programação com a usina), impermeabilização, empreiteiro de reboco.

### Parâmetros por família

O app vem com parâmetros iniciais por família de insumo. São propostas para calibrar com as obras da HN, todas editáveis.

| Família | Prazo de entrega (dias) | Lote | Perda inicial |
| --- | --- | --- | --- |
| Cimento e argamassa industrializada | 2 | saco | da composição |
| Areia e brita | 1 | m³ (caminhão) | da composição |
| Aço (corte e dobra) | 10 | kg por bitola | da composição |
| Blocos e tijolos | 5 | milheiro ou palete | da composição |
| Concreto usinado | 2 (programação) | m³ | da composição |
| Revestimento cerâmico | 10 | caixa (m²) | da composição |
| Louças e metais | 10 | unidade | 0% |
| Esquadrias sob medida | 40 | conjunto | 0% |
| Estrutura metálica | 45 | conjunto | da composição |
| Elevador | 120 | unidade | 0% |

### Aprendizado \[v2\]

- Compras reais entram por XML da NF-e, por foto ou PDF da nota lida pelo assistente (conferida pelo engenheiro antes de gravar) ou digitadas.
- O app compara previsto × comprado × aplicado e calcula, por família: prazo de entrega real, perda real, consumo real por unidade de serviço e preço pago.
- A cada obra encerrada, sugere novos parâmetros mostrando média, dispersão e nº de obras; o engenheiro aceita ou não.
- Os preços pagos alimentam a base própria de mercado.

## Avisos, backup e troca com o assistente

O próprio app gera os avisos e os backups, porque o banco é local; o assistente conversa com o app por arquivos de troca na v1 e por conector direto depois.

### Avisos

- Painel de pendências na tela inicial e notificação do Windows.
- v1: base nova disponível; pedidos e contratações a fazer nos próximos 7 e 14 dias; revisão com alterações não emitida; orçamento de licitação sem conferência contra a base.
- v2: lançar notas fiscais; informar avanço físico da semana; pedido atrasado; desvio de custo acima do limite.
- Resumo semanal: o app grava `resumo-semanal.md` na pasta de backup do Google Drive. Uma tarefa agendada no Claude lê esse arquivo e manda o lembrete ao celular.

### Backup

- Cópia diária dos bancos (API de backup do SQLite, sem corromper arquivo em uso) para a pasta escolhida no Google Drive.
- Guarda as últimas 30 cópias; restauração pelo próprio app.
- Cópia extra antes de importar base e antes de emitir revisão.

### Pacote de troca com o assistente (v1)

Arquivo JSON (`*.hnobra.json`), com uma cópia em Excel para leitura humana. Tipos de pacote:

| Tipo | Quem gera | Conteúdo |
| --- | --- | --- |
| `itens_orcamento` | Assistente | Etapa, local, descrição, unidade, quantidade, memória de cálculo, composição sugerida (base e código), grau de confiança e observações |
| `precos_mercado` | Assistente | Insumo, preço, unidade, fonte, link, data, cidade |
| `modelo_sequencia` | Assistente | Tipologia, atividades padrão e dependências com defasagem |
| `nota_fiscal` | Assistente \[v2\] | Dados lidos de foto ou PDF de NF, para conferência |
| `contexto_obra` | App | Orçamento, cronograma e suprimentos resumidos, para o assistente revisar |

Regras: o app valida o esquema, mostra prévia com o que entra, o que muda e o que tem erro, e só aplica após confirmação. Itens com composição inexistente na data-base ficam marcados para escolha manual. O esquema é versionado e documentado em `docs/pacote-de-troca.md`.

### Conector direto (depois da v1)

Servidor MCP local que expõe leitura das bases e das obras e escrita controlada (lançar itens, preços, notas), para o assistente operar o app pela conversa. Toda escrita passa pela mesma validação e prévia do pacote de troca.

## Saídas e relatórios

Todo relatório sai em Excel editável (com fórmulas vivas) e em PDF no padrão HN, com responsável técnico Henrique Nery, CREA RNP 0711938121, data-base e revisão no cabeçalho.

| Relatório | Versão |
| --- | --- |
| Orçamento sintético (com e sem BDI; com separação de material e mão de obra) | v1 |
| Orçamento analítico (composições abertas) | v1 |
| Resumo por etapa e por local | v1 |
| Composição do BDI e encargos sociais | v1 |
| Curva ABC de serviços e de insumos | v1 |
| Comparativo oficial × mercado | v1 |
| Comparativo venda × meta (margem por item e etapa) | v1 |
| Comparativo entre revisões | v1 |
| Conferência contra a base oficial | v1 |
| Cronograma (Gantt) e caminho crítico | v1 |
| Cronograma físico-financeiro e curva S | v1 |
| Plano de suprimentos (pedidos, contratações, saldo a comprar) | v1 |
| Painel do cliente (curva S, marcos, caminho crítico, resumo de custo) | v1.5 |
| Pacote de licitação: sintético, analítico, BDI, encargos, cronograma, memória de cálculo e pesquisa de preços | v1.5 |
| Planilha no formato dos portais de compras públicas | v1.5 |
| Linha de Balanço e histogramas | v1.5 |
| Arquivo para MS Project (XML) | v1.5 |
| Orçado × realizado, medições, PPC | v2 |

Regras de Excel: fórmulas reais (quantidade × preço, somatórios, BDI), valores de entrada destacados e uma aba de parâmetros; abrir no Excel sem erro de fórmula é critério de aceite.

## Interface e padrão visual HN

A interface segue o HN Sistema v3.3 (`hn-tokens.css`, pasta “HN Engenharia · Design System” no Google Drive), em petróleo, e prioriza trabalhar rápido em tabelas, como numa planilha.

### Padrão visual

- Tokens v3.3 copiados para `interface/estilos/hn-tokens.css`; nenhuma cor ou fonte fora deles.
- Petróleo como cor de sinal (programa não pago). Topo e abertura sempre escuros, com a faixa HN.
- Archivo nos títulos; IBM Plex Sans no texto; IBM Plex Mono, tabular, em todos os números.
- Tema claro ou escuro conforme o Windows.
- Estados sempre com cor e forma: verde + círculo, amarelo + triângulo, vermelho + quadrado.
- Ícones Lucide; ícone próprio do HN OBRA, único, que não se confunda com os outros programas HN.
- Logo: somente os arquivos oficiais (positivo e negativo), nunca redesenhado.
- Movimento só nos gráficos (curva S que se desenha, transição ao mudar dados), respeitando “reduzir animações”.

### Telas

1. **Início:** painel de pendências, obras recentes, bases e meses disponíveis.
2. **Obra**, com abas: Dados · Orçamento de venda · Orçamento meta · Mercado · BDI e encargos · Planejamento · Físico-financeiro · Suprimentos · Revisões · Relatórios.
3. **Bases:** UF e meses importados, importação, busca de insumos e composições, composições próprias HN.
4. **Mercado:** base própria de preços, fornecedores e cotações.
5. **Configurações:** calendários, parâmetros por família, faixas de BDI e de alerta, pasta de backup, modelos de EAP e de sequência.

### Usabilidade (contra as queixas comuns dos concorrentes)

- Edição direta na célula; colar do Excel; editar várias linhas de uma vez.
- Atalhos: `Insert` novo item, `Ctrl+D` duplicar, `Ctrl+Z`/`Ctrl+Y`, `F2` editar, `Ctrl+K` busca geral (composição, insumo, item, tela).
- Totais da obra sempre visíveis no rodapé (custo, BDI, venda, meta, margem).
- Salvamento automático; nenhum trabalho se perde ao fechar.
- Sem janelas empilhadas: detalhes abrem em painel lateral.
- Resposta da tabela abaixo de 100 ms para editar uma célula num orçamento de 3.000 itens.

## Modelo de dados

São dois bancos: `bases.sqlite` guarda os preços oficiais imutáveis por mês; `obras.sqlite` guarda tudo que a HN cria. Toda tabela tem `id` (UUID), `criado_em`, `alterado_em` e `excluido_em`. Os nomes abaixo são a referência; campos de apoio ficam a critério da implementação.

### bases.sqlite

| Entidade | Campos principais |
| --- | --- |
| `referencia` | base, UF, mês, regime (desonerado ou não), layout do importador, data da importação, hash do arquivo de origem |
| `insumo` | referencia, código, descrição, unidade, preço, tipo (material, mão de obra, equipamento), família |
| `composicao` | referencia, código, descrição, unidade, custo publicado, % de mão de obra, grupo, link do caderno técnico |
| `composicao_item` | composicao, insumo ou composição auxiliar, coeficiente |
| `regra_arredondamento` | base, etapa do cálculo, casas decimais, modo (arredondar ou truncar) |

### obras.sqlite

| Entidade | Campos principais |
| --- | --- |
| `obra` | nome, cliente, endereço, município, UF, tipologia, modo (privado, licitação), situação, área, pavimentos |
| `local` | obra, nome, tipo (pavimento, bloco, unidade), ordem, repetição |
| `orcamento` | obra, tipo (venda, meta), data-base (base, UF, mês, regime), BDI, revisão atual |
| `revisao` | orcamento, número (R00…), data, motivo, totais, cópia congelada |
| `item_eap` | orcamento, pai, nível, ordem, numeração calculada, descrição, multiplicador de etapa |
| `item_orcamento` | item\_eap, origem (base e código ou composição HN), unidade, quantidade, memória de cálculo, custo unitário (material, mão de obra, equipamento), BDI aplicável, item de venda correspondente (no meta) |
| `quantidade_local` | item\_orcamento, local, quantidade |
| `composicao_hn` e `composicao_hn_item` | cópia ou criação própria, origem, motivo, justificativa |
| `bdi` | orcamento, componentes, tributos, tipo (geral, diferenciado) |
| `historico_alteracao` | entidade, campo, valor antes e depois, motivo, data |
| `preco_mercado` | insumo (código de referência ou descrição), preço, unidade, fonte (NF, cotação, web), fornecedor, cidade, data, documento |
| `fornecedor` | nome, CNPJ, cidade, contato, famílias atendidas |
| `tarefa` | obra, itens do orçamento meta ligados, local, duração, equipe, datas cedo e tarde, folgas, externa (sim ou não), restrição |
| `dependencia` | predecessora, sucessora, tipo (TI, II, TT, IT), defasagem |
| `calendario` e `feriado` | jornada por dia da semana, feriados, período chuvoso e fator |
| `linha_base` | obra, data, cópia das datas e custos |
| `modelo_eap` e `modelo_sequencia` | tipologia, atividades e dependências padrão |
| `parametro_familia` | família, prazo de entrega, lote, janela de consumo, perda, origem (padrão ou calibrado), nº de obras |
| `pedido_previsto` | obra, insumo, data do pedido, data de necessidade, quantidade, % do total |
| `contratacao_prevista` | obra, serviço, data de contratar, antecedência, prazo de fabricação |
| `aviso` | tipo, obra, data, situação (aberto, visto, resolvido) |
| `compra_real` e `nota_fiscal` \[v2\] | fornecedor, data, itens, quantidades, preços, chave da NF-e, pedido previsto ligado |
| `avanco_fisico` \[v2\] | tarefa, data, % executado |

## Roadmap e fases de implementação

A v1 é implementada em sete fases, cada uma termina com algo usável e testado; só se passa à seguinte com os critérios da fase atendidos.

| Fase | Entrega | Pronto quando |
| --- | --- | --- |
| 0. Fundação | Repositório, estrutura de pastas, `CLAUDE.md` com as regras deste documento, tokens HN, janela desktop abrindo, testes rodando | App abre com a faixa HN e os testes passam |
| 1. Base SINAPI | Download, importação PI (desonerado e não), conferência pós-importação, busca de insumos e composições, UF sob demanda | Mês real do SINAPI-PI importado e conferido contra o custo publicado |
| 2. Orçamento de venda | Obra, locais, EAP com numeração automática, itens, composições oficiais, encargos, BDI TCU, curva ABC, revisões, Excel sintético e analítico | Orçamento-teste de casa térrea bate com o cálculo manual de referência |
| 3. Meta e mercado | Orçamento meta, composições HN, troca em lote, aba de mercado, cotações, conferência contra a base, PDF padrão HN | Margem venda × meta e comparativo de mercado corretos no teste |
| 4. Base SICRO | Importador SICRO-PI e uso em orçamento de pavimentação | Orçamento-teste de pavimentação conferido |
| 5. Planejamento | Geração do cronograma, CPM, Gantt editável, calendário de Teresina, linha de base, físico-financeiro, curva S | Caminho crítico de rede-teste igual ao resultado de referência |
| 6. Suprimentos e entrega | Plano de compras e contratações, avisos, backup no Drive, resumo semanal, pacote de troca, instalador | Obra-piloto real da HN orçada e planejada de ponta a ponta |

### v1.5

Linha de Balanço; histogramas e nivelamento; cenários “e se”; verificador de qualidade do cronograma; importar e exportar MS Project (XML); pacote de licitação e planilha dos portais; painel do cliente; SEINFRA-CE e ORSE; transporte e DMT (momento de transporte do SICRO por material e distância).

### v2

Acompanhamento: avanço físico, medições, orçado × realizado, curva S prevista × real e reprogramação; compras reais por XML de NF-e, foto ou digitação; lookahead de 4 a 6 semanas com restrições; programação semanal com PPC; aprendizado de parâmetros; conector direto (MCP) com o assistente.

### Depois

Versão web sincronizada com o desktop.

## Critérios de aceite e testes

O núcleo de cálculo é escrito com teste primeiro, e nenhuma fase é dada como pronta sem rodar os testes e ler o resultado.

### Testes obrigatórios do núcleo

- [ ] Importação: arquivo real do SINAPI-PI importado; amostra de 50 composições recalculadas a partir dos insumos bate com o custo publicado (tolerância R$ 0,01).
- [ ] Arredondamento: regras por base testadas com casos-limite (x,xx5; truncamento).
- [ ] Orçamento: total de um orçamento-teste igual ao de uma planilha de referência montada à mão.
- [ ] BDI: fórmula do TCU com valores conhecidos; alerta dispara fora da faixa.
- [ ] Numeração: inserir, mover e excluir itens mantém a numeração correta em 4 níveis.
- [ ] Revisões: emitir revisão não altera a anterior; comparativo aponta exatamente as diferenças.
- [ ] Curva ABC: classificação correta em conjunto conhecido.
- [ ] CPM: rede-teste com os quatro tipos de dependência e defasagens dá as mesmas datas e folgas de um cálculo de referência; ciclo detectado.
- [ ] Calendário: feriados de Teresina e fator de chuva aplicados só às tarefas externas.
- [ ] Físico-financeiro: soma dos períodos = total do orçamento (venda e meta), sem diferença de centavos.
- [ ] Suprimentos: exemplo do cimento (1.000 sacos; 200 + 300; faltam 500) e arredondamento por lote.
- [ ] Modo licitação: troca automática por preço de mercado bloqueada.
- [ ] Pacote de troca: arquivo inválido é recusado com mensagem clara; válido mostra prévia antes de aplicar.

### Aceite da v1

- [ ] Uma obra real da HN orçada (venda e meta), planejada e com plano de compras, feita de ponta a ponta no app.
- [ ] Excel abre sem erro de fórmula; PDF no padrão HN conferido visualmente.
- [ ] Backup diário no Drive restaurado com sucesso em outro computador.
- [ ] Instalador roda num Windows limpo sem instalar nada à parte.
- [ ] Interface testada no Google Chrome (versão de desenvolvimento) e na janela desktop.

## Referências

- [SINAPI — Caixa (relatórios mensais a partir de 2025)](https://www.caixa.gov.br/poder-publico/modernizacao-gestao/sinapi/paginas/default.aspx)
- [SINAPI: a referência para o seu orçamento de obra — apresentação Caixa, jun/2025](https://www.gov.br/transferegov/pt-br/noticias/eventos/fntu/x-fntu/apresentacoes/evento-016-sinapi-a-referencia-para-o-seu-orcamento-de-obra.pdf)
- [CBIC e Caixa discutem atualização do SINAPI após redução da jornada e reforma tributária (out/2026)](https://cbic.org.br/infraestrutura/2026/10/26/cbic-e-caixa-discutem-atualizacao-do-sinapi-apos-reducao-da-jornada-de-trabalho-e-reforma-tributaria/)
- [TCU — Orçamento detalhado do custo global da obra (art. 23, § 2º, Lei 14.133/2021)](https://licitacoesecontratos.tcu.gov.br/4-4-3-6-orcamento-detalhado-do-custo-global-da-obra/)
- [Art. 23 da Lei 14.133/2021](https://www.legjur.com/legislacao/art/lei_00141332021-23)
- [Boletim SIEC jan/2025 — periodicidade e defasagem do SICRO](https://www.cptm.sp.gov.br/licitacoes/BoletimSiec/2025-01%20-%20Janeiro%20-%20Boletim%20SIEC.pdf)
- [OrçaFascio — Gestão de bases próprias (arredondamento por fonte)](https://www.orcafascio.com/modulos-e-plugins/gestao-de-bases-proprias)
- [OrçaFascio — Bases adicionais](https://www.orcafascio.com/modulos-e-plugins/bases-adicionais)
- [Reclamações de usuários do OrçaFascio — Reclame Aqui](https://www.reclameaqui.com.br/empresa/orcafascio/lista-reclamacoes/)
- [Prevision — Gantt e Linha de Balanço](https://sienge.com.br/mrproduct/prevision-obras/)
- [MS Project ou software de planejamento de obras — Sienge](https://sienge.com.br/blog/ms-project-ou-software-de-planejamento-de-obras/)
- [Last Planner System — Prevision](https://sienge.com.br/prevision-obras/blog/last-planner-system/)
- [Compras de itens da curva A — Sienge](https://sienge.com.br/blog/compras-de-itens-da-curva-a/)
- [HN Sistema v3 · Design System](https://claude.ai/artifact/61n2Lnbyw9QLqF5Rdk6Vh8)
