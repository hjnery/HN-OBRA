# Registro de decisões

| Data | Decisão | Motivo |
| --- | --- | --- |
| 16/12/2026 | Python + FastAPI local + interface React/Vite em janela pywebview | Mesma interface serve à futura versão web |
| 16/12/2026 | Dois bancos SQLite: `bases.sqlite` e `obras.sqlite` | Bases oficiais grandes e imutáveis separadas dos dados da HN |
| 16/12/2026 | Dinheiro em `Decimal`; arredondamento centralizado em `hnobra.nucleo.dinheiro` | Total tem de bater com a base oficial ao centavo |
| 16/12/2026 | pywebview como dependência opcional (`[desktop]`) | Testes e CI rodam sem interface gráfica |
| 16/12/2026 | Logo não versionado no repositório até o usuário copiar os arquivos oficiais para `interface/public/marca/` | Regra HN: só o logo original, nunca recriado |
