import { Fragment, useEffect, useRef, useState } from "react";
import { FileSpreadsheet, Paperclip, Trash2, Upload, X } from "lucide-react";
import { brl, dataBR, pct, projetoApi, qtd, type Anexo, type ComparacaoPlanilha, type LeituraPlanilha, type MapaPlanilha, type Obra } from "../api";
import Estado from "../Estado";

const mb = (b: number) => `${(b / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
const letra = (n: number) => { let s = ""; n += 1; while (n > 0) { const r = (n - 1) % 26; s = String.fromCharCode(65 + r) + s; n = Math.floor((n - 1) / 26); } return s; };
const sinal = (v: string | null) => (v == null ? "—" : `${Number(v) > 0 ? "+" : ""}${pct(v)}`);
const cor = (v: string | null): "ok" | "atencao" | "erro" => { const a = Math.abs(Number(v)); return a <= 10 ? "ok" : a <= 25 ? "atencao" : "erro"; };

/** Planilhas e outros arquivos da obra: guardar, ler a planilha, comparar com o orçamento e levar os itens. */
export default function Arquivos({ obra, aviso, aberto, setAberto }: {
  obra: Obra; aviso: (tipo: "erro" | "ok", texto: string) => void; aberto: string | null; setAberto: (id: string | null) => void;
}) {
  const [arquivos, setArquivos] = useState<Anexo[]>([]);
  const [enviando, setEnviando] = useState(0);
  const [sobre, setSobre] = useState(false);
  const entrada = useRef<HTMLInputElement>(null);
  useEffect(() => { projetoApi.arquivos(obra.id).then(setArquivos).catch(() => setArquivos([])); }, [obra.id]);

  async function anexar(lista: FileList) {
    for (const f of Array.from(lista)) {
      setEnviando((n) => n + 1);
      try { const novo = await projetoApi.anexarArquivo(obra.id, f); setArquivos((x) => [...x, novo]); if (novo.planilha) setAberto(novo.id); }
      catch (e) { aviso("erro", `${f.name}: ${(e as Error).message}`); }
      finally { setEnviando((n) => n - 1); }
    }
  }
  async function excluir(a: Anexo) {
    if (!confirm(`Tirar “${a.nome}” da obra?`)) return;
    await projetoApi.excluirAnexo(a.id);
    setArquivos((x) => x.filter((y) => y.id !== a.id));
    if (aberto === a.id) setAberto(null);
  }

  return (
    <section className="cartao">
      <div className="cartao-titulo"><Paperclip size={16} /> Planilhas e outros arquivos</div>
      <div className={`soltar compacto ${sobre ? "sobre" : ""}`} role="button" onClick={() => entrada.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setSobre(true); }} onDragLeave={() => setSobre(false)}
        onDrop={(e) => { e.preventDefault(); setSobre(false); anexar(e.dataTransfer.files); }}>
        <Upload size={20} />
        <b>Solte aqui planilhas e arquivos ou clique para escolher</b>
        <span className="mudo pequeno">Planilha da licitação, orçamento anterior, memorial, cotações… Excel (.xlsx) e CSV são lidos e comparados com o orçamento.</span>
        <input ref={entrada} type="file" multiple hidden onChange={(e) => e.target.files && anexar(e.target.files)} />
      </div>
      {enviando > 0 && <p className="mudo">Enviando {enviando} arquivo(s)…</p>}
      {arquivos.length > 0 && (
        <table className="tabela compacta">
          <thead><tr><th>Arquivo</th><th className="num">Tamanho</th><th>Anexado</th><th></th></tr></thead>
          <tbody>{arquivos.map((a) => (
            <tr key={a.id} className={aberto === a.id ? "sel" : ""}>
              <td><a className="link" href={projetoApi.arquivo(a.id)} target="_blank" rel="noreferrer">{a.nome}</a></td>
              <td className="num mono">{mb(a.tamanho)}</td><td className="mudo">{dataBR(a.criado_em)}</td>
              <td className="sem-quebra direita-acoes">
                {a.planilha && <button className="btn pequeno" onClick={() => setAberto(aberto === a.id ? null : a.id)}><FileSpreadsheet size={13} /> {aberto === a.id ? "Fechar" : "Ler planilha"}</button>}
                <button className="btn icone" title="Tirar da obra" onClick={() => excluir(a)}><Trash2 size={14} /></button></td></tr>))}</tbody>
        </table>)}
      <p className="mudo pequeno">O Claude também recebe estes arquivos quando você pede a análise ou os itens.</p>
    </section>
  );
}

export function Planilha({ anexo, obra, aviso, levado, fechar }: { anexo: string; obra: Obra; aviso: (tipo: "erro" | "ok", texto: string) => void; levado: () => void; fechar: () => void }) {
  const [p, setP] = useState<LeituraPlanilha | null>(null);
  const [aba, setAba] = useState("");
  const [mapa, setMapa] = useState<MapaPlanilha>({});
  const [inicio, setInicio] = useState(0);
  const [comp, setComp] = useState<ComparacaoPlanilha | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const usar = (r: LeituraPlanilha) => { setP(r); setAba(r.aba); setMapa(r.mapa); setInicio(r.inicio); };
  useEffect(() => { projetoApi.planilha(anexo).then(usar).catch((e) => aviso("erro", e.message)); }, [anexo]);

  const mudou = p && (aba !== p.aba || inicio !== p.inicio || JSON.stringify(mapa) !== JSON.stringify(p.mapa));
  async function guardar() {
    setOcupado(true);
    try { usar(await projetoApi.guardarPlanilha(anexo, { aba, inicio, mapa })); setComp(null); } catch (e) { aviso("erro", (e as Error).message); } finally { setOcupado(false); }
  }
  async function comparar(qual: "venda" | "meta") {
    const orc = obra.orcamentos.find((o) => o.tipo === qual);
    if (!orc) return;
    setOcupado(true);
    try { setComp(await projetoApi.compararPlanilha(anexo, orc.id)); } catch (e) { aviso("erro", (e as Error).message); } finally { setOcupado(false); }
  }
  async function levar() {
    setOcupado(true);
    try {
      const l = await projetoApi.levarPlanilha(anexo);
      aviso("ok", `${l.progresso}. Confira a prévia em “Proposta de itens”, logo abaixo, antes de lançar no orçamento.`);
      levado();
    } catch (e) { aviso("erro", (e as Error).message); } finally { setOcupado(false); }
  }

  if (!p) return <p className="mudo">Lendo a planilha…</p>;
  const r = p.leitura;
  const colunas = Array.from({ length: p.colunas }, (_, i) => i);
  const temMeta = obra.orcamentos.some((o) => o.tipo === "meta");
  const papel = Object.fromEntries(Object.entries(mapa).map(([k, v]) => [v, p.campos.find((c) => c.campo === k)?.rotulo]));
  return (
    <section className="cartao planilha-obra">
      <div className="cartao-titulo"><FileSpreadsheet size={15} /> Planilha: {p.anexo.nome}<button className="fechar" onClick={fechar}><X size={16} /></button></div>
      <p className="mudo pequeno">Diga qual coluna é cada coisa. Linha com unidade vira item; sem unidade, vira etapa; linhas de total são ignoradas.
        {!p.guardado && " O programa sugeriu as colunas pelo cabeçalho: confira e clique em Guardar."}</p>
      <div className="form"><div className="form-linha quebra">
        {p.abas.length > 1 && <label>Aba<select value={aba} onChange={(e) => setAba(e.target.value)}>{p.abas.map((a) => <option key={a}>{a}</option>)}</select></label>}
        {p.campos.map(({ campo, rotulo }) => (
          <label key={campo}>{rotulo}<select value={mapa[campo] ?? ""} onChange={(e) => setMapa({ ...mapa, [campo]: e.target.value === "" ? undefined : Number(e.target.value) })}>
            <option value="">—</option>{colunas.map((c) => <option key={c} value={c}>{letra(c)}</option>)}</select></label>))}
        <label>Itens começam na linha<input className="mono" type="number" min={1} value={inicio + 1} onChange={(e) => setInicio(Math.max(0, Number(e.target.value) - 1))} /></label>
      </div></div>
      <div className="acoes">
        <button className="btn primario" disabled={ocupado || (!mudou && p.guardado)} onClick={guardar}>{mudou ? "Guardar e reler" : "Guardar"}</button>
        {r && r.erros.length === 0 && !mudou && <>
          <button className="btn" disabled={ocupado} onClick={() => comparar("venda")}>Comparar com a venda</button>
          {temMeta && <button className="btn" disabled={ocupado} onClick={() => comparar("meta")}>Comparar com o meta</button>}
          <button className="btn" disabled={ocupado || r.itens.length === 0} onClick={levar} title="Cria uma proposta de itens com a prévia de sempre; nada entra sem você lançar">Levar itens para o orçamento</button>
        </>}
      </div>
      {r && (
        <p>{r.erros.length > 0 ? <Estado tipo="erro">{r.erros.length} linha(s) ilegível(is)</Estado> : <Estado tipo="ok">lida</Estado>}
          {" "}<b>{r.itens.length}</b> itens em <b>{r.etapas.length}</b> etapas · total da planilha <b className="mono">{brl(r.total)}</b>
          {r.ignoradas.length > 0 && <span className="mudo"> · ignoradas as linhas {r.ignoradas.slice(0, 12).join(", ")}{r.ignoradas.length > 12 ? "…" : ""}</span>}</p>)}
      {r && r.erros.length > 0 && <div className="faixa erro">■ {r.erros.slice(0, 8).join(" · ")}</div>}
      {!comp && (
        <div className="rolagem-planilha">
          <table className="tabela compacta grade-planilha">
            <thead><tr><th></th>{colunas.map((c) => <th key={c}>{letra(c)}{papel[c] && <div className="papel">{papel[c]}</div>}</th>)}</tr></thead>
            <tbody>{p.linhas.map((l, n) => (
              <tr key={n} className={n < inicio ? "mudo" : ""}><td className="mono mudo">{n + 1}</td>{colunas.map((c) => <td key={c} className={papel[c] ? "marcada" : ""}>{l[c] ?? ""}</td>)}</tr>))}</tbody>
          </table>
          {p.total_linhas > p.linhas.length && <p className="mudo pequeno">Mostrando {p.linhas.length} de {p.total_linhas} linhas.</p>}
        </div>)}
      {comp && <Comparacao c={comp} fechar={() => setComp(null)} />}
    </section>
  );
}

function Comparacao({ c, fechar }: { c: ComparacaoPlanilha; fechar: () => void }) {
  const t = c.totais;
  const rotulo = c.tipo === "venda" ? "preço unitário com BDI" : "custo unitário da HN (meta, sem BDI)";
  return (
    <div>
      <div className="cartao-titulo">Planilha × orçamento {c.tipo === "venda" ? "de venda" : "meta"}<button className="fechar" onClick={fechar} title="Voltar à planilha"><X size={16} /></button></div>
      <div className="indicadores">
        <div><span>Total da planilha</span><b className="mono">{brl(t.planilha)}</b></div>
        <div><span>Total do orçamento</span><b className="mono">{brl(t.orcamento)}</b></div>
        <div><span>Itens com par</span><b className="mono">{t.itens_casados} de {t.itens_planilha}</b><small className="mudo">pelo código da base</small></div>
        <div><span>Itens com par: nosso × planilha</span><b className="mono">{sinal(t.dif_casados_pct)}</b><small className="mudo">{brl(t.casados_orcamento)} × {brl(t.casados_planilha)}</small></div>
      </div>
      <p className="mudo pequeno">Compara o {rotulo} com o preço unitário da planilha. Diferença = (nosso − planilha) ÷ planilha.</p>
      <table className="tabela compacta">
        <thead><tr><th>Item</th><th>Código</th><th>Serviço na planilha</th><th>Un.</th><th className="num">Qtd. planilha</th><th className="num">Qtd. nossa</th><th className="num">Dif.</th>
          <th className="num">Unit. planilha</th><th className="num">Unit. nosso</th><th className="num">Dif.</th><th>Nosso item</th></tr></thead>
        <tbody>{c.linhas.map((l) => (
          <Fragment key={l.linha}>
            <tr className={l.nosso ? "" : "mudo"}>
              <td className="mono">{l.item}</td><td className="mono">{l.base && l.base.toUpperCase() !== "SINAPI" ? `${l.base} ` : ""}{l.codigo}</td><td>{l.descricao}</td>
              <td className="mono">{l.unidade}{l.unidade_diferente && <Estado tipo="atencao"> {l.nosso?.unidade}</Estado>}</td>
              <td className="num mono">{qtd(l.quantidade)}</td><td className="num mono">{l.nosso ? qtd(l.nosso.quantidade) : "—"}</td>
              <td className="num sem-quebra">{l.dif_quantidade_pct != null ? <Estado tipo={cor(l.dif_quantidade_pct)}>{sinal(l.dif_quantidade_pct)}</Estado> : "—"}</td>
              <td className="num mono">{brl(l.unitario)}</td><td className="num mono forte">{l.nosso ? brl(l.nosso.unitario) : "—"}</td>
              <td className="num sem-quebra">{l.dif_unitario_pct != null ? <Estado tipo={cor(l.dif_unitario_pct)}>{sinal(l.dif_unitario_pct)}</Estado> : "—"}</td>
              <td className="mono">{l.nosso ? l.nosso.numero : <span className="mudo">sem par</span>}</td>
            </tr>
          </Fragment>))}</tbody>
      </table>
      {c.so_no_orcamento.length > 0 && <>
        <div className="secao">Só no nosso orçamento ({c.so_no_orcamento.length})</div>
        <table className="tabela compacta">
          <thead><tr><th>Item</th><th>Código</th><th>Serviço</th><th>Un.</th><th className="num">Qtd.</th><th className="num">Unitário</th><th className="num">Total</th></tr></thead>
          <tbody>{c.so_no_orcamento.map((l) => (
            <tr key={l.id}><td className="mono">{l.numero}</td><td className="mono">{l.codigo}</td><td>{l.descricao}</td><td className="mono">{l.unidade}</td>
              <td className="num mono">{qtd(l.quantidade)}</td><td className="num mono">{brl(l.unitario)}</td><td className="num mono">{brl(l.total)}</td></tr>))}</tbody>
        </table></>}
      <p className="mudo pequeno legenda"><Estado tipo="ok">até ±10%</Estado> <Estado tipo="atencao">até ±25%</Estado> <Estado tipo="erro">acima</Estado> · unidade em amarelo: a unidade do nosso item é diferente.</p>
    </div>
  );
}
