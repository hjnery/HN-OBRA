import { useCallback, useEffect, useState } from "react";
import { Building2, Landmark, Search, Tags, Trash2 } from "lucide-react";
import { brl, diaBR, FONTES, mercadoApi, mesBR, UFS, type Cub, type Fornecedor, type PrecoMercado } from "./api";
import FormPreco from "./FormPreco";

type Aba = "precos" | "fornecedores" | "cub";

/** Base própria de mercado da HN: preços (notas fiscais, cotações, pesquisa web), fornecedores e CUB. Vale para todas as obras. */
export default function Mercado() {
  const [aba, setAba] = useState<Aba>("precos");
  return (
    <div className="pagina">
      <div className="pagina-topo"><div><h1>Mercado</h1><p className="sub">Base própria de preços da HN: o que a empresa paga de fato. Alimenta a aba Mercado de cada obra.</p></div></div>
      <nav className="abas soltas">
        <button className={aba === "precos" ? "ativo" : ""} onClick={() => setAba("precos")}><Tags size={14} /> Preços e cotações</button>
        <button className={aba === "fornecedores" ? "ativo" : ""} onClick={() => setAba("fornecedores")}><Building2 size={14} /> Fornecedores</button>
        <button className={aba === "cub" ? "ativo" : ""} onClick={() => setAba("cub")}><Landmark size={14} /> CUB</button>
      </nav>
      {aba === "precos" ? <Precos /> : aba === "fornecedores" ? <Fornecedores /> : <Cubs />}
    </div>
  );
}

function Precos() {
  const [lista, setLista] = useState<PrecoMercado[]>([]);
  const [termo, setTermo] = useState("");
  const carregar = useCallback(() => mercadoApi.precos({ termo }).then(setLista).catch(() => setLista([])), [termo]);
  useEffect(() => { const t = setTimeout(carregar, 150); return () => clearTimeout(t); }, [carregar]);
  return (
    <div className="grade-mercado">
      <section className="cartao"><div className="cartao-titulo">Registrar preço</div><FormPreco salvo={carregar} /></section>
      <section className="cartao">
        <div className="cartao-titulo">Preços registrados <span className="mudo normal">({lista.length})</span>
          <div className="barra-busca curta direita"><Search size={15} /><input placeholder="Insumo, código ou fornecedor" value={termo} onChange={(e) => setTermo(e.target.value)} /></div></div>
        <div className="tabela-rolagem">
          <table className="tabela compacta">
            <thead><tr><th>Insumo</th><th className="num">Preço</th><th>Fonte</th><th>Fornecedor</th><th /></tr></thead>
            <tbody>
              {lista.map((p) => (
                <tr key={p.id}>
                  <td><span className="mono mudo">{p.codigo ? `${p.base} ${p.codigo}` : "fora da base"}</span><div className="duas-linhas" title={p.descricao}>{p.descricao}</div></td>
                  <td className="num mono forte sem-quebra">{brl(p.preco)} <span className="mudo">/{p.unidade}</span></td>
                  <td className="sem-quebra"><span className={`tag-texto ${p.fonte_tipo === "web" ? "" : "incluido"}`}>{FONTES[p.fonte_tipo]}</span><div className="mono mudo pequeno">{diaBR(p.data)}</div></td>
                  <td>{p.fornecedor || "—"}<div className="mudo pequeno">{[p.cidade, p.link ? null : p.documento].filter(Boolean).join(" · ")}
                    {p.link && <> · <a href={p.link} target="_blank" rel="noreferrer">link</a></>}</div></td>
                  <td><button className="btn-icone" title="Excluir" onClick={() => mercadoApi.excluirPreco(p.id).then(carregar)}><Trash2 size={14} /></button></td></tr>
              ))}
              {lista.length === 0 && <tr><td colSpan={5} className="mudo centro">{termo ? "Nada encontrado." : "Nenhum preço registrado ainda. Comece pelas notas fiscais e cotações dos insumos da faixa A das suas obras."}</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

const FORNECEDOR_VAZIO = { nome: "", cnpj: "", cidade: "Teresina", contato: "", familias: "" };
function Fornecedores() {
  const [lista, setLista] = useState<Fornecedor[]>([]);
  const [f, setF] = useState<typeof FORNECEDOR_VAZIO & { id?: string }>(FORNECEDOR_VAZIO);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = useCallback(() => mercadoApi.fornecedores().then(setLista), []);
  useEffect(() => { carregar(); }, [carregar]);
  async function salvar() {
    try { await mercadoApi.salvarFornecedor(f, f.id); setF(FORNECEDOR_VAZIO); setErro(null); carregar(); } catch (e) { setErro((e as Error).message); }
  }
  const campo = (c: keyof typeof FORNECEDOR_VAZIO, rotulo: string, dica = "") => (
    <label>{rotulo}<input value={f[c]} placeholder={dica} onChange={(e) => setF({ ...f, [c]: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter") salvar(); }} /></label>
  );
  return (
    <div className="grade-mercado">
      <section className="cartao">
        <div className="cartao-titulo">{f.id ? "Alterar fornecedor" : "Novo fornecedor"}</div>
        <div className="form">
          {campo("nome", "Nome")}{campo("cnpj", "CNPJ", "00.000.000/0001-00")}{campo("cidade", "Cidade")}{campo("contato", "Contato", "telefone, e-mail, vendedor")}
          {campo("familias", "O que fornece", "ex.: blocos, telhas, cimento")}
          {erro && <div className="faixa erro">{erro}</div>}
          <div className="acoes"><button className="btn primario" onClick={salvar}>{f.id ? "Salvar" : "Cadastrar"}</button>{f.id && <button className="btn" onClick={() => setF(FORNECEDOR_VAZIO)}>Cancelar</button>}</div>
        </div>
      </section>
      <section className="cartao">
        <div className="cartao-titulo">Fornecedores <span className="mudo normal">({lista.length})</span></div>
        <table className="tabela compacta clicavel">
          <thead><tr><th>Nome</th><th>Cidade</th><th>Contato</th><th>Fornece</th><th /></tr></thead>
          <tbody>
            {lista.map((x) => (
              <tr key={x.id} onClick={() => setF(x)} title="Clique para alterar"><td className="forte">{x.nome}<div className="mono mudo pequeno">{x.cnpj}</div></td><td>{x.cidade}</td><td>{x.contato}</td><td>{x.familias}</td>
                <td><button className="btn-icone" title="Excluir" onClick={(e) => { e.stopPropagation(); mercadoApi.excluirFornecedor(x.id).then(carregar); }}><Trash2 size={14} /></button></td></tr>
            ))}
            {lista.length === 0 && <tr><td colSpan={5} className="mudo centro">Nenhum fornecedor cadastrado. O cadastro é opcional: ao registrar um preço basta digitar o nome.</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}

function Cubs() {
  const [lista, setLista] = useState<Cub[]>([]);
  const [f, setF] = useState({ uf: "PI", mes: "", projeto: "R1-N", valor: "" });
  const [erro, setErro] = useState<string | null>(null);
  const carregar = useCallback(() => mercadoApi.cub().then(setLista), []);
  useEffect(() => { carregar(); }, [carregar]);
  async function salvar() {
    try { await mercadoApi.salvarCub({ ...f, valor: f.valor.replace(/\./g, "").replace(",", ".") }); setF({ ...f, valor: "" }); setErro(null); carregar(); }
    catch (e) { setErro((e as Error).message); }
  }
  return (
    <div className="grade-mercado">
      <section className="cartao">
        <div className="cartao-titulo">Registrar CUB</div>
        <div className="form">
          <p className="mudo pequeno">Custo Unitário Básico publicado pelo Sinduscon do estado (R$/m²). Serve só como ordem de grandeza: a aba Mercado da obra compara com o custo por m² do orçamento.</p>
          <div className="form-linha">
            <label>UF<select value={f.uf} onChange={(e) => setF({ ...f, uf: e.target.value })}>{UFS.map((u) => <option key={u}>{u}</option>)}</select></label>
            <label>Mês<input type="month" value={f.mes} onChange={(e) => setF({ ...f, mes: e.target.value })} /></label>
          </div>
          <div className="form-linha">
            <label>Projeto-padrão<input className="curto" value={f.projeto} onChange={(e) => setF({ ...f, projeto: e.target.value })} placeholder="R1-N" /></label>
            <label>Valor (R$/m²)<input className="curto num mono" inputMode="decimal" value={f.valor} placeholder="0,00" onChange={(e) => setF({ ...f, valor: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter") salvar(); }} /></label>
          </div>
          {erro && <div className="faixa erro">{erro}</div>}
          <div className="acoes"><button className="btn primario" onClick={salvar}>Registrar</button></div>
        </div>
      </section>
      <section className="cartao">
        <div className="cartao-titulo">CUB registrados</div>
        <table className="tabela compacta">
          <thead><tr><th>Mês</th><th>UF</th><th>Projeto</th><th className="num">R$/m²</th><th /></tr></thead>
          <tbody>
            {lista.map((c) => (
              <tr key={c.id}><td className="mono">{mesBR(c.mes)}</td><td>{c.uf}</td><td className="mono">{c.projeto}</td><td className="num mono forte">{brl(c.valor)}</td>
                <td><button className="btn-icone" title="Excluir" onClick={() => mercadoApi.excluirCub(c.id).then(carregar)}><Trash2 size={14} /></button></td></tr>
            ))}
            {lista.length === 0 && <tr><td colSpan={5} className="mudo centro">Nenhum CUB registrado.</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}
