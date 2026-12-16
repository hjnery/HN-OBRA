import { useEffect, useMemo, useRef, useState } from "react";
import { Search, Upload, RefreshCw, X, Download, Plus, Layers, Package } from "lucide-react";
import { api, brl, mesBR, REGIMES, UFS, type Achado, type ItemAnalitico, type Referencia, type Verificacao } from "./api";

export default function Bases() {
  const [refs, setRefs] = useState<Referencia[]>([]);
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro" | "info"; texto: string } | null>(null);
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [verif, setVerif] = useState<Verificacao[] | null>(null);

  const [q, setQ] = useState("");
  const [tipo, setTipo] = useState<"composicao" | "insumo">("composicao");
  const [uf, setUf] = useState("PI");
  const [regime, setRegime] = useState("SD");
  const [achados, setAchados] = useState<Achado[]>([]);
  const [aberta, setAberta] = useState<Achado | null>(null);
  const [itens, setItens] = useState<ItemAnalitico[]>([]);
  const arquivo = useRef<HTMLInputElement>(null);

  const carregar = () => api.referencias().then(setRefs).catch((e) => setAviso({ tipo: "erro", texto: e.message }));
  useEffect(() => { carregar(); }, []);

  const meses = useMemo(() => {
    const m = new Map<string, Set<string>>();
    refs.forEach((r) => m.set(r.mes, (m.get(r.mes) ?? new Set()).add(r.uf)));
    return [...m.entries()];
  }, [refs]);
  const ufsDisponiveis = useMemo(() => [...new Set(refs.map((r) => r.uf))].sort(), [refs]);
  const ultimoMes = meses[0]?.[0];

  useEffect(() => {
    if (q.trim().length < 2 || !refs.length) { setAchados([]); return; }
    const t = setTimeout(() => api.busca(q, tipo, uf, regime).then(setAchados).catch(() => setAchados([])), 200);
    return () => clearTimeout(t);
  }, [q, tipo, uf, regime, refs.length]);

  useEffect(() => {
    if (!aberta) return;
    api.composicao(aberta.codigo, aberta.uf, aberta.regime, aberta.mes).then(setItens);
  }, [aberta]);

  async function executar(rotulo: string, acao: () => Promise<{ mes: string; ufs: string[]; conferencias: { conferidas: number }[] }>) {
    setOcupado(rotulo); setAviso(null);
    try {
      const r = await acao();
      const n = r.conferencias[0]?.conferidas ?? 0;
      setAviso({ tipo: "ok", texto: `SINAPI ${mesBR(r.mes)} · ${r.ufs.join(", ")} importado. ${n.toLocaleString("pt-BR")} composições recalculadas por regime, todas iguais ao valor publicado.` });
      await carregar();
    } catch (e) {
      setAviso({ tipo: "erro", texto: (e as Error).message });
    } finally { setOcupado(null); }
  }

  async function verificar() {
    setOcupado("verificar"); setAviso(null);
    try { setVerif(await api.verificar()); } catch (e) { setAviso({ tipo: "erro", texto: (e as Error).message }); }
    finally { setOcupado(null); }
  }

  return (
    <div className="pagina">
      <header className="pagina-topo">
        <div>
          <h1>Bases de preços</h1>
          <p className="sub">SINAPI importado, conferido e pronto para orçar. Piauí por padrão; outros estados quando precisar.</p>
        </div>
        <div className="acoes">
          <button className="btn" onClick={verificar} disabled={!!ocupado}>
            <RefreshCw size={16} className={ocupado === "verificar" ? "gira" : ""} /> Verificar novo mês
          </button>
          <button className="btn primario" onClick={() => arquivo.current?.click()} disabled={!!ocupado}>
            <Upload size={16} /> Importar ZIP
          </button>
          <input ref={arquivo} type="file" accept=".zip" hidden onChange={(e) => {
            const f = e.target.files?.[0]; e.target.value = "";
            if (f) executar("importar", () => api.importar(f, "PI"));
          }} />
        </div>
      </header>

      {ocupado && ocupado !== "verificar" && (
        <div className="faixa info"><RefreshCw size={16} className="gira" /> Lendo o pacote e recalculando todas as composições… (cerca de 20 s)</div>
      )}
      {aviso && <div className={`faixa ${aviso.tipo}`}>{aviso.texto}<button className="fechar" onClick={() => setAviso(null)}><X size={14} /></button></div>}

      {verif && (
        <section className="cartao">
          <div className="cartao-titulo"><Download size={16} /> Meses depois do último importado</div>
          {verif.length === 0 ? <p className="mudo">Tudo em dia.</p> : (
            <ul className="lista-verif">
              {verif.map((v) => (
                <li key={v.mes}>
                  <span className="mono">{mesBR(v.mes)}</span>
                  {v.situacao === "disponivel" && <><span className="estado ok">publicado</span>
                    <button className="btn pequeno primario" disabled={!!ocupado} onClick={() => executar("baixar", () => api.baixar(v.mes))}>Baixar e importar</button></>}
                  {v.situacao === "nao_publicado" && <span className="estado neutro">ainda não publicado</span>}
                  {v.situacao === "erro" && <><span className="estado atencao">sem acesso ao site</span><span className="mudo pequeno">Baixe o ZIP em caixa.gov.br/sinapi e use “Importar ZIP”.</span></>}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <div className="grade-bases">
        <section className="cartao">
          <div className="cartao-titulo"><Layers size={16} /> Referências importadas</div>
          {meses.length === 0 ? (
            <div className="vazio-grande">
              <Package size={28} />
              <p>Nenhuma base ainda. Clique em <b>Importar ZIP</b> e escolha o pacote do SINAPI baixado do site da Caixa.</p>
            </div>
          ) : meses.map(([mes, ufs]) => (
            <div className="ref-mes" key={mes}>
              <div className="ref-mes-cab"><span className="mono forte">SINAPI {mesBR(mes)}</span></div>
              <div className="chips">
                {[...ufs].sort().map((u) => <span className="chip" key={u}>{u}</span>)}
                <OutraUF disabled={!!ocupado} jaTem={ufs} onEscolher={(u) => executar("uf", () => api.importarUF(mes, u))} />
              </div>
              <p className="mudo pequeno">Desonerado, não desonerado e sem encargos. Composições recalculadas e iguais ao publicado:{" "}
                {[...ufs].sort().map((u) => `${u} ${refs.find((r) => r.mes === mes && r.uf === u)?.conferidas.toLocaleString("pt-BR")}`).join(" · ")}</p>
            </div>
          ))}
        </section>

        <section className="cartao busca">
          <div className="barra-busca">
            <Search size={18} />
            <input autoFocus placeholder={ultimoMes ? "Buscar por código ou palavras (ex.: alvenaria 9x19x19)" : "Importe uma base para buscar"}
              value={q} onChange={(e) => setQ(e.target.value)} disabled={!ultimoMes} />
          </div>
          <div className="filtros">
            <div className="segmentado">
              <button className={tipo === "composicao" ? "ativo" : ""} onClick={() => setTipo("composicao")}>Composições</button>
              <button className={tipo === "insumo" ? "ativo" : ""} onClick={() => setTipo("insumo")}>Insumos</button>
            </div>
            <select value={uf} onChange={(e) => setUf(e.target.value)}>
              {(ufsDisponiveis.length ? ufsDisponiveis : ["PI"]).map((u) => <option key={u}>{u}</option>)}
            </select>
            <select value={regime} onChange={(e) => setRegime(e.target.value)}>
              {Object.entries(REGIMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            {ultimoMes && <span className="mudo pequeno">ref. {mesBR(ultimoMes)}</span>}
          </div>
          <div className="tabela-rolagem">
            <table className="tabela">
              <thead><tr><th>Código</th><th>Descrição</th><th>Un.</th><th className="num">{tipo === "insumo" ? "Preço" : "Custo"} (R$)</th></tr></thead>
              <tbody>
                {achados.map((a) => (
                  <tr key={a.codigo} className={aberta?.codigo === a.codigo ? "sel" : ""} onClick={() => tipo === "composicao" && setAberta(a)}>
                    <td className="mono">{a.codigo}</td>
                    <td><div>{a.descricao}</div><div className="mudo pequeno">{a.classe}</div></td>
                    <td className="mono">{a.unidade}</td>
                    <td className="num mono">{brl(a.valor)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {q.trim().length >= 2 && achados.length === 0 && <p className="mudo centro">Nada encontrado.</p>}
          </div>
        </section>
      </div>

      {aberta && (
        <aside className="painel-lateral">
          <div className="painel-cab">
            <div>
              <div className="mono mudo">{aberta.codigo} · {aberta.uf} · {REGIMES[aberta.regime]} · {mesBR(aberta.mes)}</div>
              <h2>{aberta.descricao}</h2>
              <div className="total mono">R$ {brl(aberta.valor)} / {aberta.unidade}</div>
            </div>
            <button className="fechar" onClick={() => setAberta(null)}><X size={18} /></button>
          </div>
          <table className="tabela compacta">
            <thead><tr><th>Item</th><th className="num">Coef.</th><th className="num">Preço</th><th className="num">Total</th></tr></thead>
            <tbody>
              {itens.map((i, n) => {
                const total = i.preco == null ? null : Math.trunc(Number(i.coeficiente) * Number(i.preco) * 100) / 100;
                return (
                  <tr key={n}>
                    <td><span className={`tag ${i.tipo === "COMPOSICAO" ? "comp" : "ins"}`}>{i.tipo === "COMPOSICAO" ? "C" : "I"}</span> <span className="mono mudo">{i.codigo}</span><div>{i.descricao}</div></td>
                    <td className="num mono">{Number(i.coeficiente).toLocaleString("pt-BR", { maximumFractionDigits: 7 })} {i.unidade}</td>
                    <td className="num mono">{brl(i.preco)}{i.atribuido_sp ? <span className="sp" title="Sem coleta no estado: preço de São Paulo, como faz a Caixa">SP</span> : null}</td>
                    <td className="num mono">{total == null ? "—" : brl(String(total))}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mudo pequeno">Total de cada item = coeficiente × preço, truncado em 2 casas (regra do SINAPI). “SP” marca insumo sem coleta no estado, com preço de São Paulo. Valores exibidos; o cálculo oficial é feito no núcleo em decimal exato.</p>
        </aside>
      )}
    </div>
  );
}

function OutraUF({ jaTem, onEscolher, disabled }: { jaTem: Set<string>; onEscolher: (uf: string) => void; disabled: boolean }) {
  const [aberto, setAberto] = useState(false);
  if (!aberto) return <button className="chip mais" disabled={disabled} onClick={() => setAberto(true)}><Plus size={12} /> estado</button>;
  return (
    <select autoFocus className="chip-select" defaultValue="" onBlur={() => setAberto(false)}
      onChange={(e) => { setAberto(false); if (e.target.value) onEscolher(e.target.value); }}>
      <option value="" disabled>UF…</option>
      {UFS.filter((u) => !jaTem.has(u)).map((u) => <option key={u}>{u}</option>)}
    </select>
  );
}
