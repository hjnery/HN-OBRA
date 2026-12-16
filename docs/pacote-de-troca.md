# Pacote de troca com o assistente

Formato: JSON com extensão `.hnobra.json` (+ cópia em Excel para leitura). Esquema definitivo e validador na Fase 6.

Envelope comum a todos os tipos:

```json
{
  "formato": "hnobra-pacote",
  "versao": 1,
  "tipo": "itens_orcamento | precos_mercado | modelo_sequencia | nota_fiscal | contexto_obra",
  "gerado_por": "assistente | app",
  "gerado_em": "2026-12-16T16:00:00-03:00",
  "obra": {"id": "uuid ou null", "nome": "texto"},
  "conteudo": []
}
```

Item de `itens_orcamento`:

```json
{
  "etapa": "03 Estrutura", "local": "Pavimento tipo",
  "descricao": "Alvenaria de vedação com bloco cerâmico 9x19x19 cm",
  "unidade": "m2", "quantidade": "412.35",
  "memoria": "Paredes do eixo A ao F, desconto de vãos > 2 m²",
  "composicao_sugerida": {"base": "SINAPI", "uf": "PI", "mes": "2026-11", "codigo": "00000"},
  "confianca": "alta | media | baixa",
  "observacoes": ""
}
```

Quantidades e preços vão como texto decimal (ponto como separador) para não perder precisão.
