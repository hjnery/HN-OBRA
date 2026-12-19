import { useEffect, useMemo, useState } from "react";
import { ArrowRight, ClipboardCheck, GitBranch, Route } from "lucide-react";
import { diaBR, planoApi, type AnalisePlano, type Obra, type TarefaCritica } from "../api";
import Estado from "../Estado";

const ROTULO_ESTADO = { critica: "crítica", quase: "quase crítica", folga: "com folga" } as const;
const COR_ESTADO = { critica: "erro", quase: "atencao", folga: "ok" } as const;
const pct = (v: string) => Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 1 });
const dias = (n: number) => `${n} dia${n === 1 ? "" : "s"}`;

/** Caminho crítico (cadeia, diagrama de rede e folgas) e Análise do cronograma (checagens de qualidade). */
export default function CaminhoCritico({ obra, vista, versao, irPara }: {
  obra: Obra; vista: "critico" | "analise"; versao: unknown; irPara: (aba: string) => void }) {
  const [a, setA] = useState<AnalisePlano | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => { planoApi.analise(obra.id).then((x) => { setA(x); setErro(null); }).catch((x: Error) => setErro(x.message)); }, [obra.id, versao]);

  if (erro) return <div className="pagina-aba"><div className="faixa erro">{erro}</div></div>;
  if (!a) return <div className="pagina-aba mudo">Calculando o caminho crítico…</div>;
  if (!a.resumo) {
    return (
      <div className="pagina-aba">
        <section className="cartao intro">
          <div className="cartao-titulo"><Route size={16} /> O caminho crítico sai do cronograma</div>
          <p>É a sequência de tarefas que não pode atrasar: qualquer dia perdido nela vira dia a mais na obra. As outras têm folga, que é quanto
            podem escorregar sem mexer no prazo. Gere o cronograma e esta aba mostra a cadeia, o diagrama de rede e a análise do planejamento.</p>
          <div className="acoes"><button className="btn primario" onClick={() => irPara("planejamento")}>Ir para o Cronograma</button></div>
        </section>
      </div>
    );
  }
  const r = a.resumo;
  const kpis = (
    <div className="cartoes-kpi">
      <div className="kpi"><span>Prazo</span><b className="mono">{diaBR(r.inicio).slice(0, 5)} a {diaBR(r.termino)}</b><small>{r.dias_uteis} dias úteis · {r.dias_corridos} corridos</small></div>
      <div className="kpi"><span>Tarefas críticas</span><b className="mono">{r.criticas} de {r.tarefas}</b><small>{pct(r.pct_criticas)}% das tarefas · {pct(r.pct_custo_critico)}% do custo</small></div>
      <div className="kpi"><span>Quase críticas</span><b className="mono">{r.quase}</b><small>folga de até 5 dias úteis: vigie de perto</small></div>
      <div className="kpi"><span>Folga média</span><b className="mono">{pct(r.folga_media)} dias</b><small>das tarefas que não são críticas</small></div>
    </div>);
  return vista === "critico" ? <Critico a={a} kpis={kpis} irPara={irPara} /> : <Analise a={a} kpis={kpis} irPara={irPara} />;
}

function Critico({ a, kpis, irPara }: { a: AnalisePlano; kpis: React.ReactNode; irPara: (aba: string) => void }) {
  const ordenadas = [...a.tarefas].sort((x, y) => x.folga_total - y.folga_total || x.inicio.localeCompare(y.inicio));
  return (
    <div className="pagina-aba">
      {kpis}
      <section className="cartao">
        <div className="cartao-titulo"><Route size={16} /> Cadeia crítica <span className="normal mudo pequeno">em ordem de início; a ligação mostra o que prende uma tarefa à outra</span></div>
        <div className="cadeia">
          {a.cadeia.map((t, i) => (
            <div key={t.id} className="cadeia-passo">
              {i > 0 && <span className="cadeia-seta" title="Ligação com a tarefa anterior">{t.ligacao ? <small className="mono">{t.ligacao}</small> : null}<ArrowRight size={14} /></span>}
              <div className="cadeia-no" title={`${t.numero} ${t.nome}\n${diaBR(t.inicio)} a ${diaBR(t.termino)} · ${dias(t.duracao)}`}>
                <span className="mono mudo pequeno">{t.numero}</span><b>{t.nome}</b>
                <small className="mono">{diaBR(t.inicio).slice(0, 5)} → {diaBR(t.termino).slice(0, 5)} · {dias(t.duracao)}</small>
              </div>
            </div>))}
        </div>
        <p className="mudo pequeno">Para encurtar a obra, mexa nestas tarefas: mais equipe, ligação início-início com a anterior ou quebra por local. Encurtar uma tarefa com folga não muda o prazo.</p>
      </section>

      <section className="cartao">
        <div className="cartao-titulo"><GitBranch size={16} /> Diagrama de rede <span className="normal mudo pequeno">cada coluna só começa depois da anterior; passe o mouse para ver datas e folga</span></div>
        <Rede tarefas={a.tarefas} />
        <div className="legenda-rede"><Estado tipo="erro">crítica</Estado><Estado tipo="atencao">quase crítica (até 5 dias de folga)</Estado><Estado tipo="ok">com folga</Estado></div>
      </section>

      <section className="cartao">
        <div className="cartao-titulo">Folgas: quanto cada tarefa aguenta atrasar</div>
        <div className="tabela-rolagem">
          <table className="tabela compacta">
            <thead><tr><th>Item</th><th>Tarefa</th><th>Situação</th><th>Início</th><th>Término</th><th title="Data mais tarde em que pode começar sem atrasar a obra">Início mais tarde</th>
              <th title="Data mais tarde em que pode terminar sem atrasar a obra">Término mais tarde</th>
              <th className="num" title="Dias úteis que pode atrasar sem mexer no prazo da obra">Folga total</th>
              <th className="num" title="Dias úteis que pode atrasar sem mexer em nenhuma sucessora">Folga livre</th></tr></thead>
            <tbody>
              {ordenadas.map((t) => (
                <tr key={t.id}><td className="mono mudo">{t.numero}</td><td><span className="duas-linhas" title={t.nome}>{t.nome}</span></td>
                  <td><Estado tipo={COR_ESTADO[t.estado]}>{ROTULO_ESTADO[t.estado]}</Estado></td>
                  <td className="mono">{diaBR(t.inicio)}</td><td className="mono">{diaBR(t.termino)}</td>
                  <td className="mono">{diaBR(t.inicio_tarde)}</td><td className="mono">{diaBR(t.termino_tarde)}</td>
                  <td className="num mono forte">{t.folga_total}</td><td className="num mono">{t.folga_livre}</td></tr>))}
            </tbody>
          </table>
        </div>
        <p className="mudo pequeno">Atraso maior que a folga total empurra o fim da obra na mesma quantidade de dias úteis. Datas e folgas
          vêm do Cronograma: <button className="link" onClick={() => irPara("planejamento")}>abrir o Cronograma</button>.</p>
      </section>
    </div>
  );
}

const LARGURA = 204, ALTURA = 62, ESPACO_X = 46, ESPACO_Y = 16;

/** Diagrama de precedência: coluna = maior número de predecessoras em cadeia; dentro da coluna, por data de início. */
function Rede({ tarefas }: { tarefas: TarefaCritica[] }) {
  const { nos, arestas, largura, altura } = useMemo(() => {
    const porNumero = new Map(tarefas.map((t) => [t.numero, t]));
    const preds = new Map(tarefas.map((t) => [t.id, (t.predecessoras || "").split(";").map((p) => p.trim().match(/^(\d+(?:\.\d+)*)/)?.[1])
      .filter((n): n is string => !!n && porNumero.has(n)).map((n) => porNumero.get(n)!.id)]));
    const nivel = new Map<string, number>();
    const calcular = (id: string, pilha: Set<string>): number => {
      if (nivel.has(id)) return nivel.get(id)!;
      if (pilha.has(id)) return 0;
      pilha.add(id);
      const n = Math.max(-1, ...(preds.get(id) ?? []).map((p) => calcular(p, pilha))) + 1;
      nivel.set(id, n);
      return n;
    };
    tarefas.forEach((t) => calcular(t.id, new Set()));
    const colunas = new Map<number, TarefaCritica[]>();
    [...tarefas].sort((x, y) => x.inicio.localeCompare(y.inicio)).forEach((t) => {
      const c = nivel.get(t.id)!;
      colunas.set(c, [...(colunas.get(c) ?? []), t]);
    });
    const pos = new Map<string, { x: number; y: number }>();
    colunas.forEach((lista, c) => lista.forEach((t, i) => pos.set(t.id, { x: 8 + c * (LARGURA + ESPACO_X), y: 8 + i * (ALTURA + ESPACO_Y) })));
    const arestas = tarefas.flatMap((t) => (preds.get(t.id) ?? []).map((p) => ({
      de: pos.get(p)!, para: pos.get(t.id)!, critica: tarefas.find((x) => x.id === p)!.critica && t.critica })));
    const maxCol = Math.max(0, ...colunas.keys()), maxLin = Math.max(1, ...[...colunas.values()].map((l) => l.length));
    return { nos: tarefas.map((t) => ({ t, ...pos.get(t.id)! })), arestas,
      largura: 16 + (maxCol + 1) * LARGURA + maxCol * ESPACO_X, altura: 16 + maxLin * ALTURA + (maxLin - 1) * ESPACO_Y };
  }, [tarefas]);
  return (
    <div className="rede-rolagem">
      <svg width={largura} height={altura} className="rede" role="img" aria-label="Diagrama de rede das tarefas">
        <defs>
          <marker id="seta" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#94a3b8" /></marker>
          <marker id="seta-critica" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" className="rede-critica-preenche" /></marker>
        </defs>
        {arestas.map((e, i) => {
          const x1 = e.de.x + LARGURA, y1 = e.de.y + ALTURA / 2, x2 = e.para.x, y2 = e.para.y + ALTURA / 2, meio = (x1 + x2) / 2;
          return <path key={i} d={`M${x1},${y1} C${meio},${y1} ${meio},${y2} ${x2 - 2},${y2}`} className={e.critica ? "rede-aresta critica" : "rede-aresta"}
            markerEnd={`url(#${e.critica ? "seta-critica" : "seta"})`} />;
        })}
        {nos.map(({ t, x, y }) => (
          <g key={t.id} transform={`translate(${x},${y})`} className={`rede-no ${t.estado}`}>
            <title>{`${t.numero} ${t.nome}\n${diaBR(t.inicio)} a ${diaBR(t.termino)} · ${dias(t.duracao)}\nFolga total ${t.folga_total} · livre ${t.folga_livre}`}</title>
            <rect width={LARGURA} height={ALTURA} rx={6} />
            {t.estado === "critica" ? <rect x={LARGURA - 14} y={6} width={8} height={8} className="rede-forma" />
              : t.estado === "quase" ? <path d={`M${LARGURA - 10},5 L${LARGURA - 5},14 L${LARGURA - 15},14 z`} className="rede-forma" />
              : <circle cx={LARGURA - 10} cy={10} r={4} className="rede-forma" />}
            <text x={8} y={16} className="rede-num">{t.numero}</text>
            <text x={8} y={33} className="rede-nome">{t.nome.length > 28 ? t.nome.slice(0, 27) + "…" : t.nome}</text>
            <text x={8} y={51} className="rede-datas">{diaBR(t.inicio).slice(0, 5)}–{diaBR(t.termino).slice(0, 5)} · {t.duracao}d · folga {t.folga_total}</text>
          </g>))}
      </svg>
    </div>
  );
}

const ORDEM = { problema: 0, atencao: 1, ok: 2 } as const;
const COR = { problema: "erro", atencao: "atencao", ok: "ok" } as const;
const ROTULO = { problema: "problema", atencao: "atenção", ok: "ok" } as const;

function Analise({ a, kpis, irPara }: { a: AnalisePlano; kpis: React.ReactNode; irPara: (aba: string) => void }) {
  const lista = [...a.checagens].sort((x, y) => ORDEM[x.estado] - ORDEM[y.estado]);
  const conta = (e: keyof typeof ORDEM) => a.checagens.filter((c) => c.estado === e).length;
  const destino: Record<string, string> = { equipe: "equipe", desembolso: "fisico", sem_tarefa: "planejamento" };
  return (
    <div className="pagina-aba">
      {kpis}
      <section className="cartao">
        <div className="cartao-titulo"><ClipboardCheck size={16} /> Análise do cronograma
          <span className="normal pequeno" style={{ marginLeft: 8, display: "inline-flex", gap: 6 }}>
            {conta("problema") > 0 && <Estado tipo="erro">{conta("problema")} problema{conta("problema") > 1 ? "s" : ""}</Estado>}
            {conta("atencao") > 0 && <Estado tipo="atencao">{conta("atencao")} atenç{conta("atencao") > 1 ? "ões" : "ão"}</Estado>}
            <Estado tipo="ok">{conta("ok")} ok</Estado></span></div>
        <p className="mudo pequeno">Conferências de um bom cronograma, para obra pública (medição, aditivo de prazo) e privada (parcelas, entrega). Nenhuma muda nada sozinha.</p>
        <div className="checagens">
          {lista.map((c) => (
            <div key={c.codigo} className={`checagem ${c.estado}`}>
              <Estado tipo={COR[c.estado]}>{ROTULO[c.estado]}</Estado>
              <div>
                <b>{c.titulo}</b>
                <p>{c.detalhe}</p>
                {c.o_que_fazer && <p className="mudo"><b className="normal">O que fazer:</b> {c.o_que_fazer}
                  {destino[c.codigo] && <> <button className="link" onClick={() => irPara(destino[c.codigo])}>Abrir</button></>}</p>}
              </div>
            </div>))}
        </div>
      </section>
    </div>
  );
}
