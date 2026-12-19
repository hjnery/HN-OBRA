import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BookmarkPlus, CalendarDays, ChevronDown, ChevronRight, ChevronUp, Diamond, Download, FileSpreadsheet, FileText, Flag, GitBranch, Plus, Redo2, RefreshCw, Target, Trash2, Undo2, Upload, X } from "lucide-react";
import { brl, cronoExtraApi, diaBR, diaNum, diaSemana, hojeISO, numDia, planoApi, sistemaApi, TIPOS_DEPENDENCIA, TIPOLOGIAS, type ModeloSequencia, type Obra, type Plano, type Tarefa } from "../api";
import Estado from "../Estado";

const ALTURA = 32; // altura da linha, igual na tabela e no Gantt
const ESCALA = 46; // altura do cabeçalho de datas
const ZOOM: Record<string, { rotulo: string; px: number }> = { dia: { rotulo: "Dia", px: 26 }, semana: { rotulo: "Semana", px: 9 }, mes: { rotulo: "Mês", px: 3.2 } };
const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const DIAS_SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
const CURVAS: Record<string, string> = { linear: "Linear", inicio: "Início carregado", fim: "Fim carregado" };

type Arrasto = { tipo: "mover" | "esticar" | "ligar"; id: string; x0: number; dx: number; x: number; y: number };

/** Calendário no navegador, só para traduzir o arrasto da barra em duração (a conta que vale é a do servidor). */
function rendimento(plano: Plano, dia: number, externa: boolean, parados: Set<string>): number {
  const horas = plano.calendario.jornada.map(Number);
  const iso = numDia(dia);
  if (parados.has(iso)) return 0;
  const r = horas[diaSemana(dia)] / Math.max(...horas);
  return externa && plano.calendario.chuva_meses.includes(+iso.slice(5, 7)) ? r * Number(plano.calendario.chuva_fator) : r;
}

export default function Planejamento({ obra, temMeta, irParaMeta }: { obra: Obra; temMeta: boolean; irParaMeta: () => void }) {
  const [plano, setPlano] = useState<Plano | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [zoom, setZoom] = useState("semana");
  const [sel, setSel] = useState<string | null>(null);
  const [painel, setPainel] = useState<"tarefa" | "calendario" | null>(null);
  const [baseId, setBaseId] = useState<string | null>(null);
  const [desfazer, setDesfazer] = useState<Record<string, unknown>[]>([]);
  const [refazer, setRefazer] = useState<Record<string, unknown>[]>([]);
  const [editando, setEditando] = useState<{ id: string; campo: string } | null>(null);
  const [arrasto, setArrasto] = useState<Arrasto | null>(null);
  const [avisosAbertos, setAvisosAbertos] = useState(false);
  const [gerando, setGerando] = useState(false);
  const [simples, setSimples] = useState(() => localStorage.getItem("hnobra.cronograma.simples") === "1");
  const [aviso, setAviso] = useState<string | null>(null);
  const arquivoMsp = useRef<HTMLInputElement>(null);
  const grade = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);

  const carregar = useCallback((base: string | null = baseId) => planoApi.obter(obra.id, base).then(setPlano).catch((e: Error) => setErro(e.message)), [obra.id, baseId]);
  useEffect(() => { carregar(); }, [carregar]);

  /** Toda edição passa por aqui: guarda o estado para o desfazer, aplica e mostra o plano recalculado. */
  const aplicar = useCallback(async (operacao: () => Promise<Plano>, guardar = true) => {
    const antes = plano?.estado;
    try {
      let novo = await operacao();
      if (baseId) novo = await planoApi.obter(obra.id, baseId);
      setPlano(novo); setErro(null);
      if (guardar && antes) { setDesfazer((d) => [...d, antes]); setRefazer([]); }
      return true;
    } catch (e) {
      const msg = (e as Error).message;
      // a tela pode estar com um cronograma velho (gerado ou restaurado em outro lugar): recarrega e avisa
      if (/não encontrad/i.test(msg)) {
        try { setPlano(await planoApi.obter(obra.id, baseId ?? undefined)); setErro("O cronograma tinha mudado fora desta tela; recarreguei. Tente de novo."); return false; } catch { /* segue */ }
      }
      setErro(msg); return false;
    }
  }, [plano, baseId, obra.id]);

  const voltar = useCallback(async (de: Record<string, unknown>[], setDe: typeof setDesfazer, setPara: typeof setDesfazer) => {
    if (!de.length || !plano) return;
    const atual = plano.estado, alvo = de[de.length - 1];
    if (await aplicar(() => planoApi.restaurar(obra.id, alvo), false)) { setDe(de.slice(0, -1)); setPara((p) => [...p, atual]); }
  }, [plano, aplicar, obra.id]);
  const fazerDesfazer = useCallback(() => voltar(desfazer, setDesfazer, setRefazer), [voltar, desfazer]);
  const fazerRefazer = useCallback(() => voltar(refazer, setRefazer, setDesfazer), [voltar, refazer]);

  const tarefas = plano?.tarefas ?? [];
  const selecionada = tarefas.find((t) => t.id === sel) ?? null;
  const editar = (t: Tarefa, dados: Record<string, unknown>) => aplicar(() => planoApi.editarTarefa(t.id, dados));
  const excluir = (t: Tarefa) => { setPainel(null); setSel(null); return aplicar(() => planoApi.excluirTarefa(t.id)); };
  const novaTarefa = (tipo: "tarefa" | "marco") => {
    const pai = selecionada ? (selecionada.tipo === "resumo" ? selecionada.id : selecionada.pai_id) : null;
    return aplicar(() => planoApi.criarTarefa(obra.id, { nome: tipo === "marco" ? "Novo marco" : "Nova tarefa", tipo, pai_id: pai }));
  };

  // teclado: Ctrl+Z / Ctrl+Y, Delete, Esc
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      const emCampo = /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !emCampo) { e.preventDefault(); if (e.shiftKey) fazerRefazer(); else fazerDesfazer(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y" && !emCampo) { e.preventDefault(); fazerRefazer(); }
      else if (e.key === "Escape") { if (editando) setEditando(null); else if (painel) setPainel(null); else setSel(null); }
      else if (e.key === "Delete" && !emCampo && selecionada && !painel) { e.preventDefault(); excluir(selecionada); }
      else if (e.key === "Enter" && !emCampo && selecionada && !painel) { e.preventDefault(); setPainel("tarefa"); }
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  });

  // ---- geometria do Gantt
  const geo = useMemo(() => {
    if (!plano?.prazo) return null;
    const px = ZOOM[zoom].px;
    const datas = tarefas.flatMap((t) => [t.inicio, t.termino, t.termino_tarde, t.base_inicio, t.base_termino, t.limite, t.nao_antes]).filter(Boolean) as string[];
    const d0 = Math.min(...datas.map(diaNum)) - 3;
    const d1 = Math.max(...datas.map(diaNum)) + Math.max(14, Math.round(240 / px));
    const parados = new Set(plano.calendario.feriados.filter((f) => !f.trabalha).map((f) => f.data));
    return { px, d0, d1, largura: (d1 - d0 + 1) * px, x: (iso: string) => (diaNum(iso) - d0) * px, parados };
  }, [plano, tarefas, zoom]);
  const linhaDe = useMemo(() => new Map(tarefas.map((t, i) => [t.id, i])), [tarefas]);

  // ---- arrasto das barras
  useEffect(() => {
    if (!arrasto || !geo || !plano) return;
    const ponto = (e: PointerEvent) => { const r = svg.current!.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    const mover = (e: PointerEvent) => setArrasto((a) => a && { ...a, dx: e.clientX - a.x0, ...ponto(e) });
    const soltar = (e: PointerEvent) => {
      const a = arrasto, t = tarefas.find((x) => x.id === a.id);
      setArrasto(null);
      if (!t || !t.inicio || !t.termino) return;
      const dias = Math.round((e.clientX - a.x0) / geo.px);
      if (a.tipo === "ligar") {
        const alvo = tarefas[Math.floor(ponto(e).y / ALTURA)];
        if (alvo && alvo.id !== t.id && alvo.tipo !== "resumo") aplicar(() => planoApi.criarDependencia(obra.id, { de: t.id, para: alvo.id, tipo: "TI" }));
        else if (alvo?.tipo === "resumo") setErro("Solte sobre uma tarefa: a etapa (tarefa-resumo) não recebe dependência.");
      } else if (dias !== 0 && a.tipo === "mover") {
        editar(t, { nao_antes: numDia(diaNum(t.inicio) + dias) });
      } else if (dias !== 0 && t.tipo === "tarefa") {
        let soma = 0;
        for (let d = diaNum(t.inicio); d <= diaNum(t.termino) + dias; d++) soma += rendimento(plano, d, t.externa, geo.parados);
        editar(t, { duracao: Math.max(1, Math.floor(soma + 1e-9)) });
      }
    };
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar, { once: true });
    return () => { window.removeEventListener("pointermove", mover); window.removeEventListener("pointerup", soltar); };
  }, [arrasto?.id, arrasto?.tipo]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!temMeta) {
    return (
      <div className="pagina-aba">
        <section className="cartao intro">
          <div className="cartao-titulo"><Target size={16} /> O cronograma nasce do orçamento meta</div>
          <p>Cada tarefa do cronograma carrega os itens do orçamento <b>meta</b> (o custo que a HN pretende gastar) e, por eles, o preço de venda.
            É isso que permite tirar o físico-financeiro de venda e de desembolso do mesmo plano.</p>
          <div className="acoes"><button className="btn primario" onClick={irParaMeta}>Criar o orçamento meta</button></div>
        </section>
      </div>
    );
  }
  if (!plano) return <div className="pagina-aba mudo">{erro ? <div className="faixa erro">{erro}</div> : "Abrindo o planejamento…"}</div>;
  const trocarModo = () => { const v = !simples; setSimples(v); localStorage.setItem("hnobra.cronograma.simples", v ? "1" : "0"); };

  const importarMsp = async (f: File | undefined) => {
    if (!f) return;
    const tem = (plano?.tarefas.length ?? 0) > 0;
    if (tem && !window.confirm("Substituir o cronograma atual pelo do arquivo do MS Project? Dá para desfazer com Ctrl+Z.")) return;
    if (await aplicar(() => cronoExtraApi.importarMsproject(obra.id, f, tem))) { setGerando(false); setAviso(`Cronograma importado de “${f.name}”. Confira as tarefas sem item do orçamento na Análise.`); }
  };

  const salvarModelo = async () => {
    const nome = window.prompt("Nome do modelo (ex.: Residência térrea, Reforma de banheiros). As etapas e as ligações entre elas viram o modelo para as próximas obras.", obra.tipologia ?? "");
    if (!nome?.trim()) return;
    try { const m = await cronoExtraApi.salvarModelo(obra.id, nome.trim(), obra.tipologia ?? undefined); setAviso(`Modelo “${m.nome}” salvo. Ele aparece em “Gerar de novo” › Sequência pelo modelo.`); setErro(null); }
    catch (e) { setErro((e as Error).message); }
  };

  if (tarefas.length === 0 || gerando) {
    return <Gerar obra={obra} erro={erro} temPlano={tarefas.length > 0} inicioAtual={plano.prazo?.inicio ?? null} cancelar={() => setGerando(false)} importar={importarMsp}
      gerar={async (dados) => { if (await aplicar(() => planoApi.gerar(obra.id, dados), tarefas.length > 0)) setGerando(false); }} />;
  }
  const prazo = plano.prazo!, g = geo!;

  return (
    <div className="plan">
      <div className="barra-ferramentas">
        <button className="btn icone" title="Desfazer (Ctrl+Z)" disabled={!desfazer.length} onClick={fazerDesfazer}><Undo2 size={15} /></button>
        <button className="btn icone" title="Refazer (Ctrl+Y)" disabled={!refazer.length} onClick={fazerRefazer}><Redo2 size={15} /></button>
        <span className="separador" />
        <button className="btn pequeno" onClick={() => novaTarefa("tarefa")} title="Nova tarefa na etapa selecionada"><Plus size={14} /> Tarefa</button>
        <button className="btn pequeno" onClick={() => novaTarefa("marco")} title="Marco: data importante, sem duração"><Diamond size={13} /> Marco</button>
        <span className="separador" />
        <span className="segmentado pequeno">{Object.entries(ZOOM).map(([k, z]) => <button key={k} className={zoom === k ? "ativo" : ""} onClick={() => setZoom(k)}>{z.rotulo}</button>)}</span>
        <span className="separador" />
        <button className="btn pequeno" onClick={() => setPainel("calendario")} title="Início da obra, jornada, feriados e período chuvoso"><CalendarDays size={14} /> Calendário</button>
        <LinhaDeBase plano={plano} baseId={baseId} escolher={(id) => { setBaseId(id); carregar(id); }}
          salvar={(nome) => aplicar(() => planoApi.salvarBase(obra.id, nome), false)}
          excluir={(id) => { setBaseId(null); return aplicar(() => planoApi.excluirBase(id), false); }} />
        <button className="btn pequeno" onClick={() => setGerando(true)} title="Gerar de novo a partir do orçamento meta"><RefreshCw size={13} /> Gerar de novo</button>
        {!simples && <button className="btn pequeno" onClick={salvarModelo} title="Guardar as etapas e as ligações deste cronograma como modelo para as próximas obras"><BookmarkPlus size={13} /> Salvar como modelo</button>}
        <span className="separador" />
        <span className="segmentado pequeno" title="Simples esconde as colunas de ligação e folga e os botões avançados">
          <button className={simples ? "ativo" : ""} onClick={() => !simples && trocarModo()}>Simples</button>
          <button className={simples ? "" : "ativo"} onClick={() => simples && trocarModo()}>Completo</button>
        </span>
        <div className="direita">
          {!simples && <>
            <a className="btn pequeno" href={cronoExtraApi.msprojectUrl(obra.id)} download title="Exportar para o MS Project (arquivo XML que o Project abre)"><Download size={13} /> MS Project</a>
            <button className="btn pequeno" onClick={() => arquivoMsp.current?.click()} title="Importar um cronograma salvo no MS Project como XML"><Upload size={13} /> Importar</button>
            <input ref={arquivoMsp} type="file" accept=".xml" hidden onChange={(e) => { importarMsp(e.target.files?.[0]); e.target.value = ""; }} />
          </>}
          <a className="btn pequeno" href={planoApi.pdf(obra.id, "mensal")} download title="Cronograma, Gantt e físico-financeiro de venda, para o cliente"><FileText size={13} /> PDF</a>
          <a className="btn pequeno" href={planoApi.excel(obra.id, "mensal")} download title="Cronograma e físico-financeiro de venda e de meta (uso interno)"><FileSpreadsheet size={13} /> Excel</a>
        </div>
      </div>
      <div className="plan-resumo">
        <div><span>Início</span><b className="mono">{diaBR(prazo.inicio)}</b></div>
        <div><span>Término</span><b className="mono">{diaBR(prazo.termino)}</b></div>
        <div><span>Prazo</span><b className="mono">{prazo.dias_corridos} dias corridos</b><small>{prazo.dias_uteis} dias de trabalho</small></div>
        <div><span>Caminho crítico</span><b><Estado tipo="erro">{plano.criticas} tarefa{plano.criticas === 1 ? "" : "s"}</Estado></b></div>
        {plano.base && <div><span>Contra “{plano.base.nome}”</span><b>{plano.base.desvio_dias === 0 ? <Estado tipo="ok">no prazo</Estado>
          : plano.base.desvio_dias > 0 ? <Estado tipo="erro">{plano.base.desvio_dias} dia(s) útil(eis) de atraso</Estado>
          : <Estado tipo="ok">{-plano.base.desvio_dias} dia(s) útil(eis) adiantado</Estado>}</b></div>}
        {plano.avisos.length > 0 && (
          <button className="estado atencao clicavel" onClick={() => setAvisosAbertos(!avisosAbertos)}>
            {plano.avisos.length} aviso{plano.avisos.length > 1 ? "s" : ""} {avisosAbertos ? <ChevronUp size={12} /> : <ChevronDown size={12} />}</button>)}
        <div className="plan-legenda">
          <span><i className="lg critica" /> crítica</span><span><i className="lg normal" /> com folga</span><span><i className="lg folga" /> folga</span>
          {plano.base && <span><i className="lg base" /> linha de base</span>}
        </div>
      </div>
      {aviso && <div className="faixa ok"><span>● {aviso}</span><button className="btn-icone" onClick={() => setAviso(null)} title="Fechar"><X size={14} /></button></div>}
      {erro && <div className="faixa erro"><span>{erro}</span><button className="btn-icone" onClick={() => setErro(null)} title="Fechar"><X size={14} /></button></div>}
      {avisosAbertos && plano.avisos.length > 0 && (
        <div className="faixa atencao coluna">{plano.avisos.map((a, i) => (
          <button key={i} className="aviso-linha" onClick={() => { if (a.tarefa_id) { setSel(a.tarefa_id); setPainel("tarefa"); } }}>▲ {a.texto}</button>))}</div>)}

      <div className="gantt" ref={grade}>
        <table className={`tabela planilha gantt-tabela${simples ? " simples" : ""}`}>
          <thead><tr><th className="g-item">Item</th><th className="g-nome">Tarefa</th><th className="g-dias num" title="Duração em dias de trabalho">Dias</th>
            <th className="g-data">Início</th><th className="g-data">Término</th><th className="g-pred" title="Predecessoras: número da tarefa, tipo e defasagem. Ex.: 2.1 · 2.1II+3 · 1.4TT-2">Depende de</th>
            <th className="g-folga num" title="Folga total em dias úteis">Folga</th><th className="g-abrir" /></tr></thead>
          <tbody>{tarefas.map((t) => {
            const celula = (campo: string, valor: string, salvar: (v: string) => void, tipo = "text") => (
              editando?.id === t.id && editando.campo === campo
                ? <input autoFocus type={tipo} className="celula-edicao" defaultValue={valor} onFocus={(e) => tipo === "text" && e.target.select()}
                    onBlur={(e) => { setEditando(null); if (e.target.value !== valor) salvar(e.target.value); }}
                    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") { (e.target as HTMLInputElement).value = valor; setEditando(null); } e.stopPropagation(); }} />
                : null);
            const abrir = (campo: string) => (e: React.MouseEvent) => { e.stopPropagation(); setSel(t.id); setEditando({ id: t.id, campo }); };
            const detalhes = (e: React.MouseEvent) => { e.stopPropagation(); setSel(t.id); setPainel("tarefa"); };
            const resumo = t.tipo === "resumo";
            return (
              <tr key={t.id} className={`${resumo ? `grupo n${Math.min(t.nivel, 3)}` : "item"} ${sel === t.id ? "sel" : ""} ${t.critica && !resumo ? "critica" : ""}`}
                onClick={() => setSel(t.id)}>
                <td className="mono g-item" onDoubleClick={detalhes}>{t.numero}</td>
                <td className="g-nome editavel" onDoubleClick={abrir("nome")} title={t.nome}>
                  {celula("nome", t.nome, (v) => editar(t, { nome: v })) ?? <span className="uma-linha" style={{ paddingLeft: (t.nivel - 1) * 12 }}>
                    {t.tipo === "marco" && <Diamond size={11} className="ic-marco" />}{t.nome}</span>}</td>
                <td className={`num mono g-dias ${resumo || t.tipo === "marco" ? "" : "editavel"}`} onDoubleClick={!resumo && t.tipo !== "marco" ? abrir("duracao") : undefined}>
                  {editando?.id === t.id && editando.campo === "duracao"
                    ? <NumeroVivo autoFocus className="celula-edicao" valor={t.duracao} min={1} salvar={(v) => editar(t, { duracao: v })} aoSair={() => setEditando(null)} />
                    : t.tipo === "marco" ? "—" : t.duracao}</td>
                <td className={`mono g-data ${resumo ? "" : "editavel"}`} onDoubleClick={!resumo ? abrir("inicio") : undefined}
                  title={t.nao_antes ? `Não iniciar antes de ${diaBR(t.nao_antes)}` : resumo ? undefined : "Digitar uma data cria a restrição “não iniciar antes de”"}>
                  {celula("inicio", t.inicio ?? "", (v) => editar(t, { nao_antes: v || null }), "date") ?? <>{diaBR(t.inicio)}{t.nao_antes && <Flag size={10} className={t.restricao_domina ? "ic-restricao domina" : "ic-restricao"} />}</>}</td>
                <td className="mono g-data">{diaBR(t.termino)}{t.limite && <Flag size={10} className={t.termino && t.termino > t.limite ? "ic-restricao domina" : "ic-restricao"} />}</td>
                <td className={`mono g-pred ${resumo ? "" : "editavel"}`} onDoubleClick={!resumo ? abrir("pred") : undefined} title={t.predecessoras}>
                  {celula("pred", t.predecessoras, (v) => editar(t, { predecessoras: v })) ?? <span className="uma-linha">{t.predecessoras}</span>}</td>
                <td className="num mono g-folga">{resumo || t.folga_total == null ? "" : t.critica ? <span className="marca-critica" title="Tarefa crítica">■ {t.folga_total}</span> : t.folga_total}</td>
                <td className="g-abrir"><button className="btn-icone" title="Detalhes da tarefa (Enter)" onClick={detalhes}><ChevronRight size={14} /></button></td>
              </tr>);
          })}</tbody>
        </table>

        <div className="gantt-direita" style={{ width: g.largura }}>
          <EscalaDeDatas d0={g.d0} d1={g.d1} px={g.px} zoom={zoom} />
          <svg ref={svg} width={g.largura} height={tarefas.length * ALTURA} className={`gantt-svg ${arrasto ? "arrastando" : ""}`}>
            <defs>
              <pattern id="hachura" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#c62f3b" /><rect width="2" height="6" fill="#9f1f2b" /></pattern>
              <marker id="seta" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#7b8683" /></marker>
              <marker id="seta-critica" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#c62f3b" /></marker>
            </defs>
            <FundoDoGantt plano={plano} d0={g.d0} d1={g.d1} px={g.px} altura={tarefas.length * ALTURA} parados={g.parados} zoom={zoom} />
            {tarefas.map((t, i) => (i % 2 ? <rect key={t.id} x={0} y={i * ALTURA} width={g.largura} height={ALTURA} className="g-zebra" /> : null))}
            {sel && linhaDe.has(sel) && <rect x={0} y={linhaDe.get(sel)! * ALTURA} width={g.largura} height={ALTURA} className="g-sel" />}
            {plano.dependencias.map((d) => {
              const a = tarefas[linhaDe.get(d.de)!], b = tarefas[linhaDe.get(d.para)!];
              if (!a?.inicio || !b?.inicio || !a.termino || !b.termino) return null;
              const x1 = d.tipo[0] === "T" ? g.x(a.termino) + g.px : g.x(a.inicio), x2 = d.tipo[1] === "I" ? g.x(b.inicio) : g.x(b.termino) + g.px;
              const y1 = linhaDe.get(d.de)! * ALTURA + ALTURA / 2, y2 = linhaDe.get(d.para)! * ALTURA + ALTURA / 2;
              const fora = d.tipo[0] === "T" ? 7 : -7, chega = d.tipo[1] === "I" ? -9 : 9;
              const meio = y2 > y1 ? y2 - ALTURA / 2 : y2 + ALTURA / 2;
              const caminho = (d.tipo === "TI" && x2 + chega >= x1 + fora)
                ? `M${x1},${y1} H${x1 + fora} V${y2} H${x2}` : `M${x1},${y1} H${x1 + fora} V${meio} H${x2 + chega} V${y2} H${x2}`;
              const critica = a.critica && b.critica;
              return <path key={d.id} d={caminho} className={`g-seta ${critica ? "critica" : ""}`} markerEnd={`url(#${critica ? "seta-critica" : "seta"})`}
                onClick={() => { setSel(d.para); setPainel("tarefa"); }}><title>{`${d.de_numero} → ${d.para_numero} · ${d.tipo}${d.defasagem ? (d.defasagem > 0 ? "+" : "") + d.defasagem + (d.corridos ? "c" : "") : ""} (clique para editar)`}</title></path>;
            })}
            {tarefas.map((t, i) => {
              if (!t.inicio || !t.termino) return null;
              const y = i * ALTURA, movendo = arrasto?.id === t.id ? arrasto : null;
              let x = g.x(t.inicio), w = Math.max(g.x(t.termino) + g.px - x, 3);
              if (movendo?.tipo === "mover") x += movendo.dx;
              if (movendo?.tipo === "esticar") w = Math.max(w + movendo.dx, g.px * 0.6);
              const rotulo = `${t.numero} ${t.nome}\n${diaBR(t.inicio)} a ${diaBR(t.termino)} · ${t.duracao} dia(s)${t.critica ? " · crítica" : ` · folga ${t.folga_total}`}`;
              if (t.tipo === "resumo") return (
                <g key={t.id} onClick={() => setSel(t.id)}><title>{rotulo}</title>
                  <path d={`M${x},${y + 11} H${x + w} V${y + 20} L${x + w - 5},${y + 15} H${x + 5} L${x},${y + 20} Z`} className="g-resumo" /></g>);
              if (t.tipo === "marco") {
                const cx = g.x(t.termino) + g.px + (movendo?.tipo === "mover" ? movendo.dx : 0), cy = y + ALTURA / 2;
                return (
                  <g key={t.id} onClick={() => setSel(t.id)} onDoubleClick={() => { setSel(t.id); setPainel("tarefa"); }}><title>{rotulo}</title>
                    <path d={`M${cx},${cy - 8} L${cx + 8},${cy} L${cx},${cy + 8} L${cx - 8},${cy} Z`} className={`g-marco ${t.critica ? "critica" : ""}`}
                      onPointerDown={(e) => { e.preventDefault(); setSel(t.id); setArrasto({ tipo: "mover", id: t.id, x0: e.clientX, dx: 0, x: 0, y: 0 }); }} />
                    <text x={cx + 13} y={cy + 4} className="g-texto">{t.nome}</text></g>);
              }
              const folga = t.termino_tarde && !t.critica ? g.x(t.termino_tarde) + g.px : 0;
              return (
                <g key={t.id} onClick={() => setSel(t.id)} onDoubleClick={() => { setSel(t.id); setPainel("tarefa"); }}>
                  <title>{rotulo}</title>
                  {t.base_inicio && t.base_termino && <rect x={g.x(t.base_inicio)} y={y + 24} width={Math.max(g.x(t.base_termino) + g.px - g.x(t.base_inicio), 3)} height={4} rx={2} className="g-base" />}
                  {folga > x + w && !movendo && <path d={`M${x + w},${y + ALTURA / 2} H${folga} m0,-4 v8`} className="g-folga" />}
                  <rect x={x} y={y + 7} width={w} height={16} rx={3} className={`g-barra ${t.critica ? "critica" : ""} ${movendo ? "movendo" : ""}`}
                    onPointerDown={(e) => { e.preventDefault(); setSel(t.id); setArrasto({ tipo: "mover", id: t.id, x0: e.clientX, dx: 0, x: 0, y: 0 }); }} />
                  <rect x={x + w - Math.min(5, w / 3)} y={y + 7} width={Math.min(5, w / 3) + 3} height={16} className="g-pega" onPointerDown={(e) => { e.preventDefault(); e.stopPropagation(); setSel(t.id); setArrasto({ tipo: "esticar", id: t.id, x0: e.clientX, dx: 0, x: 0, y: 0 }); }}><title>Arraste para mudar a duração</title></rect>
                  <circle cx={x + w + 8} cy={y + ALTURA / 2} r={4.5} className="g-conector" onPointerDown={(e) => { e.preventDefault(); e.stopPropagation(); setSel(t.id);
                    const r = svg.current!.getBoundingClientRect(); setArrasto({ tipo: "ligar", id: t.id, x0: e.clientX, dx: 0, x: e.clientX - r.left, y: e.clientY - r.top }); }}>
                    <title>Arraste até outra tarefa para criar a dependência (término → início)</title></circle>
                </g>);
            })}
            {tarefas.map((t, i) => (t.limite && t.termino ? <path key={`l${t.id}`} d={`M${g.x(t.limite) + g.px},${i * ALTURA + 4} v${ALTURA - 8}`} className={`g-limite ${t.termino > t.limite ? "estourado" : ""}`}><title>{`Data limite ${diaBR(t.limite)}`}</title></path> : null))}
            {arrasto?.tipo === "ligar" && (() => { const t = tarefas[linhaDe.get(arrasto.id)!]; return t?.termino ? <line x1={g.x(t.termino) + g.px + 8} y1={linhaDe.get(arrasto.id)! * ALTURA + ALTURA / 2} x2={arrasto.x} y2={arrasto.y} className="g-ligando" /> : null; })()}
            {(() => { const hoje = diaNum(hojeISO()); return hoje >= g.d0 && hoje <= g.d1 ? <line x1={(hoje - g.d0 + 0.5) * g.px} x2={(hoje - g.d0 + 0.5) * g.px} y1={0} y2={tarefas.length * ALTURA} className="g-hoje"><title>Hoje</title></line> : null; })()}
          </svg>
        </div>
      </div>
      <div className="plan-rodape mudo pequeno">
        Na tabela: duplo clique edita a célula · Enter abre os detalhes · Delete exclui · Ctrl+Z desfaz. No gráfico: arraste a barra (início), a borda direita (duração) ou a bolinha até outra tarefa (dependência)
      </div>

      {painel === "tarefa" && selecionada && <PainelTarefa key={selecionada.id} t={selecionada} plano={plano} fechar={() => setPainel(null)} editar={(d) => editar(selecionada, d)}
        excluir={() => excluir(selecionada)} aplicar={aplicar} />}
      {painel === "calendario" && <PainelCalendario plano={plano} obra={obra} fechar={() => setPainel(null)} aplicar={aplicar} />}
    </div>
  );
}

// ---------------------------------------------------------------- cabeçalho e fundo do Gantt

function EscalaDeDatas({ d0, d1, px, zoom }: { d0: number; d1: number; px: number; zoom: string }) {
  const meses: { x: number; w: number; rotulo: string }[] = [], marcas: { x: number; rotulo: string; forte: boolean }[] = [];
  for (let d = d0; d <= d1; d++) {
    const iso = numDia(d), dia = +iso.slice(8, 10);
    if (d === d0 || dia === 1) meses.push({ x: (d - d0) * px, w: 0, rotulo: `${MESES[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}` });
    meses[meses.length - 1].w += px;
    if (zoom === "dia") marcas.push({ x: (d - d0) * px, rotulo: String(dia), forte: diaSemana(d) === 0 });
    else if (zoom === "semana" && diaSemana(d) === 0) marcas.push({ x: (d - d0) * px, rotulo: `${iso.slice(8, 10)}/${iso.slice(5, 7)}`, forte: true });
    else if (zoom === "mes" && (dia === 1 || dia === 16)) marcas.push({ x: (d - d0) * px, rotulo: String(dia), forte: dia === 1 });
  }
  return (
    <svg className="gantt-escala" width={(d1 - d0 + 1) * px} height={ESCALA}>
      {meses.map((m, i) => (<g key={i}><line x1={m.x} x2={m.x} y1={0} y2={ESCALA} className="e-linha" />{m.w > 46 && <text x={m.x + 6} y={16} className="e-mes">{m.rotulo}</text>}</g>))}
      {marcas.map((m, i) => (<g key={i}>{m.forte && <line x1={m.x} x2={m.x} y1={24} y2={ESCALA} className="e-linha" />}
        <text x={m.x + (zoom === "dia" ? px / 2 : 4)} y={38} textAnchor={zoom === "dia" ? "middle" : "start"} className="e-dia">{m.rotulo}</text></g>))}
      <line x1={0} x2={(d1 - d0 + 1) * px} y1={ESCALA - 0.5} y2={ESCALA - 0.5} className="e-base" />
    </svg>
  );
}

function FundoDoGantt({ plano, d0, d1, px, altura, parados, zoom }: { plano: Plano; d0: number; d1: number; px: number; altura: number; parados: Set<string>; zoom: string }) {
  const jornada = plano.calendario.jornada.map(Number), cheio = Math.max(...jornada);
  const faixas: JSX.Element[] = [];
  for (let d = d0; d <= d1; d++) {
    const iso = numDia(d), horas = parados.has(iso) ? 0 : jornada[diaSemana(d)];
    if (zoom !== "mes" && horas < cheio) faixas.push(<rect key={d} x={(d - d0) * px} y={0} width={px} height={altura} className={horas === 0 ? "g-parado" : "g-meio"} />);
    if (+iso.slice(8, 10) === 1 || (zoom !== "mes" && diaSemana(d) === 0)) faixas.push(<line key={`l${d}`} x1={(d - d0) * px} x2={(d - d0) * px} y1={0} y2={altura} className={+iso.slice(8, 10) === 1 ? "g-mes" : "g-semana"} />);
  }
  return <g>{faixas}</g>;
}

// ---------------------------------------------------------------- gerar o cronograma

function Gerar({ obra, erro, temPlano, inicioAtual, gerar, cancelar, importar }: { obra: Obra; erro: string | null; temPlano: boolean; inicioAtual: string | null; gerar: (d: Record<string, unknown>) => Promise<void>; cancelar: () => void; importar: (f: File | undefined) => void }) {
  const [inicio, setInicio] = useState(inicioAtual ?? hojeISO());
  const [manter, setManter] = useState(true);
  const [agrupamento, setAgrupamento] = useState("etapa");
  const [sequencia, setSequencia] = useState("construtiva");
  const [equipe, setEquipe] = useState("1");
  const [ocupado, setOcupado] = useState(false);
  const [modelos, setModelos] = useState<ModeloSequencia[]>([]);
  const [modeloId, setModeloId] = useState("");
  useEffect(() => { sistemaApi.modelos().then((m) => { setModelos(m); setModeloId((m.find((x) => x.tipologia === obra.tipologia) ?? m[0])?.id ?? ""); }).catch(() => setModelos([])); }, [obra.tipologia]);
  const opcao = (valor: string, atual: string, escolher: (v: string) => void, titulo: string, texto: string) => (
    <button type="button" className={`opcao ${atual === valor ? "ativo" : ""}`} onClick={() => escolher(valor)}><b>{titulo}</b><span>{texto}</span></button>);
  return (
    <div className="pagina-aba">
      <section className="cartao intro">
        <div className="cartao-titulo"><GitBranch size={16} /> {temPlano ? "Gerar o cronograma de novo" : "Gerar o cronograma a partir do orçamento meta"}</div>
        <p>O programa monta um rascunho para você ajustar: cada {agrupamento === "etapa" ? "subetapa" : "item"} do orçamento meta vira uma tarefa, a duração sai da mão de obra da
          composição{obra.tipologia === "pavimentacao" ? " (no SICRO, da produção da equipe)" : ""} e as tarefas são ligadas pela lógica da obra (fundação, estrutura, alvenaria com as instalações, cobertura, revestimento, acabamentos), com frentes em paralelo. Depois é só ajustar no Gantt.</p>
        {temPlano && <div className="faixa atencao">▲ Gerar de novo refaz as tarefas a partir do orçamento meta. {manter ? "As tarefas que continuam com o mesmo nome voltam com a duração, a equipe, as datas e as ligações que você ajustou; marcos também. Só o que é novo recebe a sequência padrão." : "Tudo volta ao padrão: durações, equipes e ligações ajustadas se perdem."} As linhas de base continuam guardadas, e dá para desfazer (Ctrl+Z).</div>}
        {erro && <div className="faixa erro">{erro}</div>}
        <form className="form gerar" onSubmit={async (e) => { e.preventDefault(); setOcupado(true); await gerar({ inicio, agrupamento, sequencia, equipe, substituir: temPlano, manter_ajustes: manter, modelo_id: modeloId }); setOcupado(false); }}>
          <div className="form-linha">
            <label>Início da obra<input type="date" required value={inicio} onChange={(e) => setInicio(e.target.value)} /></label>
            <label title="Número de profissionais (ou de equipes, no SICRO) de cada tarefa; dá para mudar tarefa a tarefa depois">Profissionais por tarefa
              <input type="number" min={1} value={equipe} onChange={(e) => setEquipe(e.target.value)} /></label>
          </div>
          {temPlano && <label className="marcar"><input type="checkbox" checked={manter} onChange={(e) => setManter(e.target.checked)} /> Manter os ajustes que já fiz (durações, equipes, datas, ligações e marcos)</label>}
          <div className="rotulo-grupo">Uma tarefa para cada…</div>
          <div className="opcoes">
            {opcao("etapa", agrupamento, setAgrupamento, "Subetapa", "Junta os itens de cada subetapa (e de cada local, se houver quantidades por local). Cronograma enxuto, bom para começar.")}
            {opcao("item", agrupamento, setAgrupamento, "Item do orçamento", "Uma tarefa por item, com as etapas como resumo. Mais detalhe, mais trabalho para manter.")}
          </div>
          <div className="rotulo-grupo">Sequência inicial</div>
          <div className="opcoes">
            {opcao("construtiva", sequencia, setSequencia, "Pela lógica da obra (recomendado)", "Reconhece as etapas pelo nome e liga as frentes em paralelo: alvenaria durante a estrutura, instalações com a alvenaria, revestimento quando há parede, forro depois da cobertura. Ninguém fica solto.")}
            {opcao("serie", sequencia, setSequencia, "Em série, na ordem do orçamento", "Cada tarefa começa quando a anterior termina. Você solta as que podem andar em paralelo.")}
            {opcao("nenhuma", sequencia, setSequencia, "Sem dependências", "Todas começam no primeiro dia; você liga uma a uma.")}
            {modelos.length > 0 && opcao("modelo", sequencia, setSequencia, "Pelo modelo de sequência", "As etapas são ligadas como no modelo enviado pelo assistente; dentro de cada etapa, em série.")}
          </div>
          {sequencia === "modelo" && (
            <label>Modelo
              <select value={modeloId} onChange={(e) => setModeloId(e.target.value)}>
                {modelos.map((m) => <option key={m.id} value={m.id}>{m.nome} — {TIPOLOGIAS[m.tipologia] ?? m.tipologia} ({m.atividades.length} atividades)</option>)}</select></label>)}
          <div className="acoes">
            <button className="btn primario" disabled={ocupado}>{ocupado ? "Gerando…" : temPlano ? "Substituir o cronograma" : "Gerar cronograma"}</button>
            {temPlano && <button type="button" className="btn" onClick={cancelar}>Cancelar</button>}
            <label className="btn" title="Usar um cronograma feito no MS Project (salvo como XML)"><Upload size={13} /> Importar do MS Project
              <input type="file" accept=".xml" hidden onChange={(e) => { importar(e.target.files?.[0]); e.target.value = ""; }} /></label>
          </div>
        </form>
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- linha de base

function LinhaDeBase({ plano, baseId, escolher, salvar, excluir }: { plano: Plano; baseId: string | null; escolher: (id: string | null) => void;
  salvar: (nome: string) => Promise<boolean>; excluir: (id: string) => Promise<boolean> }) {
  const [nome, setNome] = useState<string | null>(null);
  return (
    <span className="linha-base">
      {plano.linhas_base.length > 0 && (
        <select className="chip-select" value={baseId ?? ""} onChange={(e) => escolher(e.target.value || null)} title="Comparar o plano atual com uma linha de base">
          <option value="">Comparar com…</option>
          {plano.linhas_base.map((b) => <option key={b.id} value={b.id}>{b.nome} ({diaBR(b.data)})</option>)}
        </select>)}
      {baseId && <button className="btn-icone" title="Excluir esta linha de base" onClick={() => excluir(baseId)}><Trash2 size={13} /></button>}
      {nome === null
        ? <button className="btn pequeno" onClick={() => setNome("")} title="Guardar as datas e os valores do plano aprovado para comparar depois"><Flag size={13} /> Linha de base</button>
        : (
          <form className="linha-base-form" onSubmit={async (e) => { e.preventDefault(); if (await salvar(nome)) setNome(null); }}>
            <input autoFocus placeholder="Nome (ex.: Plano aprovado)" value={nome} onChange={(e) => setNome(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") setNome(null); e.stopPropagation(); }} />
            <button className="btn pequeno primario">Salvar</button>
            <button type="button" className="btn-icone" onClick={() => setNome(null)} title="Cancelar"><X size={13} /></button>
          </form>)}
    </span>
  );
}

// ---------------------------------------------------------------- número que grava sozinho

/** Campo numérico que grava meio segundo depois da última mudança (digitar ou setinhas), sem esperar sair do
 * campo: duração e equipe mudam o início, o término, as sucessoras e o Gantt na hora. */
function NumeroVivo({ valor, salvar, min, autoFocus, className, aoSair }: {
  valor: number; salvar: (v: string) => void; min?: number; autoFocus?: boolean; className?: string; aoSair?: () => void }) {
  const [texto, setTexto] = useState(String(valor));
  const focado = useRef(false), relogio = useRef<number>();
  const enviado = useRef(String(valor));
  useEffect(() => { if (!focado.current) setTexto(String(valor)); enviado.current = String(valor); }, [valor]);
  const gravar = (v: string) => {
    window.clearTimeout(relogio.current);
    if (v === "" || v === enviado.current || (min !== undefined && Number(v) < min)) return;
    enviado.current = v; salvar(v);
  };
  return <input type="number" min={min} autoFocus={autoFocus} className={className} value={texto}
    onFocus={(e) => { focado.current = true; e.target.select(); }}
    onChange={(e) => { const v = e.target.value; setTexto(v); window.clearTimeout(relogio.current); relogio.current = window.setTimeout(() => gravar(v), 500); }}
    onBlur={() => { focado.current = false; gravar(texto); if (texto === "") setTexto(String(valor)); aoSair?.(); }}
    onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") { window.clearTimeout(relogio.current); setTexto(String(valor)); aoSair?.(); } e.stopPropagation(); }} />;
}

// ---------------------------------------------------------------- painel da tarefa

function PainelTarefa({ t, plano, fechar, editar, excluir, aplicar }: { t: Tarefa; plano: Plano; fechar: () => void; editar: (d: Record<string, unknown>) => Promise<boolean>;
  excluir: () => void; aplicar: (op: () => Promise<Plano>) => Promise<boolean> }) {
  const resumo = t.tipo === "resumo";
  const entram = plano.dependencias.filter((d) => d.para === t.id), saem = plano.dependencias.filter((d) => d.de === t.id);
  const nomeDe = (id: string) => { const x = plano.tarefas.find((y) => y.id === id); return x ? `${x.numero} ${x.nome}` : ""; };
  const candidatas = plano.tarefas.filter((x) => x.tipo !== "resumo" && x.id !== t.id && !entram.some((d) => d.de === x.id));
  const [nova, setNova] = useState("");
  const [itemNovo, setItemNovo] = useState("");
  const texto = (campo: string, valor: string | number, tipo = "text", extra: Record<string, unknown> = {}) => (
    <input type={tipo} defaultValue={valor} key={`${campo}${valor}`} {...extra}
      onBlur={(e) => { if (e.target.value !== String(valor)) editar({ [campo]: e.target.value === "" && tipo === "date" ? null : e.target.value }); }}
      onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />);
  return (
    <aside className="painel-lateral estreito">
      <div className="painel-cab">
        <div style={{ flex: 1 }}><div className="mono mudo pequeno">{t.numero} · {resumo ? "etapa (tarefa-resumo)" : t.tipo === "marco" ? "marco" : "tarefa"}</div>
          <h2 className="painel-titulo">{t.nome}</h2></div>
        <button className="btn-icone" onClick={fechar} title="Fechar (Esc)"><X size={18} /></button>
      </div>
      <div className="quadro-datas">
        <div><span>Início</span><b className="mono">{diaBR(t.inicio)}</b></div><div><span>Término</span><b className="mono">{diaBR(t.termino)}</b></div>
        {!resumo && <div><span>Mais tarde</span><b className="mono">{diaBR(t.termino_tarde)}</b></div>}
        <div><span>Folga</span><b>{t.critica ? <Estado tipo="erro">crítica{t.folga_total ? ` (${t.folga_total})` : ""}</Estado> : <Estado tipo="ok">{t.folga_total} dia(s)</Estado>}</b></div>
      </div>
      {t.desvio_dias != null && t.base_termino && <p className="pequeno">Linha de base: {diaBR(t.base_inicio)} a {diaBR(t.base_termino)} ·{" "}
        {t.desvio_dias === 0 ? "sem desvio" : t.desvio_dias > 0 ? <b className="texto-erro">{t.desvio_dias} dia(s) útil(eis) de atraso</b> : `${-t.desvio_dias} dia(s) útil(eis) adiantada`}</p>}
      <div className="form">
        <label>Nome{texto("nome", t.nome)}</label>
        {!resumo && <>
          <div className="form-linha">
            {t.tipo !== "marco" && <label>Duração (dias de trabalho)<NumeroVivo valor={t.duracao} min={1} salvar={(v) => editar({ duracao: v })} /></label>}
            {t.tipo !== "marco" && <label title="Profissionais que comandam o serviço (no SICRO, número de equipes)">Equipe<NumeroVivo valor={t.equipe} min={1} salvar={(v) => editar({ equipe: v })} /></label>}
          </div>
          {t.memoria && <p className="memoria"><b>Como a duração foi calculada:</b> {t.memoria}{t.calculavel && ". Mudar a equipe recalcula a duração."}</p>}
          <div className="form-linha">
            <label title="A lógica das dependências continua valendo; a tarefa só não começa antes desta data">Não iniciar antes de{texto("nao_antes", t.nao_antes ?? "", "date")}</label>
            <label title="O programa avisa se a tarefa passar desta data">Data limite{texto("limite", t.limite ?? "", "date")}</label>
          </div>
          {t.tipo !== "marco" && <>
            <label className="marcar"><input type="checkbox" checked={t.externa} onChange={(e) => editar({ externa: e.target.checked })} />
              <span>Serviço a céu aberto <small className="mudo">— rende {Math.round(Number(plano.calendario.chuva_fator) * 100)}% no período chuvoso</small></span></label>
            <div className="rotulo-grupo">Distribuição do valor no tempo</div>
            <span className="segmentado pequeno">{Object.entries(CURVAS).map(([k, r]) => <button key={k} className={t.curva === k ? "ativo" : ""} onClick={() => editar({ curva: k })}>{r}</button>)}</span>
          </>}
        </>}
      </div>

      {!resumo && <>
        <h3 className="secao">Depende de</h3>
        {entram.length === 0 && <p className="mudo pequeno">Nenhuma predecessora: começa no início da obra{t.nao_antes ? " ou na data de restrição" : ""}.</p>}
        {entram.map((d) => (
          <div key={d.id} className="dep">
            <span className="dep-nome" title={nomeDe(d.de)}>{nomeDe(d.de)}</span>
            <select value={d.tipo} title={TIPOS_DEPENDENCIA[d.tipo]} onChange={(e) => aplicar(() => planoApi.editarDependencia(d.id, { tipo: e.target.value }))}>
              {Object.entries(TIPOS_DEPENDENCIA).map(([k, r]) => <option key={k} value={k} title={r}>{k}</option>)}</select>
            <input type="number" className="dep-lag" defaultValue={d.defasagem} key={d.defasagem} title={d.corridos ? "Defasagem em dias corridos (cura, secagem, entrega)" : "Defasagem em dias úteis da obra (negativa adianta)"}
              onBlur={(e) => { if (+e.target.value !== d.defasagem) aplicar(() => planoApi.editarDependencia(d.id, { defasagem: e.target.value || 0 })); }}
              onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
            <select className="dep-un" value={d.corridos ? "c" : "u"} title="Unidade da defasagem: dias úteis da obra ou dias corridos (cura do concreto, secagem)"
              onChange={(e) => aplicar(() => planoApi.editarDependencia(d.id, { corridos: e.target.value === "c" }))}>
              <option value="u">úteis</option><option value="c">corridos</option></select>
            <button className="btn-icone" title="Remover dependência" onClick={() => aplicar(() => planoApi.excluirDependencia(d.id))}><Trash2 size={13} /></button>
          </div>))}
        <div className="dep">
          <select className="dep-nome" value={nova} onChange={(e) => setNova(e.target.value)}><option value="">Adicionar predecessora…</option>
            {candidatas.map((x) => <option key={x.id} value={x.id}>{x.numero} {x.nome}</option>)}</select>
          <button className="btn pequeno" disabled={!nova} onClick={async () => { if (await aplicar(() => planoApi.criarDependencia(plano.obra_id, { de: nova, para: t.id, tipo: "TI" }))) setNova(""); }}>Ligar</button>
        </div>
        <p className="mudo pequeno">TI término→início · II início→início · TT término→término · IT início→término. Defasagem em dias úteis.</p>
        {saem.length > 0 && <p className="pequeno"><b>Liberam depois dela:</b> {saem.map((d) => nomeDe(d.para)).join(" · ")}</p>}

        <h3 className="secao">Itens do orçamento meta nesta tarefa</h3>
        {t.itens.length === 0 && <p className="mudo pequeno">Nenhum item ligado: a tarefa não leva valor para o físico-financeiro.</p>}
        {t.itens.map((i) => (
          <div key={i.id} className="dep">
            <span className="dep-nome" title={i.descricao}><span className="mono">{i.numero}</span> {i.descricao}</span>
            {Number(i.fracao) < 1 && <span className="mono pequeno mudo">{Math.round(Number(i.fracao) * 100)}%</span>}
            <button className="btn-icone" title="Tirar o item desta tarefa" onClick={() => editar({ itens: t.itens.filter((x) => x.id !== i.id).map((x) => x.id) })}><Trash2 size={13} /></button>
          </div>))}
        {plano.itens_livres.length > 0 && (
          <div className="dep">
            <select className="dep-nome" value={itemNovo} onChange={(e) => setItemNovo(e.target.value)}><option value="">Ligar item sem tarefa…</option>
              {plano.itens_livres.filter((i) => !t.itens.some((x) => x.id === i.id)).map((i) => <option key={i.id} value={i.id}>{i.numero} {i.descricao}</option>)}</select>
            <button className="btn pequeno" disabled={!itemNovo} onClick={async () => { if (await editar({ itens: [...t.itens.map((x) => x.id), itemNovo] })) setItemNovo(""); }}>Ligar</button>
          </div>)}
      </>}
      <div className="quadro-datas valores">
        <div><span>Preço de venda</span><b className="mono">R$ {brl(t.valor_venda)}</b></div>
        <div><span>Custo meta</span><b className="mono">R$ {brl(t.custo_meta)}</b></div>
      </div>
      <div className="acoes espalhar">
        {!resumo && <span className="pares">
          <button className="btn pequeno" onClick={() => editar({ mover: -1 })} title="Subir dentro da etapa"><ChevronUp size={13} /></button>
          <button className="btn pequeno" onClick={() => editar({ mover: 1 })} title="Descer dentro da etapa"><ChevronDown size={13} /></button></span>}
        <button className="btn pequeno perigo" onClick={excluir} title={resumo ? "Exclui a etapa e as tarefas dentro dela (dá para desfazer)" : "Dá para desfazer com Ctrl+Z"}><Trash2 size={13} /> Excluir {resumo ? "etapa" : "tarefa"}</button>
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------- painel do calendário

function PainelCalendario({ plano, obra, fechar, aplicar }: { plano: Plano; obra: Obra; fechar: () => void; aplicar: (op: () => Promise<Plano>) => Promise<boolean> }) {
  const c = plano.calendario;
  const [data, setData] = useState("");
  const [nome, setNome] = useState("");
  const salvar = (dados: Record<string, unknown>) => aplicar(() => planoApi.calendario(obra.id, dados));
  const semana = c.jornada.reduce((s, h) => s + Number(h), 0);
  return (
    <aside className="painel-lateral estreito">
      <div className="painel-cab"><div style={{ flex: 1 }}><h2 className="painel-titulo">Calendário da obra</h2>
        <div className="mudo pequeno">{obra.municipio || "—"} · {obra.uf}</div></div>
        <button className="btn-icone" onClick={fechar} title="Fechar (Esc)"><X size={18} /></button></div>
      <div className="form">
        <label>Início da obra<input type="date" defaultValue={plano.inicio ?? ""} key={plano.inicio} onChange={(e) => e.target.value && e.target.value !== plano.inicio && salvar({ inicio: e.target.value })} /></label>
      </div>
      <h3 className="secao">Jornada <span className="mudo normal">— {String(semana).replace(".", ",")} h por semana</span></h3>
      <div className="jornada">{DIAS_SEMANA.map((d, i) => (
        <label key={d}><span>{d.slice(0, 3)}</span>
          <input type="number" min={0} max={24} step={0.5} defaultValue={c.jornada[i]} key={c.jornada[i]}
            onBlur={(e) => { if (e.target.value !== c.jornada[i]) salvar({ jornada: c.jornada.map((h, n) => (n === i ? e.target.value || "0" : h)) }); }}
            onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} /></label>))}</div>
      <p className="mudo pequeno">Horas por dia. O dia de maior jornada vale 1 dia de trabalho; um sábado de 4 h numa semana de 8 h rende meio dia. Zero = não trabalha.</p>

      <h3 className="secao">Período chuvoso</h3>
      <div className="meses">{MESES.map((m, i) => (
        <button key={m} className={c.chuva_meses.includes(i + 1) ? "ativo" : ""}
          onClick={() => salvar({ chuva_meses: c.chuva_meses.includes(i + 1) ? c.chuva_meses.filter((x) => x !== i + 1) : [...c.chuva_meses, i + 1] })}>{m}</button>))}</div>
      {c.chuva_sugerida && (
        <p className="mudo pequeno">Para {obra.municipio || obra.uf}/{obra.uf}: {c.chuva_sugerida.texto}.
          {[...c.chuva_meses].sort((a, b) => a - b).join() !== c.chuva_sugerida.meses.join() && (
            <> <button className="btn pequeno" onClick={() => salvar({ chuva_meses: c.chuva_sugerida!.meses })}>Usar o da cidade</button></>)}</p>)}
      <div className="form"><label>Rendimento das tarefas a céu aberto nesses meses (%)
        <input type="number" min={1} max={100} defaultValue={Math.round(Number(c.chuva_fator) * 100)} key={c.chuva_fator}
          onBlur={(e) => { const f = String(Number(e.target.value) / 100); if (f !== c.chuva_fator) salvar({ chuva_fator: f }); }}
          onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} /></label></div>
      <p className="mudo pequeno">Só as tarefas marcadas como “serviço a céu aberto” demoram mais na chuva. Com 70%, uma tarefa de 7 dias leva 10.</p>

      <h3 className="secao">Produtividade da equipe HN</h3>
      <div className="form"><label>Quanto a equipe rende em relação à base (%)
        <input type="number" min={50} max={300} step={5} defaultValue={Math.round(Number(c.produtividade ?? "1") * 100)} key={c.produtividade}
          onBlur={(e) => { const f = String(Number(e.target.value) / 100); if (Number(f) && Number(f) !== Number(c.produtividade ?? "1")) salvar({ produtividade: f }); }}
          onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} /></label></div>
      <p className="mudo pequeno">100% = a produtividade do SINAPI. Com 125%, as horas de mão de obra viram horas ÷ 1,25 nas durações calculadas e na aba Equipe. O custo do orçamento não muda.</p>

      <h3 className="secao">Feriados e dias parados</h3>
      <table className="tabela compacta"><tbody>{c.feriados.map((f) => (
        <tr key={f.data} className={f.trabalha ? "riscado" : ""}>
          <td className="mono sem-quebra">{diaBR(f.data)}</td><td>{f.nome} <span className="mudo pequeno">{f.ambito === "obra" ? "da obra" : f.ambito}</span></td>
          <td className="sem-quebra">{f.ambito === "obra"
            ? <button className="btn-icone" title="Remover" onClick={() => aplicar(() => planoApi.excluirFeriado(f.id!))}><Trash2 size={13} /></button>
            : <label className="marcar pequeno" title="Marque se a obra trabalha neste feriado"><input type="checkbox" checked={f.trabalha}
                onChange={() => aplicar(() => (f.trabalha ? planoApi.excluirFeriado(f.id!) : planoApi.criarFeriado(obra.id, { data: f.data, trabalha: true })))} /> trabalha</label>}</td>
        </tr>))}</tbody></table>
      <form className="dep" onSubmit={async (e) => { e.preventDefault(); if (await aplicar(() => planoApi.criarFeriado(obra.id, { data, nome }))) { setData(""); setNome(""); } }}>
        <input type="date" required value={data} onChange={(e) => setData(e.target.value)} />
        <input className="dep-nome" required placeholder="Carnaval, Corpus Christi, recesso…" value={nome} onChange={(e) => setNome(e.target.value)} />
        <button className="btn pequeno">Adicionar</button>
      </form>
      <p className="mudo pequeno">Vêm pré-carregados os feriados nacionais, os do estado e, nas capitais, os do município, do início ao fim do cronograma.
        Pontos facultativos (Carnaval, Corpus Christi) e recessos você cadastra aqui.</p>
    </aside>
  );
}
