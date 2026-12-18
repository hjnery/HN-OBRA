import { useCallback, useEffect, useState } from "react";
import { Calculator, PieChart } from "lucide-react";
import { brl, diaBR, mesBR, pct, projetoApi, REGIMES, type NumerosResumo, type Obra, type Resumo, type SimulacaoLucro } from "../api";

/** Números macro da obra, sem conta à mão, e o ajuste do preço de venda pelo lucro desejado. */
export default function ResumoObra({ obra, recarregar, irPara }: { obra: Obra; recarregar: () => void; irPara: (aba: string) => void }) {
  const [r, setR] = useState<Resumo | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = useCallback(() => projetoApi.resumo(obra.id).then((x) => { setR(x); setErro(null); }).catch((e) => setErro(e.message)), [obra.id]);
  useEffect(() => { carregar(); }, [carregar]);

  if (erro) return <div className="pagina-aba"><div className="faixa erro">{erro}</div></div>;
  if (!r) return <div className="pagina-aba mudo">Calculando o resumo…</div>;
  const negativo = Number(r.lucro) < 0;

  return (
    <div className="pagina-aba resumo-obra">
      {r.meta_estimado && (
        <div className="faixa atencao">▲ Ainda não há orçamento meta: o custo real foi estimado pelo custo direto da venda.
          <button className="link" onClick={() => irPara("meta")}>Criar o orçamento meta</button></div>)}
      <section className="cartao">
        <div className="cartao-titulo"><PieChart size={16} /> Resumo da obra
          <span className="mudo pequeno direita">{r.base} {mesBR(r.mes)} · {r.uf} · {REGIMES[r.regime]}</span></div>
        <div className="kpis">
          <Kpi rotulo="Preço de venda" valor={r.preco_venda} destaque nota={r.preco_m2 ? `R$ ${brl(r.preco_m2)}/m²` : undefined} />
          <Kpi rotulo={r.meta_estimado ? "Custo real (estimado)" : "Custo real (meta)"} valor={r.custo_meta} nota={r.custo_m2 ? `R$ ${brl(r.custo_m2)}/m²` : undefined} />
          <Kpi rotulo="Lucro previsto" valor={r.lucro} cor={negativo ? "erro" : "ok"} nota={`${pct(r.lucro_pct)} do preço`} />
          <Kpi rotulo="Prazo" texto={r.prazo ? `${r.prazo.dias_uteis} dias úteis` : "sem cronograma"}
            nota={r.prazo ? `${diaBR(r.prazo.inicio)} a ${diaBR(r.prazo.termino)}` : undefined} />
        </div>
        <div className="grade-2 resumo-tabelas">
          <table className="tabela compacta">
            <thead><tr><th>Do preço de venda</th><th className="num">R$</th><th className="num">% do preço</th></tr></thead>
            <tbody>
              <Linha rotulo="Custo real (meta)" valor={r.custo_meta} base={r.preco_venda} />
              <Linha rotulo="Despesas indiretas (adm. central, seguro, risco, financeiras)" valor={r.despesas_indiretas} base={r.preco_venda} />
              <Linha rotulo="Tributos (PIS, COFINS, ISS, CPRB)" valor={r.tributos} base={r.preco_venda} />
              <Linha rotulo="Lucro" valor={r.lucro} base={r.preco_venda} forte />
              <tr className="total"><td>Preço de venda</td><td className="num mono">{brl(r.preco_venda)}</td><td className="num mono">100,00%</td></tr>
            </tbody>
          </table>
          <table className="tabela compacta">
            <thead><tr><th /><th className="num" title="O que se vende ao cliente: custo do orçamento de venda com BDI">Venda, com BDI (R$)</th>
              <th className="num" title={r.meta.estimado ? "Sem orçamento meta: estimado pelo custo do orçamento de venda" : "O que a HN espera gastar: orçamento meta, sem BDI"}>{r.meta.estimado ? "Meta estimado (R$)" : "Meta, custo real (R$)"}</th>
              <th className="num" title="Venda − meta">Diferença (R$)</th></tr></thead>
            <tbody>
              <tr><td>Material</td><td className="num mono">{brl(r.venda.material)}</td><td className="num mono">{brl((Number(r.meta.material) + Number(r.meta.equipamento)).toFixed(2))}</td>
                <td className="num mono">{brl((Number(r.venda.material) - Number(r.meta.material) - Number(r.meta.equipamento)).toFixed(2))}</td></tr>
              <tr><td>Mão de obra</td><td className="num mono">{brl(r.venda.mao_obra)}</td><td className="num mono">{brl(r.meta.mao_obra)}</td>
                <td className="num mono">{brl((Number(r.venda.mao_obra) - Number(r.meta.mao_obra)).toFixed(2))}</td></tr>
              <tr className="total"><td>Total</td><td className="num mono">{brl(r.venda.total)}</td><td className="num mono">{brl(r.meta.total)}</td>
                <td className="num mono">{brl((Number(r.venda.total) - Number(r.meta.total)).toFixed(2))}</td></tr>
            </tbody>
          </table>
        </div>
        <p className="mudo pequeno">Equipamento entra junto do material ({r.meta.estimado ? "estimado" : "meta"}: R$ {brl(r.meta.equipamento)}). Custo do orçamento de venda sem BDI: R$ {brl(r.custo_direto)}; BDI {pct(r.bdi_pct)} (lucro do BDI {pct(r.lucro_bdi_pct)}) = R$ {brl(r.valor_bdi)}.
          {r.meta.estimado && " Crie o orçamento meta (aba Orçamento) para ter o custo real previsto separado da venda."}</p>
        <p className="mudo pequeno">Lucro previsto = preço de venda − custo real − despesas indiretas − tributos. As despesas indiretas e os tributos seguem as taxas do BDI.
          É o lucro que sobra se a obra custar o que está no meta; o “lucro do BDI” é só a taxa usada para formar o preço.</p>
      </section>
      <LucroDesejado obra={obra} r={r} aplicado={() => { carregar(); recarregar(); }} />
    </div>
  );
}

function Kpi({ rotulo, valor, texto, nota, destaque, cor }: { rotulo: string; valor?: string; texto?: string; nota?: string; destaque?: boolean; cor?: "ok" | "erro" }) {
  return (
    <div className={`kpi ${destaque ? "destaque" : ""}`}>
      <span>{rotulo}</span>
      <b className={`mono ${cor === "erro" ? "negativo" : cor === "ok" ? "positivo" : ""}`}>{valor != null ? `R$ ${brl(valor)}` : texto}</b>
      {nota && <small className="mudo">{nota}</small>}
    </div>);
}

function Linha({ rotulo, valor, base, forte }: { rotulo: string; valor: string; base: string; forte?: boolean }) {
  const p = Number(base) ? (Number(valor) / Number(base)) * 100 : 0;
  return <tr className={forte ? "forte" : ""}><td>{rotulo}</td><td className="num mono">{brl(valor)}</td><td className="num mono">{brl(p.toFixed(2))}%</td></tr>;
}

function LucroDesejado({ obra, r, aplicado }: { obra: Obra; r: Resumo; aplicado: () => void }) {
  const [alvo, setAlvo] = useState<"margem" | "bdi">("margem");
  const [valor, setValor] = useState("");
  const [sim, setSim] = useState<SimulacaoLucro | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const licitacao = obra.modo === "licitacao";

  async function simular(aplicar = false) {
    if (!valor.trim()) return;
    setOcupado(true);
    try {
      const s = await projetoApi.lucro(obra.id, alvo, valor.replace(",", "."), aplicar);
      setSim(s); setErro(null);
      if (aplicar) aplicado();
    } catch (e) { setErro((e as Error).message); setSim(null); } finally { setOcupado(false); }
  }
  const linhas: [string, keyof NumerosResumo][] = [["Preço de venda", "preco_venda"], ["BDI (R$)", "valor_bdi"], ["Tributos", "tributos"], ["Lucro", "lucro"]];

  return (
    <section className="cartao">
      <div className="cartao-titulo"><Calculator size={16} /> Ajustar o preço pelo lucro desejado</div>
      <p className="mudo">Diga quanto a HN quer ganhar nesta obra. O programa calcula a taxa de lucro do BDI que leva a esse resultado; só o lucro do BDI geral muda,
        as outras parcelas ficam como estão.{licitacao && " Em licitação, o BDI continua sujeito às faixas do TCU (o alerta aparece na aba BDI)."}</p>
      <div className="form-linha lucro-alvo">
        <span className="segmentado normal">
          <button className={alvo === "margem" ? "ativo" : ""} onClick={() => { setAlvo("margem"); setSim(null); }}>Lucro real (% do preço)</button>
          <button className={alvo === "bdi" ? "ativo" : ""} onClick={() => { setAlvo("bdi"); setSim(null); }}>BDI total (%)</button>
        </span>
        <span className="segmentado normal">
          {(alvo === "margem" ? ["10", "15", "20", "30"] : ["20", "25", "28", "30"]).map((v) => (
            <button key={v} className={valor === v ? "ativo" : ""} onClick={() => { setValor(v); setSim(null); }}>{v}%</button>))}
        </span>
        <label className="curto-medio"><input className="mono" value={valor} inputMode="decimal" placeholder="outro %"
          onChange={(e) => { setValor(e.target.value); setSim(null); }} onKeyDown={(e) => { if (e.key === "Enter") simular(); }} /></label>
        <button className="btn" disabled={!valor.trim() || ocupado} onClick={() => simular()}>Simular</button>
      </div>
      {erro && <div className="faixa erro">■ {erro}</div>}
      {sim && (
        <>
          <table className="tabela compacta lucro-sim">
            <thead><tr><th></th><th className="num">Hoje</th><th className="num">Com {alvo === "margem" ? `lucro de ${brl(sim.valor)}%` : `BDI de ${brl(sim.valor)}%`}</th><th className="num">Diferença</th></tr></thead>
            <tbody>
              <tr><td>Lucro do BDI</td><td className="num mono">{pct(r.lucro_bdi_pct)}</td><td className="num mono forte">{pct(sim.lucro_bdi)}</td><td></td></tr>
              <tr><td>BDI total</td><td className="num mono">{pct(r.bdi_pct)}</td><td className="num mono forte">{pct(sim.bdi)}</td><td></td></tr>
              {linhas.map(([rot, k]) => (
                <tr key={k}><td>{rot}</td><td className="num mono">{brl(String(sim.antes[k]))}</td><td className="num mono forte">{brl(String(sim.depois[k]))}</td>
                  <td className="num mono">{brl((Number(sim.depois[k]) - Number(sim.antes[k])).toFixed(2))}</td></tr>))}
              <tr><td>Lucro (% do preço)</td><td className="num mono">{pct(sim.antes.lucro_pct)}</td><td className="num mono forte">{pct(sim.depois.lucro_pct)}</td><td></td></tr>
            </tbody>
          </table>
          {sim.aplicado
            ? <div className="faixa ok">● Aplicado: lucro do BDI geral agora é {pct(sim.lucro_bdi)}. O orçamento de venda foi recalculado; emita uma revisão quando mandar ao cliente.</div>
            : <div className="acoes"><button className="btn primario" disabled={ocupado} onClick={() => simular(true)}>Aplicar ao orçamento de venda</button>
              <span className="mudo pequeno">A previsão arredonda o total; ao aplicar, cada item é recalculado e o centavo final pode variar.</span></div>}
        </>)}
    </section>
  );
}
