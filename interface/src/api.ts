export type Referencia = { base: string; mes: string; uf: string; regime: string; conferidas: number; importado_em: string; calculado?: boolean };
export type Achado = { codigo: number; descricao: string; unidade: string; valor: string | null; classe: string; base: string; mes: string; uf: string; regime: string };
export type ItemAnalitico = { tipo: string; codigo: number | null; descricao: string; unidade: string; coeficiente: string; preco: string | null; atribuido_sp: number;
  trocado?: boolean; preco_oficial?: string | null; classe?: string | null; fonte?: string };
/** Linha de composição do SICRO: seção A equipamento, B mão de obra, C material, D atividade auxiliar, E tempo fixo. */
export type LinhaSicro = ItemAnalitico & { secao: "A" | "B" | "C" | "D" | "E"; total: string; operativa?: string; improdutiva?: string;
  codigo_improdutivo?: number; preco_improdutivo?: string | null };
export type TransporteSicro = { tipo: string; codigo: number; descricao: string; quantidade: string; ln: number | null; rp: number | null; pav: number | null; fe: number | null };
export type SicroAberta = { codigo: number; descricao: string; unidade: string; producao: string; fic: string | null; linhas: LinhaSicro[];
  totais: { equipamento_horario: string; mao_obra_horario: string; execucao: string; fic: string; material: string; auxiliares: string; subtotal: string; tempo_fixo: string; custo: string };
  transporte: TransporteSicro[]; sem_preco: { tipo: string; codigo: number; descricao: string }[];
  /** Insumos sem preço na tabela do DNIT em qualquer nível (ex.: CAP dentro da usinagem), por unidade do serviço. */
  nao_incluso: { codigo: number; descricao: string; unidade: string; quantidade: string }[] };
export type Verificacao = { mes: string; situacao: "disponivel" | "nao_publicado" | "erro"; url: string; detalhe: string; base: string; uf: string };
export type ResultadoImportacao = {
  base: string; mes: string; ufs: string[];
  conferencias: { uf: string; regime: string; conferidas: number; sem_dados: number; divergentes: number; calculado?: boolean }[];
};

async function pedir<T>(url: string, opcoes?: RequestInit): Promise<T> {
  const r = await fetch(url, opcoes);
  if (!r.ok) {
    let msg = `${r.status}`;
    try { msg = (await r.json()).detail ?? msg; } catch { /* resposta sem JSON */ }
    throw new Error(msg);
  }
  return r.json();
}

export const api = {
  referencias: () => pedir<Referencia[]>("/api/bases/referencias"),
  busca: (q: string, tipo: string, uf: string, regime: string, mes?: string, base = "SINAPI") =>
    pedir<Achado[]>(`/api/bases/busca?${new URLSearchParams({ q, tipo, uf, regime, base, ...(mes ? { mes } : {}) })}`),
  composicao: (codigo: number, uf: string, regime: string, mes: string) =>
    pedir<ItemAnalitico[]>(`/api/bases/composicao/${codigo}?${new URLSearchParams({ uf, regime, mes })}`),
  sicro: (codigo: number, uf: string, regime: string, mes: string) =>
    pedir<SicroAberta>(`/api/bases/sicro/${codigo}?${new URLSearchParams({ uf, regime, mes })}`),
  importar: (arquivo: File, ufs: string) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    f.append("ufs", ufs);
    return pedir<ResultadoImportacao>("/api/bases/importar", { method: "POST", body: f });
  },
  importarPlanilha: (arquivo: File) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    return pedir<{ base: string; mes: string; ufs: string[]; insumos: number; composicoes: number; conferidas: number; sem_preco: number }>(
      "/api/bases/importar-planilha", { method: "POST", body: f });
  },
  modeloPlanilha: "/api/bases/modelo-planilha",
  importarUF: (mes: string, uf: string) =>
    pedir<ResultadoImportacao>("/api/bases/importar-uf", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mes, uf }),
    }),
  verificar: () => pedir<Verificacao[]>("/api/bases/verificar"),
  baixar: (mes: string, base = "SINAPI", uf = "") =>
    pedir<ResultadoImportacao>("/api/bases/baixar", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mes, base, uf }),
    }),
};

/** Código como a base publica. SINAPI: o número. SICRO: composição com 7 dígitos ("0307731"); insumo com letra + 4 dígitos
 *  ("M0191" material, "P9824" mão de obra, "E9545" equipamento). Espelha `hnobra.nucleo.codigos.texto`. */
export function cod(base: string | undefined, codigo: number | string | null | undefined): string {
  if (codigo == null) return "";
  if (base !== "SICRO" || typeof codigo !== "number") return String(codigo);
  if (codigo >= 100000) return String(codigo).padStart(7, "0");
  return `${"?EMPEAA"[Math.floor(codigo / 10000)] ?? "?"}${String(codigo % 10000).padStart(4, "0")}`;
}
export const BASES: Record<string, string> = { SINAPI: "SINAPI — edificações (Caixa)", SICRO: "SICRO — infraestrutura e pavimentação (DNIT)" };

export const brl = (v: string | null) =>
  v == null ? "—" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const mesBR = (mes: string) => `${mes.slice(5)}/${mes.slice(0, 4)}`;

export const REGIMES: Record<string, string> = { SD: "Não desonerado", CD: "Desonerado", SE: "Sem encargos" };
export const UFS = ["AC","AL","AM","AP","BA","CE","DF","ES","GO","MA","MG","MS","MT","PA","PB","PE","PI","PR","RJ","RN","RO","RR","RS","SC","SE","SP","TO"];

// ---------------------------------------------------------------- obras e orçamento (Fase 2)

export type Local = { id?: string; nome: string; tipo: string; repeticao: number };
export type OrcamentoResumo = { id: string; tipo: string; base: string; uf: string; mes: string; regime: string };
export type Obra = {
  id: string; nome: string; cliente: string | null; endereco: string | null; municipio: string | null; uf: string;
  tipologia: string; modo: string; situacao: string; area: string | null; pavimentos: number | null; unidades: number | null;
  locais: Local[]; orcamentos: OrcamentoResumo[];
  preco_total?: string; revisao?: string | null; pendente_revisao?: boolean; alterado_em: string; custo_meta?: string;
};
export type Origem = { tipo: "COMPOSICAO" | "INSUMO" | "HN"; base: string; uf: string; mes: string; regime: string; codigo: number | string; composicao_hn_id?: string;
  preco_hn?: { motivo: string; em: string; antes: string } };
export type Linha = {
  id: string; pai: string | null; tipo: "grupo" | "item"; numero: string; nivel: number; descricao: string;
  multiplicador: string; custo_total: string; preco_total: string; preco_total_mao_obra: string; preco_total_material: string;
  origem?: Origem; unidade?: string; quantidade?: string; memoria?: string; bdi_tipo?: string; bdi?: string;
  custo_material?: string; custo_mao_obra?: string; custo_equipamento?: string; custo_unitario?: string;
  preco_unitario?: string; quantidades_local?: { local_id: string; quantidade: string }[];
  venda_id?: string | null; preco_trocado?: boolean;
};
export type LinhaQtd = {
  id: string; pai: string | null; tipo: "grupo" | "item"; numero: string; nivel: number; descricao: string;
  codigo?: string; unidade?: string; quantidade?: string; memoria?: string; quantidades_local?: { local_id: string; quantidade: string }[];
  meta?: { no_id: string; quantidade: string; igual: boolean } | null;
};
export type Quantidades = { obra_id: string; venda_id: string; meta_id: string | null; tem_meta: boolean; linhas: LinhaQtd[];
  so_meta: LinhaQtd[]; divergentes: number; sem_par: number };
export type EstadoCor = "ok" | "atencao" | "erro";
export type AlertaBDI = { componente: string; valor: string; minimo: string; maximo: string; estado: EstadoCor };
export type BDI = Record<string, string> & { tributos: string; bdi: string; perfil: string } &
  { alertas: AlertaBDI[]; faixas: Record<string, string[]> };
export type Orcamento = {
  id: string; obra_id: string; obra_nome: string; tipo: string; base: string; uf: string; mes: string; regime: string;
  arredondamento: string; desconto: string; encargos_horista: string; encargos_mensalista: string; revisao: string | null;
  pendente_revisao: boolean; bdi: Record<"geral" | "diferenciado", BDI>; linhas: Linha[];
  totais: { custo_total: string; valor_bdi: string; preco_total: string; preco_total_mao_obra: string; preco_total_material: string };
  novo_id?: string;
};
export type Revisao = { numero: number; rotulo: string; data: string; motivo: string; custo_total: string; preco_total: string };
export type Diferenca = { id: string; situacao: "incluido" | "excluido" | "alterado"; antes: Linha | null; depois: Linha | null;
  dif_quantidade: string; dif_preco: string; dif_total: string };
export type Comparativo = { de: string; para: string; motivo: string | null; diferencas: Diferenca[]; total_de: string; total_para: string; dif_total: string };
export type Historico = { data: string; entidade: string; descricao: string; campo: string; antes: string | null; depois: string | null; motivo: string | null };
export type LinhaABC = { codigo: number; descricao: string; unidade: string; quantidade: string; valor: string; percentual: string; acumulado: string; faixa: string; classe?: string; preco?: string };
export type CurvaABC = { total: string; linhas: LinhaABC[]; limite_a: string; limite_b: string };
export type RegimeTotal = { custo_total: string; preco_total: string; sem_preco: number; atual: boolean; importado: boolean };

const json = (metodo: string, corpo?: unknown): RequestInit =>
  ({ method: metodo, headers: { "Content-Type": "application/json" }, body: corpo === undefined ? undefined : JSON.stringify(corpo) });

export const obrasApi = {
  listar: () => pedir<Obra[]>("/api/obras"),
  criar: (dados: Record<string, unknown>) => pedir<Obra>("/api/obras", json("POST", dados)),
  obter: (id: string) => pedir<Obra>(`/api/obras/${id}`),
  atualizar: (id: string, dados: Record<string, unknown>) => pedir<Obra>(`/api/obras/${id}`, json("PATCH", dados)),
  excluir: (id: string) => pedir<unknown>(`/api/obras/${id}`, { method: "DELETE" }),
  locais: (id: string, locais: Local[]) => pedir<Obra>(`/api/obras/${id}/locais`, json("PUT", locais)),

  orcamento: (id: string) => pedir<Orcamento>(`/api/orcamentos/${id}`),
  atualizarOrcamento: (id: string, dados: Record<string, unknown>) => pedir<Orcamento>(`/api/orcamentos/${id}`, json("PATCH", dados)),
  lancarAquisicao: (orc: string, dados: { insumo: number; preco: string; fonte: string }) => pedir<Orcamento>(`/api/orcamentos/${orc}/ligantes`, json("POST", dados)),
  buscaGeral: (q: string, obra?: string) => pedir<BuscaGeralR>(`/api/busca?${new URLSearchParams({ q, ...(obra ? { obra_id: obra } : {}) })}`),
  colar: (orc: string, texto: string, pai_id: string, aplicar = false) => pedir<PreviaColar>(`/api/orcamentos/${orc}/colar`, json("POST", { texto, pai_id, aplicar })),
  inserir: (orc: string, dados: Record<string, unknown>) => pedir<Orcamento>(`/api/orcamentos/${orc}/nos`, json("POST", dados)),
  editar: (no: string, dados: Record<string, unknown>) => pedir<Orcamento>(`/api/nos/${no}`, json("PATCH", dados)),
  quantidades: (obra: string) => pedir<Quantidades>(`/api/obras/${obra}/quantidades`),
  igualarQuantidades: (obra: string) => pedir<Quantidades>(`/api/obras/${obra}/quantidades/igualar`, json("POST")),
  mover: (no: string, pai_id: string | null, posicao: number) => pedir<Orcamento>(`/api/nos/${no}/mover`, json("POST", { pai_id, posicao })),
  duplicar: (no: string) => pedir<Orcamento>(`/api/nos/${no}/duplicar`, json("POST")),
  restaurar: (no: string) => pedir<Orcamento>(`/api/nos/${no}/restaurar`, json("POST")),
  excluirNo: (no: string) => pedir<Orcamento>(`/api/nos/${no}`, { method: "DELETE" }),
  analitico: (no: string) => pedir<ItemAnalitico[]>(`/api/nos/${no}/analitico`),
  sicro: (no: string) => pedir<SicroAberta>(`/api/nos/${no}/sicro`),

  salvarBdi: (orc: string, dados: Record<string, Record<string, string>>) => pedir<Orcamento>(`/api/orcamentos/${orc}/bdi`, json("PUT", dados)),
  regimes: (orc: string) => pedir<Record<string, RegimeTotal>>(`/api/orcamentos/${orc}/regimes`),
  revisoes: (orc: string) => pedir<Revisao[]>(`/api/orcamentos/${orc}/revisoes`),
  emitir: (orc: string, motivo: string) => pedir<Revisao>(`/api/orcamentos/${orc}/revisoes`, json("POST", { motivo })),
  comparativo: (orc: string, de: string, para: string) => pedir<Comparativo>(`/api/orcamentos/${orc}/comparativo?${new URLSearchParams({ de, para })}`),
  historico: (orc: string) => pedir<Historico[]>(`/api/orcamentos/${orc}/historico`),
  reajustar: (orc: string, mes: string, regime: string, motivo: string) =>
    pedir<{ orcamento: Orcamento; sem_preco: { numero: string; codigo: number; descricao: string }[] }>(`/api/orcamentos/${orc}/reajustar`, json("POST", { mes, regime, motivo })),
  abc: (orc: string, tipo: string) => pedir<CurvaABC>(`/api/orcamentos/${orc}/abc?tipo=${tipo}`),
  excel: (orc: string, qual: string, opcoes?: Record<string, string>) => `/api/orcamentos/${orc}/excel/${qual}${opcoes ? `?${new URLSearchParams(opcoes)}` : ""}`,
  pdf: (orc: string, qual: string, opcoes?: Record<string, string>) => `/api/orcamentos/${orc}/pdf/${qual}${opcoes ? `?${new URLSearchParams(opcoes)}` : ""}`,

  // Fase 3: meta, margem, composições HN, trocas de preço, mercado e conferência
  criarMeta: (obra: string) => pedir<Obra>(`/api/obras/${obra}/meta`, json("POST")),
  margem: (obra: string) => pedir<Margem>(`/api/obras/${obra}/margem`),
  precoHN: (no: string, dados: { custo_unitario?: string; motivo?: string; remover?: boolean }) =>
    pedir<Orcamento>(`/api/nos/${no}/preco-hn`, json("POST", dados)),
  empreitada: (no: string, dados: { preco: string; fonte: string; motivo: string; justificativa?: string }) =>
    pedir<{ composicao_hn_id: string; orcamento: Orcamento; retirados: { tipo: string; codigo: number; descricao: string; coeficiente: string }[]; mao_obra_restante: string }>(
      `/api/nos/${no}/empreitada`, json("POST", dados)),
  personalizar: (no: string, motivo: string, justificativa: string) =>
    pedir<{ composicao_hn_id: string; orcamento: Orcamento }>(`/api/nos/${no}/personalizar`, json("POST", { motivo, justificativa })),
  trocas: (orc: string) => pedir<Troca[]>(`/api/orcamentos/${orc}/trocas`),
  trocar: (orc: string, trocas: PedidoTroca[], aplicar: boolean, motivo = "") =>
    pedir<ResultadoTroca>(`/api/orcamentos/${orc}/trocas`, json("POST", { trocas, aplicar, motivo })),
  mercado: (orc: string) => pedir<ComparativoMercado>(`/api/orcamentos/${orc}/mercado`),
  conferencia: (orc: string) => pedir<Conferencia>(`/api/orcamentos/${orc}/conferencia`),
  naoIncluso: (orc: string) => pedir<NaoIncluso[]>(`/api/orcamentos/${orc}/nao-incluso`),
};

const comOrc = (orc?: string) => (orc ? `?orcamento=${orc}` : "");
export const hnApi = {
  listar: (termo = "") => pedir<ResumoHN[]>(`/api/composicoes-hn?termo=${encodeURIComponent(termo)}`),
  obter: (id: string, orc?: string) => pedir<ComposicaoHN>(`/api/composicoes-hn/${id}${comOrc(orc)}`),
  criar: (dados: Record<string, unknown>, orc?: string) => pedir<ComposicaoHN>(`/api/composicoes-hn${comOrc(orc)}`, json("POST", dados)),
  salvar: (id: string, dados: Record<string, unknown>, orc?: string) => pedir<ComposicaoHN>(`/api/composicoes-hn/${id}${comOrc(orc)}`, json("PUT", dados)),
  excluir: (id: string) => pedir<unknown>(`/api/composicoes-hn/${id}`, { method: "DELETE" }),
};

export type OrigemHN = "cotacao" | "nota" | "compra" | "mercado" | "mao_obra" | "obra_anterior" | "outro";
export const ORIGENS_HN: Record<OrigemHN, string> = { cotacao: "Cotação", nota: "Nota fiscal", compra: "Compra", mercado: "Mediana de mercado",
  mao_obra: "Mão de obra calculada", obra_anterior: "Obra anterior", outro: "Outro" };
export type CalculoMaoObra = { forma: "hora" | "diaria" | "mensal"; valor: string; encargos: string; horas_dia: string; horas_mes: string };
export type FonteHN = { fornecedor?: string; documento?: string; link?: string; observacao?: string; cidade?: string;
  calculo?: CalculoMaoObra; fontes?: { fornecedor: string; preco: string; data: string; tipo: string }[] };
export type PrecoHNResumo = { id: string; preco: string; origem: OrigemHN; rotulo_origem: string; data: string; validade: string | null; vencido: boolean; fonte: FonteHN };
export type PrecoHN = PrecoHNResumo & { base: string; insumo: number; codigo: string; descricao: string; unidade: string; uf: string;
  situacao: "aprovado" | "proposto"; vigente: boolean; criado_em: string };
export type FuncaoHN = { codigo: number; descricao: string; unidade: string; preco_oficial: string | null; hn: PrecoHN | null };
export type PadroesHN = { encargos: string; horas_dia: string; horas_mes: string };
export const baseHnApi = {
  precos: (filtro: { termo?: string; uf?: string } = {}) =>
    pedir<PrecoHN[]>(`/api/base-hn/precos?${new URLSearchParams({ termo: filtro.termo ?? "", ...(filtro.uf ? { uf: filtro.uf } : {}) })}`),
  salvar: (dados: Record<string, unknown>) => pedir<PrecoHN>("/api/base-hn/precos", json("POST", dados)),
  aprovar: (id: string) => pedir<PrecoHN>(`/api/base-hn/precos/${id}/aprovar`, json("POST", {})),
  excluir: (id: string) => pedir<unknown>(`/api/base-hn/precos/${id}`, { method: "DELETE" }),
  maoObra: (dados: Record<string, unknown>) => pedir<PrecoHN & { preco_oficial: string | null }>("/api/base-hn/mao-obra", json("POST", dados)),
  funcoes: (uf: string, termo = "") => pedir<{ funcoes: FuncaoHN[]; padroes: PadroesHN; referencia: { base: string; uf: string; regime: string; mes: string } | null }>(
    `/api/base-hn/funcoes?${new URLSearchParams({ uf, termo })}`),
  salvarPadroes: (dados: Partial<PadroesHN>) => pedir<PadroesHN>("/api/base-hn/padroes", json("PUT", dados)),
  deMercado: (insumo: number, uf: string) => pedir<PrecoHN>("/api/base-hn/de-mercado", json("POST", { insumo, uf })),
  produtividades: (termo = "") => pedir<{ produtividades: ProdutividadeHN[] }>(`/api/base-hn/produtividades?${new URLSearchParams({ termo })}`)
    .then((r) => r.produtividades),
  salvarProdutividade: (dados: Record<string, unknown>) => pedir<ProdutividadeHN>("/api/base-hn/produtividades", json("POST", dados)),
  aprovarProdutividade: (id: string) => pedir<ProdutividadeHN>(`/api/base-hn/produtividades/${id}/aprovar`, json("POST", {})),
  excluirProdutividade: (id: string) => pedir<unknown>(`/api/base-hn/produtividades/${id}`, { method: "DELETE" }),
  aplicarProdutividade: (orc: string, aplicar: boolean, nos?: string[]) =>
    pedir<PreviaProdutividade>(`/api/orcamentos/${orc}/produtividade`, json("POST", { aplicar, ...(nos ? { nos } : {}) })),
};

export type OrigemProdutividade = "medicao" | "experiencia" | "empreiteiro" | "outro";
export const ORIGENS_PRODUTIVIDADE: Record<OrigemProdutividade, string> = {
  medicao: "Medição em obra", experiencia: "Experiência da equipe", empreiteiro: "Empreiteiro", outro: "Outro" };
export type MaoObraProdutiva = { tipo: string; codigo: number; descricao: string; unidade: string; coeficiente: string; coeficiente_hn: string };
export type ProdutividadeHN = { id: string; base: string; codigo: number; codigo_texto: string; descricao: string; unidade: string;
  produtividade: string; origem: OrigemProdutividade; rotulo_origem: string; data: string; situacao: "aprovado" | "proposto";
  fonte: { obra?: string; documento?: string; observacao?: string }; vigente: boolean; mao_obra: MaoObraProdutiva[] };
export type ItemProdutividade = { no_id: string; descricao: string; codigo: number; unidade: string; quantidade: string; produtividade: string;
  origem: string; data: string; custo_unitario_antes: string; custo_unitario_depois: string; custo_antes: string; custo_depois: string;
  horas_antes: string; horas_depois: string; mao_obra: MaoObraProdutiva[] };
export type PreviaProdutividade = { itens: ItemProdutividade[]; totais: { custo_antes: string; custo_depois: string; horas_antes: string; horas_depois: string };
  orcamento: Orcamento | null };

export const mercadoApi = {
  precos: (filtro: { insumo?: number; termo?: string; base?: string } = {}) =>
    pedir<PrecoMercado[]>(`/api/mercado/precos?${new URLSearchParams({ ...(filtro.insumo ? { insumo: String(filtro.insumo), base: filtro.base ?? "SINAPI" } : {}), termo: filtro.termo ?? "" })}`),
  registrar: (dados: Record<string, unknown>) => pedir<PrecoMercado>("/api/mercado/precos", json("POST", dados)),
  excluirPreco: (id: string) => pedir<unknown>(`/api/mercado/precos/${id}`, { method: "DELETE" }),
  fornecedores: () => pedir<Fornecedor[]>("/api/mercado/fornecedores"),
  salvarFornecedor: (dados: Record<string, unknown>, id?: string) =>
    pedir<Fornecedor>(`/api/mercado/fornecedores${id ? `/${id}` : ""}`, json(id ? "PUT" : "POST", dados)),
  excluirFornecedor: (id: string) => pedir<unknown>(`/api/mercado/fornecedores/${id}`, { method: "DELETE" }),
  cub: () => pedir<Cub[]>("/api/mercado/cub"),
  salvarCub: (dados: Record<string, unknown>) => pedir<Cub>("/api/mercado/cub", json("POST", dados)),
  excluirCub: (id: string) => pedir<unknown>(`/api/mercado/cub/${id}`, { method: "DELETE" }),
};

export type LinhaMargem = { venda_id: string | null; meta_id: string | null; tipo: "grupo" | "item"; numero: string; nivel: number; descricao: string;
  venda: string; meta: string; margem: string; margem_pct: string | null; situacao: "ok" | "so_venda" | "so_meta" };
export type Margem = { venda: string; meta: string; margem: string; margem_pct: string | null; custo_venda: string; bdi_venda: string; linhas: LinhaMargem[] };
export type FonteMercado = { tipo: string; preco: string; data: string; fornecedor: string; documento: string; cidade: string };
export type Troca = { insumo: number; descricao: string; unidade: string; preco: string; preco_oficial: string | null; motivo: string; data: string;
  fonte: { tipo: "mercado" | "base"; fontes?: FonteMercado[]; base?: string; uf?: string; mes?: string; regime?: string } };
export type FontePreco = { fornecedor: string; link: string; documento: string; preco: string; unidade: string; data: string; tipo?: string };
export type PedidoTroca = { insumo: number; fonte: "mercado" | "base" | "remover" | "hn" | "base_hn"; uf?: string; mes?: string; regime?: string;
  preco?: string; motivo?: string; referencias?: FontePreco[] };
export type ResultadoTroca = { aplicado: boolean; total_antes: string; total_depois: string; diferenca: string; preco_antes: string; preco_depois: string;
  itens: { id: string; numero: string; descricao: string; custo_antes: string; custo_depois: string; total_antes: string; total_depois: string }[]; orcamento?: Orcamento };
export type InsumoMercado = { codigo: number | string; descricao: string; unidade: string; classe: string; quantidade: string; preco_oficial: string | null;
  preco_orcamento: string; trocado: boolean; valor_oficial: string; faixa: string; percentual: string; mediana: string | null; fontes: number; fontes_web: number;
  mais_recente: string | null; dif_pct: string | null; estado: EstadoCor | null; desatualizado: boolean; indicativa: boolean; pode_usar: boolean; motivo: string; referencias: FontePreco[];
  hn: PrecoHNResumo | null; pode_usar_hn: boolean };
export type ItemMercado = { id: string; numero: string; codigo: number | string; descricao: string; unidade: string; quantidade: string; custo_oficial: string;
  custo_mercado: string; total_oficial: string; total_mercado: string; dif_pct: string | null; estado: EstadoCor | null };
export type ComparativoMercado = { tipo: string; modo: string; hoje: string; limite_ok: string; limite_atencao: string; meses: number; insumos: InsumoMercado[]; itens: ItemMercado[];
  totais: { oficial: string; mercado: string; diferenca: string; dif_pct: string | null; atual: string; insumos: number; insumos_com_mercado: number; cobertura_pct: string;
    base_hn: string; insumos_com_hn: number; cobertura_hn_pct: string };
  cub: { area: string; custo_m2: string; mes: string | null; projeto: string | null; valor: string | null; dif_pct: string | null } | null };
export type LinhaConferencia = { id: string; numero: string; codigo: number | string; descricao: string; unidade: string; custo: string; custo_oficial: string | null;
  diferenca: string | null; situacao: string; motivo: string };
/** Insumo que as composições consomem mas a base não precifica (SICRO: ligantes betuminosos). */
export type NaoIncluso = { codigo: number; descricao: string; unidade: string; quantidade: string; adquirido: string; falta: string; itens: { id: string; numero: string; descricao: string }[] };
export type Conferencia = { linhas: LinhaConferencia[]; resumo: Record<string, number>; aprovado: boolean };
export type ItemHN = { tipo: "INSUMO" | "COMPOSICAO" | "LIVRE"; codigo: number | null; descricao: string; unidade: string; coeficiente: string;
  preco: string | null; classe: string | null; fonte: string; trocado?: boolean };
export type ComposicaoHN = { id: string; codigo: string; base: string; descricao: string; unidade: string; motivo: string; justificativa: string;
  origem: { base: string; uf: string; mes: string; regime: string; codigo: number } | null;
  referencia: { base: string; uf: string; regime: string; mes: string }; itens: ItemHN[]; custo: string | null; alteracoes: string[];
  usos: { obra_id: string; obra: string; tipo: string }[] };
export type ResumoHN = { id: string; codigo: string; base: string; descricao: string; unidade: string; motivo: string; origem: ComposicaoHN["origem"]; usos: number };
export type PrecoMercado = { id: string; base: string; insumo: number | null; codigo: string | null; descricao: string; unidade: string; preco: string; fonte_tipo: "nf" | "cotacao" | "web";
  fornecedor_id: string | null; fornecedor: string; cidade: string; data: string; documento: string; link: string };
export type Fornecedor = { id: string; nome: string; cnpj: string; cidade: string; contato: string; familias: string };
export type Cub = { id: string; uf: string; mes: string; projeto: string; valor: string };

export const FONTES: Record<string, string> = { nf: "Nota fiscal", cotacao: "Cotação", web: "Pesquisa web" };
export const SITUACOES_CONFERENCIA: Record<string, { rotulo: string; estado: EstadoCor }> = {
  confere: { rotulo: "confere", estado: "ok" }, arredondamento: { rotulo: "arredondamento", estado: "ok" },
  preco_trocado: { rotulo: "preço trocado", estado: "atencao" }, propria: { rotulo: "composição própria", estado: "atencao" },
  sem_referencia: { rotulo: "sem referência", estado: "erro" }, diverge: { rotulo: "diverge", estado: "erro" },
};
/** Data AAAA-MM-DD → DD/MM/AAAA, sem passar por fuso horário. */
export const diaBR = (iso: string | null | undefined) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "—");
export const hojeISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
/** Total de uma linha de composição: coeficiente × preço truncado em 2 casas (regra do SINAPI). */
export const truncar2 = (coef: string, preco: string | null) => (preco == null || coef === "" ? null : Math.trunc(Number(coef.replace(",", ".")) * Number(preco) * 100 + 1e-7) / 100);

export const qtd = (v: string | null | undefined) =>
  v == null || v === "" ? "—" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
export const pct = (v: string | null | undefined) => (v == null ? "—" : `${brl(v)}%`);
export const dataBR = (iso: string) => new Date(iso).toLocaleDateString("pt-BR");

export const TIPOLOGIAS: Record<string, string> = { residencial: "Residencial", comercial: "Comercial", galpao: "Galpão", reforma: "Reforma", pavimentacao: "Pavimentação", outra: "Outra" };
export const MODOS: Record<string, string> = { privado: "Privado", licitacao: "Licitação" };
export const SITUACOES: Record<string, string> = { em_orcamento: "Em orçamento", contratada: "Contratada", em_execucao: "Em execução", encerrada: "Encerrada" };

/** Reaproveita os objetos das linhas que não mudaram, para a planilha só redesenhar o que mudou. */
export function estabilizar(antes: Orcamento | null, novo: Orcamento): Orcamento {
  if (!antes) return novo;
  const velhas = new Map(antes.linhas.map((l) => [l.id, l]));
  return { ...novo, linhas: novo.linhas.map((l) => { const v = velhas.get(l.id); return v && JSON.stringify(v) === JSON.stringify(l) ? v : l; }) };
}

// ---------------------------------------------------------------- Fase 5: planejamento
export type ItemLigado = { id: string; numero: string; descricao: string; fracao: string };
export type Tarefa = {
  id: string; pai_id: string | null; numero: string; nivel: number; tipo: "tarefa" | "marco" | "resumo"; nome: string;
  duracao: number; equipe: number; externa: boolean; curva: "linear" | "inicio" | "fim"; nao_antes: string | null; limite: string | null;
  memoria: string; calculavel: boolean; predecessoras: string; itens: ItemLigado[];
  inicio: string | null; termino: string | null; inicio_tarde: string | null; termino_tarde: string | null;
  folga_total: number | null; folga_livre: number | null; critica: boolean; restricao_domina: boolean;
  custo_meta: string; valor_venda: string; base_inicio?: string; base_termino?: string; desvio_dias?: number;
};
export type Dependencia = { id: string; de: string; para: string; tipo: "TI" | "II" | "TT" | "IT"; defasagem: number; corridos: boolean; de_numero: string; para_numero: string };
export type Feriado = { id: string | null; data: string; nome: string; ambito: string; trabalha: boolean };
export type LinhaBase = { id: string; nome: string; data: string; inicio: string; termino: string; valor_venda: string; custo_meta: string };
export type NaoProgramado = { venda: string; meta: string; itens: number };
export type Plano = {
  obra_id: string; tem_meta: boolean; inicio: string | null;
  calendario: { jornada: string[]; chuva_meses: number[]; chuva_fator: string; produtividade?: string; feriados: Feriado[];
    chuva_sugerida?: { meses: number[]; texto: string } };
  tarefas: Tarefa[]; dependencias: Dependencia[];
  prazo: { inicio: string; termino: string; dias_uteis: number; dias_corridos: number } | null;
  criticas: number; totais: { venda: string; meta: string }; nao_programado: NaoProgramado; itens_livres: ItemLigado[];
  avisos: { tipo: string; tarefa_id: string | null; texto: string }[]; linhas_base: LinhaBase[];
  base?: { id: string; nome: string; inicio: string; termino: string; desvio_dias: number };
  estado: Record<string, unknown>;
};
export type VisaoFF = { periodos: string[]; pct: string[]; acumulado: string[]; acumulado_pct: string[]; total: string; orcamento: string };
export type EtapaFF = { numero: string; nome: string; venda: string[]; meta: string[]; venda_total: string; meta_total: string; venda_pct: string[]; meta_pct: string[] };
export type FisicoFinanceiro = {
  periodo: string; periodos: { inicio: string; fim: string; rotulo: string }[]; etapas: EtapaFF[]; venda: VisaoFF; meta: VisaoFF;
  saldo_acumulado: string[]; nao_programado: NaoProgramado;
};

export type FuncaoEquipe = { nome: string; horas: string; horas_periodos: string[]; pessoas_periodos: number[]; pico: number; media: string };
export type Equipe = {
  periodo: string; periodos: { inicio: string; fim: string; rotulo: string }[]; funcoes: FuncaoEquipe[];
  total: { horas: string; pico: number; media: string; equivalente: string; horas_periodos?: string[]; pessoas_periodos?: number[]; equivalente_periodos?: string[] };
  tarefas: { id: string; numero: string; nome: string; inicio: string; termino: string; dias: number; equipe_cadastrada: number;
    equipe: { funcao: string; horas: string; pessoas: number }[] }[];
  sem_tarefa: { horas: string; itens: number }; sem_mao_de_obra: { numero: string; descricao: string }[]; horas_dia: string | null;
  produtividade?: string;
};
export type Nivelamento = {
  limite: string; pico_antes: string; pico_depois: string; termino_antes: string; termino_depois: string; dias_acima: number; aplicado: boolean;
  movidas: { id: string; numero: string; nome: string; inicio_antes: string; nao_antes: string; inicio_depois: string }[];
};
export type TarefaCritica = {
  id: string; numero: string; nome: string; tipo: string; duracao: number; inicio: string; termino: string; inicio_tarde: string; termino_tarde: string;
  folga_total: number; folga_livre: number; critica: boolean; predecessoras: string; custo_meta: string; externa: boolean;
  estado: "critica" | "quase" | "folga"; ligacao?: string;
};
export type Checagem = { codigo: string; titulo: string; estado: "ok" | "atencao" | "problema"; detalhe: string; o_que_fazer: string; tarefas: string[] };
export type AnalisePlano = {
  resumo: { inicio: string; termino: string; dias_uteis: number; dias_corridos: number; tarefas: number; criticas: number; quase: number;
    pct_criticas: string; pct_custo_critico: string; folga_media: string } | null;
  cadeia: TarefaCritica[]; tarefas: TarefaCritica[]; checagens: Checagem[];
};

export const planoApi = {
  obter: (obra: string, base?: string | null) => pedir<Plano>(`/api/obras/${obra}/planejamento${base ? `?base=${base}` : ""}`),
  gerar: (obra: string, dados: Record<string, unknown>) => pedir<Plano>(`/api/obras/${obra}/planejamento/gerar`, json("POST", dados)),
  restaurar: (obra: string, estado: Record<string, unknown>) => pedir<Plano>(`/api/obras/${obra}/planejamento/estado`, json("PUT", estado)),
  calendario: (obra: string, dados: Record<string, unknown>) => pedir<Plano>(`/api/obras/${obra}/planejamento/calendario`, json("PUT", dados)),
  criarFeriado: (obra: string, dados: Record<string, unknown>) => pedir<Plano>(`/api/obras/${obra}/planejamento/feriados`, json("POST", dados)),
  excluirFeriado: (id: string) => pedir<Plano>(`/api/feriados/${id}`, { method: "DELETE" }),
  criarTarefa: (obra: string, dados: Record<string, unknown>) => pedir<Plano>(`/api/obras/${obra}/planejamento/tarefas`, json("POST", dados)),
  editarTarefa: (id: string, dados: Record<string, unknown>) => pedir<Plano>(`/api/tarefas/${id}`, json("PATCH", dados)),
  excluirTarefa: (id: string) => pedir<Plano>(`/api/tarefas/${id}`, { method: "DELETE" }),
  criarDependencia: (obra: string, dados: Record<string, unknown>) => pedir<Plano>(`/api/obras/${obra}/planejamento/dependencias`, json("POST", dados)),
  editarDependencia: (id: string, dados: Record<string, unknown>) => pedir<Plano>(`/api/dependencias/${id}`, json("PATCH", dados)),
  excluirDependencia: (id: string) => pedir<Plano>(`/api/dependencias/${id}`, { method: "DELETE" }),
  salvarBase: (obra: string, nome: string) => pedir<Plano>(`/api/obras/${obra}/planejamento/linhas-base`, json("POST", { nome })),
  excluirBase: (id: string) => pedir<Plano>(`/api/linhas-base/${id}`, { method: "DELETE" }),
  equipe: (obra: string, periodo: string) => pedir<Equipe>(`/api/obras/${obra}/equipe?periodo=${periodo}`),
  nivelar: (obra: string, limite: string, aplicar = false) => pedir<Nivelamento>(`/api/obras/${obra}/planejamento/nivelar`, json("POST", { limite, aplicar })),
  analise: (obra: string) => pedir<AnalisePlano>(`/api/obras/${obra}/planejamento/analise`),
  fisico: (obra: string, periodo: string) => pedir<FisicoFinanceiro>(`/api/obras/${obra}/fisico-financeiro?periodo=${periodo}`),
  excel: (obra: string, periodo: string) => `/api/obras/${obra}/excel/cronograma?periodo=${periodo}`,
  pdf: (obra: string, periodo: string) => `/api/obras/${obra}/pdf/cronograma?periodo=${periodo}`,
};

export const TIPOS_DEPENDENCIA: Record<string, string> = {
  TI: "Término → início (começa quando a outra termina)", II: "Início → início (começam juntas)",
  TT: "Término → término (terminam juntas)", IT: "Início → término (termina quando a outra começa)" };
const DIA_MS = 86400000;
/** Datas ISO (aaaa-mm-dd) como dias inteiros, sem fuso horário no caminho. */
export const diaNum = (iso: string) => Math.round(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / DIA_MS);
export const numDia = (n: number) => new Date(n * DIA_MS).toISOString().slice(0, 10);
export const diaSemana = (n: number) => (new Date(n * DIA_MS).getUTCDay() + 6) % 7; // 0 = segunda

// ---------------------------------------------------------------- Fase 6: suprimentos, avisos, backup, pacote de troca
export type PrazoEstado = "atrasado" | "7dias" | "14dias" | "adiante";
export type PedidoSugerido = { pedir_em: string; na_obra: string; quantidade: string; percentual: string; saldo: string; prazo: PrazoEstado; valor: string; local?: boolean };
export type PedidoFeito = { id: string; data: string; quantidade: string; fornecedor: string; observacao: string };
export type InsumoSup = {
  base: string; insumo: string; codigo: string; descricao: string; unidade: string; familia: string; familia_nome: string; faixa: "A" | "B" | "C";
  estrategia: string; preco: string; valor: string; total: string; pedido: string; saldo: string; pct_pedido: string; pct_falta: string; sem_data: string;
  parametros: { prazo: number; margem: number; janela: number; lote: string; proprios: string[]; familia_propria: boolean };
  proximos: PedidoSugerido[]; feitos: PedidoFeito[]; semanas: { inicio: string; quantidade: string }[] };
export type Contratacao = { id: string; servico: string; tarefa_id: string | null; tarefa: string | null; antecedencia: number; prazo: number;
  situacao: "a_contratar" | "contratado"; contratado_em: string | null; fornecedor: string; observacao: string; inicio: string | null;
  contratar_em: string | null; prazo_estado: PrazoEstado | null };
export type ItemAgenda = { tipo: "pedido" | "contratacao"; local?: boolean; data: string; prazo: PrazoEstado; na_obra: string; descricao: string; base?: string; insumo?: string;
  codigo?: string; unidade?: string; quantidade?: string; valor?: string; faixa?: string; id?: string; tarefa?: string | null };
export type PlanoSup = {
  obra_id: string; hoje: string; tem_meta: boolean; tem_cronograma: boolean; insumos: InsumoSup[]; contratacoes: Contratacao[]; agenda: ItemAgenda[];
  avisos: { tipo: string; texto: string }[]; familias?: { familia: string; nome: string }[];
  tarefas?: { id: string; numero: string; nome: string; tipo: string }[];
  resumo: { atrasados: number; em_7_dias: number; em_14_dias: number; valor_material: string; valor_pedido: string; pct_pedido: string; insumos: number } };
export type Familia = { familia: string; nome: string; lote_nome: string; prazo: number; margem: number; janela: number; lotes: Record<string, string>;
  perda: string; origem: "padrao" | "editado"; n_obras: number; padrao: { prazo: number; margem: number; janela: number; lotes: Record<string, string> } };

export const supApi = {
  obter: (obra: string) => pedir<PlanoSup>(`/api/obras/${obra}/suprimentos`),
  registrarPedido: (obra: string, dados: Record<string, unknown>) => pedir<PlanoSup>(`/api/obras/${obra}/suprimentos/pedidos`, json("POST", dados)),
  excluirPedido: (id: string) => pedir<PlanoSup>(`/api/pedidos/${id}`, { method: "DELETE" }),
  ajustarInsumo: (obra: string, dados: Record<string, unknown>) => pedir<PlanoSup>(`/api/obras/${obra}/suprimentos/insumo`, json("PUT", dados)),
  criarContratacao: (obra: string, dados: Record<string, unknown>) => pedir<PlanoSup>(`/api/obras/${obra}/suprimentos/contratacoes`, json("POST", dados)),
  editarContratacao: (id: string, dados: Record<string, unknown>) => pedir<PlanoSup>(`/api/contratacoes/${id}`, json("PATCH", dados)),
  excluirContratacao: (id: string) => pedir<PlanoSup>(`/api/contratacoes/${id}`, { method: "DELETE" }),
  familias: () => pedir<Familia[]>("/api/suprimentos/familias"),
  salvarFamilia: (familia: string, dados: Record<string, unknown>) => pedir<Familia[]>(`/api/suprimentos/familias/${familia}`, json("PUT", dados)),
  excel: (obra: string) => `/api/obras/${obra}/excel/suprimentos`,
  pdf: (obra: string) => `/api/obras/${obra}/pdf/suprimentos`,
};

export type Aviso = { chave: string; tipo: string; gravidade: "alto" | "medio" | "baixo"; texto: string; obra_id: string | null; obra: string | null;
  aba?: string; tela?: string; visto: boolean };
export type CopiaBackup = { arquivo: string; data: string; motivo: string; motivo_nome: string; tamanho: number };
export type SituacaoBackup = { pasta: string | null; pasta_ok: boolean; copias: CopiaBackup[]; manter: number; pasta_dados: string;
  restauracao?: { restaurado: CopiaBackup; bancos: string[]; copia_anterior: CopiaBackup } };
export type CalendarioPadrao = { jornada: string[]; chuva_meses: number[]; chuva_fator: string };
export type ModeloSequencia = { id: string; tipologia: string; nome: string; atividades: { nome: string }[];
  dependencias: { de: string; para: string; tipo: string; defasagem: number }[]; alterado_em: string };
export type SituacaoPacote = "entra" | "muda" | "ja_existe" | "manual" | "erro";
export type LinhaPacote = { n: number; situacao: SituacaoPacote; detalhe: string; descricao: string; notas: string[]; etapa?: string; unidade?: string;
  quantidade?: string; confianca?: string; local?: string; observacoes?: string; memoria?: string; codigo?: string | null; composicao?: string; unidade_base?: string;
  preco?: string; fonte?: string; data?: string; cidade?: string; link?: string; fornecedor?: string; insumo_base?: string;
  atividades?: string[]; dependencias?: string[] };
export type PreviaPacote = { tipo: "itens_orcamento" | "precos_mercado" | "modelo_sequencia"; gerado_em: string; aplicado: boolean;
  obra_do_pacote: { id: string | null; nome: string }; resumo: Record<SituacaoPacote, number>; linhas: LinhaPacote[]; novas_etapas?: string[];
  obra?: { id: string; nome: string }; orcamento?: { id: string; tipo: string; base: string; uf: string; mes: string; regime: string } };

export type LinhaColada = { n: number; texto: string; codigo: string; quantidade: string | null; descricao: string; unidade: string;
  custo_unitario: string | null; detalhe: string; situacao: "entra" | "erro" | "ignorada" };
export type PreviaColar = { aplicado: boolean; linhas: LinhaColada[]; resumo: { entra: number; erro: number; ignorada: number }; etapa: string; orcamento?: Orcamento };
export type BuscaGeralR = { obras: { id: string; nome: string; cliente: string | null; municipio: string | null }[];
  itens: { no_id: string; descricao: string; unidade: string; quantidade: string; orcamento: string; obra_id: string; obra: string; codigo: string }[];
  composicoes: Achado[]; insumos: Achado[]; base: { base: string; uf: string; regime: string; mes: string } | null };
export type Limites = { mercado_ok: string; mercado_atencao: string; mercado_meses: number; abc_a: string; abc_b: string };
export type FaixasBdi = Record<"edificios" | "rodovias" | "fornecimento", Record<string, [string, string, string]>> & { proprias: string[] };

export const sistemaApi = {
  avisos: () => pedir<Aviso[]>("/api/avisos"),
  visto: (chave: string) => pedir<Aviso[]>("/api/avisos/visto", json("POST", { chave })),
  rotina: () => pedir<{ backup: string; erro?: string }>("/api/rotina", { method: "POST" }),
  backup: () => pedir<SituacaoBackup>("/api/backup"),
  definirPasta: (pasta: string) => pedir<SituacaoBackup>("/api/backup/pasta", json("PUT", { pasta })),
  fazerBackup: () => pedir<SituacaoBackup>("/api/backup", { method: "POST" }),
  restaurar: (arquivo: string) => pedir<SituacaoBackup>("/api/backup/restaurar", json("POST", { arquivo })),
  calendario: () => pedir<CalendarioPadrao>("/api/configuracoes/calendario"),
  limites: () => pedir<Limites>("/api/configuracoes/limites"),
  salvarLimites: (dados: Record<string, unknown>) => pedir<Limites>("/api/configuracoes/limites", json("PUT", dados)),
  faixasBdi: () => pedir<FaixasBdi>("/api/configuracoes/faixas-bdi"),
  salvarFaixasBdi: (dados: Record<string, unknown>) => pedir<FaixasBdi>("/api/configuracoes/faixas-bdi", json("PUT", dados)),
  salvarCalendario: (dados: Record<string, unknown>) => pedir<CalendarioPadrao>("/api/configuracoes/calendario", json("PUT", dados)),
  modelos: () => pedir<ModeloSequencia[]>("/api/modelos-sequencia"),
  excluirModelo: (id: string) => pedir<ModeloSequencia[]>(`/api/modelos-sequencia/${id}`, { method: "DELETE" }),
  pacote: (arquivo: File, opcoes: { obra_id?: string; orcamento?: string; escolhas?: Record<string, string>; aplicar?: boolean }) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    f.append("obra_id", opcoes.obra_id ?? "");
    f.append("orcamento", opcoes.orcamento ?? "venda");
    f.append("escolhas", JSON.stringify(opcoes.escolhas ?? {}));
    f.append("aplicar", opcoes.aplicar ? "true" : "false");
    return pedir<PreviaPacote>("/api/pacote", { method: "POST", body: f });
  },
  contexto: (obra: string, formato: "json" | "xlsx" = "json") => `/api/obras/${obra}/pacote/contexto?formato=${formato}`,
  resumoSemanal: () => fetch("/api/resumo-semanal").then((r) => r.text()),
};
export const ROTULO_PRAZO: Record<PrazoEstado, { rotulo: string; estado: EstadoCor | "neutro" }> = {
  atrasado: { rotulo: "atrasado", estado: "erro" }, "7dias": { rotulo: "em 7 dias", estado: "atencao" },
  "14dias": { rotulo: "em 14 dias", estado: "ok" }, adiante: { rotulo: "adiante", estado: "neutro" } };

// ---------------------------------------------------------------- projeto, contexto, resumo e leitura com IA
export type Pergunta = { id: string; pergunta: string; motivo: string; resposta: string };
export type Contexto = { obra_id: string; alterado_em: string | null; servico: string; fornecimento: string; padrao: string; contratante: string;
  prazo_desejado: string; inicio_previsto: string; descricao: string; restricoes: string; exclusoes: string; entendimento: string; perguntas: Pergunta[] };
export type Anexo = { id: string; obra_id: string; nome: string; tamanho: number; paginas: number; criado_em: string; tipo?: "projeto" | "arquivo"; planilha?: boolean };
export type MapaPlanilha = Partial<Record<"item" | "codigo" | "base" | "descricao" | "unidade" | "quantidade" | "preco_unitario", number>>;
export type ItemPlanilha = { linha: number; item: string; codigo: string; base: string; descricao: string; unidade: string; quantidade: string;
  preco_unitario: string | null; total: string | null; etapa: string; subetapa: string };
export type LeituraPlanilha = { anexo: Anexo; abas: string[]; aba: string; mapa: MapaPlanilha; inicio: number; guardado: boolean;
  campos: { campo: keyof MapaPlanilha; rotulo: string }[]; colunas: number; linhas: string[][]; total_linhas: number;
  leitura: { itens: ItemPlanilha[]; etapas: { linha: number; item: string; descricao: string }[]; ignoradas: number[]; erros: string[]; total: string } | null };
export type ComparacaoPlanilha = { tipo: "venda" | "meta"; comparado: string;
  linhas: { linha: number; item: string; codigo: string; base: string; descricao: string; unidade: string; quantidade: string; unitario: string | null;
    total: string | null; etapa: string; unidade_diferente: boolean; dif_quantidade_pct: string | null; dif_unitario_pct: string | null;
    nosso: { id: string; numero: string; descricao: string; unidade: string; quantidade: string; unitario: string; total: string } | null }[];
  so_no_orcamento: { id: string; numero: string; codigo: string; descricao: string; unidade: string; quantidade: string; unitario: string; total: string }[];
  totais: { planilha: string; orcamento: string; casados_planilha: string; casados_orcamento: string; dif_casados_pct: string | null; itens_casados: number; itens_planilha: number } };
export type NumerosResumo = { custo_direto: string; preco_venda: string; valor_bdi: string; custo_meta: string; meta_estimado: boolean;
  tributos: string; despesas_indiretas: string; lucro: string; lucro_pct: string | null };
export type Resumo = NumerosResumo & { obra_id: string; venda_id: string; meta_id: string | null; base: string; uf: string; mes: string; regime: string;
  custo_material: string; custo_mao_obra: string; custo_equipamento: string; preco_material: string; preco_mao_obra: string;
  venda: { material: string; mao_obra: string; total: string };
  meta: { material: string; mao_obra: string; equipamento: string; total: string; estimado: boolean };
  bdi_pct: string; lucro_bdi_pct: string; area: string | null; custo_m2: string | null; preco_m2: string | null;
  prazo: { inicio: string; termino: string; dias_uteis: number; dias_corridos: number } | null;
  cub: (CubResumo & { opcoes: CubResumo[] }) | null };
export type CubResumo = { mes: string; projeto: string; valor: string; dif_preco_pct: string | null; dif_custo_pct: string | null };
export type PreviaVendaMeta = { custo_antes: string; preco_antes: string; custo_depois: string; preco_depois: string; itens_mudam: number;
  itens_ligados: number; so_no_meta: string[]; so_na_venda: string[]; orcamento: Orcamento | null };
export type SimulacaoLucro = { alvo: "margem" | "bdi"; valor: string; lucro_bdi: string; bdi: string; antes: NumerosResumo; depois: NumerosResumo; aplicado: boolean };
export type Analise = { entendimento: string; documentos: { disciplina: string; situacao: string; observacao: string }[]; faltando: string[];
  incompatibilidades: string[]; premissas: string[]; perguntas: { pergunta: string; motivo: string }[] };
export type Leitura = { id: string; obra_id: string; etapa: "analisar" | "orcar" | "cotar"; situacao: "rodando" | "aguardando" | "com_claude" | "concluida" | "erro" | "cancelada" | "interrompida";
  modelo: string; erro: string | null; progresso: string | null; tokens_entrada: number; tokens_saida: number; tokens_cache: number; custo_usd: string;
  criado_em: string; alterado_em: string;
  resultado: null | { aviso?: string; paginas?: { arquivo: string; pagina: number; recortes: number }[]; analise?: Analise;
    pacote?: { conteudo: unknown[] }; premissas?: string[]; pendencias?: string[] } };
export type SituacaoChave = { configurada: boolean; origem: "arquivo" | "ambiente" | "perfil" | "nenhuma"; final: string; modelo?: string };

export const OPCOES_CONTEXTO: Record<string, Record<string, string>> = {
  servico: { construcao_nova: "Construção nova", reforma: "Reforma", ampliacao: "Ampliação", reforma_e_ampliacao: "Reforma e ampliação",
    pavimentacao: "Pavimentação / calçamento", manutencao: "Manutenção", outro: "Outro" },
  fornecimento: { material_e_mao_de_obra: "Material e mão de obra", so_mao_de_obra: "Só mão de obra", mao_de_obra_e_parte_do_material: "Mão de obra e parte do material" },
  padrao: { popular: "Popular", normal: "Normal", alto: "Alto" },
  contratante: { privado: "Privado", publico: "Público" },
};


export const projetoApi = {
  ditado: () => pedir<{ aberto: boolean }>("/api/ditado", { method: "POST" }),
  contexto: (obra: string) => pedir<Contexto>(`/api/obras/${obra}/contexto`),
  salvarContexto: (obra: string, dados: Record<string, unknown>) => pedir<Contexto>(`/api/obras/${obra}/contexto`, json("PUT", dados)),
  anexos: (obra: string) => pedir<Anexo[]>(`/api/obras/${obra}/anexos`),
  anexar: (obra: string, arquivo: File) => { const f = new FormData(); f.append("arquivo", arquivo); return pedir<Anexo>(`/api/obras/${obra}/anexos`, { method: "POST", body: f }); },
  arquivo: (anexo: string) => `/api/anexos/${anexo}/arquivo`,
  arquivos: (obra: string) => pedir<Anexo[]>(`/api/obras/${obra}/arquivos`),
  anexarArquivo: (obra: string, arquivo: File) => { const f = new FormData(); f.append("arquivo", arquivo); return pedir<Anexo>(`/api/obras/${obra}/arquivos`, { method: "POST", body: f }); },
  planilha: (anexo: string) => pedir<LeituraPlanilha>(`/api/anexos/${anexo}/planilha`),
  guardarPlanilha: (anexo: string, dados: { aba: string; inicio: number; mapa: MapaPlanilha }) => pedir<LeituraPlanilha>(`/api/anexos/${anexo}/planilha`, json("PUT", dados)),
  compararPlanilha: (anexo: string, orc: string) => pedir<ComparacaoPlanilha>(`/api/anexos/${anexo}/comparar?orcamento=${orc}`),
  levarPlanilha: (anexo: string) => pedir<Leitura>(`/api/anexos/${anexo}/levar`, { method: "POST" }),
  excluirAnexo: (anexo: string) => pedir<unknown>(`/api/anexos/${anexo}`, { method: "DELETE" }),
  resumo: (obra: string) => pedir<Resumo>(`/api/obras/${obra}/resumo`),
  vendaPeloMeta: (obra: string, aplicar: boolean, motivo = "") =>
    pedir<PreviaVendaMeta>(`/api/obras/${obra}/venda-pelo-meta`, json("POST", { aplicar, motivo })),
  lucro: (obra: string, alvo: "margem" | "bdi", valor: string, aplicar = false) =>
    pedir<SimulacaoLucro>(`/api/obras/${obra}/resumo/lucro`, json("POST", { alvo, valor, aplicar })),
  leituras: (obra: string) => pedir<Leitura[]>(`/api/obras/${obra}/leituras`),
  ler: (obra: string, etapa: "analisar" | "orcar") => pedir<Leitura>(`/api/obras/${obra}/ia/${etapa}`, { method: "POST" }),
  pedirAoClaude: (obra: string, etapa: "analisar" | "orcar" | "cotar") => pedir<Leitura>(`/api/obras/${obra}/claude/${etapa}`, { method: "POST" }),
  cancelar: (leitura: string) => pedir<Leitura>(`/api/leituras/${leitura}/cancelar`, { method: "POST" }),
  previa: (leitura: string, escolhas: Record<string, string> = {}) => pedir<PreviaPacote>(`/api/leituras/${leitura}/previa`, json("POST", { orcamento: "venda", escolhas })),
  aplicar: (leitura: string, escolhas: Record<string, string> = {}) => pedir<PreviaPacote>(`/api/leituras/${leitura}/aplicar`, json("POST", { orcamento: "venda", escolhas })),
  chave: () => pedir<SituacaoChave>("/api/ia/chave"),
  gravarChave: (chave: string) => pedir<SituacaoChave>("/api/ia/chave", json("PUT", { chave })),
  apagarChave: () => pedir<SituacaoChave>("/api/ia/chave", { method: "DELETE" }),
  testarChave: () => pedir<{ ok: boolean; mensagem: string }>("/api/ia/chave/testar", { method: "POST" }),
};

export type CalendarioCidade = { uf: string; municipio: string; chuva_meses: number[]; chuva_texto: string;
  feriados: { data: string; nome: string; ambito: string }[]; cidades: string[] };
export const calendarioCidade = (uf: string, municipio: string) =>
  pedir<CalendarioCidade>(`/api/calendario/cidade?uf=${encodeURIComponent(uf)}&municipio=${encodeURIComponent(municipio)}`);

// ---------------------------------------------------------------- acompanhamento da obra
export type EstadoAcomp = "ok" | "atencao" | "problema";
export type TarefaAcomp = { id: string; numero: string; nome: string; custo_meta: string; previsto: string; real: string;
  estado: EstadoAcomp; inicio_base: string | null; termino_base: string | null; inicio: string | null; termino: string | null; medido_em: string | null };
export type GastoReal = { id: string; data: string; descricao: string; categoria: string; rotulo: string; valor: string;
  tarefa_id: string | null; fornecedor: string | null; documento: string | null };
export type Acompanhamento = {
  obra_id: string; corte: string; base: { id: string; nome: string } | null; status_em: string | null;
  indicadores: { meta: string; planejado: string; agregado: string; real: string; idp: string | null; idc: string | null;
    fisico_previsto: string; fisico_real: string; variacao_prazo: string; variacao_custo: string; custo_final: string | null };
  estados: { prazo: EstadoAcomp; custo: EstadoAcomp };
  tarefas: TarefaAcomp[]; curva: { data: string; previsto: string; real: string }[]; curva_prevista: { data: string; previsto: string }[];
  gastos: GastoReal[]; gastos_por_categoria: Record<string, string>; categorias: Record<string, string>;
  projecao: { termino_base: string; termino_atual: string; termino_projetado: string; atraso_dias: number } | null;
};
export type PreviaReprogramacao = { corte: string; termino_antes: string; termino_depois: string; atraso_dias: number };
export const acompApi = {
  obter: (obra: string, corte: string) => pedir<Acompanhamento>(`/api/obras/${obra}/acompanhamento?corte=${corte}`),
  avancar: (obra: string, data: string, avancos: { tarefa_id: string; percentual: string }[]) =>
    pedir<Acompanhamento>(`/api/obras/${obra}/avancos`, json("POST", { data, avancos })),
  gasto: (obra: string, dados: Record<string, unknown>) => pedir<Acompanhamento>(`/api/obras/${obra}/gastos`, json("POST", dados)),
  excluirGasto: (id: string) => pedir<Acompanhamento>(`/api/gastos/${id}`, { method: "DELETE" }),
  previaReprogramar: (obra: string, data: string) => pedir<PreviaReprogramacao>(`/api/obras/${obra}/reprogramar`, json("POST", { data, aplicar: false })),
  reprogramar: (obra: string, data: string) => pedir<Plano>(`/api/obras/${obra}/reprogramar`, json("POST", { data, aplicar: true })),
  pdf: (obra: string, corte: string, observacoes: string) =>
    `/api/obras/${obra}/pdf/andamento?corte=${corte}&observacoes=${encodeURIComponent(observacoes)}`,
};

// ---------------------------------------------------------------- curto prazo: 6 semanas, plano da semana e PPC
export type Prontidao = "pronta" | "restricao" | "vencida";
export type Restricao = { id: string | null; tipo: string; tipo_nome: string; descricao: string; responsavel: string | null;
  prazo: string | null; resolvida_em: string | null; automatica: boolean };
export type TarefaCurto = { id: string; numero: string; nome: string; inicio: string; termino: string; critica: boolean; real: string;
  ativa: boolean[]; restricoes: Restricao[]; prontidao: Prontidao };
export type CompraCurto = { data: string; prazo: string; na_obra: string; descricao: string; quantidade: string; unidade: string; valor: string };
export type CurtoPrazo = { obra_id: string; hoje: string; semanas: { inicio: string; fim: string }[]; tarefas: TarefaCurto[];
  compras: CompraCurto[]; tipos: Record<string, string>;
  resumo: { tarefas: number; prontas: number; restricoes_abertas: number; vencidas: number; compras_atrasadas: number } };
export type Compromisso = { id: string; tarefa_id: string; numero: string; nome: string; descricao: string | null; responsavel: string | null;
  meta: string; real: string; concluido: boolean | null; motivo: string | null; motivo_nome: string | null; observacao: string | null };
export type EstadoPPC = "ok" | "atencao" | "problema";
export type Semana = { obra_id: string; semana: string; fim: string; compromissos: Compromisso[]; ppc: string | null; estado: EstadoPPC;
  sugestoes: { tarefa_id: string; numero: string; nome: string; meta: string; real: string }[]; motivos: Record<string, string> };
export type HistoricoPPC = { semanas: { semana: string; compromissos: number; fechados: number; ppc: string | null; estado: EstadoPPC }[];
  ppc_geral: string | null; estado: EstadoPPC; motivos: { motivo: string; nome: string; vezes: number }[] };

export const curtoApi = {
  obter: (obra: string, inicio: string, semanas: number) =>
    pedir<CurtoPrazo>(`/api/obras/${obra}/curto-prazo?${new URLSearchParams({ inicio, semanas: String(semanas) })}`),
  restricao: (obra: string, dados: Record<string, unknown>) => pedir<{ id: string }>(`/api/obras/${obra}/restricoes`, json("POST", dados)),
  alterarRestricao: (id: string, dados: Record<string, unknown>) => pedir<{ id: string }>(`/api/restricoes/${id}`, json("PATCH", dados)),
  excluirRestricao: (id: string) => pedir<{ obra_id: string }>(`/api/restricoes/${id}`, { method: "DELETE" }),
  semana: (obra: string, semana: string) => pedir<Semana>(`/api/obras/${obra}/semana?semana=${semana}`),
  planejar: (obra: string, semana: string, compromissos: { tarefa_id: string; meta: string; descricao?: string; responsavel?: string }[]) =>
    pedir<Semana>(`/api/obras/${obra}/semana`, json("POST", { semana, compromissos })),
  fechar: (id: string, dados: Record<string, unknown>) => pedir<Semana>(`/api/compromissos/${id}`, json("PATCH", dados)),
  excluir: (id: string) => pedir<Semana>(`/api/compromissos/${id}`, { method: "DELETE" }),
  historico: (obra: string) => pedir<HistoricoPPC>(`/api/obras/${obra}/ppc`),
  planilha: (obra: string, semana: string) => `/api/obras/${obra}/semana/planilha?semana=${semana}`,
  importar: (obra: string, arquivo: File) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    return pedir<Semana>(`/api/obras/${obra}/semana/planilha`, { method: "POST", body: f });
  },
};

// ---------------------------------------------------------------- painel: três sinais por obra
export type Sinal = { estado: "ok" | "atencao" | "problema" | null; valor: string; texto: string; aba: string };
export type Painel = { obra_id: string; nome: string; fase: "orcamento" | "planejada" | "em_obra"; prazo: Sinal; custo: Sinal; compras: Sinal };
export type LinhaBalanco = {
  locais: { id: string; nome: string }[];
  servicos: { nome: string; trechos: { tarefa_id: string; numero: string; local_id: string; inicio: string; termino: string; critica: boolean }[] }[];
  inicio: string | null; termino: string | null;
};

export const cronoExtraApi = {
  msprojectUrl: (obra: string) => `/api/obras/${obra}/msproject`,
  importarMsproject: (obra: string, arquivo: File, substituir: boolean) => {
    const f = new FormData(); f.append("arquivo", arquivo); f.append("substituir", substituir ? "true" : "false");
    return pedir<Plano>(`/api/obras/${obra}/msproject`, { method: "POST", body: f });
  },
  salvarModelo: (obra: string, nome: string, tipologia?: string) =>
    pedir<ModeloSequencia>(`/api/obras/${obra}/modelo-sequencia`, json("POST", { nome, ...(tipologia ? { tipologia } : {}) })),
  linhaBalanco: (obra: string) => pedir<LinhaBalanco>(`/api/obras/${obra}/linha-balanco`),
};

export type SugestaoProdutividade = {
  tarefa_id: string; numero: string; nome: string; equipe: number; inicio_real: string; termino_real: string;
  dias_previstos: string; dias_reais: string; rendimento: string;
  servicos: { codigo: number; codigo_texto: string; descricao: string; atual: string; sugerida: string; base_hn: string | null; levada: boolean }[];
};
export type Foto = { id: string; obra_id: string; nome: string; data: string; legenda: string; tamanho: number };
export const fotosApi = {
  listar: (obra: string) => pedir<Foto[]>(`/api/obras/${obra}/fotos`),
  enviar: (obra: string, arquivo: File, data: string, legenda = "") => {
    const f = new FormData(); f.append("arquivo", arquivo); f.append("data", data); f.append("legenda", legenda);
    return pedir<Foto>(`/api/obras/${obra}/fotos`, { method: "POST", body: f });
  },
  editar: (id: string, dados: Partial<Pick<Foto, "data" | "legenda">>) => pedir<Foto>(`/api/fotos/${id}`, json("PATCH", dados)),
  excluir: (id: string) => pedir<unknown>(`/api/anexos/${id}`, { method: "DELETE" }),
  url: (id: string) => `/api/fotos/${id}`,
};
export const aprendizadoApi = {
  sugestoes: (obra: string) => pedir<{ base: string; fator_obra: string; sugestoes: SugestaoProdutividade[]; aviso?: string }>(`/api/obras/${obra}/aprendizado`),
  levar: (obra: string, servicos: { tarefa_id: string; codigo: number }[]) => pedir<unknown[]>(`/api/obras/${obra}/aprendizado`, json("POST", { servicos })),
};

export const painelApi = {
  obra: (obra: string) => pedir<Painel>(`/api/obras/${obra}/painel`),
  todas: () => pedir<Painel[]>("/api/painel"),
};
