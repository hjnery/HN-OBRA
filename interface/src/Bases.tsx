import { useEffect, useMemo, useRef, useState } from "react";
import { pedidoDaBusca } from "./BuscaGeral";
import { Search, Upload, RefreshCw, X, Download, FileSpreadsheet, Plus, Layers, Package } from "lucide-react";
import { api, brl, cod, mesBR, REGIMES, UFS, type Achado, type ItemAnalitico, type Referencia, type ResultadoImportacao, type SicroAberta, type Verificacao } from "./api";
import ComposicaoSicro from "./ComposicaoSicro";

export default function Bases() {
  const [refs, setRefs] = useState<Referencia[]>([]);
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro" | "info"; texto: string } | null>(null);
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [verif, setVerif] = useState<Verificacao[] | null>(null);

  const [pedido] = useState(pedidoDaBusca);  // a busca geral (Ctrl+K) pode abrir esta tela já com a consulta
  const [q, setQ] = useState(pedido.q ?? "");
  const [tipo, setTipo] = useState<"composicao" | "insumo">(pedido.tipo === "insumo" ? "insumo" : "composicao");
  const [base, setBase] = useState(pedido.base ?? "SINAPI");
  const [sicro, setSicro] = useState<SicroAberta | null>(null);
  const [uf, setUf] = useState(pedido.uf ?? "PI");
  const [regime, setRegime] = useState(pedido.regime ?? "SD");
  const [achados, setAchados] = useState<Achado[]>([]);
  const [aberta, setAberta] = useState<Achado | null>(null);
  const [itens, setItens] = useState<ItemAnalitico[]>([]);
  const arquivo = useRef<HTMLInputElement>(null);
  const planilha = useRef<HTMLInputElement>(null);

  const carregar = () => api.referencias().then(setRefs).catch((e) => setAviso({ tipo: "erro", texto: e.message }));
  useEffect(() => { carregar(); }, []);

  // um bloco por base e mês: [chave, base, mês, UFs]
  const meses = useMemo(() => {
    const m = new Map<string, { base: string; mes: string; ufs: Set<string> }>();
    refs.forEach((r) => { const k = `${r.base} ${r.mes}`; m.set(k, m.get(k) ?? { base: r.base, mes: r.mes, ufs: new Set() }); m.get(k)!.ufs.add(r.uf); });
    return [...m.values()];
  }, [refs]);
  const basesImportadas = useMemo(() => [...new Set(refs.map((r) => r.base))].sort().reverse(), [refs]);
  const baseAtiva = basesImportadas.includes(base) ? base : basesImportadas[0] ?? "SINAPI";
  const ufsDisponiveis = useMemo(() => [...new Set(refs.filter((r) => r.base === baseAtiva).map((r) => r.uf))].sort(), [refs, baseAtiva]);
  const ufAtiva = ufsDisponiveis.includes(uf) ? uf : ufsDisponiveis[0] ?? "PI";
  const regimesDaBase = useMemo(() => [...new Set(refs.filter((r) => r.base === baseAtiva).map((r) => r.regime))], [refs, baseAtiva]);
  const regimeAtivo = regimesDaBase.includes(regime) ? regime : "SD";
  const ultimoMes = meses.find((m) => m.base === baseAtiva)?.mes;

  useEffect(() => {
    if (q.trim().length < 2 || !refs.length) { setAchados([]); return; }
    const t = setTimeout(() => api.busca(q, tipo, ufAtiva, regimeAtivo, undefined, baseAtiva).then(setAchados).catch(() => setAchados([])), 200);
    return () => clearTimeout(t);
  }, [q, tipo, ufAtiva, regimeAtivo, baseAtiva, refs.length]);

  useEffect(() => {
    setItens([]); setSicro(null);
    if (!aberta) return;
    if (aberta.base === "SICRO") api.sicro(aberta.codigo, aberta.uf, aberta.regime, aberta.mes).then(setSicro);
    else api.composicao(aberta.codigo, aberta.uf, aberta.regime, aberta.mes).then(setItens);
  }, [aberta]);
  useEffect(() => {
    if (!aberta) return;
    const ouvir = (e: KeyboardEvent) => { if (e.key === "Escape") setAberta(null); };
    window.addEventListener("keydown", ouvir);
    return () => window.removeEventListener("keydown", ouvir);
  }, [aberta]);

  async function executar(rotulo: string, acao: () => Promise<ResultadoImportacao>) {
    setOcupado(rotulo); setAviso(null);
    try {
      const r = await acao();
      const n = r.conferencias[0]?.conferidas ?? 0;
      setAviso({ tipo: "ok", texto: r.base === "SICRO"
        ? `SICRO ${mesBR(r.mes)} · ${r.ufs.join(", ")} importado. ${n.toLocaleString("pt-BR")} composições recalculadas pela regra do DNIT, todas iguais ao valor publicado. Com desoneração: custos calculados pelo programa (o DNIT só publica as composições sem desoneração).`
        : `SINAPI ${mesBR(r.mes)} · ${r.ufs.join(", ")} importado. ${n.toLocaleString("pt-BR")} composições recalculadas por regime, todas iguais ao valor publicado.` });
      setBase(r.base);
      await carregar();
    } catch (e) {
      setAviso({ tipo: "erro", texto: (e as Error).message });
    } finally { setOcupado(null); }
  }

  async function importarPlanilha(f: File) {
    setOcupado("planilha"); setAviso(null);
    try {
      const r = await api.importarPlanilha(f);
      setAviso({ tipo: "ok", texto: `${r.base} ${mesBR(r.mes)} · ${r.ufs.join(", ")} importado da planilha: ${r.insumos.toLocaleString("pt-BR")} insumos e `
        + `${r.composicoes.toLocaleString("pt-BR")} composições. ${r.conferidas ? `${r.conferidas.toLocaleString("pt-BR")} com o custo publicado conferido.` : "Custos calculados pelo programa (coeficiente × preço)."}`
        + `${r.sem_preco ? ` ▲ ${r.sem_preco} composições sem preço (insumo sem preço na planilha).` : ""}` });
      setBase(r.base);
      await carregar();
    } catch (e) { setAviso({ tipo: "erro", texto: (e as Error).message }); } finally { setOcupado(null); }
  }

  async function verificar() {
    setOcupado("verificar"); setAviso(null);
    try { setVerif(await api.verificar()); } catch (e) { setAviso({ tipo: "erro", texto: (e as Error).message }); }
    finally { setOcupado(null); }
  }

  return (
    <div className="pagina">
      <header className="pagina-topo quebra">
        <div>
          <h1>Bases de preços</h1>
          <p className="sub">SINAPI (edificações) e SICRO (infraestrutura e pavimentação), importados e conferidos composição por composição. Outras bases (ORSE, SEINFRA, SETOP…) entram pela planilha no modelo HN (<a href={api.modeloPlanilha} download title="Planilha modelo com as abas Base, Insumos, Composições e Itens">baixar o modelo</a>).</p>
        </div>
        <div className="acoes acoes-topo">
          <button className="btn" onClick={verificar} disabled={!!ocupado}>
            <RefreshCw size={16} className={ocupado === "verificar" ? "gira" : ""} /> Verificar publicações
          </button>
          <button className="btn primario" onClick={() => arquivo.current?.click()} disabled={!!ocupado}
            title="Pacote do SINAPI (.zip da Caixa) ou do SICRO (.7z do DNIT, um por estado): o programa reconhece qual é">
            <Upload size={16} /> Importar pacote
          </button>
          <input ref={arquivo} type="file" accept=".zip,.7z" hidden onChange={(e) => {
            const f = e.target.files?.[0]; e.target.value = "";
            if (f) executar("importar", () => api.importar(f, "PI"));
          }} />
          <button className="btn" onClick={() => planilha.current?.click()} disabled={!!ocupado}
            title="ORSE, SEINFRA, SETOP, SBC, TCPO ou outra base, copiada para a planilha no modelo HN">
            <FileSpreadsheet size={16} /> Outra base
          </button>
          <input ref={planilha} type="file" accept=".xlsx" hidden onChange={(e) => {
            const f = e.target.files?.[0]; e.target.value = "";
            if (f) importarPlanilha(f);
          }} />
        </div>
      </header>

      {ocupado && ocupado !== "verificar" && ocupado !== "planilha" && (
        <div className="faixa info"><RefreshCw size={16} className="gira" /> Lendo o pacote e recalculando todas as composições… (cerca de 20 s)</div>
      )}
      {aviso && <div className={`faixa ${aviso.tipo}`}>{aviso.texto}<button className="fechar" onClick={() => setAviso(null)}><X size={14} /></button></div>}

      {verif && (
        <section className="cartao">
          <div className="cartao-titulo"><Download size={16} /> Publicações depois da última importada</div>
          {verif.length === 0 ? <p className="mudo">Tudo em dia.</p> : (
            <ul className="lista-verif">
              {verif.map((v) => (
                <li key={`${v.base}${v.uf}${v.mes}`}>
                  <span className="mono">{v.base}{v.uf && ` ${v.uf}`} {mesBR(v.mes)}</span>
                  {v.situacao === "disponivel" && <><span className="estado ok">publicado</span>
                    <button className="btn pequeno primario" disabled={!!ocupado} onClick={() => executar("baixar", () => api.baixar(v.mes, v.base, v.uf))}>Baixar e importar</button></>}
                  {v.situacao === "nao_publicado" && <span className="estado neutro">ainda não publicado</span>}
                  {v.situacao === "erro" && <><span className="estado atencao">sem acesso ao site</span><span className="mudo pequeno">
                    {v.base === "SICRO" ? "Baixe o .7z do estado em gov.br/dnit (Custos e pagamentos › SICRO) e use “Importar pacote”." : "Baixe o ZIP em caixa.gov.br/sinapi e use “Importar pacote”."}</span></>}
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
              <p>Nenhuma base ainda. Clique em <b>Importar pacote</b> e escolha o arquivo do SINAPI (site da Caixa) ou do SICRO (site do DNIT).</p>
            </div>
          ) : meses.map(({ base: b, mes, ufs }) => (
            <div className="ref-mes" key={`${b}${mes}`}>
              <div className="ref-mes-cab"><span className="mono forte">{b} {mesBR(mes)}</span>
                <span className="mudo pequeno">{b === "SICRO" ? "DNIT · infraestrutura e pavimentação" : "Caixa · edificações"}</span></div>
              <div className="chips">
                {[...ufs].sort().map((u) => <span className="chip" key={u}>{u}</span>)}
                {b === "SINAPI" && <OutraUF disabled={!!ocupado} jaTem={ufs} onEscolher={(u) => executar("uf", () => api.importarUF(mes, u))} />}
              </div>
              <p className="mudo pequeno">{b === "SICRO"
                ? "Sem desoneração: composições recalculadas e iguais ao publicado. Com desoneração: custos calculados pelo programa com os preços desonerados (o DNIT não publica essas composições). Outro estado: importe o pacote dele. "
                : "Desonerado, não desonerado e sem encargos. Composições recalculadas e iguais ao publicado: "}
                {[...ufs].sort().map((u) => `${u} ${refs.find((r) => r.base === b && r.mes === mes && r.uf === u && !r.calculado)?.conferidas.toLocaleString("pt-BR")}`).join(" · ")}</p>
            </div>
          ))}
        </section>

        <section className="cartao busca">
          <div className="barra-busca">
            <Search size={18} />
            <input autoFocus placeholder={!ultimoMes ? "Importe uma base para buscar" : baseAtiva === "SICRO" ? "Buscar por código ou palavras (ex.: concreto asfáltico faixa c)" : "Buscar por código ou palavras (ex.: alvenaria 9x19x19)"}
              value={q} onChange={(e) => setQ(e.target.value)} disabled={!ultimoMes} />
          </div>
          <div className="filtros">
            {basesImportadas.length > 1 && (
              <div className="segmentado" title="Base em que a busca é feita">
                {basesImportadas.map((b) => <button key={b} className={baseAtiva === b ? "ativo" : ""} onClick={() => { setBase(b); setAberta(null); }}>{b}</button>)}
              </div>
            )}
            <div className="segmentado">
              <button className={tipo === "composicao" ? "ativo" : ""} onClick={() => setTipo("composicao")}>Composições</button>
              <button className={tipo === "insumo" ? "ativo" : ""} onClick={() => setTipo("insumo")}>Insumos</button>
            </div>
            <select value={ufAtiva} onChange={(e) => setUf(e.target.value)}>
              {(ufsDisponiveis.length ? ufsDisponiveis : ["PI"]).map((u) => <option key={u}>{u}</option>)}
            </select>
            <select value={regimeAtivo} onChange={(e) => setRegime(e.target.value)}>
              {Object.entries(REGIMES).filter(([k]) => !regimesDaBase.length || regimesDaBase.includes(k)).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            {ultimoMes && <span className="mudo pequeno">{baseAtiva} · ref. {mesBR(ultimoMes)}</span>}
          </div>
          <div className="tabela-rolagem">
            <table className="tabela">
              <thead><tr><th>Código</th><th>Descrição</th><th>Un.</th><th className="num">{tipo === "insumo" ? "Preço" : "Custo"} (R$)</th></tr></thead>
              <tbody>
                {achados.map((a) => (
                  <tr key={a.codigo} className={aberta?.codigo === a.codigo ? "sel" : ""} onClick={() => tipo === "composicao" && setAberta(a)}>
                    <td className="mono">{cod(a.base, a.codigo)}</td>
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
              <div className="mono mudo">{aberta.base} {cod(aberta.base, aberta.codigo)} · {aberta.uf} · {REGIMES[aberta.regime]} · {mesBR(aberta.mes)}</div>
              <h2>{aberta.descricao}</h2>
              <div className="total mono">R$ {brl(aberta.valor)} / {aberta.unidade}</div>
            </div>
            <button className="fechar" onClick={() => setAberta(null)}><X size={18} /></button>
          </div>
          {aberta.base === "SICRO" ? (sicro && <ComposicaoSicro c={sicro} />) : <>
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
          </>}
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
