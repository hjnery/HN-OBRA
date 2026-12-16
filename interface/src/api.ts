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
  busca: (q: string, tipo: string, uf: string, regime: string) =>
    pedir<Achado[]>(`/api/bases/busca?${new URLSearchParams({ q, tipo, uf, regime })}`),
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
