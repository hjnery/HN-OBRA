export type Referencia = { base: string; mes: string; uf: string; regime: string; conferidas: number; importado_em: string };
export type Achado = { codigo: number; descricao: string; unidade: string; valor: string | null; classe: string; mes: string; uf: string; regime: string };
export type ItemAnalitico = { tipo: string; codigo: number; descricao: string; unidade: string; coeficiente: string; preco: string | null; atribuido_sp: number };
export type Verificacao = { mes: string; situacao: "disponivel" | "nao_publicado" | "erro"; url: string; detalhe: string };
export type ResultadoImportacao = {
  base: string; mes: string; ufs: string[];
  conferencias: { uf: string; regime: string; conferidas: number; sem_dados: number; divergentes: number }[];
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
  busca: (q: string, tipo: string, uf: string, regime: string, mes?: string) =>
    pedir<Achado[]>(`/api/bases/busca?${new URLSearchParams({ q, tipo, uf, regime, ...(mes ? { mes } : {}) })}`),
  composicao: (codigo: number, uf: string, regime: string, mes: string) =>
    pedir<ItemAnalitico[]>(`/api/bases/composicao/${codigo}?${new URLSearchParams({ uf, regime, mes })}`),
  importar: (arquivo: File, ufs: string) => {
    const f = new FormData();
    f.append("arquivo", arquivo);
    f.append("ufs", ufs);
    return pedir<ResultadoImportacao>("/api/bases/importar", { method: "POST", body: f });
  },
  importarUF: (mes: string, uf: string) =>
    pedir<ResultadoImportacao>("/api/bases/importar-uf", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mes, uf }),
    }),
  verificar: () => pedir<Verificacao[]>("/api/bases/verificar"),
  baixar: (mes: string) =>
    pedir<ResultadoImportacao>("/api/bases/baixar", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mes }),
    }),
};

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
  preco_total?: string; revisao?: string | null; pendente_revisao?: boolean; alterado_em: string;
};
export type Origem = { tipo: "COMPOSICAO" | "INSUMO"; base: string; uf: string; mes: string; regime: string; codigo: number };
export type Linha = {
  id: string; pai: string | null; tipo: "grupo" | "item"; numero: string; nivel: number; descricao: string;
  multiplicador: string; custo_total: string; preco_total: string; preco_total_mao_obra: string; preco_total_material: string;
  origem?: Origem; unidade?: string; quantidade?: string; memoria?: string; bdi_tipo?: string; bdi?: string;
  custo_material?: string; custo_mao_obra?: string; custo_equipamento?: string; custo_unitario?: string;
  preco_unitario?: string; quantidades_local?: { local_id: string; quantidade: string }[];
};
export type EstadoCor = "ok" | "atencao" | "erro";
export type AlertaBDI = { componente: string; valor: string; minimo: string; maximo: string; estado: EstadoCor };
export type BDI = Record<string, string> & { tributos: string; bdi: string; perfil: string } &
  { alertas: AlertaBDI[]; faixas: Record<string, string[]> };
export type Orcamento = {
  id: string; obra_id: string; obra_nome: string; tipo: string; base: string; uf: string; mes: string; regime: string;
  arredondamento: string; encargos_horista: string; encargos_mensalista: string; revisao: string | null;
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
  inserir: (orc: string, dados: Record<string, unknown>) => pedir<Orcamento>(`/api/orcamentos/${orc}/nos`, json("POST", dados)),
  editar: (no: string, dados: Record<string, unknown>) => pedir<Orcamento>(`/api/nos/${no}`, json("PATCH", dados)),
  mover: (no: string, pai_id: string | null, posicao: number) => pedir<Orcamento>(`/api/nos/${no}/mover`, json("POST", { pai_id, posicao })),
  duplicar: (no: string) => pedir<Orcamento>(`/api/nos/${no}/duplicar`, json("POST")),
  restaurar: (no: string) => pedir<Orcamento>(`/api/nos/${no}/restaurar`, json("POST")),
  excluirNo: (no: string) => pedir<Orcamento>(`/api/nos/${no}`, { method: "DELETE" }),
  analitico: (no: string) => pedir<ItemAnalitico[]>(`/api/nos/${no}/analitico`),

  salvarBdi: (orc: string, dados: Record<string, Record<string, string>>) => pedir<Orcamento>(`/api/orcamentos/${orc}/bdi`, json("PUT", dados)),
  regimes: (orc: string) => pedir<Record<string, RegimeTotal>>(`/api/orcamentos/${orc}/regimes`),
  revisoes: (orc: string) => pedir<Revisao[]>(`/api/orcamentos/${orc}/revisoes`),
  emitir: (orc: string, motivo: string) => pedir<Revisao>(`/api/orcamentos/${orc}/revisoes`, json("POST", { motivo })),
  comparativo: (orc: string, de: string, para: string) => pedir<Comparativo>(`/api/orcamentos/${orc}/comparativo?${new URLSearchParams({ de, para })}`),
  historico: (orc: string) => pedir<Historico[]>(`/api/orcamentos/${orc}/historico`),
  reajustar: (orc: string, mes: string, regime: string, motivo: string) =>
    pedir<{ orcamento: Orcamento; sem_preco: { numero: string; codigo: number; descricao: string }[] }>(`/api/orcamentos/${orc}/reajustar`, json("POST", { mes, regime, motivo })),
  abc: (orc: string, tipo: string) => pedir<CurvaABC>(`/api/orcamentos/${orc}/abc?tipo=${tipo}`),
  excel: (orc: string, qual: string) => `/api/orcamentos/${orc}/excel/${qual}`,
};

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
