import { useEffect, useState } from "react";
import { brl, mesBR, obrasApi, pct, REGIMES, type BDI, type Obra, type Orcamento, type RegimeTotal } from "../api";
import Estado from "../Estado";

const COMPONENTES: [string, string, string][] = [
  ["adm_central", "Administração central", "AC"], ["seguro_garantia", "Seguro e garantia", "S + G"], ["risco", "Risco", "R"],
  ["despesas_financeiras", "Despesas financeiras", "DF"], ["lucro", "Lucro", "L"],
  ["pis", "PIS", "I"], ["cofins", "COFINS", "I"], ["iss", "ISS do município", "I"], ["cprb", "CPRB (só se desonerado)", "I"],
];
const PERFIS: Record<string, string> = { edificios: "construção de edifícios", rodovias: "rodovias e ferrovias", fornecimento: "fornecimento de materiais e equipamentos" };

export default function Bdi({ orc, setOrc, obra }: { orc: Orcamento; setOrc: (o: Orcamento) => void; obra: Obra }) {
  const [erro, setErro] = useState<string | null>(null);
  const [regimes, setRegimes] = useState<Record<string, RegimeTotal> | null>(null);
  useEffect(() => { obrasApi.regimes(orc.id).then(setRegimes).catch(() => setRegimes(null)); }, [orc]);

  const salvar = (acao: Promise<Orcamento>) => { setErro(null); acao.then(setOrc).catch((e) => setErro(e.message)); };

  return (
    <div className="pagina-aba">
      {erro && <div className="faixa erro">{erro}</div>}
      <p className="mudo">BDI = (1 + AC + S + G + R) × (1 + DF) × (1 + L) ÷ (1 − I) − 1 · Acórdão TCU 2622/2013.
        {obra.modo === "privado" ? " Em obra privada as faixas são só informativas." : " Em licitação, valor fora da faixa precisa de justificativa no processo."}</p>
      <div className="grade-2">
        {(["geral", "diferenciado"] as const).map((tipo) => (
          <Quadro key={tipo} titulo={tipo === "geral" ? "BDI geral" : "BDI diferenciado"} b={orc.bdi[tipo]}
            salvar={(campo, valor) => salvar(obrasApi.salvarBdi(orc.id, { [tipo]: { [campo]: valor } }))} />
        ))}
      </div>

      <div className="grade-2">
        <section className="cartao">
          <div className="cartao-titulo">Encargos sociais</div>
          <p>Regime da obra: <b>{REGIMES[orc.regime]}</b> · {orc.base} {mesBR(orc.mes)} {orc.uf}. Os encargos já estão dentro do custo da mão de obra das composições.</p>
          <div className="form">
            <div className="form-linha">
              <Percentual rotulo="Horista (%)" valor={orc.encargos_horista} salvar={(v) => salvar(obrasApi.atualizarOrcamento(orc.id, { encargos_horista: v }))} />
              <Percentual rotulo="Mensalista (%)" valor={orc.encargos_mensalista} salvar={(v) => salvar(obrasApi.atualizarOrcamento(orc.id, { encargos_mensalista: v }))} />
            </div>
            <p className="mudo pequeno">Copie do quadro de encargos sociais da Caixa para {orc.uf} no mês da data-base. Só aparecem nos relatórios; não entram em nenhuma conta.</p>
            <label>Arredondamento de preços e totais
              <select value={orc.arredondamento} onChange={(e) => salvar(obrasApi.atualizarOrcamento(orc.id, { arredondamento: e.target.value }))}>
                <option value="arredondar">Arredondar em 2 casas (padrão)</option>
                <option value="truncar">Truncar em 2 casas (exigido por alguns órgãos)</option>
              </select>
            </label>
          </div>
        </section>
        <section className="cartao">
          <div className="cartao-titulo">Desconto linear</div>
          <p>Baixa todos os preços unitários na mesma porcentagem (proposta de licitação, negociação). O custo não muda; cai o que sobra de BDI.</p>
          <div className="form">
            <DescontoLinear orc={orc} salvar={(v) => salvar(obrasApi.atualizarOrcamento(orc.id, { desconto: v || "0" }))} />
          </div>
          <p className="mudo pequeno">Preço unitário = custo × (1 + BDI) × (1 − desconto), em 2 casas. Gera revisão pendente; confira o lucro na aba Resumo depois.</p>
        </section>
      </div>

      <div className="grade-2">
        <section className="cartao">
          <div className="cartao-titulo">Total nos dois regimes</div>
          {regimes && (
            <table className="tabela compacta">
              <thead><tr><th>Regime</th><th className="num">Custo direto</th><th className="num">Preço de venda</th></tr></thead>
              <tbody>
                {(["SD", "CD"] as const).map((r) => (
                  <tr key={r} className={regimes[r].atual ? "sel" : ""}>
                    <td>{REGIMES[r]} {regimes[r].atual && <Estado tipo="neutro">em uso</Estado>}
                      {regimes[r].sem_preco > 0 && <div><Estado tipo="atencao">{regimes[r].sem_preco} itens sem preço neste regime</Estado></div>}</td>
                    <td className="num mono">{brl(regimes[r].custo_total)}</td>
                    <td className="num mono forte">{brl(regimes[r].preco_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="mudo pequeno">Mesmo BDI nos dois; no desonerado, lembre de pôr a CPRB nos tributos. Para trocar o regime da obra use “Atualizar data-base” na aba Revisões.</p>
        </section>
      </div>
    </div>
  );
}

function Quadro({ titulo, b, salvar }: { titulo: string; b: BDI; salvar: (campo: string, valor: string) => void }) {
  const alerta = Object.fromEntries(b.alertas.map((a) => [a.componente, a]));
  const final = alerta["bdi"];
  return (
    <section className="cartao">
      <div className="cartao-titulo">{titulo}<span className="mudo pequeno normal">faixas do TCU para {PERFIS[b.perfil]}</span></div>
      <table className="tabela compacta">
        <thead><tr><th>Componente</th><th className="num">%</th><th>Faixa de referência</th><th /></tr></thead>
        <tbody>
          {COMPONENTES.map(([campo, rotulo, sigla]) => {
            const a = alerta[campo];
            return (
              <tr key={campo}>
                <td>{rotulo} <span className="mudo pequeno">{sigla}</span></td>
                <td className="num"><Numero valor={b[campo]} salvar={(v) => salvar(campo, v)} /></td>
                <td className="mono mudo sem-quebra">{a ? `${brl(a.minimo)} a ${brl(a.maximo)}` : "conforme a lei"}</td>
                <td>{a && (a.estado === "ok" ? <Estado tipo="ok">na faixa</Estado> : <Estado tipo="atencao">{Number(a.valor) < Number(a.minimo) ? "abaixo" : "acima"}</Estado>)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="bdi-final">
        <div><div className="mudo pequeno">Tributos (I) {pct(b.tributos)}</div><div className="numero-grande mono">{pct(b.bdi)}</div></div>
        <div>{final.estado === "ok" ? <Estado tipo="ok">BDI dentro da faixa</Estado> : <Estado tipo="erro">BDI {Number(final.valor) < Number(final.minimo) ? "abaixo" : "acima"} da faixa</Estado>}
          <div className="mono mudo pequeno">{brl(final.minimo)}% a {brl(final.maximo)}%</div></div>
      </div>
    </section>
  );
}

function Numero({ valor, salvar }: { valor: string; salvar: (v: string) => void }) {
  const br = valor.replace(".", ",");
  const [v, setV] = useState(br);
  useEffect(() => setV(br), [br]);
  return <input className="celula-num mono" inputMode="decimal" value={v} onChange={(e) => setV(e.target.value)} onFocus={(e) => e.target.select()}
    onBlur={() => v.trim() !== br && (v.trim() ? salvar(v.trim()) : setV(br))}
    onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />;
}

function Percentual({ rotulo, valor, salvar }: { rotulo: string; valor: string; salvar: (v: string) => void }) {
  const [v, setV] = useState(valor);
  useEffect(() => setV(valor), [valor]);
  return <label>{rotulo}<input className="mono" inputMode="decimal" value={v} placeholder="não informado" onChange={(e) => setV(e.target.value)}
    onBlur={() => v.trim() !== valor && salvar(v.trim())} /></label>;
}

function DescontoLinear({ orc, salvar }: { orc: Orcamento; salvar: (v: string) => void }) {
  const atual = Number(orc.desconto || "0");
  const [v, setV] = useState(atual ? orc.desconto : "");
  useEffect(() => setV(Number(orc.desconto || "0") ? orc.desconto : ""), [orc.desconto]);
  const d = Number((v || "0").replace(",", "."));
  const semDesconto = Number(orc.totais.preco_total) / (1 - atual / 100);
  const previsto = Number.isFinite(d) && d >= 0 && d < 100 ? semDesconto * (1 - d / 100) : null;
  return (
    <>
      <label>Desconto sobre o preço (%)
        <input className="mono" inputMode="decimal" value={v} placeholder="0" onChange={(e) => setV(e.target.value)} />
      </label>
      <p>Preço sem desconto: <b className="mono">{brl(semDesconto.toFixed(2))}</b>
        {previsto !== null && d !== atual && <> · com {v}%: <b className="mono">≈ {brl(previsto.toFixed(2))}</b></>}
        {atual > 0 && <> · <Estado tipo="atencao">desconto de {pct(orc.desconto)} aplicado</Estado></>}</p>
      <div className="acoes">
        <button className="btn primario" disabled={previsto === null || d === atual} onClick={() => salvar((v || "0").replace(",", "."))}>Aplicar desconto</button>
        {atual > 0 && <button className="btn" onClick={() => salvar("0")}>Tirar desconto</button>}
      </div>
    </>
  );
}
