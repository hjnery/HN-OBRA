import { useEffect, useMemo, useState } from "react";
import { Activity, CalendarClock, Camera, FileText, GraduationCap, Receipt, RotateCcw, Trash2 } from "lucide-react";
import { acompApi, aprendizadoApi, brl, fotosApi, type Foto, diaBR, hojeISO, pct, type Acompanhamento as AcompT, type EstadoAcomp, type Obra, type PreviaReprogramacao, type SugestaoProdutividade } from "../api";
import Estado from "../Estado";

const COR: Record<EstadoAcomp, "ok" | "atencao" | "erro"> = { ok: "ok", atencao: "atencao", problema: "erro" };
const ROTULO: Record<EstadoAcomp, string> = { ok: "em dia", atencao: "atenção", problema: "atrasada" };
const indice = (v: string | null) => (v == null ? "—" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 2 }));

/** Acompanhamento da obra: medição do avanço, gastos reais, previsto × real, projeção e reprogramação. */
export default function Acompanhamento({ obra, versao, irPara }: { obra: Obra; versao: unknown; irPara: (aba: string) => void }) {
  const [corte, setCorte] = useState(hojeISO());
  const [a, setA] = useState<AcompT | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [novos, setNovos] = useState<Record<string, string>>({});
  const [previa, setPrevia] = useState<PreviaReprogramacao | null>(null);
  const [obs, setObs] = useState("");
  useEffect(() => {
    acompApi.obter(obra.id, corte).then((x) => { setA(x); setErro(null); }).catch((x: Error) => setErro(x.message));
  }, [obra.id, corte, versao]);

  async function executar(op: () => Promise<AcompT>, ok: string) {
    try { setA(await op()); setErro(null); setAviso(ok); setNovos({}); } catch (x) { setErro((x as Error).message); setAviso(null); }
  }

  if (!a) return <div className="pagina-aba">{erro ? <div className="faixa erro">{erro}</div> : <span className="mudo">Calculando…</span>}</div>;
  if (a.tarefas.length === 0) {
    return (
      <div className="pagina-aba">
        <section className="cartao intro">
          <div className="cartao-titulo"><Activity size={16} /> O acompanhamento parte do cronograma</div>
          <p>Gere o cronograma e salve a linha de base quando o cliente aprovar. Depois, toda semana, lance aqui quanto de cada serviço
            ficou pronto e os gastos da obra: o programa compara com o previsto, projeta o término e o custo final.</p>
          <div className="acoes"><button className="btn primario" onClick={() => irPara("planejamento")}>Ir para o cronograma</button></div>
        </section>
      </div>
    );
  }
  const ind = a.indicadores, proj = a.projecao;
  const mudou = Object.entries(novos).filter(([id, v]) => v !== "" && v !== a.tarefas.find((t) => t.id === id)?.real);

  return (
    <div className="pagina-aba ff">
      <div className="ff-barra">
        <label className="linha-rotulo"><CalendarClock size={14} /> Data da medição
          <input type="date" value={corte} onChange={(e) => e.target.value && setCorte(e.target.value)} /></label>
        <span className="mudo pequeno">Previsto pela {a.base ? <>linha de base <b>{a.base.nome}</b></> : "programação atual (salve uma linha de base para comparar)"}
          {a.status_em && <> · reprogramado em {diaBR(a.status_em)}</>}</span>
        <div className="direita acoes">
          <button className="btn" onClick={() => acompApi.previaReprogramar(obra.id, corte).then(setPrevia).catch((x: Error) => setErro(x.message))}
            title="Refaz o cronograma a partir desta data com o avanço lançado"><RotateCcw size={14} /> Reprogramar</button>
          <a className="btn primario" href={acompApi.pdf(obra.id, corte, obs)} download><FileText size={14} /> Relatório para o cliente</a>
        </div>
      </div>
      {erro && <div className="faixa erro">{erro}</div>}
      {aviso && !erro && <div className="faixa ok">{aviso}</div>}

      {previa && (
        <section className="cartao">
          <div className="cartao-titulo"><RotateCcw size={16} /> Reprogramar a partir de {diaBR(previa.corte)}</div>
          <p>Término hoje: <b>{diaBR(previa.termino_antes)}</b> → com o avanço medido: <b>{diaBR(previa.termino_depois)}</b>
            {previa.atraso_dias > 0 ? ` (${previa.atraso_dias} dias depois)` : previa.atraso_dias < 0 ? ` (${-previa.atraso_dias} dias antes)` : " (sem mudança)"}.</p>
          <p className="mudo pequeno">Serviços concluídos ficam nas datas reais; os em andamento fazem só o que falta a partir desta data; os não iniciados não começam antes dela.
            O cronograma de agora fica guardado como linha de base “Antes da reprogramação”.</p>
          <div className="acoes">
            <button className="btn primario" onClick={async () => {
              try { await acompApi.reprogramar(obra.id, previa.corte); setPrevia(null); setAviso("Cronograma reprogramado."); setA(await acompApi.obter(obra.id, corte)); }
              catch (x) { setErro((x as Error).message); }
            }}>Reprogramar</button>
            <button className="btn fantasma" onClick={() => setPrevia(null)}>Cancelar</button>
          </div>
        </section>
      )}

      <div className="indicadores">
        <div><span>Avanço físico</span><b>{pct(ind.fisico_real)}</b>
          <small><Estado tipo={COR[a.estados.prazo]}>previsto {pct(ind.fisico_previsto)}</Estado></small></div>
        <div><span>Ritmo (IDP)</span><b>{indice(ind.idp)}</b>
          <small className="mudo">{ind.idp ? `fez ${Math.round(Number(ind.idp) * 100)}% do que devia até aqui` : "sem previsto até esta data"}</small></div>
        <div><span>Término</span><b>{proj ? diaBR(proj.termino_projetado) : "—"}</b>
          <small>{proj && (proj.atraso_dias > 0 ? <Estado tipo={proj.atraso_dias > 7 ? "erro" : "atencao"}>{proj.atraso_dias} dias após {diaBR(proj.termino_base)}</Estado>
            : <Estado tipo="ok">no prazo ({diaBR(proj.termino_base)})</Estado>)}</small></div>
        <div><span>Custo (IDC)</span><b>{indice(ind.idc)}</b>
          <small>{ind.custo_final ? <Estado tipo={COR[a.estados.custo]}>final previsto R$ {brl(ind.custo_final)}</Estado>
            : <span className="mudo">lance os gastos para comparar com o meta</span>}</small></div>
      </div>

      <section className="cartao">
        <div className="cartao-titulo">Curva S — previsto × realizado</div>
        <CurvaS a={a} />
      </section>

      <section className="cartao">
        <div className="cartao-titulo">Medição de {diaBR(corte)}
          <span className="mudo normal">digite o % acumulado de cada serviço e clique em lançar</span></div>
        <div className="tabela-rolagem"><table className="tabela">
          <thead><tr><th>Item</th><th>Serviço</th><th>Período previsto</th><th className="num">Previsto</th><th className="num">Realizado</th>
            <th className="num">Novo %</th><th>Situação</th></tr></thead>
          <tbody>{a.tarefas.map((t) => (
            <tr key={t.id}>
              <td className="num">{t.numero}</td><td>{t.nome}</td>
              <td className="mudo pequeno">{diaBR(t.inicio_base)} a {diaBR(t.termino_base)}</td>
              <td className="num">{pct(t.previsto)}</td>
              <td className="num">{pct(t.real)}{t.medido_em && <div className="mudo pequeno">{diaBR(t.medido_em)}</div>}</td>
              <td className="num"><input className="pequeno-num" type="number" min={0} max={100} step={5} placeholder={t.real}
                value={novos[t.id] ?? ""} onChange={(e) => setNovos({ ...novos, [t.id]: e.target.value })} /></td>
              <td><Estado tipo={COR[t.estado]}>{ROTULO[t.estado]}</Estado></td>
            </tr>))}</tbody>
        </table></div>
        <div className="acoes">
          <button className="btn primario" disabled={mudou.length === 0}
            onClick={() => executar(() => acompApi.avancar(obra.id, corte, mudou.map(([tarefa_id, percentual]) => ({ tarefa_id, percentual }))),
              `Medição de ${diaBR(corte)} lançada (${mudou.length} serviço${mudou.length > 1 ? "s" : ""}).`)}>
            Lançar medição{mudou.length ? ` (${mudou.length})` : ""}</button>
          <span className="mudo pequeno">O avanço é acumulado: 60% quer dizer que 60% do serviço já está pronto. Na mesma data, um novo lançamento corrige o anterior.</span>
        </div>
      </section>

      <Gastos a={a} obra={obra} corte={corte} executar={executar} />

      <Aprender obra={obra} versao={a} />

      <section className="cartao">
        <div className="cartao-titulo"><FileText size={16} /> Relatório para o cliente</div>
        <label className="form">Observações que vão no relatório (opcional)
          <textarea rows={3} value={obs} onChange={(e) => setObs(e.target.value)} placeholder="Ex.: fundação liberada pela fiscalização; chuva parou a obra 3 dias." /></label>
        <p className="mudo pequeno">O PDF sai no padrão HN com o avanço previsto × realizado, a curva S, o término previsto, a situação de cada serviço, o que começa nos próximos 30 dias
          e as fotos dos 31 dias até a data da medição. Não mostra custos internos (meta e gastos).</p>
        <Fotos obra={obra} corte={corte} />
      </section>
    </div>
  );
}

function Gastos({ a, obra, corte, executar }: { a: AcompT; obra: Obra; corte: string; executar: (op: () => Promise<AcompT>, ok: string) => void }) {
  const vazio = { data: corte, descricao: "", categoria: "material", valor: "", fornecedor: "", documento: "", tarefa_id: "" };
  const [g, setG] = useState(vazio);
  useEffect(() => setG((x) => ({ ...x, data: corte })), [corte]);
  const total = useMemo(() => a.gastos.reduce((s, x) => s + Number(x.valor), 0), [a.gastos]);
  return (
    <section className="cartao">
      <div className="cartao-titulo"><Receipt size={16} /> Gastos reais
        <span className="mudo normal">R$ {brl(a.indicadores.real)} até {diaBR(a.corte)} · serviço executado vale R$ {brl(a.indicadores.agregado)} pelo meta</span></div>
      <form className="form-linha quebra" onSubmit={(e) => { e.preventDefault(); executar(() => acompApi.gasto(obra.id, { ...g, tarefa_id: g.tarefa_id || null }), "Gasto lançado."); setG(vazio); }}>
        <label className="curto">Data<input type="date" required value={g.data} onChange={(e) => setG({ ...g, data: e.target.value })} /></label>
        <label className="cresce">Descrição<input required value={g.descricao} placeholder="Ex.: concreto usinado, folha da semana" onChange={(e) => setG({ ...g, descricao: e.target.value })} /></label>
        <label>Categoria<select value={g.categoria} onChange={(e) => setG({ ...g, categoria: e.target.value })}>
          {Object.entries(a.categorias).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="curto">Valor (R$)<input required inputMode="decimal" value={g.valor} onChange={(e) => setG({ ...g, valor: e.target.value.replace(",", ".") })} /></label>
        <label>Fornecedor<input value={g.fornecedor} onChange={(e) => setG({ ...g, fornecedor: e.target.value })} /></label>
        <label className="curto">Documento<input value={g.documento} placeholder="NF, recibo" onChange={(e) => setG({ ...g, documento: e.target.value })} /></label>
        <label>Serviço (opcional)<select value={g.tarefa_id} onChange={(e) => setG({ ...g, tarefa_id: e.target.value })}>
          <option value="">—</option>{a.tarefas.map((t) => <option key={t.id} value={t.id}>{t.numero} {t.nome.slice(0, 40)}</option>)}</select></label>
        <button className="btn primario">Lançar gasto</button>
      </form>
      {a.gastos.length > 0 && (
        <div className="tabela-rolagem"><table className="tabela">
          <thead><tr><th>Data</th><th>Descrição</th><th>Categoria</th><th>Fornecedor</th><th>Documento</th><th className="num">Valor (R$)</th><th /></tr></thead>
          <tbody>{a.gastos.map((x) => (
            <tr key={x.id}><td className="num">{diaBR(x.data)}</td><td>{x.descricao}</td><td>{x.rotulo}</td><td>{x.fornecedor ?? ""}</td><td>{x.documento ?? ""}</td>
              <td className="num">{brl(x.valor)}</td>
              <td><button className="btn pequeno fantasma" aria-label="Excluir" title="Excluir"
                onClick={() => { if (confirm("Excluir este gasto?")) executar(() => acompApi.excluirGasto(x.id), "Gasto excluído."); }}><Trash2 size={13} /></button></td></tr>))}
            <tr className="total"><td colSpan={5}>Total lançado</td><td className="num">{brl(total.toFixed(2))}</td><td /></tr></tbody>
        </table></div>)}
    </section>
  );
}

function CurvaS({ a }: { a: AcompT }) {
  const L = 760, A = 220, m = { e: 40, d: 12, t: 10, b: 26 };
  const datas = [...a.curva_prevista.map((p) => p.data), ...a.curva.map((p) => p.data)].sort();
  if (datas.length < 2) return <p className="mudo pequeno">Salve uma linha de base e lance medições para ver a curva.</p>;
  const t0 = Date.parse(datas[0]), t1 = Math.max(Date.parse(datas[datas.length - 1]), t0 + 86400000);
  const x = (iso: string) => m.e + ((Date.parse(iso) - t0) / (t1 - t0)) * (L - m.e - m.d);
  const y = (v: string) => m.t + (1 - Number(v) / 100) * (A - m.t - m.b);
  const linha = (pts: [string, string][]) => pts.map(([d, v], i) => `${i ? "L" : "M"}${x(d).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${L} ${A}`} className="curva-s" role="img" aria-label="Curva S: avanço previsto e realizado em % do total">
      {[0, 25, 50, 75, 100].map((v) => <g key={v}><line x1={m.e} x2={L - m.d} y1={y(String(v))} y2={y(String(v))} className="s-grade" />
        <text x={m.e - 6} y={y(String(v)) + 4} textAnchor="end" className="s-eixo">{v}%</text></g>)}
      <line x1={x(a.corte)} x2={x(a.corte)} y1={m.t} y2={A - m.b} className="hoje" />
      <text x={x(a.corte)} y={A - 8} textAnchor="middle" className="s-eixo">{diaBR(a.corte)}</text>
      <path d={linha(a.curva_prevista.map((p) => [p.data, p.previsto]))} className="serie-prevista" fill="none" />
      <path d={linha(a.curva.map((p) => [p.data, p.real]))} className="serie-real" fill="none" />
      {a.curva.map((p) => <circle key={p.data} cx={x(p.data)} cy={y(p.real)} r={3.5} className="ponto-real"><title>{`${diaBR(p.data)}: realizado ${pct(p.real)} · previsto ${pct(p.previsto)}`}</title></circle>)}
      <text x={m.e} y={A - 8} className="s-eixo">{diaBR(datas[0])}</text>
      <text x={L - m.d} y={A - 8} textAnchor="end" className="s-eixo">{diaBR(datas[datas.length - 1])}</text>
    </svg>
  );
}

/** Tarefas concluídas viram sugestão de produtividade da equipe HN; só valem levadas à Base HN (aprovação). */
function Aprender({ obra, versao }: { obra: Obra; versao: unknown }) {
  const [lista, setLista] = useState<SugestaoProdutividade[] | null>(null);
  const [marcados, setMarcados] = useState<Set<string>>(new Set());
  const [msg, setMsg] = useState<{ tipo: "ok" | "erro"; texto: string } | null>(null);
  const [rev, setRev] = useState(0);
  useEffect(() => { aprendizadoApi.sugestoes(obra.id).then((r) => setLista(r.sugestoes)).catch(() => setLista([])); }, [obra.id, versao, rev]);
  const num = (v: string) => Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 1 });
  const chave = (t: string, c: number) => `${t}|${c}`;
  const alternar = (k: string) => { const n = new Set(marcados); if (n.has(k)) n.delete(k); else n.add(k); setMarcados(n); };
  const levar = async () => {
    try {
      const servicos = [...marcados].map((k) => { const [tarefa_id, c] = k.split("|"); return { tarefa_id, codigo: Number(c) }; });
      const r = await aprendizadoApi.levar(obra.id, servicos);
      setMarcados(new Set()); setRev((x) => x + 1); setMsg({ tipo: "ok", texto: `${r.length} produtividade(s) gravada(s) na Base HN; valem para as próximas obras e para “Aplicar produtividade” no meta.` });
    } catch (e) { setMsg({ tipo: "erro", texto: (e as Error).message }); }
  };
  return (
    <section className="cartao">
      <div className="cartao-titulo"><GraduationCap size={16} /> Aprender com a obra: produtividade da equipe</div>
      <p className="mudo pequeno">Cada tarefa concluída (100%) compara os dias úteis que levou com os previstos pelas horas da composição, supondo a equipe planejada.
        Terminou antes? A equipe rende mais que o planejado. Nada muda sozinho: marque o que confere com o que você viu na obra e leve à Base HN.</p>
      {msg && <div className={`faixa ${msg.tipo}`}>{msg.tipo === "ok" ? "● " : "■ "}{msg.texto}</div>}
      {!lista ? <p className="mudo">Calculando…</p> : lista.length === 0 ? <p className="mudo">Ainda não há tarefa concluída com horas de mão de obra. Lance o avanço até 100% para a medida aparecer.</p> : (
        <div className="tabela-rolagem"><table className="tabela">
          <thead><tr><th /><th>Tarefa</th><th className="num">Dias previstos</th><th className="num">Dias reais</th><th className="num">Rendeu</th><th>Serviço</th><th className="num" title="Produtividade que o cronograma usou (base × fator da obra)">Planejada</th><th className="num">Na Base HN</th><th className="num">Medida</th></tr></thead>
          <tbody>{lista.flatMap((t) => t.servicos.map((s, i) => {
            const k = chave(t.tarefa_id, s.codigo); const r = Number(t.rendimento);
            return (
              <tr key={k}>
                <td>{s.levada ? <Estado tipo="ok">na base</Estado> : <input type="checkbox" checked={marcados.has(k)} onChange={() => alternar(k)} aria-label={`Levar ${s.codigo_texto}`} />}</td>
                <td>{i === 0 ? <>{t.numero} {t.nome}<div className="mudo pequeno">{diaBR(t.inicio_real)} a {diaBR(t.termino_real)} · equipe {t.equipe}</div></> : ""}</td>
                <td className="num mono">{i === 0 ? num(t.dias_previstos) : ""}</td><td className="num mono">{i === 0 ? num(t.dias_reais) : ""}</td>
                <td className="num">{i === 0 ? <span title={r > 150 || r < 67 ? "Diferença grande: confira se a equipe foi a planejada antes de levar" : undefined}>
                  <Estado tipo={r > 150 || r < 67 ? "atencao" : r >= 95 ? "ok" : "erro"}>{t.rendimento}%</Estado></span> : ""}</td>
                <td><span className="mono">{s.codigo_texto}</span> {s.descricao}</td>
                <td className="num mono">{s.atual}%</td><td className="num mono">{s.base_hn ? `${s.base_hn}%` : "—"}</td><td className="num mono forte">{s.sugerida}%</td>
              </tr>);
          }))}</tbody>
        </table></div>)}
      <div className="acoes">
        <button className="btn primario" disabled={marcados.size === 0} onClick={levar}>Levar {marcados.size || ""} à Base HN</button>
        <button className="btn" onClick={() => { location.hash = "base-hn"; }}>Ver produtividades na Base HN</button>
      </div>
    </section>
  );
}

/** Fotos da obra: o relatório do cliente leva as dos 31 dias até a data da medição. */
function Fotos({ obra, corte }: { obra: Obra; corte: string }) {
  const [lista, setLista] = useState<Foto[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(0);
  const carregar = () => fotosApi.listar(obra.id).then(setLista).catch((e: Error) => setErro(e.message));
  useEffect(() => { carregar(); }, [obra.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const enviar = async (arquivos: FileList | null) => {
    if (!arquivos?.length) return;
    setEnviando(arquivos.length); setErro(null);
    for (const a of Array.from(arquivos)) {
      try { await fotosApi.enviar(obra.id, a, corte); } catch (e) { setErro(`${a.name}: ${(e as Error).message}`); }
      setEnviando((n) => n - 1);
    }
    carregar();
  };
  const inicio = new Date(Date.parse(corte) - 30 * 86400000).toISOString().slice(0, 10);
  const noRelatorio = lista.filter((f) => f.data >= inicio && f.data <= corte).length;
  return (
    <div className="fotos-obra">
      <div className="fotos-cab"><Camera size={15} /> <b>Fotos da obra</b>
        <span className="mudo pequeno">{noRelatorio} entram no relatório de {diaBR(corte)} · {lista.length} no total</span>
        <label className="btn pequeno">{enviando ? `Enviando ${enviando}…` : "Adicionar fotos"}
          <input type="file" accept="image/jpeg,image/png" multiple hidden onChange={(e) => { enviar(e.target.files); e.target.value = ""; }} /></label>
      </div>
      {erro && <div className="faixa erro">■ {erro}</div>}
      {lista.length === 0 ? <p className="mudo pequeno">Adicione fotos tiradas na obra: elas recebem a data da medição (dá para mudar) e uma legenda.</p> : (
        <div className="fotos-grade">{[...lista].reverse().map((f) => {
          const entra = f.data >= inicio && f.data <= corte;
          return (
            <figure key={f.id} className={entra ? "entra" : ""}>
              <img src={fotosApi.url(f.id)} alt={f.legenda || f.nome} loading="lazy" />
              <figcaption>
                <input type="date" value={f.data} onChange={(e) => fotosApi.editar(f.id, { data: e.target.value }).then(carregar)} aria-label="Data da foto" />
                <input defaultValue={f.legenda} placeholder="Legenda" onBlur={(e) => e.target.value !== f.legenda && fotosApi.editar(f.id, { legenda: e.target.value }).then(carregar)} />
                <span className="fotos-acoes">{entra ? <Estado tipo="ok">no relatório</Estado> : <span className="mudo pequeno">fora do período</span>}
                  <button className="btn-icone" title="Excluir a foto" onClick={() => window.confirm("Excluir esta foto?") && fotosApi.excluir(f.id).then(carregar)}><Trash2 size={13} /></button></span>
              </figcaption>
            </figure>);
        })}</div>)}
    </div>
  );
}
