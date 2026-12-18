import { useEffect, useMemo, useRef, useState } from "react";
import { Database, HardHat, LayoutGrid, ListTree, Search } from "lucide-react";
import { brl, cod, mesBR, obrasApi, qtd, type BuscaGeralR } from "./api";

type Resultado = { grupo: string; titulo: string; sub?: string; direita?: string; icone: JSX.Element; abrir: () => void };

/** Chave que as telas leem ao abrir, para a busca levar direto ao item ou à composição. */
export const PEDIDO_DA_BUSCA = "hnobra-busca";
export const pedidoDaBusca = (): Record<string, string> => {
  try { const v = JSON.parse(sessionStorage.getItem(PEDIDO_DA_BUSCA) ?? "{}"); sessionStorage.removeItem(PEDIDO_DA_BUSCA); return v; } catch { return {}; }
};

/** Busca geral (Ctrl+K): telas, obras, itens dos orçamentos e composições/insumos da base. */
export default function BuscaGeral({ telas, obraId, ir, fechar }: {
  telas: { destino: string; rotulo: string }[]; obraId?: string; ir: (destino: string) => void; fechar: () => void }) {
  const [q, setQ] = useState("");
  const [r, setR] = useState<BuscaGeralR | null>(null);
  const [foco, setFoco] = useState(0);
  const lista = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (q.trim().length < 2) { setR(null); return; }
    let vale = true;
    const espera = setTimeout(() => obrasApi.buscaGeral(q.trim(), obraId).then((x) => { if (vale) setR(x); }).catch(() => undefined), 180);
    return () => { vale = false; clearTimeout(espera); };
  }, [q, obraId]);

  const resultados = useMemo(() => {
    const sem = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const palavras = sem(q).split(/\s+/).filter(Boolean);
    const saida: Resultado[] = telas.filter((t) => palavras.every((p) => sem(t.rotulo).includes(p)))
      .slice(0, q.trim() ? 6 : 20).map((t) => ({ grupo: "Telas", titulo: t.rotulo, icone: <LayoutGrid size={15} />, abrir: () => ir(t.destino) }));
    if (!r) return saida;
    const pedir = (dados: Record<string, string>, destino: string) => () => { sessionStorage.setItem(PEDIDO_DA_BUSCA, JSON.stringify(dados)); ir(destino); };
    r.obras.forEach((o) => saida.push({ grupo: "Obras", titulo: o.nome, sub: [o.cliente, o.municipio].filter(Boolean).join(" · "), icone: <HardHat size={15} />, abrir: () => ir(`obra/${o.id}/orcamento`) }));
    r.itens.forEach((i) => saida.push({ grupo: "Itens dos orçamentos", titulo: i.descricao, sub: `${i.obra} · orçamento ${i.orcamento === "meta" ? "meta" : "de venda"} · ${i.codigo}`,
      direita: `${qtd(i.quantidade)} ${i.unidade}`, icone: <ListTree size={15} />, abrir: pedir({ item: i.no_id }, `obra/${i.obra_id}/${i.orcamento === "meta" ? "meta" : "orcamento"}`) }));
    const b = r.base;
    if (b) {
      const onde = `${b.base} ${mesBR(b.mes)} · ${b.uf}`;
      r.composicoes.forEach((c) => saida.push({ grupo: `Composições — ${onde}`, titulo: c.descricao, sub: `${cod(b.base, c.codigo)} · ${c.unidade}`, direita: c.valor ? brl(c.valor) : "",
        icone: <Database size={15} />, abrir: pedir({ q: cod(b.base, c.codigo), tipo: "composicao", base: b.base, uf: b.uf, regime: b.regime }, "bases") }));
      r.insumos.forEach((c) => saida.push({ grupo: `Insumos — ${onde}`, titulo: c.descricao, sub: `${cod(b.base, c.codigo)} · ${c.unidade}`, direita: c.valor ? brl(c.valor) : "",
        icone: <Database size={15} />, abrir: pedir({ q: cod(b.base, c.codigo), tipo: "insumo", base: b.base, uf: b.uf, regime: b.regime }, "bases") }));
    }
    return saida;
  }, [q, r, telas, ir]);

  useEffect(() => setFoco(0), [q, r]);
  useEffect(() => { lista.current?.querySelector(".foco")?.scrollIntoView({ block: "nearest" }); }, [foco]);
  const abrir = (x?: Resultado) => { if (x) { fechar(); x.abrir(); } };

  return (
    <div className="veu topo" onMouseDown={(e) => { if (e.target === e.currentTarget) fechar(); }}>
      <div className="busca-geral" role="dialog" aria-label="Busca geral">
        <div className="busca-geral-campo"><Search size={17} />
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar tela, obra, item, composição ou insumo (código ou palavras)"
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { setFoco((f) => Math.min(f + 1, resultados.length - 1)); e.preventDefault(); }
              else if (e.key === "ArrowUp") { setFoco((f) => Math.max(f - 1, 0)); e.preventDefault(); }
              else if (e.key === "Enter") { abrir(resultados[foco]); e.preventDefault(); }
              else if (e.key === "Escape") fechar();
            }} />
          <kbd>Esc</kbd></div>
        <div className="busca-geral-lista" ref={lista}>
          {resultados.length === 0 && <p className="mudo">{q.trim().length < 2 ? "Digite pelo menos 2 letras." : "Nada encontrado."}</p>}
          {resultados.map((x, i) => (
            <div key={i}>
              {(i === 0 || resultados[i - 1].grupo !== x.grupo) && <div className="busca-geral-grupo">{x.grupo}</div>}
              <button className={`busca-geral-item ${i === foco ? "foco" : ""}`} onMouseEnter={() => setFoco(i)} onClick={() => abrir(x)}>
                {x.icone}<span className="cresce"><span className="uma-linha">{x.titulo}</span>{x.sub && <span className="mudo pequeno uma-linha">{x.sub}</span>}</span>
                {x.direita && <span className="mono pequeno">{x.direita}</span>}</button>
            </div>))}
        </div>
        <div className="busca-geral-pe"><span><kbd>↑</kbd><kbd>↓</kbd> escolher</span><span><kbd>Enter</kbd> abrir</span><span><kbd>Ctrl</kbd>+<kbd>K</kbd> abre esta busca em qualquer tela</span></div>
      </div>
    </div>
  );
}
