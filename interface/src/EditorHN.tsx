import { useEffect, useMemo, useRef, useState } from "react";
import { Plus, Search, Trash2, X } from "lucide-react";
import { api, brl, cod, hnApi, mesBR, REGIMES, truncar2, type Achado, type ComposicaoHN, type ItemHN, type Orcamento } from "./api";

type Ref = { base: string; uf: string; regime: string; mes: string };
const CLASSES: Record<string, string> = { material: "Material", mao_obra: "Mão de obra", equipamento: "Equipamento" };
const VAZIA = { descricao: "", unidade: "", motivo: "", justificativa: "" };

/** Editor de composição própria HN: criada do zero ou cópia de uma oficial. Os preços vêm da data-base do orçamento. */
export default function EditorHN({ id, orc, licitacao, fechar, salvo }: {
  id: string | null; orc?: Orcamento; licitacao?: boolean; fechar: () => void; salvo: (c: ComposicaoHN) => void;
}) {
  const [comp, setComp] = useState<ComposicaoHN | null>(null);
  const [cab, setCab] = useState(VAZIA);
  const [itens, setItens] = useState<ItemHN[]>([]);
  const [ref, setRef] = useState<Ref | null>(orc ? { base: orc.base, uf: orc.uf, regime: orc.regime, mes: orc.mes } : null);
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [mudou, setMudou] = useState(false);
  const [tipoBusca, setTipoBusca] = useState<"insumo" | "composicao">("insumo");
  const [q, setQ] = useState("");
  const [achados, setAchados] = useState<Achado[]>([]);
  const ultimo = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (id) hnApi.obter(id, orc?.id).then((c) => { setComp(c); setCab({ descricao: c.descricao, unidade: c.unidade, motivo: c.motivo, justificativa: c.justificativa }); setItens(c.itens); setRef(c.referencia); }).catch((e) => setErro(e.message));
    else if (!orc) api.referencias().then((refs) => {  // sem orçamento: a referência mais recente, de preferência não desonerada
      const r = refs.filter((x) => x.base === "SINAPI").sort((a, b) => b.mes.localeCompare(a.mes) || (a.regime === "SD" ? -1 : b.regime === "SD" ? 1 : 0))[0];
      if (r) setRef({ base: r.base, uf: r.uf, regime: r.regime, mes: r.mes });
    });
  }, [id, orc?.id]);
  useEffect(() => {
    if (!ref || q.trim().length < 2) { setAchados([]); return; }
    const t = setTimeout(() => api.busca(q, tipoBusca, ref.uf, ref.regime, ref.mes, ref.base).then(setAchados).catch(() => setAchados([])), 200);
    return () => clearTimeout(t);
  }, [q, tipoBusca, ref]);
  useEffect(() => {
    const ouvir = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); sair(); } };
    window.addEventListener("keydown", ouvir, true);
    return () => window.removeEventListener("keydown", ouvir, true);
  });

  const custo = useMemo(() => itens.reduce((s, i) => s + (truncar2(i.coeficiente, i.preco) ?? 0), 0), [itens]);
  const semPreco = itens.some((i) => i.preco == null || i.preco === "");
  const mudar = (n: number, dados: Partial<ItemHN>) => { setItens(itens.map((i, k) => (k === n ? { ...i, ...dados } : i))); setMudou(true); };
  const campo = (c: keyof typeof VAZIA, v: string) => { setCab({ ...cab, [c]: v }); setMudou(true); };
  function sair() { if (!mudou || confirm("Sair sem salvar as alterações da composição?")) fechar(); }

  function incluir(a: Achado) {
    const tipo = tipoBusca === "insumo" ? "INSUMO" : "COMPOSICAO";
    if (itens.some((i) => i.tipo === tipo && i.codigo === a.codigo)) { setErro(`${cod(a.base, a.codigo)} já está na composição; altere o coeficiente da linha.`); return; }
    setItens([...itens, { tipo, codigo: a.codigo, descricao: a.descricao, unidade: a.unidade, coeficiente: "1", preco: a.valor, classe: null, fonte: "" }]);
    setQ(""); setAchados([]); setMudou(true); setErro(null);
    setTimeout(() => { ultimo.current?.focus(); ultimo.current?.select(); }, 0);
  }
  function incluirLivre() {
    setItens([...itens, { tipo: "LIVRE", codigo: null, descricao: "", unidade: "un", coeficiente: "1", preco: "", classe: "material", fonte: "" }]);
    setMudou(true);
  }

  async function salvar() {
    setSalvando(true); setErro(null);
    try {
      const dados = { ...cab, itens: itens.map((i) => ({ ...i, coeficiente: i.coeficiente.replace(",", "."), preco: i.preco == null ? null : String(i.preco).replace(",", ".") })) };
      const c = id ? await hnApi.salvar(id, dados, orc?.id) : await hnApi.criar(dados, orc?.id);
      setMudou(false); salvo(c); fechar();
    } catch (e) { setErro((e as Error).message); } finally { setSalvando(false); }
  }

  if (id && !comp) return <aside className="painel-lateral largo"><div className="mudo">{erro ?? "Abrindo a composição…"}</div></aside>;
  return (
    <aside className="painel-lateral largo" onKeyDown={(e) => { if (e.ctrlKey && e.key === "Enter") salvar(); }}>
      <div className="painel-cab">
        <div>
          <div className="mono mudo">{comp ? comp.codigo : "Nova"} · composição própria HN{ref && <> · preços de {ref.base} {mesBR(ref.mes)} · {ref.uf} · {REGIMES[ref.regime]}</>}</div>
          <h2>{cab.descricao || "Nova composição própria"}</h2>
          {comp?.origem && <div className="mudo pequeno">Cópia de {comp.origem.base} {cod(comp.origem.base, comp.origem.codigo)} ({comp.origem.uf} {mesBR(comp.origem.mes)}). A oficial não é alterada.</div>}
        </div>
        <button className="fechar" onClick={sair} title="Fechar (Esc)"><X size={18} /></button>
      </div>

      <div className="form">
        <div className="form-linha">
          <label className="cresce">Descrição<input autoFocus={!id} value={cab.descricao} onChange={(e) => campo("descricao", e.target.value)} /></label>
          <label>Unidade<input className="curto" value={cab.unidade} onChange={(e) => campo("unidade", e.target.value)} placeholder="m2" /></label>
        </div>
        <label>Motivo — por que esta composição existe ou o que muda em relação à oficial
          <input value={cab.motivo} onChange={(e) => campo("motivo", e.target.value)} placeholder="Ex.: produtividade de pedreiro medida em 3 obras da HN" />
        </label>
        <label>Justificativa técnica {licitacao ? <b>(obrigatória para usar no orçamento de venda em licitação)</b> : <span className="mudo">(exigida só em licitação)</span>}
          <textarea rows={2} value={cab.justificativa} onChange={(e) => campo("justificativa", e.target.value)} />
        </label>
      </div>

      <h3 className="secao">Itens</h3>
      <table className="tabela compacta editor-hn">
        <thead><tr><th>Item</th><th className="num c-coef">Coeficiente</th><th className="num c-preco">Preço unit.</th><th className="num c-total">Total</th><th className="c-acao" /></tr></thead>
        <tbody>
          {itens.map((i, n) => {
            const total = truncar2(i.coeficiente, i.preco);
            return (
              <tr key={n}>
                <td>
                  {i.tipo === "LIVRE" ? (
                    <div className="livre">
                      <div className="form-linha"><span className="tag comp" title="Item próprio da HN, com preço informado">H</span>
                        <input className="cresce" placeholder="Descrição do item" value={i.descricao} onChange={(e) => mudar(n, { descricao: e.target.value })} />
                        <input className="mini" placeholder="un" value={i.unidade} onChange={(e) => mudar(n, { unidade: e.target.value })} />
                        <select value={i.classe ?? "material"} onChange={(e) => mudar(n, { classe: e.target.value })}>{Object.entries(CLASSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
                      </div>
                      <input placeholder="Fonte do preço: fornecedor, data e documento (obrigatório)" value={i.fonte} onChange={(e) => mudar(n, { fonte: e.target.value })} />
                    </div>
                  ) : (
                    <><span className={`tag ${i.tipo === "COMPOSICAO" ? "comp" : "ins"}`}>{i.tipo === "COMPOSICAO" ? "C" : "I"}</span> <span className="mono mudo">{cod(ref?.base, i.codigo)}</span> <span className="mono mudo">· {i.unidade}</span><div>{i.descricao}</div></>
                  )}
                </td>
                <td className="num"><input ref={n === itens.length - 1 ? ultimo : undefined} className="celula-num mono" inputMode="decimal" value={i.coeficiente.replace(".", ",")}
                  onChange={(e) => mudar(n, { coeficiente: e.target.value })} onFocus={(e) => e.target.select()} /></td>
                <td className="num mono">{i.tipo === "LIVRE"
                  ? <input className="celula-num mono" inputMode="decimal" placeholder="0,00" value={String(i.preco ?? "").replace(".", ",")} onChange={(e) => mudar(n, { preco: e.target.value.replace(",", ".") })} />
                  : i.preco == null ? <span className="estado erro" title="Sem preço nesta referência">sem preço</span>
                  : <>{brl(i.preco)}{i.trocado && <span className="tag troca" title="Preço trocado neste orçamento">$</span>}</>}</td>
                <td className="num mono forte">{total == null || Number.isNaN(total) ? "—" : brl(String(total))}</td>
                <td className="c-acao"><button className="btn-icone" title="Retirar da composição" onClick={() => { setItens(itens.filter((_, k) => k !== n)); setMudou(true); }}><Trash2 size={14} /></button></td>
              </tr>
            );
          })}
          {itens.length === 0 && <tr><td colSpan={5} className="mudo centro">Inclua os insumos e as composições auxiliares abaixo.</td></tr>}
        </tbody>
        <tfoot><tr><td colSpan={3} className="num">Custo unitário{cab.unidade && ` por ${cab.unidade}`} <span className="mudo pequeno">(cada linha truncada em 2 casas, como no SINAPI)</span></td>
          <td className="num mono forte total-hn">{semPreco ? "—" : brl(String(custo))}</td><td /></tr></tfoot>
      </table>

      <div className="incluir-hn">
        <div className="filtros">
          <span className="forte pequeno">Incluir</span>
          <div className="segmentado">
            <button className={tipoBusca === "insumo" ? "ativo" : ""} onClick={() => setTipoBusca("insumo")}>Insumo da base</button>
            <button className={tipoBusca === "composicao" ? "ativo" : ""} onClick={() => setTipoBusca("composicao")}>Composição auxiliar</button>
          </div>
          <button className="btn pequeno" onClick={incluirLivre} title="Item que não existe na base, com preço e fonte informados por você"><Plus size={14} /> Item próprio</button>
        </div>
        <div className="barra-busca"><Search size={16} /><input placeholder="Código ou palavras" value={q} onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && achados[0]) { e.preventDefault(); incluir(achados[0]); } }} /></div>
        {achados.length > 0 && (
          <div className="tabela-rolagem baixa"><table className="tabela compacta clicavel"><tbody>
            {achados.slice(0, 40).map((a) => (
              <tr key={a.codigo} onClick={() => incluir(a)}><td className="mono">{cod(a.base, a.codigo)}</td><td>{a.descricao}</td><td className="mono">{a.unidade}</td><td className="num mono">{a.valor == null ? "sem preço" : brl(a.valor)}</td></tr>
            ))}
          </tbody></table></div>
        )}
      </div>

      {comp && comp.alteracoes.length > 0 && (
        <><h3 className="secao">Diferenças para a oficial (até o último salvamento)</h3><ul className="lista-simples">{comp.alteracoes.map((a, i) => <li key={i}>{a}</li>)}</ul></>
      )}
      {comp && comp.usos.length > 0 && (
        <div className="faixa info">Em uso em: {comp.usos.map((u) => `${u.obra} (${u.tipo})`).join(" · ")}. Ao salvar, esses orçamentos são recalculados e ficam com revisão pendente; revisões já emitidas não mudam.</div>
      )}
      {erro && <div className="faixa erro">{erro}</div>}
      <div className="acoes fixas">
        <button className="btn primario" disabled={salvando} onClick={salvar}>{salvando ? "Salvando…" : id ? "Salvar composição" : "Criar composição"}</button>
        <button className="btn" onClick={sair}>Cancelar</button>
        <span className="mudo pequeno"><kbd>Ctrl</kbd>+<kbd>Enter</kbd> salva</span>
      </div>
    </aside>
  );
}
