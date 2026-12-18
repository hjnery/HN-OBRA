import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRightLeft, ChevronDown, ChevronRight, Gauge, Plus, Scale, Search, Trash2, Undo2, Wallet, X } from "lucide-react";
import { baseHnApi, brl, cod, diaBR, FONTES, mercadoApi, mesBR, obrasApi, pct, projetoApi, qtd, type ComparativoMercado, type InsumoMercado, type Obra, type Orcamento,
  type PedidoTroca, type PrecoMercado, type PreviaProdutividade, type ResultadoTroca } from "../api";
import Estado from "../Estado";
import FormPreco, { type InsumoFixo } from "../FormPreco";
import { useEsc } from "./Orcamento";

type Filtro = "todos" | "A" | "com" | "hn" | "uso";
const sinal = (v: string | null) => (v == null ? "—" : `${Number(v) > 0 ? "+" : ""}${pct(v)}`);

/** Aba de mercado: preço oficial × preço praticado, insumo a insumo, e a troca em lote com prévia do impacto. */
export default function Mercado({ obra, venda, meta, setVenda, setMeta }: {
  obra: Obra; venda: Orcamento; meta: Orcamento | null; setVenda: (o: Orcamento) => void; setMeta: (o: Orcamento) => void;
}) {
  const [qual, setQual] = useState<"venda" | "meta">(meta ? "meta" : "venda");
  const orc = qual === "meta" && meta ? meta : venda;
  const [dados, setDados] = useState<ComparativoMercado | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [filtro, setFiltro] = useState<Filtro>("todos");
  const [termo, setTermo] = useState("");
  const [visao, setVisao] = useState<"insumos" | "servicos">("insumos");
  const [aberto, setAberto] = useState<number | null>(null);
  const [fontes, setFontes] = useState<PrecoMercado[]>([]);
  const [form, setForm] = useState<InsumoFixo | null>(null);
  const [previa, setPrevia] = useState<{ pedido: PedidoTroca[]; r: ResultadoTroca; titulo: string } | null>(null);
  const [motivo, setMotivo] = useState("");
  const [cotacao, setCotacao] = useState<string | null>(null);
  const [prod, setProd] = useState<PreviaProdutividade | null>(null);

  async function pedirCotacao() {
    try {
      await projetoApi.pedirAoClaude(obra.id, "cotar");
      setCotacao("Pedido feito. Numa sessão do Claude ligada a este computador, escreva “atende o HN OBRA”: ele pesquisa na internet os materiais das faixas A e B e os preços aparecem aqui como pesquisa web.");
    } catch (e) { setErro((e as Error).message); }
  }
  function adotarHN(i: InsumoMercado) {
    const n = i.referencias.length;
    simular([{ insumo: i.codigo as number, fonte: "hn", preco: i.mediana!, referencias: i.referencias,
      motivo: `Mediana de ${n} preço${n > 1 ? "s" : ""} de mercado (${i.indicativa ? "pesquisa na internet" : "notas e cotações"}), conferida pelo engenheiro` }],
      `Adotar ${brl(i.mediana!)} como preço HN de ${cod(orc.base, i.codigo)}`);
  }

  const carregar = useCallback(() => obrasApi.mercado(orc.id).then((d) => { setDados(d); setErro(null); }).catch((e) => setErro(e.message)), [orc.id]);
  useEffect(() => { setDados(null); setSel(new Set()); carregar(); }, [carregar, orc.totais.custo_total]);
  useEffect(() => { if (aberto != null) mercadoApi.precos({ insumo: aberto, base: orc.base }).then(setFontes); else setFontes([]); }, [aberto, dados]);

  const licitacaoVenda = obra.modo === "licitacao" && orc.tipo === "venda";
  const linhas = useMemo(() => {
    const palavras = termo.toLowerCase().split(/\s+/).filter(Boolean);
    return (dados?.insumos ?? []).filter((i) =>
      (filtro === "todos" || (filtro === "A" && i.faixa === "A") || (filtro === "com" && i.mediana != null) || (filtro === "hn" && i.hn != null) || (filtro === "uso" && i.trocado))
      && palavras.every((p) => `${cod(orc.base, i.codigo)} ${i.descricao}`.toLowerCase().includes(p)));
  }, [dados, filtro, termo]);
  const usaveis = linhas.filter((i) => (i.pode_usar || i.pode_usar_hn) && typeof i.codigo === "number");
  const selMercado = [...sel].filter((c) => dados?.insumos.find((i) => i.codigo === c)?.pode_usar);
  const comHN = (dados?.insumos ?? []).filter((i) => i.pode_usar_hn && typeof i.codigo === "number");
  const selHN = sel.size ? [...sel].filter((c) => comHN.some((i) => i.codigo === c)) : comHN.map((i) => i.codigo as number);
  async function guardarNaBaseHN(i: InsumoMercado) {
    try { await baseHnApi.deMercado(i.codigo as number, orc.uf); carregar(); } catch (e) { setErro((e as Error).message); }
  }
  const emUso = (dados?.insumos ?? []).filter((i) => i.trocado).length;

  async function simular(pedido: PedidoTroca[], titulo: string) {
    try { setPrevia({ pedido, titulo, r: await obrasApi.trocar(orc.id, pedido, false) }); setMotivo(""); setErro(null); }
    catch (e) { setErro((e as Error).message); }
  }
  async function aplicar() {
    if (!previa) return;
    try {
      const r = await obrasApi.trocar(orc.id, previa.pedido, true, motivo);
      if (r.orcamento) (orc.tipo === "meta" ? setMeta : setVenda)(r.orcamento);
      setPrevia(null); setSel(new Set()); carregar();
    } catch (e) { setErro((e as Error).message); setPrevia(null); }
  }
  async function simularProdutividade() {
    try { setProd(await baseHnApi.aplicarProdutividade(orc.id, false)); setPrevia(null); setErro(null); } catch (e) { setErro((e as Error).message); }
  }
  async function aplicarProdutividade() {
    try {
      const r = await baseHnApi.aplicarProdutividade(orc.id, true);
      if (r.orcamento) (orc.tipo === "meta" ? setMeta : setVenda)(r.orcamento);
      setProd(null); carregar();
    } catch (e) { setErro((e as Error).message); setProd(null); }
  }
  const alternar = (c: number) => { const n = new Set(sel); n.has(c) ? n.delete(c) : n.add(c); setSel(n); };
  const t = dados?.totais;

  return (
    <div className="pagina-aba mercado">
      <div className="barra-mercado">
        {meta && (
          <div className="seletor-orc sem-margem"><span className="mudo">Comparar e aplicar em:</span>
            <span className="segmentado normal">
              <button className={orc === venda ? "ativo" : ""} onClick={() => setQual("venda")}>Venda</button>
              <button className={orc === meta ? "ativo" : ""} onClick={() => setQual("meta")}>Meta</button>
            </span>
          </div>
        )}
        <span className="mudo pequeno">Preço oficial: {orc.base} {mesBR(orc.mes)} · {orc.uf}. Mercado: mediana das notas fiscais e cotações registradas.</span>
        <button className="btn pequeno" onClick={pedirCotacao} title="O Claude do app pesquisa na internet os materiais que mais pesam (faixas A e B) e devolve preço, loja, link e data">
          <Search size={13} /> Pedir cotação ao Claude</button>
      </div>
      {cotacao && <div className="faixa info">{cotacao}<button className="fechar" onClick={() => setCotacao(null)}><X size={14} /></button></div>}
      {licitacaoVenda && (
        <div className="faixa info"><Scale size={15} /> <b>Modo licitação.</b> No orçamento de venda o preço de referência é o da base oficial (art. 23, § 2º, da Lei 14.133/2021):
          aqui o mercado é só informativo. {meta ? "Para usar preço de mercado, escolha o orçamento Meta acima." : "Crie o orçamento meta para usar os preços de mercado no custo da HN."}</div>
      )}
      {erro && <div className="faixa erro">{erro}<button className="fechar" onClick={() => setErro(null)}><X size={14} /></button></div>}
      {!dados ? <p className="mudo">Calculando o comparativo…</p> : (
        <>
          <div className="indicadores">
            <div><span>Custo a preço oficial</span><b className="mono">{brl(t!.oficial)}</b></div>
            <div><span>Custo a preço de mercado</span><b className="mono">{brl(t!.mercado)}</b><small className="mudo">se todo insumo com fonte forte fosse trocado</small></div>
            <div><span>Diferença</span><b className={`mono ${Number(t!.diferenca) < 0 ? "positivo" : Number(t!.diferenca) > 0 ? "negativo" : ""}`}>{brl(t!.diferenca)}</b><small className="mudo">{sinal(t!.dif_pct)}</small></div>
            <div><span>Custo pela Base HN</span><b className="mono">{brl(t!.base_hn)}</b>
              <small className="mudo">{t!.insumos_com_hn ? `${t!.insumos_com_hn} insumos com preço HN · ${pct(t!.cobertura_hn_pct)} do custo` : "nenhum insumo com preço na Base HN"}</small></div>
            <div><span>Cobertura</span><b className="mono">{t!.insumos_com_mercado} de {t!.insumos}</b><small className="mudo">insumos com mercado · {pct(t!.cobertura_pct)} do custo</small></div>
            <div><span>Custo por m²</span>
              {dados.cub ? <><b className="mono">{brl(dados.cub.custo_m2)}</b><small className="mudo">{dados.cub.valor ? `CUB ${dados.cub.projeto} ${mesBR(dados.cub.mes!)}: ${brl(dados.cub.valor)} (${sinal(dados.cub.dif_pct)})` : obra.tipologia === "pavimentacao" ? "por m² pavimentado (área em Dados da obra)" : "cadastre o CUB em Mercado › CUB"}</small></>
                : <><b className="mono">—</b><small className="mudo">informe a área em Dados da obra</small></>}</div>
          </div>

          <div className="barra-ferramentas solta">
            <span className="segmentado normal">
              <button className={visao === "insumos" ? "ativo" : ""} onClick={() => setVisao("insumos")}>Insumos</button>
              <button className={visao === "servicos" ? "ativo" : ""} onClick={() => setVisao("servicos")}>Serviços</button>
            </span>
            {visao === "insumos" && (
              <>
                <div className="barra-busca curta"><Search size={15} /><input placeholder="Filtrar insumo" value={termo} onChange={(e) => setTermo(e.target.value)} /></div>
                <span className="segmentado normal">
                  <button className={filtro === "todos" ? "ativo" : ""} onClick={() => setFiltro("todos")}>Todos</button>
                  <button className={filtro === "A" ? "ativo" : ""} onClick={() => setFiltro("A")} title="Só a faixa A da curva ABC: onde a pesquisa de preço rende mais">Faixa A</button>
                  <button className={filtro === "com" ? "ativo" : ""} onClick={() => setFiltro("com")}>Com mercado</button>
                  <button className={filtro === "hn" ? "ativo" : ""} onClick={() => setFiltro("hn")} title="Insumos com preço aprovado na Base HN">Com Base HN</button>
                  <button className={filtro === "uso" ? "ativo" : ""} onClick={() => setFiltro("uso")}>Em uso ({emUso})</button>
                </span>
                <span className="direita">
                  <button className="btn pequeno primario" disabled={selHN.length === 0}
                    onClick={() => simular(selHN.map((insumo) => ({ insumo, fonte: "base_hn" })), `Usar a Base HN em ${selHN.length} insumo${selHN.length > 1 ? "s" : ""}`)}
                    title={sel.size ? "Usa o preço da Base HN nos selecionados que têm preço HN; mostra a prévia antes" : "Usa o preço da Base HN em todos os insumos que têm preço HN; mostra a prévia antes"}>
                    <Wallet size={14} /> {sel.size ? "Usar Base HN nos selecionados" : "Usar a Base HN em tudo"}{selHN.length > 0 && ` (${selHN.length})`}</button>
                  <button className="btn pequeno" disabled={licitacaoVenda} onClick={simularProdutividade}
                    title={licitacaoVenda ? "Licitação: a venda usa a composição oficial; aplique no orçamento meta" : "Usa a produtividade da equipe HN (Base HN › Produtividade) nos serviços; mostra a prévia antes"}>
                    <Gauge size={14} /> Produtividade HN</button>
                  <button className="btn pequeno" disabled={selMercado.length === 0}
                    onClick={() => simular(selMercado.map((insumo) => ({ insumo, fonte: "mercado" })), `Usar preço de mercado em ${selMercado.length} insumo${selMercado.length > 1 ? "s" : ""}`)}
                    title={licitacaoVenda ? "Bloqueado no orçamento de venda em licitação" : "Mostra a prévia do impacto antes de aplicar"}>
                    <ArrowRightLeft size={14} /> Usar mercado nos selecionados{selMercado.length > 0 && ` (${selMercado.length})`}</button>
                </span>
              </>
            )}
          </div>

          {visao === "insumos" ? (
            <div className="rolagem-x"><table className="tabela compacta tabela-mercado">
              <thead><tr>
                <th className="c-check"><input type="checkbox" title="Selecionar todos os que podem usar o preço de mercado" disabled={usaveis.length === 0}
                  checked={usaveis.length > 0 && usaveis.every((i) => sel.has(i.codigo as number))}
                  onChange={(e) => setSel(e.target.checked ? new Set(usaveis.map((i) => i.codigo as number)) : new Set())} /></th>
                <th>ABC</th><th>Código</th><th>Insumo</th><th>Un.</th><th className="num">Quantidade</th><th className="num">Oficial</th><th className="num" title="Preço aprovado na Base HN para o estado da obra">Base HN</th><th className="num">Mercado</th>
                <th className="num">Diferença</th><th title="Quantidade de fontes e data da mais recente">Fontes</th><th>Situação</th><th />
              </tr></thead>
              <tbody>
                {linhas.map((i) => <LinhaInsumo key={`${i.codigo}-${i.descricao}`} i={i} base={orc.base} sel={sel} alternar={alternar} aberto={aberto === i.codigo} fontes={fontes}
                  abrir={() => setAberto(aberto === i.codigo ? null : (i.codigo as number))}
                  novoPreco={() => setForm({ codigo: i.codigo as number, descricao: i.descricao, unidade: i.unidade, oficial: i.preco_oficial })}
                  voltar={() => simular([{ insumo: i.codigo as number, fonte: "remover" }], `Voltar ${cod(orc.base, i.codigo)} ao preço oficial`)}
                  excluirFonte={(id) => mercadoApi.excluirPreco(id).then(carregar)}
                  adotar={licitacaoVenda && i.preco_oficial != null ? undefined : () => adotarHN(i)}
                  guardar={() => guardarNaBaseHN(i)} />)}
                {linhas.length === 0 && <tr><td colSpan={13} className="mudo centro">{dados.insumos.length === 0 ? "O orçamento ainda não tem itens." : "Nenhum insumo neste filtro."}</td></tr>}
              </tbody>
            </table></div>
          ) : (
            <table className="tabela compacta">
              <thead><tr><th>Item</th><th>Código</th><th>Serviço</th><th>Un.</th><th className="num">Custo oficial</th><th className="num">A mercado</th><th className="num">Diferença</th>
                <th className="num">Total oficial</th><th className="num">Total a mercado</th></tr></thead>
              <tbody>
                {dados.itens.map((i) => (
                  <tr key={i.id}><td className="mono">{i.numero}</td><td className="mono">{cod(orc.base, i.codigo)}</td><td>{i.descricao}</td><td className="mono">{i.unidade}</td>
                    <td className="num mono">{brl(i.custo_oficial)}</td><td className="num mono forte">{brl(i.custo_mercado)}</td>
                    <td className="num sem-quebra">{i.estado ? <Estado tipo={i.estado}>{sinal(i.dif_pct)}</Estado> : <span className="mudo">—</span>}</td>
                    <td className="num mono">{brl(i.total_oficial)}</td><td className="num mono">{brl(i.total_mercado)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="mudo pequeno legenda">
            <Estado tipo="ok">até ±{qtdInt(dados.limite_ok)}%</Estado> <Estado tipo="atencao">até ±{qtdInt(dados.limite_atencao)}%</Estado> <Estado tipo="erro">acima</Estado>
            {" "}· preço com mais de {dados.meses} meses aparece como desatualizado · com nota fiscal ou cotação, a pesquisa na internet sai da mediana.
          </p>
        </>
      )}

      {form && (
        <aside className="painel-lateral">
          <div className="painel-cab"><div><h2>Registrar preço de mercado</h2><div className="mudo pequeno">Fica na base própria da HN e vale para todas as obras.</div></div>
            <button className="fechar" onClick={() => setForm(null)}><X size={18} /></button></div>
          <FormPreco insumo={form} base={orc.base} cidade={obra.municipio ?? undefined} salvo={carregar} cancelar={() => setForm(null)} />
          <FecharComEsc fechar={() => setForm(null)} />
        </aside>
      )}
      {prod && (
        <aside className="painel-lateral">
          <div className="painel-cab"><div><div className="mono mudo">Prévia · orçamento {orc.tipo === "meta" ? "meta" : "de venda"}</div><h2>Produtividade da equipe HN</h2></div>
            <button className="fechar" onClick={() => setProd(null)}><X size={18} /></button></div>
          {prod.itens.length === 0 ? <p className="mudo">Nenhum serviço deste orçamento tem produtividade aprovada na Base HN. Cadastre em Base HN › Produtividade.</p> : <>
            <div className="previa-totais">
              <div><span>Custo hoje</span><b className="mono">{brl(prod.totais.custo_antes)}</b></div>
              <div><span>Custo depois</span><b className="mono">{brl(prod.totais.custo_depois)}</b></div>
              <div><span>Mão de obra</span><b className="mono">{qtd(prod.totais.horas_antes)} → {qtd(prod.totais.horas_depois)} h</b></div>
            </div>
            <table className="tabela compacta">
              <thead><tr><th>Serviço</th><th className="num">HN</th><th className="num">Horas</th><th className="num">Total</th></tr></thead>
              <tbody>{prod.itens.map((i) => (
                <tr key={i.no_id}><td><span className="mono mudo">{cod(orc.base, i.codigo)}</span><div className="duas-linhas">{i.descricao}</div>
                  <div className="mudo pequeno">{i.origem} · {diaBR(i.data)}</div></td>
                  <td className="num mono">{i.produtividade.replace(".", ",")}%</td>
                  <td className="num mono sem-quebra">{qtd(i.horas_antes)} → <b>{qtd(i.horas_depois)}</b></td>
                  <td className="num mono sem-quebra">{brl(i.custo_antes)} → <b>{brl(i.custo_depois)}</b></td></tr>
              ))}</tbody>
            </table>
            <p className="mudo pequeno">Cada serviço passa a usar uma composição HN igual à oficial, com a mão de obra dividida pela produtividade da equipe. A duração no cronograma e o quadro da equipe mudam junto. Se a produtividade geral do calendário (Planejamento) estiver diferente de 100%, ela se soma a esta.</p>
            <div className="acoes"><button className="btn primario" onClick={aplicarProdutividade}>Aplicar no orçamento {orc.tipo === "meta" ? "meta" : "de venda"}</button><button className="btn" onClick={() => setProd(null)}>Cancelar</button></div>
          </>}
          <FecharComEsc fechar={() => setProd(null)} />
        </aside>
      )}
      {previa && (
        <aside className="painel-lateral">
          <div className="painel-cab"><div><div className="mono mudo">Prévia · orçamento {orc.tipo === "meta" ? "meta" : "de venda"}</div><h2>{previa.titulo}</h2></div>
            <button className="fechar" onClick={() => setPrevia(null)}><X size={18} /></button></div>
          <div className="previa-totais">
            <div><span>Custo hoje</span><b className="mono">{brl(previa.r.total_antes)}</b></div>
            <div><span>Custo depois</span><b className="mono">{brl(previa.r.total_depois)}</b></div>
            <div><span>Impacto</span><b className={`mono ${Number(previa.r.diferenca) <= 0 ? "positivo" : "negativo"}`}>{Number(previa.r.diferenca) > 0 ? "+" : ""}{brl(previa.r.diferenca)}</b></div>
          </div>
          {orc.tipo !== "meta" && <p className="mudo pequeno">Preço de venda: {brl(previa.r.preco_antes)} → <b>{brl(previa.r.preco_depois)}</b> (com BDI).</p>}
          <h3 className="secao">{previa.r.itens.length} {previa.r.itens.length === 1 ? "serviço afetado" : "serviços afetados"}</h3>
          <table className="tabela compacta">
            <thead><tr><th>Item</th><th className="num">Custo unit.</th><th className="num">Total</th></tr></thead>
            <tbody>{previa.r.itens.map((i) => (
              <tr key={i.id}><td><span className="mono mudo">{i.numero}</span><div className="duas-linhas">{i.descricao}</div></td>
                <td className="num mono sem-quebra">{brl(i.custo_antes)} → <b>{brl(i.custo_depois)}</b></td>
                <td className="num mono sem-quebra">{brl(i.total_antes)} → <b>{brl(i.total_depois)}</b></td></tr>
            ))}</tbody>
          </table>
          {previa.r.itens.length === 0 && <p className="mudo">Nenhum serviço muda de custo.</p>}
          <div className="form">
            <label>Motivo (vai para o histórico)<input autoFocus value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="Ex.: cotações de dezembro"
              onKeyDown={(e) => { if (e.key === "Enter") aplicar(); }} /></label>
            <p className="mudo pequeno">A fonte de cada preço (fornecedor, data, documento) fica gravada na troca. O orçamento fica com revisão pendente; revisões já emitidas não mudam.</p>
            <div className="acoes"><button className="btn primario" onClick={aplicar}>Aplicar no orçamento {orc.tipo === "meta" ? "meta" : "de venda"}</button><button className="btn" onClick={() => setPrevia(null)}>Cancelar</button></div>
          </div>
          <FecharComEsc fechar={() => setPrevia(null)} />
        </aside>
      )}
    </div>
  );
}

const qtdInt = (v: string) => Number(v).toLocaleString("pt-BR");
function FecharComEsc({ fechar }: { fechar: () => void }) { useEsc(fechar); return null; }

function LinhaInsumo({ i, base, sel, alternar, aberto, fontes, abrir, novoPreco, voltar, excluirFonte, adotar, guardar }: {
  i: InsumoMercado; base: string; sel: Set<number>; alternar: (c: number) => void; aberto: boolean; fontes: PrecoMercado[]; abrir: () => void;
  novoPreco: () => void; voltar: () => void; excluirFonte: (id: string) => void; adotar?: () => void; guardar: () => void;
}) {
  const daBase = typeof i.codigo === "number";
  return (
    <Fragment>
      <tr className={`${aberto ? "sel" : ""} ${i.trocado ? "em-uso" : ""}`}>
        <td className="c-check">{daBase && <input type="checkbox" disabled={!i.pode_usar && !i.pode_usar_hn} checked={sel.has(i.codigo as number)} onChange={() => alternar(i.codigo as number)}
          title={i.pode_usar || i.pode_usar_hn ? "Selecionar para usar o preço da Base HN ou de mercado" : i.motivo} />}</td>
        <td><span className={`faixa-abc f${i.faixa}`} title={`${pct(i.percentual)} do custo`}>{i.faixa}</span></td>
        <td className="mono">{cod(base, i.codigo)}</td>
        <td className="clicavel" onClick={daBase ? abrir : undefined} title={daBase ? "Ver as fontes de mercado" : undefined}>
          {daBase && (aberto ? <ChevronDown size={13} /> : <ChevronRight size={13} />)} {i.descricao}</td>
        <td className="mono">{i.unidade}</td><td className="num mono">{qtd(i.quantidade)}</td>
        <td className={`num mono ${i.trocado ? "riscado" : ""}`}>{brl(i.preco_oficial)}</td>
        <td className="num mono sem-quebra">{i.hn ? <span title={`${i.hn.rotulo_origem} de ${diaBR(i.hn.data)}${i.hn.vencido ? " (passou da validade)" : ""}`}>
          {brl(i.hn.preco)}{i.hn.vencido && <span className="estado atencao"> ▲</span>}</span> : <span className="mudo">—</span>}</td>
        <td className="num mono forte">{i.mediana ? brl(i.mediana) : <span className="mudo">—</span>}</td>
        <td className="num sem-quebra">{i.estado ? <Estado tipo={i.estado}>{sinal(i.dif_pct)}</Estado> : <span className="mudo">—</span>}</td>
        <td className="mono sem-quebra">{i.fontes ? <>{i.fontes} <span className="mudo">· {diaBR(i.mais_recente || "")}</span></> : ""}</td>
        <td className="sem-quebra">
          {i.trocado && <span className="chip uso" title={`Este orçamento usa ${brl(i.preco_orcamento)} no lugar do oficial`}>em uso: {brl(i.preco_orcamento)}</span>}
          {i.desatualizado && <span className="tag-texto" title="A fonte mais recente passou da validade definida em Configurações">desatualizado</span>}
          {i.indicativa && <span className="tag-texto" title="Preço vindo de pesquisa na internet: confira o link antes de usar">internet</span>}
          {i.mediana && !i.pode_usar && !i.indicativa && !i.trocado && <span className="tag-texto" title={i.motivo}>não utilizável</span>}
        </td>
        <td className="sem-quebra direita-acoes">
          {i.trocado && <button className="btn-icone" title="Voltar ao preço oficial (mostra a prévia)" onClick={voltar}><Undo2 size={14} /></button>}
          {daBase && <button className="btn pequeno" title="Registrar nota fiscal, cotação ou pesquisa web deste insumo" onClick={novoPreco}><Plus size={13} /> Preço</button>}
        </td>
      </tr>
      {aberto && (
        <tr className="detalhe-fontes"><td colSpan={13}>
          {fontes.length === 0 ? <span className="mudo">Nenhum preço de mercado registrado para este insumo. Use o + para registrar uma nota fiscal ou cotação.</span> : (
            <table className="tabela compacta"><tbody>
              {fontes.map((f) => (
                <tr key={f.id}><td><span className={`tag-texto ${f.fonte_tipo === "web" ? "" : "incluido"}`}>{FONTES[f.fonte_tipo]}</span></td><td className="mono forte">{brl(f.preco)}</td>
                  <td>{f.fornecedor || "—"}</td><td>{f.cidade}</td><td className="mono">{diaBR(f.data)}</td>
                  <td className="mudo">{f.link ? <a href={f.link} target="_blank" rel="noreferrer">{f.link.slice(0, 50)}</a> : f.documento}</td>
                  <td><button className="btn-icone" title="Excluir este preço da base de mercado" onClick={() => excluirFonte(f.id)}><Trash2 size={13} /></button></td></tr>
              ))}
            </tbody></table>
          )}
          {!i.pode_usar && i.mediana && <div className="mudo pequeno">Para usar como preço de mercado: {i.motivo}</div>}
          {i.mediana && adotar && (
            <div className="acoes"><button className="btn pequeno primario" onClick={adotar}
              title="Grava a mediana como preço HN do insumo, citando as fontes; mostra a prévia antes">
              Adotar {brl(i.mediana)} como preço HN</button>
              <button className="btn pequeno" onClick={guardar} title="Grava a mediana na Base HN (vale para as outras obras deste estado)"><Wallet size={13} /> Guardar na Base HN</button>
              <span className="mudo pequeno">Você decide: o preço da base continua guardado e dá para voltar a ele.</span></div>
          )}
        </td></tr>
      )}
    </Fragment>
  );
}
