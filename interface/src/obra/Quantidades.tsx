import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Ruler, Search, X } from "lucide-react";
import { obrasApi, qtd, type LinhaQtd, type Obra, type Orcamento, type Quantidades as QuantidadesT } from "../api";
import { pedidoDaBusca } from "../BuscaGeral";

type Edicao = { id: string; campo: "quantidade" | "memoria" } | null;

/** Aba Quantidades: o único lugar onde se muda a quantidade. Venda, meta e mercado leem daqui. */
export default function Quantidades({ obra, setVenda, setMeta }: { obra: Obra; setVenda: (o: Orcamento) => void; setMeta: (o: Orcamento | null) => void }) {
  const [q, setQ] = useState<QuantidadesT | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [editando, setEditando] = useState<Edicao>(null);
  const [aberto, setAberto] = useState<string | null>(null); // item com a quantidade por local aberta
  const [filtro, setFiltro] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const [gravando, setGravando] = useState(false);
  const tabela = useRef<HTMLDivElement>(null);

  const carregar = useCallback(() => obrasApi.quantidades(obra.id).then((x) => { setQ(x); setErro(null); return x; }).catch((e: Error) => { setErro(e.message); return null; }), [obra.id]);
  useEffect(() => {
    const pedido = pedidoDaBusca();
    carregar().then((x) => {
      const alvo = [pedido.item, pedido.alt].find((id) => id && x && [...x.linhas, ...x.so_meta].some((l) => l.id === id));
      if (alvo) {
        setSel(alvo); setEditando({ id: alvo, campo: "quantidade" });
        setTimeout(() => tabela.current?.querySelector(`tr[data-id="${alvo}"]`)?.scrollIntoView({ block: "center" }), 50);
      }
    });
  }, [carregar]);

  const itens = useMemo(() => q ? [...q.linhas.filter((l) => l.tipo === "item"), ...q.so_meta] : [], [q]);
  const visiveis = useMemo(() => {
    if (!q) return [];
    const t = filtro.trim().toLowerCase();
    if (!t) return q.linhas;
    const casa = (l: LinhaQtd) => l.tipo === "item" && `${l.numero} ${l.codigo} ${l.descricao}`.toLowerCase().includes(t);
    return q.linhas.filter(casa);
  }, [q, filtro]);
  const soMeta = useMemo(() => q?.so_meta ?? [], [q]);

  /** Grava no item (da venda ou só do meta) e atualiza venda, meta e esta aba. */
  async function gravar(l: LinhaQtd, dados: Record<string, unknown>) {
    if (!q) return;
    setGravando(true); setErro(null);
    try {
      const o = await obrasApi.editar(l.id, dados);
      if (o.tipo === "venda") { setVenda(o); if (q.meta_id) setMeta(await obrasApi.orcamento(q.meta_id)); } else setMeta(o);
      await carregar();
    } catch (e) { setErro((e as Error).message); } finally { setGravando(false); }
  }

  function confirmar(l: LinhaQtd, campo: "quantidade" | "memoria", valor: string, descer: boolean) {
    setEditando(null);
    const texto = valor.trim();
    const atual = campo === "quantidade" ? (l.quantidade ?? "") : (l.memoria ?? "");
    if (campo === "quantidade") {
      const numero = texto.replace(/\./g, "").replace(",", ".");
      if (texto && Number(numero) !== Number(atual)) {
        if (!/^\d+(\.\d+)?$/.test(numero)) { setErro(`"${texto}" não é uma quantidade`); return; }
        setQ((x) => x && { ...x, linhas: x.linhas.map((y) => (y.id === l.id ? { ...y, quantidade: numero } : y)),
          so_meta: x.so_meta.map((y) => (y.id === l.id ? { ...y, quantidade: numero } : y)) });
        gravar(l, { quantidade: numero });
      }
    } else if (texto !== atual) gravar(l, { memoria: texto });
    if (descer) { // Enter desce para o próximo item, como numa planilha
      const lista = itens.filter((x) => !x.quantidades_local?.length);
      const prox = lista[lista.findIndex((x) => x.id === l.id) + 1];
      if (prox) { setSel(prox.id); setEditando({ id: prox.id, campo }); }
    }
  }

  if (erro && !q) return <div className="pagina-aba"><div className="faixa erro">{erro}</div></div>;
  if (!q) return <div className="pagina-aba mudo">Abrindo as quantidades…</div>;
  const zerados = itens.filter((l) => Number(l.quantidade) === 0).length;

  const linha = (l: LinhaQtd, doMeta = false) => {
    if (l.tipo === "grupo") {
      return <tr key={l.id} className={`grupo n${l.nivel}`}><td className="mono c-item">{l.numero}</td><td colSpan={q.tem_meta ? 6 : 5} style={{ paddingLeft: 10 + (l.nivel - 1) * 16 }}>{l.descricao}</td></tr>;
    }
    const locais = !!l.quantidades_local?.length;
    const zerado = Number(l.quantidade) === 0;
    const ed = editando?.id === l.id ? editando.campo : null;
    const caixa = (campo: "quantidade" | "memoria", valor: string) => (
      <input className={`celula-edit ${campo === "quantidade" ? "num" : ""}`} autoFocus defaultValue={valor} onFocus={(e) => e.target.select()}
        inputMode={campo === "quantidade" ? "decimal" : "text"}
        onBlur={(e) => confirmar(l, campo, e.target.value, false)}
        onKeyDown={(e) => {
          if (e.key === "Enter") { e.preventDefault(); confirmar(l, campo, e.currentTarget.value, true); }
          else if (e.key === "Escape") { e.preventDefault(); setEditando(null); }
          else if (e.key === "Tab" && campo === "quantidade") { e.preventDefault(); confirmar(l, campo, e.currentTarget.value, false); setEditando({ id: l.id, campo: "memoria" }); }
        }} />
    );
    return [
      <tr key={l.id} data-id={l.id} className={`item ${sel === l.id ? "sel" : ""}`} onClick={() => setSel(l.id)}>
        <td className="mono c-item">{l.numero}</td>
        <td className="mono c-cod">{l.codigo}</td>
        <td className="c-desc" title={l.descricao} style={{ paddingLeft: 10 + (l.nivel - 1) * 16 }}><span className="duas-linhas">{l.descricao}</span></td>
        <td className="mono c-un">{l.unidade}</td>
        <td className={`num mono c-qtd editavel ${zerado ? "zerado" : ""}`} title={locais ? "Soma dos locais: clique para abrir" : "Clique ou Enter para editar"}
          onClick={() => (locais ? setAberto(aberto === l.id ? null : l.id) : setEditando({ id: l.id, campo: "quantidade" }))}>
          {ed === "quantidade" ? caixa("quantidade", (l.quantidade ?? "").replace(".", ","))
            : <>{locais && <span className="tag comp" title="Quantidade distribuída por locais">L</span>}{zerado ? <span title="Falta a quantidade">▲ 0,00</span> : qtd(l.quantidade)}</>}
        </td>
        <td className="c-memoria editavel" title={l.memoria || "Clique para escrever a memória de cálculo"} onClick={() => setEditando({ id: l.id, campo: "memoria" })}>
          {ed === "memoria" ? caixa("memoria", l.memoria ?? "") : <span className="uma-linha mudo">{l.memoria}</span>}
        </td>
        {q.tem_meta && (
          <td className="c-meta">
            {doMeta ? <span className="mudo pequeno" title="Item lançado só no meta: a quantidade é dele">só no meta</span>
              : !l.meta ? <span className="mudo pequeno" title="Este item da venda não foi lançado no meta">fora do meta</span>
              : l.meta.igual ? <span className="estado ok" title="O meta usa esta quantidade">igual</span>
              : <span className="estado atencao" title="O meta está com outra quantidade (orçamento feito antes desta aba). Use “Igualar o meta à venda”.">{qtd(l.meta.quantidade)}</span>}
          </td>
        )}
      </tr>,
      aberto === l.id && (
        <tr key={`${l.id}-locais`} className="item-locais"><td colSpan={q.tem_meta ? 7 : 6}>
          <Locais l={l} obra={obra} aplicar={(dados) => { gravar(l, { quantidades_local: dados }); setAberto(null); }} fechar={() => setAberto(null)} />
        </td></tr>
      ),
    ];
  };

  const cabecalho = (
    <thead><tr>
      <th className="c-item">Item</th><th className="c-cod">Código</th><th>Descrição</th><th className="c-un">Un.</th>
      <th className="num c-qtd">Quantidade</th><th className="c-memoria">Memória de cálculo</th>
      {q.tem_meta && <th className="c-meta" title="Situação da quantidade no orçamento meta">No meta</th>}
    </tr></thead>
  );

  return (
    <div className="orc quantidades">
      <div className="barra-ferramentas">
        <span className="busca-curta"><Search size={14} /><input value={filtro} placeholder="Filtrar por item, código ou descrição" onChange={(e) => setFiltro(e.target.value)} />
          {filtro && <button className="fechar" onClick={() => setFiltro("")}><X size={13} /></button>}</span>
        <span className="direita">
          {zerados > 0 && <span className="estado atencao" title="Itens ainda com quantidade zero">{zerados} sem quantidade</span>}
          <span className={`salvo ${gravando ? "gravando" : ""}`}>{gravando ? "Salvando…" : "Salvamento automático"}</span>
        </span>
      </div>
      <div className="faixa info"><Ruler size={14} /> A quantidade de cada item é uma só: a que está aqui. Os orçamentos de venda e meta e a aba Mercado usam este número.
        {q.tem_meta ? " O meta muda só o preço; a quantidade acompanha." : ""}</div>
      {erro && <div className="faixa erro">{erro}<button className="fechar" onClick={() => setErro(null)}><X size={14} /></button></div>}
      {q.divergentes > 0 && (
        <div className="faixa atencao"><span className="estado atencao">quantidade diferente</span>
          <span>{q.divergentes === 1 ? "1 item do meta está" : `${q.divergentes} itens do meta estão`} com quantidade diferente da venda (orçamento feito antes desta aba). Confira a coluna “No meta”.</span>
          <button className="btn pequeno primario" disabled={gravando} onClick={async () => {
            setGravando(true);
            try { setQ(await obrasApi.igualarQuantidades(obra.id)); if (q.meta_id) setMeta(await obrasApi.orcamento(q.meta_id)); }
            catch (e) { setErro((e as Error).message); } finally { setGravando(false); }
          }}>Igualar o meta à venda</button>
        </div>
      )}
      <div className="grade" ref={tabela}>
        <table className="tabela planilha">
          {cabecalho}
          <tbody>{visiveis.flatMap((l) => linha(l))}</tbody>
        </table>
        {q.linhas.length === 0 && <div className="vazio-grande"><p><b>Nenhum item ainda.</b> Lance os serviços no Orçamento de venda; as quantidades aparecem aqui.</p></div>}
      </div>
      {soMeta.length > 0 && (
        <>
          <h3 className="secao">Itens lançados só no meta <span className="mudo pequeno">(a quantidade é deles: não existem na venda)</span></h3>
          <div className="grade">
            <table className="tabela planilha">{cabecalho}<tbody>{soMeta.flatMap((l) => linha(l, true))}</tbody></table>
          </div>
        </>
      )}
    </div>
  );
}

function Locais({ l, obra, aplicar, fechar }: { l: LinhaQtd; obra: Obra; aplicar: (dados: { local_id: string; quantidade: string }[]) => void; fechar: () => void }) {
  const [valores, setValores] = useState<Record<string, string>>(() => Object.fromEntries((l.quantidades_local ?? []).map((x) => [x.local_id, x.quantidade.replace(".", ",")])));
  if (obra.locais.length === 0) return <span className="mudo pequeno">Cadastre pavimentos ou blocos em Dados da obra para distribuir a quantidade por local.</span>;
  return (
    <div className="locais-linha">
      {obra.locais.map((loc) => (
        <label key={loc.id}>{loc.nome}{loc.repeticao > 1 && <span className="mudo"> × {loc.repeticao}</span>}
          <input className="curto num mono" inputMode="decimal" value={valores[loc.id!] ?? ""} placeholder="0"
            onChange={(e) => setValores({ ...valores, [loc.id!]: e.target.value })} /></label>
      ))}
      <button className="btn pequeno primario" onClick={() => aplicar(Object.entries(valores).filter(([, v]) => v.trim())
        .map(([local_id, v]) => ({ local_id, quantidade: v.trim().replace(/\./g, "").replace(",", ".") })))}>Aplicar</button>
      <button className="btn pequeno" onClick={fechar}>Fechar</button>
      <span className="mudo pequeno">Total = soma de quantidade × repetição. Hoje: <b className="mono">{qtd(l.quantidade)} {l.unidade}</b></span>
    </div>
  );
}
