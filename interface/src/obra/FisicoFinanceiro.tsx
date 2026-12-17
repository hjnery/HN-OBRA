import { useEffect, useState } from "react";
import { FileSpreadsheet, FileText, GitBranch } from "lucide-react";
import { brl, diaBR, pct, planoApi, type FisicoFinanceiro as FF, type Obra } from "../api";

const PERIODOS: Record<string, string> = { mensal: "Mensal", quinzenal: "Quinzenal", semanal: "Semanal" };
type Visao = "venda" | "meta";

export default function FisicoFinanceiro({ obra, temMeta, versao, irPara }: { obra: Obra; temMeta: boolean; versao: unknown; irPara: (aba: string) => void }) {
  const [periodo, setPeriodo] = useState("mensal");
  const [visao, setVisao] = useState<Visao>("venda");
  const [emPct, setEmPct] = useState(false);
  const [ff, setFf] = useState<FF | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => { planoApi.fisico(obra.id, periodo).then((f) => { setFf(f); setErro(null); }).catch((e: Error) => setErro(e.message)); }, [obra.id, periodo, versao]);

  if (erro) return <div className="pagina-aba"><div className="faixa erro">{erro}</div></div>;
  if (!ff) return <div className="pagina-aba mudo">Calculando o físico-financeiro…</div>;
  if (ff.periodos.length === 0) {
    return (
      <div className="pagina-aba">
        <section className="cartao intro">
          <div className="cartao-titulo"><GitBranch size={16} /> O físico-financeiro sai do cronograma</div>
          <p>Ele distribui o valor de cada tarefa pelos períodos em que ela acontece: a visão de <b>venda</b> é o faturamento previsto ao cliente; a de <b>meta</b>, o desembolso da HN.
            {temMeta ? " Gere o cronograma na aba Planejamento e este quadro aparece sozinho." : " Crie o orçamento meta e gere o cronograma."}</p>
          <div className="acoes"><button className="btn primario" onClick={() => irPara(temMeta ? "planejamento" : "meta")}>{temMeta ? "Ir para o Planejamento" : "Criar o orçamento meta"}</button></div>
        </section>
      </div>
    );
  }
  const v = ff[visao], n = ff.periodos.length;
  const maior = Math.max(...v.periodos.map(Number), 1);
  const pico = v.periodos.map(Number).indexOf(Math.max(...v.periodos.map(Number)));
  const margemFinal = Number(ff.saldo_acumulado[n - 1]);
  const menorSaldo = Math.min(...ff.saldo_acumulado.map(Number));

  return (
    <div className="pagina-aba ff">
      <div className="ff-barra">
        <span className="segmentado normal">{Object.entries(PERIODOS).map(([k, r]) => <button key={k} className={periodo === k ? "ativo" : ""} onClick={() => setPeriodo(k)}>{r}</button>)}</span>
        <span className="segmentado normal">
          <button className={visao === "venda" ? "ativo" : ""} onClick={() => setVisao("venda")} title="Faturamento previsto ao cliente, pelo preço de venda">Venda (faturamento)</button>
          <button className={visao === "meta" ? "ativo" : ""} onClick={() => setVisao("meta")} title="Desembolso previsto da HN, pelo custo meta">Meta (desembolso)</button>
        </span>
        <span className="segmentado normal"><button className={!emPct ? "ativo" : ""} onClick={() => setEmPct(false)}>R$</button><button className={emPct ? "ativo" : ""} onClick={() => setEmPct(true)}>% da etapa</button></span>
        <span className="direita pares">
          <a className="btn pequeno" href={planoApi.pdf(obra.id, periodo)} download title="Para o cliente: só a visão de venda"><FileText size={13} /> PDF (venda)</a>
          <a className="btn pequeno" href={planoApi.excel(obra.id, periodo)} download title="Uso interno: venda e meta, com totais em fórmula"><FileSpreadsheet size={13} /> Excel</a>
        </span>
      </div>
      {ff.nao_programado.itens > 0 && (
        <div className="faixa atencao">▲ {ff.nao_programado.itens} ite{ff.nao_programado.itens > 1 ? "ns" : "m"} do orçamento sem tarefa (venda R$ {brl(ff.nao_programado.venda)}, meta R$ {brl(ff.nao_programado.meta)})
          {" "}não entra{ff.nao_programado.itens > 1 ? "m" : ""} neste quadro. <button className="link" onClick={() => irPara("planejamento")}>Ligar no Planejamento</button></div>)}

      <div className="cartoes-kpi">
        <div className="kpi"><span>{visao === "venda" ? "Faturamento programado" : "Desembolso programado"}</span><b className="mono">R$ {brl(v.total)}</b>
          <small>{v.total === v.orcamento ? "igual ao total do orçamento" : `orçamento: R$ ${brl(v.orcamento)}`}</small></div>
        <div className="kpi"><span>Período</span><b className="mono">{diaBR(ff.periodos[0].inicio)} a {diaBR(ff.periodos[n - 1].fim)}</b><small>{n} período{n > 1 ? "s" : ""}</small></div>
        <div className="kpi"><span>Pico</span><b className="mono">R$ {brl(v.periodos[pico])}</b><small>{ff.periodos[pico].rotulo} · {pct(v.pct[pico])} do total</small></div>
        <div className="kpi"><span>Saldo no fim (venda − meta)</span><b className={`mono ${margemFinal < 0 ? "texto-erro" : ""}`}>R$ {brl(String(margemFinal))}</b>
          <small>{menorSaldo < 0 ? `■ saldo chega a R$ ${brl(String(menorSaldo))}: a obra precisa de caixa` : "● saldo acumulado nunca fica negativo"}</small></div>
      </div>

      <section className="cartao">
        <div className="cartao-titulo">Curva S — acumulado previsto
          <span className="normal legenda-s"><span><i className="ls venda" /> venda (faturamento)</span><span><i className="ls meta" /> meta (desembolso)</span><span><i className="ls barra" /> {visao === "venda" ? "venda" : "meta"} do período</span></span></div>
        <CurvaS ff={ff} visao={visao} />
      </section>

      <section className="cartao">
        <div className="cartao-titulo">{visao === "venda" ? "Faturamento previsto por etapa e período" : "Desembolso previsto por etapa e período"}</div>
        <div className="tabela-rolagem ff-rolagem">
          <table className="tabela compacta ff-tabela">
            <thead><tr><th className="ff-fixa">Etapa</th>{ff.periodos.map((p) => <th key={p.inicio} className="num" title={`${diaBR(p.inicio)} a ${diaBR(p.fim)}`}>{p.rotulo}</th>)}<th className="num">Total</th></tr></thead>
            <tbody>
              {ff.etapas.map((e) => (
                <tr key={e.numero}><td className="ff-fixa"><span className="mono mudo">{e.numero}</span> {e.nome}</td>
                  {e[visao].map((valor, i) => {
                    const total = Number(e[`${visao}_total`]), parte = total ? Number(valor) / total : 0;
                    return <td key={i} className="num mono ff-celula">{Number(valor) === 0 ? <span className="mudo">—</span> : <>
                      <i className="ff-fundo" style={{ width: `${Math.round(parte * 100)}%` }} /><span>{emPct ? pct(e[`${visao}_pct`][i]) : brl(valor)}</span></>}</td>;
                  })}
                  <td className="num mono forte">{emPct ? "100,00%" : brl(e[`${visao}_total`])}</td></tr>))}
            </tbody>
            <tfoot>
              <tr className="ff-total"><td className="ff-fixa">Total do período</td>{v.periodos.map((x, i) => <td key={i} className="num mono">{brl(x)}</td>)}<td className="num mono">{brl(v.total)}</td></tr>
              <tr><td className="ff-fixa">% do período</td>{v.pct.map((x, i) => <td key={i} className="num mono ff-celula"><i className="ff-fundo" style={{ width: `${Math.round((Number(v.periodos[i]) / maior) * 100)}%` }} /><span>{pct(x)}</span></td>)}<td className="num mono">100,00%</td></tr>
              <tr><td className="ff-fixa">Acumulado</td>{v.acumulado.map((x, i) => <td key={i} className="num mono">{brl(x)}</td>)}<td /></tr>
              <tr><td className="ff-fixa">% acumulado</td>{v.acumulado_pct.map((x, i) => <td key={i} className="num mono">{pct(x)}</td>)}<td /></tr>
              <tr className="ff-saldo"><td className="ff-fixa" title="Venda acumulada menos meta acumulada: o que a obra gerou de caixa até o fim de cada período, se o cliente pagar no período">Saldo acumulado (venda − meta)</td>
                {ff.saldo_acumulado.map((x, i) => <td key={i} className={`num mono ${Number(x) < 0 ? "texto-erro" : ""}`}>{Number(x) < 0 ? "■ " : ""}{brl(x)}</td>)}<td /></tr>
            </tfoot>
          </table>
        </div>
      </section>
    </div>
  );
}

/** Curva S: barras do período (visão escolhida) e as duas curvas acumuladas em % do próprio total. */
function CurvaS({ ff, visao }: { ff: FF; visao: Visao }) {
  const L = 960, A = 300, esq = 46, dir = 54, topo = 18, base = 44;
  const n = ff.periodos.length, largura = (L - esq - dir) / n, alto = A - topo - base;
  const x = (i: number) => esq + largura * (i + 1); // o acumulado vale no fim do período
  const y = (p: number) => topo + alto * (1 - p / 100);
  const maior = Math.max(...ff[visao].periodos.map(Number), 1);
  const linha = (qual: Visao) => `M${esq},${y(0)} ` + ff[qual].acumulado_pct.map((p, i) => `L${x(i)},${y(Number(p))}`).join(" ");
  const pular = Math.ceil(n / 14);
  const [foco, setFoco] = useState<number | null>(null);
  return (
    <svg viewBox={`0 0 ${L} ${A}`} className="curva-s" role="img" aria-label="Curva S: acumulado previsto de venda e de meta por período" onMouseLeave={() => setFoco(null)}>
      {[0, 25, 50, 75, 100].map((p) => (<g key={p}><line x1={esq} x2={L - dir} y1={y(p)} y2={y(p)} className="s-grade" /><text x={esq - 6} y={y(p) + 4} textAnchor="end" className="s-eixo">{p}%</text></g>))}
      {ff.periodos.map((p, i) => {
        const valor = Number(ff[visao].periodos[i]), h = (valor / maior) * alto * 0.45;
        return (
          <g key={p.inicio} onMouseEnter={() => setFoco(i)}>
            <rect x={esq + largura * i} y={topo} width={largura} height={alto + base} className={`s-coluna ${foco === i ? "foco" : ""}`} />
            <rect x={esq + largura * i + largura * 0.18} y={y(0) - h} width={largura * 0.64} height={h} rx={2} className="s-barra" />
            {i % pular === 0 && <text x={esq + largura * (i + 0.5)} y={A - base + 16} textAnchor="middle" className="s-eixo">{p.rotulo.length * 7 > largura ? `${p.inicio.slice(8, 10)}/${p.inicio.slice(5, 7)}` : p.rotulo}</text>}
          </g>);
      })}
      <path d={linha("meta")} className="s-linha meta" pathLength={1} />
      <path d={linha("venda")} className="s-linha venda" pathLength={1} />
      {n <= 40 && ff.periodos.map((_, i) => (<g key={i}>
        <rect x={x(i) - 3.5} y={y(Number(ff.meta.acumulado_pct[i])) - 3.5} width={7} height={7} className="s-ponto meta" />
        <circle cx={x(i)} cy={y(Number(ff.venda.acumulado_pct[i]))} r={4} className="s-ponto venda" /></g>))}
      {foco != null && (() => {
        const ax = Math.min(x(foco) + 10, L - 250), ay = topo + 4;
        return (<g className="s-dica" pointerEvents="none">
          <line x1={x(foco)} x2={x(foco)} y1={topo} y2={y(0)} className="s-guia" />
          <rect x={ax} y={ay} width={236} height={74} rx={6} />
          <text x={ax + 10} y={ay + 18} className="s-dica-titulo">até {diaBR(ff.periodos[foco].fim)}</text>
          <text x={ax + 10} y={ay + 36}>● venda  {pct(ff.venda.acumulado_pct[foco])} · R$ {brl(ff.venda.acumulado[foco])}</text>
          <text x={ax + 10} y={ay + 52}>■ meta   {pct(ff.meta.acumulado_pct[foco])} · R$ {brl(ff.meta.acumulado[foco])}</text>
          <text x={ax + 10} y={ay + 68}>no período: R$ {brl(ff[visao].periodos[foco])}</text></g>);
      })()}
      <text x={L - dir + 6} y={y(100) + 4} className="s-eixo">100%</text>
    </svg>
  );
}
