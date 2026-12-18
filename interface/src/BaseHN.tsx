import { useCallback, useEffect, useMemo, useState } from "react";
import { Calculator, Check, Gauge, HardHat, Search, Tags, Trash2 } from "lucide-react";
import { api, baseHnApi, brl, cod, diaBR, hojeISO, mesBR, ORIGENS_HN, ORIGENS_PRODUTIVIDADE, UFS, type Achado, type CalculoMaoObra, type FuncaoHN,
  type OrigemHN, type OrigemProdutividade, type PadroesHN, type PrecoHN, type ProdutividadeHN, type Referencia } from "./api";

type Aba = "precos" | "mao_obra" | "produtividade";
const num = (v: string) => v.replace(/\./g, "").replace(",", ".");
const br = (v: string | null | undefined) => (v == null ? "" : String(v).replace(".", ","));

/** Base HN: o preço que a HN paga (material e mão de obra), por UF, válido para todas as obras. */
export default function BaseHN() {
  const [aba, setAba] = useState<Aba>("precos");
  const [uf, setUf] = useState("PI");
  return (
    <div className="pagina">
      <div className="pagina-topo"><div><h1>Base HN</h1>
        <p className="sub">Preços que a HN paga de fato, por estado. As composições continuam as do SINAPI; na obra particular, a aba Mercado da obra troca o preço oficial pelo da Base HN, com prévia.</p></div>
        <label className="seletor-uf">Estado<select value={uf} onChange={(e) => setUf(e.target.value)}>{UFS.map((u) => <option key={u}>{u}</option>)}</select></label>
      </div>
      <nav className="abas soltas">
        <button className={aba === "precos" ? "ativo" : ""} onClick={() => setAba("precos")}><Tags size={14} /> Materiais e preços</button>
        <button className={aba === "mao_obra" ? "ativo" : ""} onClick={() => setAba("mao_obra")}><HardHat size={14} /> Mão de obra</button>
        <button className={aba === "produtividade" ? "ativo" : ""} onClick={() => setAba("produtividade")}><Gauge size={14} /> Produtividade</button>
      </nav>
      {aba === "precos" ? <Precos uf={uf} /> : aba === "mao_obra" ? <MaoObra uf={uf} /> : <Produtividade uf={uf} />}
    </div>
  );
}

function Precos({ uf }: { uf: string }) {
  const [lista, setLista] = useState<PrecoHN[]>([]);
  const [termo, setTermo] = useState("");
  const [historico, setHistorico] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = useCallback(() => baseHnApi.precos({ termo, uf }).then(setLista).catch((e) => setErro(e.message)), [termo, uf]);
  useEffect(() => { const t = setTimeout(carregar, 150); return () => clearTimeout(t); }, [carregar]);
  const visiveis = lista.filter((p) => historico || p.vigente || p.situacao === "proposto");
  const propostos = lista.filter((p) => p.situacao === "proposto").length;
  const acao = (f: () => Promise<unknown>) => f().then(carregar).catch((e) => setErro(e.message));
  return (
    <div className="grade-mercado">
      <section className="cartao"><div className="cartao-titulo">Novo preço HN · {uf}</div><FormPrecoHN uf={uf} salvo={carregar} /></section>
      <section className="cartao">
        <div className="cartao-titulo">Preços da HN em {uf} <span className="mudo normal">({lista.filter((p) => p.vigente).length} valendo{propostos ? ` · ${propostos} para aprovar` : ""})</span>
          <div className="barra-busca curta direita"><Search size={15} /><input placeholder="Insumo ou código" value={termo} onChange={(e) => setTermo(e.target.value)} /></div></div>
        <label className="marcar pequeno"><input type="checkbox" checked={historico} onChange={(e) => setHistorico(e.target.checked)} /> Mostrar os preços antigos (histórico)</label>
        {erro && <div className="faixa erro">{erro}</div>}
        <div className="tabela-rolagem">
          <table className="tabela compacta">
            <thead><tr><th>Insumo</th><th className="num">Preço HN</th><th>Origem e fonte</th><th /></tr></thead>
            <tbody>
              {visiveis.map((p) => (
                <tr key={p.id} className={p.vigente ? "" : "mudo"}>
                  <td><span className="mono mudo">{p.base} {p.codigo}</span><div className="duas-linhas" title={p.descricao}>{p.descricao}</div></td>
                  <td className="num mono forte sem-quebra">{brl(p.preco)} <span className="mudo">/{p.unidade}</span></td>
                  <td><div>{ORIGENS_HN[p.origem]} <span className="mono mudo pequeno">{diaBR(p.data)}{p.validade && ` · até ${diaBR(p.validade)}`}</span></div>
                    <div className="mudo pequeno duas-linhas"><FonteTexto p={p} /></div>
                    <div className="pequeno">
                    {p.situacao === "proposto" ? <span className="estado atencao" title="Sugerido pelo assistente: só vale depois de aprovado">para aprovar</span>
                      : p.vigente ? (p.vencido ? <span className="estado atencao" title="Passou da validade: continua valendo, mas vale cotar de novo">vencido</span>
                        : <span className="estado ok">valendo</span>)
                        : <span className="mudo">histórico</span>}
                  </div></td>
                  <td className="sem-quebra direita-acoes">
                    {p.situacao === "proposto" && <button className="btn pequeno primario" title="Aprovar: passa a valer nos orçamentos" aria-label="Aprovar" onClick={() => acao(() => baseHnApi.aprovar(p.id))}><Check size={13} /></button>}
                    <button className="btn-icone" title="Excluir este preço" onClick={() => acao(() => baseHnApi.excluir(p.id))}><Trash2 size={14} /></button></td>
                </tr>
              ))}
              {visiveis.length === 0 && <tr><td colSpan={4} className="mudo centro">{termo ? "Nada encontrado." :
                "Nenhum preço da HN neste estado ainda. Comece pelos insumos da faixa A das suas obras (aba Mercado da obra) e pela mão de obra."}</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function FonteTexto({ p }: { p: PrecoHN }) {
  const f = p.fonte;
  if (f.calculo) return <span>{rotuloCalculo(f.calculo)}{f.observacao && <span className="mudo"> · {f.observacao}</span>}</span>;
  if (f.fontes?.length) return <span>{f.fontes.map((x) => `${x.fornecedor || "internet"} ${brl(x.preco)}`).join(" · ")}</span>;
  return <span>{[f.fornecedor, f.documento, f.cidade, f.observacao].filter(Boolean).join(" · ")}
    {f.link && <> · <a href={f.link} target="_blank" rel="noreferrer">link</a></>}</span>;
}

const FORMAS: Record<CalculoMaoObra["forma"], string> = { diaria: "Diária", mensal: "Salário mensal", hora: "Por hora" };
function rotuloCalculo(c: CalculoMaoObra) {
  return `${FORMAS[c.forma]} R$ ${brl(c.valor)} + ${br(c.encargos)}% encargos`;
}

function FormPrecoHN({ uf, salvo }: { uf: string; salvo: () => void }) {
  const [refs, setRefs] = useState<Referencia[]>([]);
  const [q, setQ] = useState("");
  const [achados, setAchados] = useState<Achado[]>([]);
  const [alvo, setAlvo] = useState<Achado | null>(null);
  const [f, setF] = useState({ origem: "cotacao" as OrigemHN, preco: "", data: hojeISO(), validade: "", fornecedor: "", documento: "", link: "", observacao: "" });
  const [erro, setErro] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  useEffect(() => { api.referencias().then(setRefs).catch(() => {}); }, []);
  const ref = useMemo(() => {
    const sinapi = refs.filter((r) => r.base === "SINAPI").sort((a, b) => b.mes.localeCompare(a.mes) || (a.regime === "SD" ? -1 : 1));
    return sinapi.find((r) => r.uf === uf) ?? sinapi[0] ?? null;
  }, [refs, uf]);
  useEffect(() => {
    if (!ref || q.trim().length < 2) { setAchados([]); return; }
    const t = setTimeout(() => api.busca(q, "insumo", ref.uf, ref.regime, ref.mes, ref.base).then(setAchados).catch(() => setAchados([])), 200);
    return () => clearTimeout(t);
  }, [q, ref]);
  async function salvar() {
    if (!alvo) { setErro("escolha o insumo"); return; }
    setErro(null); setOk(null);
    try {
      await baseHnApi.salvar({ insumo: alvo.codigo, base: alvo.base, uf, origem: f.origem, preco: num(f.preco), data: f.data, validade: f.validade || null,
        fonte: { fornecedor: f.fornecedor, documento: f.documento, link: f.link, observacao: f.observacao } });
      setOk(`Preço HN de ${alvo.descricao.slice(0, 40)} gravado.`);
      setF({ ...f, preco: "", documento: "", link: "", observacao: "" });
      salvo();
    } catch (e) { setErro((e as Error).message); }
  }
  if (!ref) return <p className="mudo">Importe o SINAPI em Bases de preços para cadastrar preços da HN.</p>;
  return (
    <div className="form form-preco">
      {alvo ? (
        <div className="alvo-preco">
          <div><span className="mono mudo">{alvo.base} {cod(alvo.base, alvo.codigo)}</span> <b>{alvo.descricao}</b></div>
          <div className="mudo pequeno mono">unidade {alvo.unidade} · oficial {brl(alvo.valor)} ({ref.uf} {mesBR(ref.mes)})
            <button className="link" onClick={() => setAlvo(null)}>trocar insumo</button></div>
        </div>
      ) : (
        <>
          <label>Insumo do SINAPI
            <div className="barra-busca"><Search size={16} /><input autoFocus placeholder="Código ou palavras (ex.: bloco ceramico 9x19)" value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && achados[0]) { setAlvo(achados[0]); setQ(""); } }} /></div></label>
          {achados.length > 0 && (
            <div className="tabela-rolagem baixa"><table className="tabela compacta clicavel"><tbody>
              {achados.slice(0, 30).map((a) => (
                <tr key={a.codigo} onClick={() => { setAlvo(a); setQ(""); }}>
                  <td className="mono">{cod(a.base, a.codigo)}</td><td>{a.descricao}</td><td className="mono">{a.unidade}</td><td className="num mono">{brl(a.valor)}</td></tr>
              ))}
            </tbody></table></div>
          )}
        </>
      )}
      <label>Origem
        <div className="segmentado" style={{ flexWrap: "wrap", width: "auto" }}>{(["cotacao", "nota", "compra", "obra_anterior", "outro"] as OrigemHN[]).map((o) => (
          <button key={o} type="button" className={f.origem === o ? "ativo" : ""} onClick={() => setF({ ...f, origem: o })}>{ORIGENS_HN[o]}</button>))}</div>
      </label>
      <div className="form-linha" style={{ flexWrap: "wrap" }}>
        <label>Preço (R$){alvo && <span className="mudo"> por {alvo.unidade}</span>}<input className="curto num mono" inputMode="decimal" placeholder="0,00" value={f.preco} onChange={(e) => setF({ ...f, preco: e.target.value })} /></label>
        <label>Data<input type="date" value={f.data} max={hojeISO()} onChange={(e) => setF({ ...f, data: e.target.value })} /></label>
        <label>Validade <span className="mudo">(opcional)</span><input type="date" value={f.validade} onChange={(e) => setF({ ...f, validade: e.target.value })} /></label>
      </div>
      <div className="form-linha">
        <label className="cresce">Fornecedor<input value={f.fornecedor} onChange={(e) => setF({ ...f, fornecedor: e.target.value })} /></label>
        <label className="cresce">Documento<input value={f.documento} placeholder="nota nº, proposta, e-mail" onChange={(e) => setF({ ...f, documento: e.target.value })} /></label>
      </div>
      <label>Observação<input value={f.observacao} placeholder="Ex.: preço com frete até Teresina, pagamento à vista" onChange={(e) => setF({ ...f, observacao: e.target.value })} /></label>
      <p className="mudo pequeno">Vale o preço mais recente de cada insumo; os anteriores ficam no histórico. Nenhum orçamento muda sozinho: você aplica na aba Mercado da obra, com prévia.</p>
      {erro && <div className="faixa erro">{erro}</div>}
      {ok && <div className="faixa ok">{ok}</div>}
      <div className="acoes"><button className="btn primario" onClick={salvar}>Gravar na Base HN</button></div>
    </div>
  );
}

function MaoObra({ uf }: { uf: string }) {
  const [funcoes, setFuncoes] = useState<FuncaoHN[]>([]);
  const [padroes, setPadroes] = useState<PadroesHN | null>(null);
  const [ref, setRef] = useState<{ mes: string; regime: string } | null>(null);
  const [termo, setTermo] = useState("");
  const [aberta, setAberta] = useState<FuncaoHN | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = useCallback(() => baseHnApi.funcoes(uf, termo).then((r) => { setFuncoes(r.funcoes); setPadroes(r.padroes); setRef(r.referencia); })
    .catch((e) => setErro(e.message)), [uf, termo]);
  useEffect(() => { const t = setTimeout(carregar, 150); return () => clearTimeout(t); }, [carregar]);
  return (
    <div className="grade-mercado">
      <section className="cartao">
        <div className="cartao-titulo"><Calculator size={15} /> Custo da mão de obra da HN</div>
        {aberta && padroes ? <CalcMaoObra f={aberta} uf={uf} padroes={padroes} salvo={() => { setAberta(null); carregar(); }} cancelar={() => setAberta(null)} />
          : <p className="mudo">Escolha uma função na lista. Informe a diária, o salário ou o valor por hora que a HN paga e os encargos da empresa:
            o programa calcula o custo por hora (ou por mês, nos mensalistas) e usa no lugar do SINAPI, em todas as composições que levam essa função.</p>}
        {padroes && <Padroes padroes={padroes} salvo={setPadroes} />}
      </section>
      <section className="cartao">
        <div className="cartao-titulo">Funções do SINAPI · {uf}{ref && <span className="mudo normal"> ({mesBR(ref.mes)} {ref.regime})</span>}
          <div className="barra-busca curta direita"><Search size={15} /><input placeholder="Ex.: pedreiro, servente" value={termo} onChange={(e) => setTermo(e.target.value)} /></div></div>
        {erro && <div className="faixa erro">{erro}</div>}
        <div className="tabela-rolagem">
          <table className="tabela compacta clicavel">
            <thead><tr><th>Função</th><th>Un.</th><th className="num">SINAPI</th><th className="num">HN</th><th className="num">Diferença</th></tr></thead>
            <tbody>
              {funcoes.map((f) => {
                const dif = f.hn && f.preco_oficial ? (Number(f.hn.preco) / Number(f.preco_oficial) - 1) * 100 : null;
                return (
                  <tr key={f.codigo} className={aberta?.codigo === f.codigo ? "sel" : ""} onClick={() => setAberta(f)}>
                    <td><span className="mono mudo">{f.codigo}</span> {f.descricao}</td><td className="mono">{f.unidade}</td>
                    <td className="num mono">{brl(f.preco_oficial)}</td>
                    <td className="num mono forte">{f.hn ? brl(f.hn.preco) : <span className="mudo">—</span>}</td>
                    <td className="num mono">{dif == null ? "" : `${dif > 0 ? "+" : ""}${dif.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`}</td>
                  </tr>
                );
              })}
              {funcoes.length === 0 && <tr><td colSpan={5} className="mudo centro">{ref ? "Nenhuma função encontrada." : `Importe o SINAPI de ${uf} em Bases de preços.`}</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function CalcMaoObra({ f, uf, padroes, salvo, cancelar }: { f: FuncaoHN; uf: string; padroes: PadroesHN; salvo: () => void; cancelar: () => void }) {
  const c = f.hn?.fonte.calculo;
  const [d, setD] = useState({ forma: (c?.forma ?? "diaria") as CalculoMaoObra["forma"], valor: br(c?.valor), encargos: br(c?.encargos ?? padroes.encargos),
    horas_dia: br(c?.horas_dia ?? padroes.horas_dia), horas_mes: br(c?.horas_mes ?? padroes.horas_mes), data: hojeISO(), observacao: "" });
  const [preco, setPreco] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const corpo = (gravar: boolean) => ({ insumo: f.codigo, uf, forma: d.forma, valor: num(d.valor), encargos: num(d.encargos),
    horas_dia: num(d.horas_dia), horas_mes: num(d.horas_mes), data: d.data, observacao: d.observacao, gravar });
  useEffect(() => {
    if (!d.valor) { setPreco(null); return; }
    const t = setTimeout(() => baseHnApi.maoObra(corpo(false)).then((r) => { setPreco(r.preco); setErro(null); }).catch((e) => { setPreco(null); setErro(e.message); }), 250);
    return () => clearTimeout(t);
  }, [d.forma, d.valor, d.encargos, d.horas_dia, d.horas_mes]);
  async function gravar() {
    try { await baseHnApi.maoObra(corpo(true)); salvo(); } catch (e) { setErro((e as Error).message); }
  }
  const dif = preco && f.preco_oficial ? (Number(preco) / Number(f.preco_oficial) - 1) * 100 : null;
  return (
    <div className="form">
      <div className="alvo-preco"><div><span className="mono mudo">SINAPI {f.codigo}</span> <b>{f.descricao}</b></div>
        <div className="mudo pequeno mono">SINAPI {uf}: R$ {brl(f.preco_oficial)}/{f.unidade} (já com os encargos do SINAPI)</div></div>
      <label>Como a HN paga
        <div className="segmentado">{(Object.keys(FORMAS) as CalculoMaoObra["forma"][]).map((k) => (
          <button key={k} type="button" className={d.forma === k ? "ativo" : ""} onClick={() => setD({ ...d, forma: k })}>{FORMAS[k]}</button>))}</div>
      </label>
      <div className="form-linha" style={{ flexWrap: "wrap" }}>
        <label>Valor (R$){d.forma === "diaria" ? " por dia" : d.forma === "mensal" ? " por mês" : " por hora"}
          <input autoFocus className="curto num mono" inputMode="decimal" value={d.valor} onChange={(e) => setD({ ...d, valor: e.target.value })} /></label>
        <label title="Encargos sociais e trabalhistas sobre o valor pago. Diarista ou empreiteiro sem registro: 0">Encargos (%)
          <input className="curto num mono" inputMode="decimal" value={d.encargos} onChange={(e) => setD({ ...d, encargos: e.target.value })} /></label>
        {d.forma === "diaria" && <label>Horas por dia<input className="curto num mono" inputMode="decimal" value={d.horas_dia} onChange={(e) => setD({ ...d, horas_dia: e.target.value })} /></label>}
        {(d.forma === "mensal" || f.unidade.toUpperCase() === "MES") && <label>Horas por mês<input className="curto num mono" inputMode="decimal" value={d.horas_mes} onChange={(e) => setD({ ...d, horas_mes: e.target.value })} /></label>}
      </div>
      <div className="previa-totais">
        <div><span>Custo HN</span><b className="mono">{preco ? `R$ ${brl(preco)}/${f.unidade}` : "—"}</b></div>
        <div><span>SINAPI</span><b className="mono">R$ {brl(f.preco_oficial)}/{f.unidade}</b></div>
        <div><span>Diferença</span><b className={`mono ${dif != null && dif < 0 ? "positivo" : dif != null && dif > 0 ? "negativo" : ""}`}>
          {dif == null ? "—" : `${dif > 0 ? "+" : ""}${dif.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`}</b></div>
      </div>
      <div className="form-linha">
        <label>Data<input type="date" value={d.data} max={hojeISO()} onChange={(e) => setD({ ...d, data: e.target.value })} /></label>
        <label className="cresce">Observação<input value={d.observacao} placeholder="Ex.: diária praticada em Teresina, dez/2026" onChange={(e) => setD({ ...d, observacao: e.target.value })} /></label>
      </div>
      {erro && <div className="faixa erro">{erro}</div>}
      <div className="acoes"><button className="btn primario" disabled={!preco} onClick={gravar}>Gravar na Base HN</button><button className="btn" onClick={cancelar}>Cancelar</button></div>
    </div>
  );
}

function Padroes({ padroes, salvo }: { padroes: PadroesHN; salvo: (p: PadroesHN) => void }) {
  const [d, setD] = useState({ encargos: br(padroes.encargos), horas_dia: br(padroes.horas_dia), horas_mes: br(padroes.horas_mes) });
  const [msg, setMsg] = useState<string | null>(null);
  async function gravar() {
    try { salvo(await baseHnApi.salvarPadroes({ encargos: num(d.encargos), horas_dia: num(d.horas_dia), horas_mes: num(d.horas_mes) })); setMsg("Padrões gravados."); }
    catch (e) { setMsg((e as Error).message); }
  }
  return (
    <details className="caixa pequeno">
      <summary>Padrões da HN (sugeridos em cada cálculo)</summary>
      <div className="form-linha">
        <label>Encargos (%)<input className="curto num mono" value={d.encargos} onChange={(e) => setD({ ...d, encargos: e.target.value })} /></label>
        <label>Horas por dia<input className="curto num mono" value={d.horas_dia} onChange={(e) => setD({ ...d, horas_dia: e.target.value })} /></label>
        <label>Horas por mês<input className="curto num mono" value={d.horas_mes} onChange={(e) => setD({ ...d, horas_mes: e.target.value })} /></label>
        <button className="btn pequeno" onClick={gravar}>Gravar</button>
      </div>
      {msg && <div className="mudo">{msg}</div>}
    </details>
  );
}


const pct = (v: string) => `${br(v)}%`;
const coef = (v: string) => Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 4 });

/** Produtividade da equipe HN por serviço, em % da base (vale para todas as UFs: é da equipe, não do preço). */
function Produtividade({ uf }: { uf: string }) {
  const [lista, setLista] = useState<ProdutividadeHN[]>([]);
  const [termo, setTermo] = useState("");
  const [historico, setHistorico] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = useCallback(() => baseHnApi.produtividades(termo).then(setLista).catch((e) => setErro(e.message)), [termo]);
  useEffect(() => { const t = setTimeout(carregar, 150); return () => clearTimeout(t); }, [carregar]);
  const visiveis = lista.filter((p) => historico || p.vigente || p.situacao === "proposto");
  const acao = (f: () => Promise<unknown>) => f().then(carregar).catch((e) => setErro(e.message));
  return (
    <div className="grade-mercado">
      <section className="cartao">
        <div className="cartao-titulo"><Gauge size={15} /> Nova produtividade HN</div>
        <FormProdutividade uf={uf} salvo={carregar} />
      </section>
      <section className="cartao">
        <div className="cartao-titulo">Produtividade da equipe HN <span className="mudo normal">({lista.filter((p) => p.vigente).length} valendo)</span>
          <div className="barra-busca curta direita"><Search size={15} /><input placeholder="Serviço ou código" value={termo} onChange={(e) => setTermo(e.target.value)} /></div></div>
        <label className="marcar pequeno"><input type="checkbox" checked={historico} onChange={(e) => setHistorico(e.target.checked)} /> Mostrar as antigas (histórico)</label>
        {erro && <div className="faixa erro">{erro}</div>}
        <div className="tabela-rolagem">
          <table className="tabela compacta">
            <thead><tr><th>Serviço</th><th className="num">HN</th><th>Mão de obra (h por unidade)</th><th></th></tr></thead>
            <tbody>
              {visiveis.map((p) => (
                <tr key={p.id} className={p.vigente || p.situacao === "proposto" ? "" : "apagado"}>
                  <td><div className="mono mudo">{p.base} {p.codigo_texto}</div><div>{p.descricao}</div>
                    <div className="mudo pequeno">{p.rotulo_origem} · {diaBR(p.data)}{[p.fonte.obra, p.fonte.documento, p.fonte.observacao].filter(Boolean).map((t) => ` · ${t}`).join("")}</div>
                    {p.situacao === "proposto" ? <span className="estado atencao">para aprovar</span> : p.vigente ? <span className="estado ok">valendo</span> : <span className="estado neutro">histórico</span>}</td>
                  <td className="num mono forte">{pct(p.produtividade)}</td>
                  <td className="pequeno">{p.mao_obra.map((m) => (
                    <div key={m.codigo}><span className="mudo">{m.descricao.slice(0, 34)}</span> <span className="mono">{coef(m.coeficiente)} → <b>{coef(m.coeficiente_hn)}</b> {m.unidade}</span></div>))}</td>
                  <td className="sem-quebra direita-acoes">
                    {p.situacao === "proposto" && <button className="btn pequeno primario" title="Aprovar: passa a valer nos orçamentos" aria-label="Aprovar" onClick={() => acao(() => baseHnApi.aprovarProdutividade(p.id))}><Check size={13} /></button>}
                    <button className="btn pequeno fantasma" title="Excluir" aria-label="Excluir" onClick={() => { if (confirm("Excluir esta produtividade da Base HN?")) acao(() => baseHnApi.excluirProdutividade(p.id)); }}><Trash2 size={13} /></button>
                  </td>
                </tr>
              ))}
              {visiveis.length === 0 && <tr><td colSpan={4} className="mudo centro">Nenhuma produtividade cadastrada. Comece pelos serviços que mais pesam em mão de obra: alvenaria, reboco, contrapiso, pintura.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function FormProdutividade({ uf, salvo }: { uf: string; salvo: () => void }) {
  const [refs, setRefs] = useState<Referencia[]>([]);
  const [q, setQ] = useState("");
  const [achados, setAchados] = useState<Achado[]>([]);
  const [alvo, setAlvo] = useState<Achado | null>(null);
  const [f, setF] = useState({ origem: "medicao" as OrigemProdutividade, produtividade: "100", data: hojeISO(), obra: "", documento: "", observacao: "" });
  const [erro, setErro] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  useEffect(() => { api.referencias().then(setRefs).catch(() => {}); }, []);
  const ref = useMemo(() => {
    const sinapi = refs.filter((r) => r.base === "SINAPI").sort((a, b) => b.mes.localeCompare(a.mes) || (a.regime === "SD" ? -1 : 1));
    return sinapi.find((r) => r.uf === uf) ?? sinapi[0] ?? null;
  }, [refs, uf]);
  useEffect(() => {
    if (!ref || q.trim().length < 2) { setAchados([]); return; }
    const t = setTimeout(() => api.busca(q, "composicao", ref.uf, ref.regime, ref.mes, ref.base).then(setAchados).catch(() => setAchados([])), 200);
    return () => clearTimeout(t);
  }, [q, ref]);
  const valor = Number(num(f.produtividade));
  const horas = valor > 0 ? 100 / valor : null;
  async function salvar() {
    if (!alvo) { setErro("escolha o serviço"); return; }
    setErro(null); setOk(null);
    try {
      await baseHnApi.salvarProdutividade({ base: alvo.base, codigo: alvo.codigo, produtividade: num(f.produtividade), origem: f.origem, data: f.data,
        fonte: { obra: f.obra, documento: f.documento, observacao: f.observacao } });
      setOk(`Produtividade de ${alvo.descricao.slice(0, 40)} gravada.`);
      setAlvo(null); setF({ ...f, documento: "", observacao: "" });
      salvo();
    } catch (e) { setErro((e as Error).message); }
  }
  if (!ref) return <p className="mudo">Importe o SINAPI em Bases de preços para cadastrar produtividades.</p>;
  return (
    <div className="form form-preco">
      {alvo ? (
        <div className="alvo-preco">
          <div><span className="mono mudo">{alvo.base} {cod(alvo.base, alvo.codigo)}</span> <b>{alvo.descricao}</b></div>
          <div className="mudo pequeno mono">unidade {alvo.unidade}<button className="link" onClick={() => setAlvo(null)}>trocar serviço</button></div>
        </div>
      ) : (
        <>
          <label>Serviço (composição do SINAPI)
            <div className="barra-busca"><Search size={16} /><input autoFocus placeholder="Código ou palavras (ex.: alvenaria vedacao bloco)" value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && achados[0]) { setAlvo(achados[0]); setQ(""); } }} /></div></label>
          {achados.length > 0 && (
            <div className="tabela-rolagem baixa"><table className="tabela compacta clicavel"><tbody>
              {achados.slice(0, 30).map((a) => (
                <tr key={a.codigo} onClick={() => { setAlvo(a); setQ(""); }}>
                  <td className="mono">{cod(a.base, a.codigo)}</td><td>{a.descricao}</td><td className="mono">{a.unidade}</td></tr>
              ))}
            </tbody></table></div>
          )}
        </>
      )}
      <div className="form-linha" style={{ flexWrap: "wrap" }}>
        <label>Produtividade (% da base)<input className="curto num mono" inputMode="decimal" value={f.produtividade} onChange={(e) => setF({ ...f, produtividade: e.target.value })} /></label>
        <label>Data<input type="date" value={f.data} max={hojeISO()} onChange={(e) => setF({ ...f, data: e.target.value })} /></label>
      </div>
      {horas != null && <p className="mudo pequeno">{valor === 100 ? "100% = a equipe rende igual à base." : `Com ${pct(num(f.produtividade))}, a mão de obra fica em ${(horas * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}% das horas da base: custo, duração no cronograma e equipe mudam juntos.`}</p>}
      <label>Origem
        <div className="segmentado" style={{ flexWrap: "wrap", width: "auto" }}>{(Object.keys(ORIGENS_PRODUTIVIDADE) as OrigemProdutividade[]).map((o) => (
          <button key={o} type="button" className={f.origem === o ? "ativo" : ""} onClick={() => setF({ ...f, origem: o })}>{ORIGENS_PRODUTIVIDADE[o]}</button>))}</div>
      </label>
      <div className="form-linha">
        <label className="cresce">Obra medida<input value={f.obra} placeholder="Ex.: Canil NOC" onChange={(e) => setF({ ...f, obra: e.target.value })} /></label>
        <label className="cresce">Documento<input value={f.documento} placeholder="diário de obra, planilha" onChange={(e) => setF({ ...f, documento: e.target.value })} /></label>
      </div>
      <label>Observação<input value={f.observacao} placeholder="Ex.: 12 m² por dia por pedreiro, com 1 servente para 2 pedreiros" onChange={(e) => setF({ ...f, observacao: e.target.value })} /></label>
      <p className="mudo pequeno">Nenhum orçamento muda sozinho: na obra, aba Mercado, use “Aplicar produtividade HN”, com prévia.</p>
      {erro && <div className="faixa erro">{erro}</div>}
      {ok && <div className="faixa ok">{ok}</div>}
      <div className="acoes"><button className="btn primario" onClick={salvar}>Gravar na Base HN</button></div>
    </div>
  );
}
