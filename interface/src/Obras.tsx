import { useEffect, useMemo, useState } from "react";
import { HardHat, Plus, X } from "lucide-react";
import { api, brl, dataBR, mesBR, MODOS, obrasApi, REGIMES, SITUACOES, TIPOLOGIAS, type Obra, type Referencia } from "./api";
import Estado from "./Estado";

export default function Obras({ abrir }: { abrir: (id: string) => void }) {
  const [obras, setObras] = useState<Obra[] | null>(null);
  const [refs, setRefs] = useState<Referencia[]>([]);
  const [nova, setNova] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    obrasApi.listar().then(setObras).catch((e) => setErro(e.message));
    api.referencias().then(setRefs).catch(() => setRefs([]));
  }, []);

  return (
    <div className="pagina">
      <header className="pagina-topo">
        <div>
          <h1>Obras</h1>
          <p className="sub">Cada obra tem o orçamento de venda preso à data-base em que foi feito.</p>
        </div>
        <div className="acoes">
          <button className="btn primario" onClick={() => setNova(true)} disabled={!refs.length}
            title={refs.length ? undefined : "Importe uma base de preços primeiro"}>
            <Plus size={16} /> Nova obra
          </button>
        </div>
      </header>
      {erro && <div className="faixa erro">{erro}</div>}
      {!refs.length && obras && <div className="faixa info">Para criar uma obra, importe antes o SINAPI em “Bases de preços”.</div>}

      <section className="cartao">
        {obras && obras.length === 0 ? (
          <div className="vazio-grande"><HardHat size={28} /><p>Nenhuma obra ainda. Clique em <b>Nova obra</b> para começar o primeiro orçamento.</p></div>
        ) : (
          <table className="tabela">
            <thead><tr><th>Obra</th><th>Tipo</th><th>Data-base</th><th>Situação</th><th>Revisão</th><th className="num">Preço de venda (R$)</th><th>Alterada</th></tr></thead>
            <tbody>
              {(obras ?? []).map((o) => {
                const orc = o.orcamentos.find((x) => x.tipo === "venda");
                return (
                  <tr key={o.id} onClick={() => abrir(o.id)}>
                    <td><div className="forte">{o.nome}</div><div className="mudo pequeno">{[o.cliente, o.municipio && `${o.municipio}/${o.uf}`].filter(Boolean).join(" · ")}</div></td>
                    <td>{TIPOLOGIAS[o.tipologia]}<div className="mudo pequeno">{MODOS[o.modo]}</div></td>
                    <td className="mono">{orc ? `${orc.base} ${mesBR(orc.mes)} ${orc.uf}` : "—"}<div className="mudo pequeno">{orc && REGIMES[orc.regime]}</div></td>
                    <td>{SITUACOES[o.situacao]}</td>
                    <td>{o.revisao ? <span className="mono">{o.revisao}</span> : <span className="mudo">—</span>}{" "}
                      {o.pendente_revisao && <Estado tipo="atencao">não emitida</Estado>}</td>
                    <td className="num mono forte">{brl(o.preco_total ?? null)}</td>
                    <td className="mudo">{dataBR(o.alterado_em)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
      {nova && <NovaObra refs={refs} fechar={() => setNova(false)} criada={(o) => abrir(o.id)} />}
    </div>
  );
}

function NovaObra({ refs, fechar, criada }: { refs: Referencia[]; fechar: () => void; criada: (o: Obra) => void }) {
  const ufs = useMemo(() => [...new Set(refs.map((r) => r.uf))].sort(), [refs]);
  const [f, setF] = useState({ nome: "", cliente: "", municipio: "Teresina", uf: ufs.includes("PI") ? "PI" : ufs[0], tipologia: "residencial",
    modo: "privado", area: "", mes: "", regime: "SD" });
  const meses = useMemo(() => [...new Set(refs.filter((r) => r.uf === f.uf).map((r) => r.mes))].sort().reverse(), [refs, f.uf]);
  const mes = meses.includes(f.mes) ? f.mes : meses[0] ?? "";
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const campo = (k: keyof typeof f) => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) });

  useEffect(() => {
    const ouvir = (e: KeyboardEvent) => { if (e.key === "Escape") fechar(); };
    window.addEventListener("keydown", ouvir);
    return () => window.removeEventListener("keydown", ouvir);
  }, [fechar]);

  async function salvar(e: React.FormEvent) {
    e.preventDefault();
    setSalvando(true); setErro(null);
    try { criada(await obrasApi.criar({ ...f, mes, base: "SINAPI" })); }
    catch (x) { setErro((x as Error).message); setSalvando(false); }
  }

  return (
    <aside className="painel-lateral estreito">
      <div className="painel-cab"><h2>Nova obra</h2><button className="fechar" onClick={fechar}><X size={18} /></button></div>
      <form className="form" onSubmit={salvar}>
        <label>Nome da obra<input autoFocus required {...campo("nome")} placeholder="Ex.: Residência Silva" /></label>
        <label>Cliente<input {...campo("cliente")} /></label>
        <div className="form-linha">
          <label>Município<input {...campo("municipio")} /></label>
          <label className="curto">UF<select {...campo("uf")}>{ufs.map((u) => <option key={u}>{u}</option>)}</select></label>
        </div>
        <div className="form-linha">
          <label>Tipologia<select {...campo("tipologia")}>{Object.entries(TIPOLOGIAS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Modo<select {...campo("modo")}>{Object.entries(MODOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        </div>
        <label>Área construída (m²)<input {...campo("area")} inputMode="decimal" placeholder="opcional" /></label>
        <fieldset>
          <legend>Data-base (fica congelada na obra)</legend>
          <div className="form-linha">
            <label>SINAPI — mês<select value={mes} onChange={(e) => setF({ ...f, mes: e.target.value })}>{meses.map((m) => <option key={m} value={m}>{mesBR(m)}</option>)}</select></label>
            <label>Encargos<select {...campo("regime")}><option value="SD">Não desonerado</option><option value="CD">Desonerado</option></select></label>
          </div>
          <p className="mudo pequeno">Só aparecem os meses já importados para {f.uf}. Para mudar depois, use “Atualizar data-base” em Revisões: gera revisão nova.</p>
        </fieldset>
        {erro && <div className="faixa erro">{erro}</div>}
        <div className="acoes"><button type="button" className="btn" onClick={fechar}>Cancelar</button>
          <button className="btn primario" disabled={salvando || !mes}>Criar obra</button></div>
      </form>
    </aside>
  );
}
