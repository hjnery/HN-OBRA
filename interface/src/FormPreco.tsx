import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { api, brl, cod, FONTES, hojeISO, mercadoApi, type Achado, type Fornecedor, type Referencia } from "./api";

export type InsumoFixo = { codigo: number; descricao: string; unidade: string; oficial?: string | null };

/** Registro de um preço de mercado. Todo preço guarda a fonte: nota fiscal (número), cotação (fornecedor) ou web (link). */
export default function FormPreco({ insumo, base, cidade, salvo, cancelar }: {
  insumo?: InsumoFixo; base?: string; cidade?: string; salvo: () => void; cancelar?: () => void;
}) {
  const [bases, setBases] = useState<string[]>([]);
  const [baseBusca, setBaseBusca] = useState(base ?? "SINAPI");
  const [alvo, setAlvo] = useState<InsumoFixo | null>(insumo ?? null);
  const [livre, setLivre] = useState({ descricao: "", unidade: "" });
  const [q, setQ] = useState("");
  const [achados, setAchados] = useState<Achado[]>([]);
  const [refs, setRefs] = useState<Referencia[]>([]);
  // sem orçamento: a referência mais recente da base escolhida, de preferência não desonerada
  const ref = [...refs].filter((r) => r.base === baseBusca).sort((a, b) => b.mes.localeCompare(a.mes) || (a.regime === "SD" ? -1 : 1))[0] ?? null;
  const [fornecedores, setFornecedores] = useState<Fornecedor[]>([]);
  const [f, setF] = useState({ fonte_tipo: "cotacao", preco: "", fornecedor: "", cidade: cidade ?? "Teresina", data: hojeISO(), documento: "", link: "" });
  const [erro, setErro] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);

  useEffect(() => { mercadoApi.fornecedores().then(setFornecedores).catch(() => {}); }, []);
  useEffect(() => {
    if (insumo) return;
    api.referencias().then((r) => {
      setRefs(r);
      const importadas = [...new Set(r.map((x) => x.base))].sort().reverse();
      setBases(importadas);
      if (!importadas.includes(baseBusca) && importadas[0]) setBaseBusca(importadas[0]);
    });
  }, [insumo]);
  useEffect(() => {
    if (!ref || q.trim().length < 2) { setAchados([]); return; }
    const t = setTimeout(() => api.busca(q, "insumo", ref.uf, ref.regime, ref.mes, ref.base).then(setAchados).catch(() => setAchados([])), 200);
    return () => clearTimeout(t);
  }, [q, ref?.base, ref?.uf, ref?.regime, ref?.mes]);

  async function salvar() {
    setErro(null); setOk(null);
    try {
      await mercadoApi.registrar({ ...f, preco: f.preco.replace(/\./g, "").replace(",", "."), insumo: alvo?.codigo ?? null, base: baseBusca,
        descricao: alvo?.descricao ?? livre.descricao, unidade: alvo?.unidade ?? livre.unidade,
        fornecedor_id: fornecedores.find((x) => x.nome === f.fornecedor)?.id ?? null });
      setOk(`Preço de ${f.fornecedor || "pesquisa web"} registrado.`);
      setF({ ...f, preco: "", fornecedor: "", documento: "", link: "" });  // pronto para a próxima cotação do mesmo insumo
      salvo();
    } catch (e) { setErro((e as Error).message); }
  }

  const tipo = f.fonte_tipo;
  return (
    <div className="form form-preco" onKeyDown={(e) => { if (e.key === "Enter" && (e.target as HTMLElement).tagName === "INPUT" && !(e.target as HTMLInputElement).dataset.busca) salvar(); }}>
      {alvo ? (
        <div className="alvo-preco">
          <div><span className="mono mudo">{baseBusca} {cod(baseBusca, alvo.codigo)}</span> <b>{alvo.descricao}</b></div>
          <div className="mudo pequeno mono">unidade {alvo.unidade}{alvo.oficial != null && <> · preço oficial {brl(alvo.oficial)}</>}
            {!insumo && <button className="link" onClick={() => setAlvo(null)}>trocar insumo</button>}</div>
        </div>
      ) : (
        <>
          {bases.length > 1 && (
            <div className="segmentado" title="Base em que o insumo é procurado">
              {bases.map((b) => <button key={b} type="button" className={baseBusca === b ? "ativo" : ""} onClick={() => { setBaseBusca(b); setAchados([]); }}>{b}</button>)}
            </div>
          )}
          <label>Insumo do {baseBusca} (liga o preço ao código, para comparar com o oficial)
            <div className="barra-busca"><Search size={16} /><input data-busca="1" autoFocus placeholder="Código ou palavras (ex.: cimento cp ii)" value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && achados[0]) { const a = achados[0]; setAlvo({ codigo: a.codigo, descricao: a.descricao, unidade: a.unidade, oficial: a.valor }); setQ(""); } }} /></div>
          </label>
          {achados.length > 0 && (
            <div className="tabela-rolagem baixa"><table className="tabela compacta clicavel"><tbody>
              {achados.slice(0, 30).map((a) => (
                <tr key={a.codigo} onClick={() => { setAlvo({ codigo: a.codigo, descricao: a.descricao, unidade: a.unidade, oficial: a.valor }); setQ(""); }}>
                  <td className="mono">{cod(a.base, a.codigo)}</td><td>{a.descricao}</td><td className="mono">{a.unidade}</td><td className="num mono">{brl(a.valor)}</td></tr>
              ))}
            </tbody></table></div>
          )}
          {q.trim() === "" && (
            <div className="form-linha">
              <label className="cresce">ou descreva um item fora da base<input value={livre.descricao} onChange={(e) => setLivre({ ...livre, descricao: e.target.value })} placeholder="Ex.: porta pivotante sob medida" /></label>
              <label>Unidade<input className="curto" value={livre.unidade} onChange={(e) => setLivre({ ...livre, unidade: e.target.value })} /></label>
            </div>
          )}
        </>
      )}
      <div className="form-linha">
        <label>Fonte
          <div className="segmentado">{Object.entries(FONTES).map(([k, v]) => <button key={k} type="button" className={tipo === k ? "ativo" : ""} onClick={() => setF({ ...f, fonte_tipo: k })}>{v}</button>)}</div>
        </label>
        <label>Preço (R$){alvo && <span className="mudo"> por {alvo.unidade}</span>}<input className="curto num mono" inputMode="decimal" placeholder="0,00" value={f.preco} onChange={(e) => setF({ ...f, preco: e.target.value })} /></label>
        <label>Data<input type="date" value={f.data} max={hojeISO()} onChange={(e) => setF({ ...f, data: e.target.value })} /></label>
      </div>
      <div className="form-linha">
        <label className="cresce">Fornecedor{tipo === "web" && <span className="mudo"> (opcional)</span>}
          <input list="fornecedores-hn" value={f.fornecedor} onChange={(e) => setF({ ...f, fornecedor: e.target.value })} placeholder="Nome do fornecedor" />
          <datalist id="fornecedores-hn">{fornecedores.map((x) => <option key={x.id} value={x.nome} />)}</datalist>
        </label>
        <label>Cidade<input value={f.cidade} onChange={(e) => setF({ ...f, cidade: e.target.value })} /></label>
      </div>
      {tipo === "web"
        ? <label>Link da pesquisa (obrigatório)<input value={f.link} onChange={(e) => setF({ ...f, link: e.target.value })} placeholder="https://…" /></label>
        : <label>{tipo === "nf" ? "Número da nota fiscal (obrigatório)" : "Documento da cotação (e-mail, proposta nº…)"}<input value={f.documento} onChange={(e) => setF({ ...f, documento: e.target.value })} /></label>}
      <p className="mudo pequeno">{tipo === "nf" ? "Nota fiscal é fonte forte: uma já permite usar o preço no orçamento."
        : tipo === "cotacao" ? "Cotação é fonte forte, mas são necessárias 3 do mesmo insumo para usar o preço no orçamento."
        : "Pesquisa web é só indicativa: aparece na comparação, mas não entra em orçamento."}</p>
      {erro && <div className="faixa erro">{erro}</div>}
      {ok && <div className="faixa ok">{ok}</div>}
      <div className="acoes"><button className="btn primario" onClick={salvar}>Registrar preço</button>{cancelar && <button className="btn" onClick={cancelar}>Fechar</button>}</div>
    </div>
  );
}
