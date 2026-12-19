import { useEffect, useRef, useState } from "react";
import { CalendarRange, Check, ChevronLeft, ChevronRight, Download, ListChecks, Plus, ShoppingCart, Trash2, Upload, X } from "lucide-react";
import { brl, curtoApi, diaBR, hojeISO, pct, type CurtoPrazo as CurtoT, type EstadoPPC, type HistoricoPPC, type Obra, type Prontidao,
  type Semana, type TarefaCurto } from "../api";
import Estado from "../Estado";

const PRONTO: Record<Prontidao, { tipo: "ok" | "atencao" | "erro"; rotulo: string }> = {
  pronta: { tipo: "ok", rotulo: "pronta" }, restricao: { tipo: "atencao", rotulo: "com restrição" }, vencida: { tipo: "erro", rotulo: "restrição vencida" },
};
const COR_PPC: Record<EstadoPPC, "ok" | "atencao" | "erro"> = { ok: "ok", atencao: "atencao", problema: "erro" };

function segunda(iso: string) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d.toISOString().slice(0, 10);
}
function somaDias(iso: string, n: number) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
}
const curta = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

/** Curto prazo: as próximas semanas com as restrições de cada serviço, o plano da semana com o PPC e a planilha do encarregado. */
export default function CurtoPrazo({ obra, versao, irPara }: { obra: Obra; versao: unknown; irPara: (aba: string) => void }) {
  const [inicio, setInicio] = useState(hojeISO());
  const [qtd, setQtd] = useState(6);
  const [c, setC] = useState<CurtoT | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [aberta, setAberta] = useState<string | null>(null);
  const [recarga, setRecarga] = useState(0);
  useEffect(() => {
    curtoApi.obter(obra.id, inicio, qtd).then((x) => { setC(x); setErro(null); }).catch((x: Error) => setErro(x.message));
  }, [obra.id, inicio, qtd, versao, recarga]);

  async function fazer(op: () => Promise<unknown>, ok: string) {
    try { await op(); setErro(null); setAviso(ok); setRecarga((n) => n + 1); } catch (x) { setErro((x as Error).message); setAviso(null); }
  }

  if (!c) return <div className="pagina-aba">{erro ? <div className="faixa erro">{erro}</div> : <span className="mudo">Calculando…</span>}</div>;
  const r = c.resumo;
  return (
    <div className="pagina-aba ff">
      <div className="ff-barra">
        <label className="linha-rotulo"><CalendarRange size={14} /> A partir de
          <input type="date" value={inicio} onChange={(e) => e.target.value && setInicio(e.target.value)} /></label>
        <label className="linha-rotulo">Horizonte
          <select value={qtd} onChange={(e) => setQtd(Number(e.target.value))}>
            {[4, 6, 8].map((n) => <option key={n} value={n}>{n} semanas</option>)}</select></label>
        <span className="mudo pequeno">Datas do cronograma atual{c.tarefas.length ? "" : " — nada previsto neste período"}.</span>
      </div>
      {erro && <div className="faixa erro">{erro}</div>}
      {aviso && !erro && <div className="faixa ok">{aviso}</div>}

      <div className="indicadores">
        <div><span>Serviços no período</span><b>{r.tarefas}</b><small className="mudo">{r.prontas} pronto{r.prontas === 1 ? "" : "s"} para começar</small></div>
        <div><span>Restrições abertas</span><b>{r.restricoes_abertas}</b>
          <small>{r.vencidas ? <Estado tipo="erro">{r.vencidas} serviço{r.vencidas > 1 ? "s" : ""} com prazo vencido</Estado>
            : <Estado tipo="ok">nenhuma vencida</Estado>}</small></div>
        <div><span>Compras no período</span><b>{c.compras.length}</b>
          <small>{r.compras_atrasadas ? <Estado tipo="erro">{r.compras_atrasadas} atrasada{r.compras_atrasadas > 1 ? "s" : ""}</Estado>
            : <Estado tipo="ok">em dia</Estado>}</small></div>
      </div>

      <section className="cartao">
        <div className="cartao-titulo"><CalendarRange size={16} /> Próximas {c.semanas.length} semanas
          <span className="mudo normal">só começa o que está pronto: tire as restrições antes da semana chegar</span></div>
        {c.tarefas.length === 0 ? <p className="mudo">Nenhum serviço previsto neste período. <button className="btn pequeno fantasma" onClick={() => irPara("planejamento")}>Ver cronograma</button></p> : (
          <div className="tabela-rolagem"><table className="tabela curto">
            <thead><tr><th>Item</th><th>Serviço</th>
              {c.semanas.map((s) => <th key={s.inicio} className="sem">{curta(s.inicio)}</th>)}
              <th>Situação</th><th>Restrições</th></tr></thead>
            <tbody>{c.tarefas.map((t) => (
              <LinhaTarefa key={t.id} t={t} c={c} aberta={aberta === t.id} abrir={() => setAberta(aberta === t.id ? null : t.id)} obra={obra} fazer={fazer} />))}</tbody>
          </table></div>)}
      </section>

      {c.compras.length > 0 && (
        <section className="cartao">
          <div className="cartao-titulo"><ShoppingCart size={16} /> Compras com material chegando no período
            <span className="mudo normal">pedidos sugeridos pelo plano de suprimentos</span></div>
          <div className="tabela-rolagem"><table className="tabela">
            <thead><tr><th>Pedir até</th><th>Material</th><th className="num">Quantidade</th><th>Na obra</th><th className="num">Valor (R$)</th><th>Prazo</th></tr></thead>
            <tbody>{c.compras.map((x, i) => (
              <tr key={i}><td className="num">{diaBR(x.data)}</td><td>{x.descricao}</td><td className="num">{x.quantidade} {x.unidade}</td>
                <td className="num">{diaBR(x.na_obra)}</td><td className="num">{brl(x.valor)}</td>
                <td>{x.prazo === "atrasado" ? <Estado tipo="erro">atrasado</Estado> : x.prazo === "7dias" ? <Estado tipo="atencao">esta semana</Estado> : <Estado tipo="ok">no prazo</Estado>}</td></tr>))}</tbody>
          </table></div>
          <div className="acoes"><button className="btn fantasma pequeno" onClick={() => irPara("suprimentos")}>Abrir suprimentos</button></div>
        </section>
      )}

      <PlanoDaSemana obra={obra} inicial={segunda(inicio)} recarga={recarga} aoMudar={() => setRecarga((n) => n + 1)} />
    </div>
  );
}

function LinhaTarefa({ t, c, aberta, abrir, obra, fazer }: { t: TarefaCurto; c: CurtoT; aberta: boolean; abrir: () => void; obra: Obra;
  fazer: (op: () => Promise<unknown>, ok: string) => void }) {
  const vazio = { tipo: "material", descricao: "", responsavel: "", prazo: "" };
  const [n, setN] = useState(vazio);
  const abertas = t.restricoes.filter((x) => !x.resolvida_em);
  const p = PRONTO[t.prontidao];
  return (
    <>
      <tr className={t.critica ? "critica" : undefined}>
        <td className="num">{t.numero}</td>
        <td>{t.nome}<div className="mudo pequeno">{diaBR(t.inicio)} a {diaBR(t.termino)}{Number(t.real) > 0 && ` · ${pct(t.real)} feito`}{t.critica && " · crítica"}</div></td>
        {t.ativa.map((a, i) => <td key={i} className={`sem${a ? " ativa" : ""}`} aria-label={a ? "acontece nesta semana" : ""} />)}
        <td><Estado tipo={p.tipo}>{p.rotulo}</Estado></td>
        <td><button className="btn pequeno fantasma sem-quebra" aria-expanded={aberta} onClick={abrir}>
          {abertas.length ? `${abertas.length} aberta${abertas.length > 1 ? "s" : ""}` : "incluir"} {aberta ? "▴" : "▾"}</button></td>
      </tr>
      {aberta && (
        <tr className="detalhe"><td colSpan={4 + c.semanas.length}>
          {t.restricoes.length > 0 && <ul className="restricoes">{t.restricoes.map((x, i) => (
            <li key={x.id ?? `auto${i}`} className={x.resolvida_em ? "resolvida" : undefined}>
              <span className="chip">{x.tipo_nome}</span> {x.descricao}
              {x.responsavel && <span className="mudo"> · {x.responsavel}</span>}
              {x.prazo && <span className="mudo"> · até {diaBR(x.prazo)}</span>}
              {x.automatica ? <span className="mudo pequeno"> (do plano de suprimentos: some quando a contratação for marcada como feita)</span> : x.resolvida_em
                ? <> <span className="mudo">· resolvida em {diaBR(x.resolvida_em)}</span>
                  <button className="btn pequeno fantasma" onClick={() => fazer(() => curtoApi.alterarRestricao(x.id!, { resolvida_em: null }), "Restrição reaberta.")}>reabrir</button></>
                : <button className="btn pequeno" onClick={() => fazer(() => curtoApi.alterarRestricao(x.id!, { resolvida_em: hojeISO() }), "Restrição resolvida.")}><Check size={12} /> resolvida</button>}
              {x.id && <button className="btn pequeno fantasma" aria-label="Excluir" title="Excluir"
                onClick={() => { if (confirm("Excluir esta restrição?")) fazer(() => curtoApi.excluirRestricao(x.id!), "Restrição excluída."); }}><Trash2 size={12} /></button>}
            </li>))}</ul>}
          <form className="form-restricao" onSubmit={(e) => {
            e.preventDefault();
            fazer(() => curtoApi.restricao(obra.id, { tarefa_id: t.id, ...n, prazo: n.prazo || null }), "Restrição incluída.");
            setN(vazio);
          }}>
            <label>Tipo<select value={n.tipo} onChange={(e) => setN({ ...n, tipo: e.target.value })}>
              {Object.entries(c.tipos).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label className="cresce">O que falta<input required value={n.descricao} placeholder="Ex.: aço da fundação entregue; projeto elétrico aprovado"
              onChange={(e) => setN({ ...n, descricao: e.target.value })} /></label>
            <label>Responsável<input value={n.responsavel} onChange={(e) => setN({ ...n, responsavel: e.target.value })} /></label>
            <label className="curto">Resolver até<input type="date" value={n.prazo} onChange={(e) => setN({ ...n, prazo: e.target.value })} /></label>
            <button className="btn"><Plus size={13} /> Incluir restrição</button>
          </form>
        </td></tr>)}
    </>
  );
}

function PlanoDaSemana({ obra, inicial, recarga, aoMudar }: { obra: Obra; inicial: string; recarga: number; aoMudar: () => void }) {
  const [sem, setSem] = useState(inicial);
  const [s, setS] = useState<Semana | null>(null);
  const [h, setH] = useState<HistoricoPPC | null>(null);
  const [marcadas, setMarcadas] = useState<Record<string, string>>({});
  const [motivo, setMotivo] = useState<Record<string, string>>({});
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const arquivo = useRef<HTMLInputElement>(null);
  useEffect(() => setSem(inicial), [inicial]);
  useEffect(() => {
    curtoApi.semana(obra.id, sem).then((x) => { setS(x); setMarcadas({}); }).catch((x: Error) => setErro(x.message));
    curtoApi.historico(obra.id).then(setH).catch(() => setH(null));
  }, [obra.id, sem, recarga]);

  async function fazer(op: () => Promise<Semana>, ok: string) {
    try { setS(await op()); setErro(null); setAviso(ok); setMarcadas({}); aoMudar(); } catch (x) { setErro((x as Error).message); setAviso(null); }
  }
  if (!s) return null;
  const escolhidas = Object.entries(marcadas);
  return (
    <section className="cartao">
      <div className="cartao-titulo"><ListChecks size={16} /> Plano da semana
        <span className="seletor-semana">
          <button className="btn pequeno fantasma" aria-label="Semana anterior" onClick={() => setSem(somaDias(sem, -7))}><ChevronLeft size={14} /></button>
          {diaBR(s.semana)} a {diaBR(s.fim)}
          <button className="btn pequeno fantasma" aria-label="Próxima semana" onClick={() => setSem(somaDias(sem, 7))}><ChevronRight size={14} /></button>
        </span>
        {s.ppc != null && <Estado tipo={COR_PPC[s.estado]}>PPC {pct(s.ppc)}</Estado>}
      </div>
      {erro && <div className="faixa erro">{erro}</div>}
      {aviso && !erro && <div className="faixa ok">{aviso}</div>}
      <p className="mudo pequeno">Combine com a equipe o que fica pronto até sábado. No fim da semana marque o que foi cumprido; o que não foi pede o motivo.
        O PPC (percentual do planejado concluído) é cumpridos ÷ combinados — acima de 80% a obra está bem planejada.</p>

      {s.compromissos.length > 0 && (
        <div className="tabela-rolagem"><table className="tabela">
          <thead><tr><th>Item</th><th>Serviço</th><th className="num">Meta</th><th className="num">Feito</th><th>Cumpriu?</th><th /></tr></thead>
          <tbody>{s.compromissos.map((x) => (
            <tr key={x.id}>
              <td className="num">{x.numero}</td>
              <td>{x.nome}{x.descricao && <div className="mudo pequeno">{x.descricao}</div>}{x.observacao && <div className="mudo pequeno">obs.: {x.observacao}</div>}</td>
              <td className="num">{pct(x.meta)}</td><td className="num">{pct(x.real)}</td>
              <td>{x.concluido === true ? <Estado tipo="ok">cumpriu</Estado>
                : x.concluido === false ? <Estado tipo="erro">não cumpriu: {x.motivo_nome}</Estado>
                : <span className="acoes-linha">
                  <button className="btn pequeno" onClick={() => fazer(() => curtoApi.fechar(x.id, { concluido: true }), `${x.numero} cumprido; avanço de ${pct(x.meta)} lançado.`)}>
                    <Check size={12} /> Sim</button>
                  <select aria-label="Motivo" value={motivo[x.id] ?? ""} onChange={(e) => setMotivo({ ...motivo, [x.id]: e.target.value })}>
                    <option value="">Não, porque…</option>
                    {Object.entries(s.motivos).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
                  <button className="btn pequeno fantasma" disabled={!motivo[x.id]} onClick={() => fazer(() => curtoApi.fechar(x.id, { concluido: false, motivo: motivo[x.id] }), `${x.numero}: não cumprido.`)}>
                    <X size={12} /> Não</button>
                </span>}</td>
              <td>{x.concluido !== null
                ? <button className="btn pequeno fantasma" title="Reabrir" onClick={() => fazer(() => curtoApi.fechar(x.id, { concluido: null }), "Reaberto.")}>reabrir</button>
                : <button className="btn pequeno fantasma" aria-label="Tirar da semana" title="Tirar da semana"
                  onClick={() => fazer(() => curtoApi.excluir(x.id), "Tirado do plano da semana.")}><Trash2 size={12} /></button>}</td>
            </tr>))}</tbody>
        </table></div>)}

      {s.sugestoes.length > 0 && (
        <>
          <div className="subtitulo">Previstos para esta semana pelo cronograma</div>
          <div className="tabela-rolagem"><table className="tabela">
            <thead><tr><th /><th>Item</th><th>Serviço</th><th className="num">Feito</th><th className="num">Meta até domingo</th></tr></thead>
            <tbody>{s.sugestoes.map((x) => (
              <tr key={x.tarefa_id}>
                <td><input type="checkbox" aria-label={`Incluir ${x.numero}`} checked={x.tarefa_id in marcadas}
                  onChange={(e) => { const m = { ...marcadas }; if (e.target.checked) m[x.tarefa_id] = x.meta; else delete m[x.tarefa_id]; setMarcadas(m); }} /></td>
                <td className="num">{x.numero}</td><td>{x.nome}</td><td className="num">{pct(x.real)}</td>
                <td className="num"><input className="pequeno-num" type="number" min={1} max={100} step={5} value={marcadas[x.tarefa_id] ?? x.meta}
                  onChange={(e) => setMarcadas({ ...marcadas, [x.tarefa_id]: e.target.value })} /> %</td>
              </tr>))}</tbody>
          </table></div>
        </>)}
      <div className="acoes">
        {s.sugestoes.length > 0 && <button className="btn primario" disabled={!escolhidas.length}
          onClick={() => fazer(() => curtoApi.planejar(obra.id, s.semana, escolhidas.map(([tarefa_id, meta]) => ({ tarefa_id, meta }))),
            `${escolhidas.length} serviço${escolhidas.length > 1 ? "s" : ""} no plano da semana.`)}>
          <Plus size={14} /> Incluir na semana{escolhidas.length ? ` (${escolhidas.length})` : ""}</button>}
        {s.compromissos.length > 0 && <>
          <a className="btn" href={curtoApi.planilha(obra.id, s.semana)} download><Download size={14} /> Planilha do encarregado</a>
          <button className="btn" onClick={() => arquivo.current?.click()}><Upload size={14} /> Devolver preenchida</button>
          <input ref={arquivo} type="file" accept=".xlsx" hidden onChange={(e) => {
            const f = e.target.files?.[0]; e.target.value = "";
            if (f) fazer(() => curtoApi.importar(obra.id, f), "Planilha lida: semana fechada e avanço lançado no acompanhamento.");
          }} />
        </>}
      </div>

      {h && h.semanas.some((x) => x.ppc != null) && <Historico h={h} />}
    </section>
  );
}

function Historico({ h }: { h: HistoricoPPC }) {
  const fechadas = h.semanas.filter((x) => x.ppc != null).slice(-12);
  const L = 520, A = 140, m = { e: 34, d: 8, t: 8, b: 22 };
  const bw = Math.min((L - m.e - m.d) / Math.max(fechadas.length, 1), 56);
  const y = (v: number) => m.t + (1 - v / 100) * (A - m.t - m.b);
  return (
    <div className="ppc-historico">
      <div className="subtitulo">PPC das últimas semanas {h.ppc_geral && <Estado tipo={COR_PPC[h.estado]}>geral {pct(h.ppc_geral)}</Estado>}</div>
      <div className="ppc-linha">
        <svg viewBox={`0 0 ${L} ${A}`} className="ppc-grafico" role="img" aria-label="PPC por semana">
          {[0, 50, 80, 100].map((v) => <g key={v}><line x1={m.e} x2={L - m.d} y1={y(v)} y2={y(v)} className={v === 80 ? "s-meta" : "s-grade"} />
            <text x={m.e - 5} y={y(v) + 4} textAnchor="end" className="s-eixo">{v}%</text></g>)}
          {fechadas.map((x, i) => {
            const v = Number(x.ppc);
            return <g key={x.semana}>
              <rect x={m.e + i * bw + bw * 0.18} width={bw * 0.64} y={y(v)} height={A - m.b - y(v)} className={`barra-${x.estado}`}><title>{`${diaBR(x.semana)}: ${pct(x.ppc)}`}</title></rect>
              <text x={m.e + i * bw + bw / 2} y={A - 6} textAnchor="middle" className="s-eixo">{curta(x.semana)}</text></g>;
          })}
        </svg>
        {h.motivos.length > 0 && (
          <div className="motivos">
            <div className="mudo pequeno">Por que não cumpriu</div>
            <ol>{h.motivos.slice(0, 5).map((x) => <li key={x.motivo}>{x.nome} <b>{x.vezes}×</b></li>)}</ol>
          </div>)}
      </div>
    </div>
  );
}
