import { useEffect, useMemo, useState } from "react";
import { GitCompare, History, RefreshCw, Stamp } from "lucide-react";
import { api, brl, dataBR, mesBR, obrasApi, qtd, REGIMES, type Comparativo, type Historico, type Orcamento, type Referencia, type Revisao } from "../api";
import Estado from "../Estado";

const CAMPOS: Record<string, string> = { quantidade: "quantidade", descricao: "descrição", multiplicador: "multiplicador", memoria: "memória de cálculo",
  bdi_tipo: "BDI do item", incluido: "incluído", excluido: "excluído", posicao: "posição", data_base: "data-base", arredondamento: "arredondamento",
  adm_central: "administração central", seguro_garantia: "seguro e garantia", risco: "risco", despesas_financeiras: "despesas financeiras",
  lucro: "lucro", pis: "PIS", cofins: "COFINS", iss: "ISS", cprb: "CPRB" };
const SITUACAO = { incluido: "incluído", excluido: "excluído", alterado: "alterado" };

export default function Revisoes({ orc, setOrc }: { orc: Orcamento; setOrc: (o: Orcamento) => void }) {
  const [revisoes, setRevisoes] = useState<Revisao[]>([]);
  const [historico, setHistorico] = useState<Historico[]>([]);
  const [refs, setRefs] = useState<Referencia[]>([]);
  const [motivo, setMotivo] = useState("");
  const [de, setDe] = useState(""); const [para, setPara] = useState("atual");
  const [comp, setComp] = useState<Comparativo | null>(null);
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro"; texto: string } | null>(null);
  const [novaBase, setNovaBase] = useState({ mes: orc.mes, regime: orc.regime, motivo: "" });

  useEffect(() => {
    obrasApi.revisoes(orc.id).then((r) => { setRevisoes(r); setDe((d) => d || (r.length ? String(r[r.length - 1].numero) : "")); });
    obrasApi.historico(orc.id).then(setHistorico);
  }, [orc]);
  useEffect(() => { api.referencias().then(setRefs); }, []);
  useEffect(() => {
    if (de === "" || de === para) { setComp(null); return; }
    obrasApi.comparativo(orc.id, de, para).then(setComp).catch(() => setComp(null));
  }, [orc, de, para]);

  const meses = useMemo(() => [...new Set(refs.filter((r) => r.uf === orc.uf && r.base === orc.base).map((r) => r.mes))].sort().reverse(), [refs, orc.uf, orc.base]);
  const falha = (e: Error) => setAviso({ tipo: "erro", texto: e.message });

  async function emitir() {
    try {
      const r = await obrasApi.emitir(orc.id, motivo);
      setMotivo(""); setAviso({ tipo: "ok", texto: `${r.rotulo} emitida e congelada.` });
      setOrc(await obrasApi.orcamento(orc.id));
    } catch (e) { falha(e as Error); }
  }

  async function reajustar() {
    try {
      const r = await obrasApi.reajustar(orc.id, novaBase.mes, novaBase.regime, novaBase.motivo);
      setNovaBase({ ...novaBase, motivo: "" });
      setAviso({ tipo: r.sem_preco.length ? "erro" : "ok", texto: r.sem_preco.length
        ? `Data-base atualizada, mas ${r.sem_preco.length} item(ns) ficaram com o preço antigo por não terem preço na nova referência: ${r.sem_preco.map((x) => `${x.numero} (${x.codigo})`).join(", ")}.`
        : `Data-base atualizada. Revisão ${r.orcamento.revisao} emitida; a anterior continua intacta.` });
      setOrc(r.orcamento);
    } catch (e) { falha(e as Error); }
  }

  return (
    <div className="pagina-aba">
      {aviso && <div className={`faixa ${aviso.tipo}`}>{aviso.texto}</div>}
      <div className="grade-2">
        <section className="cartao">
          <div className="cartao-titulo"><Stamp size={16} /> Emitir revisão</div>
          <p>{orc.revisao ? <>Última emitida: <b className="mono">{orc.revisao}</b>. </> : "Nenhuma revisão emitida. "}
            {orc.pendente_revisao ? <Estado tipo="atencao">há alterações não emitidas</Estado> : <Estado tipo="ok">sem alterações pendentes</Estado>}</p>
          <div className="form">
            <label>Motivo<input value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="Ex.: emissão inicial para o cliente" /></label>
            <div className="acoes"><button className="btn primario" disabled={!motivo.trim()} onClick={emitir}>Emitir {`R${String(revisoes.length).padStart(2, "0")}`}</button></div>
          </div>
          <table className="tabela compacta">
            <thead><tr><th>Rev.</th><th>Data</th><th>Motivo</th><th className="num">Preço de venda</th></tr></thead>
            <tbody>
              {[...revisoes].reverse().map((r) => (
                <tr key={r.numero}><td className="mono forte">{r.rotulo}</td><td className="mono">{dataBR(r.data)}</td><td>{r.motivo}</td><td className="num mono">{brl(r.preco_total)}</td></tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="cartao">
          <div className="cartao-titulo"><RefreshCw size={16} /> Atualizar data-base</div>
          <p>Hoje: <b className="mono">{orc.base} {mesBR(orc.mes)} {orc.uf}</b> · {REGIMES[orc.regime]}. Os preços de todos os itens passam para a referência escolhida e uma revisão nova é emitida; a anterior fica guardada.</p>
          <div className="form">
            <div className="form-linha">
              <label>Mês<select value={novaBase.mes} onChange={(e) => setNovaBase({ ...novaBase, mes: e.target.value })}>{meses.map((m) => <option key={m} value={m}>{mesBR(m)}</option>)}</select></label>
              <label>Encargos<select value={novaBase.regime} onChange={(e) => setNovaBase({ ...novaBase, regime: e.target.value })}><option value="SD">Não desonerado</option><option value="CD">Desonerado</option></select></label>
            </div>
            <label>Motivo<input value={novaBase.motivo} onChange={(e) => setNovaBase({ ...novaBase, motivo: e.target.value })} placeholder="Ex.: reajuste para a base de 12/2026" /></label>
            <div className="acoes"><button className="btn" disabled={!novaBase.motivo.trim() || (novaBase.mes === orc.mes && novaBase.regime === orc.regime)} onClick={reajustar}>Atualizar e emitir revisão</button></div>
          </div>
        </section>
      </div>

      <section className="cartao">
        <div className="cartao-titulo"><GitCompare size={16} /> Comparativo
          <span className="normal filtros">
            <select value={de} onChange={(e) => setDe(e.target.value)}>{revisoes.map((r) => <option key={r.numero} value={r.numero}>{r.rotulo}</option>)}</select>
            <span className="mudo">→</span>
            <select value={para} onChange={(e) => setPara(e.target.value)}>{revisoes.map((r) => <option key={r.numero} value={r.numero}>{r.rotulo}</option>)}<option value="atual">situação atual</option></select>
          </span>
        </div>
        {!revisoes.length ? <p className="mudo">Emita a primeira revisão para poder comparar.</p> : !comp ? <p className="mudo">Escolha duas situações diferentes.</p> : (
          <>
            <p>{comp.diferencas.length === 0 ? "Nenhuma diferença." : <>{comp.diferencas.length} diferença(s). Total: <span className="mono">{brl(comp.total_de)}</span> → <span className="mono">{brl(comp.total_para)}</span> (<b className="mono">{Number(comp.dif_total) > 0 ? "+" : ""}{brl(comp.dif_total)}</b>).</>}
              {comp.motivo && <> Motivo: <i>{comp.motivo}</i></>}</p>
            {comp.diferencas.length > 0 && (
              <table className="tabela compacta">
                <thead><tr><th>Item</th><th>Descrição</th><th /><th className="num">Qtd antes</th><th className="num">Qtd depois</th><th className="num">Preço antes</th><th className="num">Preço depois</th><th className="num">Diferença no total</th></tr></thead>
                <tbody>
                  {comp.diferencas.map((d) => {
                    const x = d.depois ?? d.antes!;
                    return (
                      <tr key={d.id}>
                        <td className="mono">{x.numero}</td><td>{x.descricao}</td><td><span className={`tag-texto ${d.situacao}`}>{SITUACAO[d.situacao]}</span></td>
                        <td className="num mono">{d.antes ? qtd(d.antes.quantidade) : "—"}</td><td className="num mono">{d.depois ? qtd(d.depois.quantidade) : "—"}</td>
                        <td className="num mono">{d.antes ? brl(d.antes.preco_unitario ?? null) : "—"}</td><td className="num mono">{d.depois ? brl(d.depois.preco_unitario ?? null) : "—"}</td>
                        <td className="num mono forte">{Number(d.dif_total) > 0 ? "+" : ""}{brl(d.dif_total)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </>
        )}
      </section>

      <section className="cartao">
        <div className="cartao-titulo"><History size={16} /> Histórico de alterações</div>
        <div className="tabela-rolagem baixa">
          <table className="tabela compacta">
            <thead><tr><th>Quando</th><th>O quê</th><th>Campo</th><th>Antes</th><th>Depois</th></tr></thead>
            <tbody>
              {historico.map((h, i) => (
                <tr key={i}><td className="mono mudo">{new Date(h.data).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}</td>
                  <td>{h.descricao}{h.motivo && <div className="mudo pequeno">{h.motivo}</div>}</td><td>{CAMPOS[h.campo] ?? h.campo}</td>
                  <td className="mono">{h.antes ?? "—"}</td><td className="mono">{h.depois ?? "—"}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
