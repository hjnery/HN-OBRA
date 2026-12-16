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
