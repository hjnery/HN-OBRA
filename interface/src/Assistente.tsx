import { useEffect, useRef, useState } from "react";
import { ArrowRight, Download, FileJson, FileSpreadsheet, Sparkles, Upload, X } from "lucide-react";
import { brl, diaBR, FONTES, mesBR, obrasApi, qtd, sistemaApi, type LinhaPacote, type Obra, type PreviaPacote, type SituacaoPacote } from "./api";
import Estado from "./Estado";

export const SITUACAO: Record<SituacaoPacote, { rotulo: string; estado: "ok" | "atencao" | "erro" | "neutro" }> = {
  entra: { rotulo: "entra", estado: "ok" }, muda: { rotulo: "muda", estado: "atencao" }, ja_existe: { rotulo: "já existe", estado: "neutro" },
  manual: { rotulo: "escolher", estado: "atencao" }, erro: { rotulo: "erro", estado: "erro" } };
const TIPO: Record<string, string> = { itens_orcamento: "Itens de orçamento", precos_mercado: "Preços de mercado", modelo_sequencia: "Modelo de sequência" };

/** Troca de arquivos com o assistente: importa o pacote (*.hnobra.json) com prévia e exporta o contexto da obra. */
export default function Assistente({ irPara }: { irPara: (destino: string) => void }) {
  const [obras, setObras] = useState<Obra[]>([]);
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [obraId, setObraId] = useState("");
  const [orcamento, setOrcamento] = useState("venda");
  const [escolhas, setEscolhas] = useState<Record<string, string>>({});
  const [previa, setPrevia] = useState<PreviaPacote | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [sobre, setSobre] = useState(false);
  const [contexto, setContexto] = useState("");
  const entrada = useRef<HTMLInputElement>(null);
  useEffect(() => { obrasApi.listar().then((o) => { setObras(o); setContexto(o[0]?.id ?? ""); }).catch(() => setObras([])); }, []);

  async function enviar(arq: File, opcoes: { obra_id?: string; orcamento?: string; escolhas?: Record<string, string>; aplicar?: boolean }) {
    setOcupado(true);
    try { setPrevia(await sistemaApi.pacote(arq, opcoes)); setErro(null); }
    catch (e) {
      const msg = (e as Error).message;
      // pacote de itens sem obra: mostra a escolha da obra em vez de erro
      if (msg.includes("escolha a obra")) {
        setPrevia(null); setErro(null);
        if (obras.length === 1 && !opcoes.obra_id) { setObraId(obras[0].id); return enviar(arq, { ...opcoes, obra_id: obras[0].id }); }
        setPrecisaObra(true);
      } else { setErro(msg); setPrevia(null); }
    } finally { setOcupado(false); }
  }
  const [precisaObra, setPrecisaObra] = useState(false);
  const abrir = (arq: File) => { setArquivo(arq); setEscolhas({}); setPrevia(null); setPrecisaObra(false); enviar(arq, { obra_id: obraId, orcamento }); };
  const refazer = (mudanca: { obra_id?: string; orcamento?: string; escolhas?: Record<string, string> }) => {
    if (arquivo) enviar(arquivo, { obra_id: obraId, orcamento, escolhas, ...mudanca });
  };
  const limpar = () => { setArquivo(null); setPrevia(null); setErro(null); setPrecisaObra(false); setEscolhas({}); if (entrada.current) entrada.current.value = ""; };
  const r = previa?.resumo;
  const aGravar = r ? r.entra + r.muda : 0;
  const obraDaPrevia = previa?.obra;

  return (
    <div className="pagina assistente">
      <header className="pagina-topo"><div><h1>Assistente</h1>
        <p className="sub">O assistente (no Projeto “HN OBRA” do Claude) levanta quantitativos, pesquisa preços e monta sequências; o programa confere e grava. A troca é por arquivo.</p></div></header>

      <section className="cartao">
        <div className="cartao-titulo"><Upload size={16} /> Importar pacote do assistente</div>
        {!arquivo ? (
          <div className={`soltar ${sobre ? "sobre" : ""}`} onDragOver={(e) => { e.preventDefault(); setSobre(true); }} onDragLeave={() => setSobre(false)}
            onDrop={(e) => { e.preventDefault(); setSobre(false); const a = e.dataTransfer.files[0]; if (a) abrir(a); }} onClick={() => entrada.current?.click()} role="button">
            <FileJson size={28} />
            <b>Solte aqui o arquivo <span className="mono">.hnobra.json</span> ou clique para escolher</b>
            <span className="mudo">Nada é gravado antes de você ver a prévia e confirmar.</span>
            <input ref={entrada} type="file" accept=".json,application/json" hidden onChange={(e) => { const a = e.target.files?.[0]; if (a) abrir(a); }} />
          </div>
        ) : (
          <div className="pacote-arquivo"><FileJson size={16} /> <b className="mono">{arquivo.name}</b>
            {previa && <span className="chip">{TIPO[previa.tipo]}</span>}
            {previa?.gerado_em && <span className="mudo pequeno">gerado em {diaBR(previa.gerado_em.slice(0, 10))}</span>}
            <button className="btn pequeno direita" onClick={limpar}><X size={13} /> Trocar de arquivo</button></div>
        )}
        {ocupado && <p className="mudo">Conferindo o pacote…</p>}
        {erro && <div className="faixa erro coluna"><b>■ {erro.split(". ")[0]}.</b>
          <ul className="lista-simples">{erro.split(". ").slice(1).join(". ").split(" · ").filter(Boolean).map((m, i) => <li key={i}>{m}</li>)}</ul>
          <span>Corrija com o assistente e importe de novo.</span></div>}

        {(precisaObra || previa?.tipo === "itens_orcamento") && (
          <div className="form sup-nova pacote-destino">
            <label className="cresce">Obra que recebe os itens
              <select value={obraDaPrevia?.id ?? obraId} onChange={(e) => { setObraId(e.target.value); setPrecisaObra(false); refazer({ obra_id: e.target.value }); }}>
                <option value="">Escolha a obra…</option>
                {obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}</select></label>
            <label>Orçamento
              <select value={orcamento} onChange={(e) => { setOrcamento(e.target.value); refazer({ orcamento: e.target.value }); }}>
                <option value="venda">Venda</option><option value="meta">Meta</option></select></label>
            {previa?.orcamento && <span className="mudo pequeno">{previa.orcamento.base} {mesBR(previa.orcamento.mes)} · {previa.orcamento.uf}</span>}
          </div>)}
        {precisaObra && !ocupado && <p className="mudo">▲ Este pacote traz itens de orçamento: escolha a obra para ver a prévia. Nada é gravado ainda.</p>}

        {previa && r && (
          <>
            <div className="pacote-resumo">
              {(Object.keys(SITUACAO) as SituacaoPacote[]).filter((s) => r[s] > 0).map((s) => <span key={s}><Estado tipo={SITUACAO[s].estado}>{SITUACAO[s].rotulo}</Estado> <b className="mono">{r[s]}</b></span>)}
              {previa.novas_etapas && previa.novas_etapas.length > 0 && <span className="mudo">cria {previa.novas_etapas.length} etapa(s): {previa.novas_etapas.join(", ")}</span>}
            </div>
            {previa.aplicado
              ? <div className="faixa ok">● Importado: {aGravar} linha(s) gravada(s).{r.manual > 0 && ` ${r.manual} ficaram para escolha manual e não entraram.`}
                {obraDaPrevia && <> <button className="link" onClick={() => irPara(`obra/${obraDaPrevia.id}/${orcamento === "meta" ? "meta" : "orcamento"}`)}>Abrir o orçamento <ArrowRight size={12} /></button></>}
                {previa.tipo === "precos_mercado" && <> <button className="link" onClick={() => irPara("mercado")}>Ver em Mercado <ArrowRight size={12} /></button></>}
                {previa.tipo === "modelo_sequencia" && <> <button className="link" onClick={() => irPara("config")}>Ver em Configurações <ArrowRight size={12} /></button></>}</div>
              : r.manual > 0 && <div className="faixa atencao">▲ {r.manual} item(ns) sem composição válida nesta data-base: digite o código da composição na linha (ou deixe em branco para não importar esse item).</div>}
            <div className="tabela-rolagem">
              <table className="tabela compacta pacote-previa">
                <thead>{previa.tipo === "itens_orcamento"
                  ? <tr><th>#</th><th>Situação</th><th>Etapa</th><th>Serviço (do assistente)</th><th className="num">Quantidade</th><th>Composição</th><th>Confiança</th></tr>
                  : previa.tipo === "precos_mercado"
                    ? <tr><th>#</th><th>Situação</th><th>Insumo</th><th className="num">Preço (R$)</th><th>Fonte</th><th>Data</th><th>Cidade</th></tr>
                    : <tr><th>#</th><th>Situação</th><th>Modelo</th><th>Atividades</th><th>Dependências</th></tr>}</thead>
                <tbody>{previa.linhas.map((l) => <LinhaPrevia key={l.n} l={l} tipo={previa.tipo} aplicado={previa.aplicado} escolha={escolhas[String(l.n)] ?? ""}
                  escolher={(codigo) => setEscolhas({ ...escolhas, [String(l.n)]: codigo })} conferir={() => refazer({})} />)}</tbody>
              </table>
            </div>
            {!previa.aplicado && (
              <div className="acoes">
                <button className="btn primario" disabled={ocupado || aGravar === 0} onMouseDown={(e) => e.preventDefault()} onClick={() => arquivo && enviar(arquivo, { obra_id: obraDaPrevia?.id ?? obraId, orcamento, escolhas, aplicar: true })}>
                  {aGravar === 0 ? "Nada novo para importar" : `Importar ${aGravar} linha(s)`}</button>
                <button className="btn" onClick={limpar}>Cancelar</button>
                <span className="mudo pequeno">Linhas “já existe”, “escolher” e “erro” não são gravadas.</span>
              </div>)}
          </>)}
      </section>

      <section className="cartao">
        <div className="cartao-titulo"><Download size={16} /> Enviar a obra para o assistente revisar</div>
        <p className="mudo">Baixe o contexto da obra (orçamento de venda e meta, cronograma e plano de suprimentos resumidos) e anexe na conversa com o assistente.
          Ele revisa com olhar de orçamentista e planejador e devolve dicas ou um novo pacote.</p>
        {obras.length === 0 ? <p className="mudo">Nenhuma obra cadastrada ainda.</p> : (
          <div className="form sup-nova">
            <label className="cresce">Obra<select value={contexto} onChange={(e) => setContexto(e.target.value)}>{obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}</select></label>
            <a className="btn primario" href={sistemaApi.contexto(contexto)} download><FileJson size={14} /> Baixar contexto (.hnobra.json)</a>
            <a className="btn" href={sistemaApi.contexto(contexto, "xlsx")} download title="A mesma informação, para você ler"><FileSpreadsheet size={14} /> Cópia em Excel</a>
          </div>)}
      </section>

      <section className="cartao">
        <div className="cartao-titulo"><Sparkles size={16} /> O que pedir ao assistente</div>
        <ul className="lista-simples">
          <li><b>Itens de orçamento:</b> “levante os quantitativos deste projeto e gere o pacote de itens” — entra aqui com prévia; composição que não existe na data-base fica para você escolher.</li>
          <li><b>Preços de mercado:</b> “pesquise o preço destes insumos em Teresina e gere o pacote de preços” — os preços vêm com link e você escolhe na aba Mercado quais usar.</li>
          <li><b>Modelo de sequência:</b> “monte a sequência padrão de uma casa térrea e gere o pacote” — depois é só escolher o modelo ao gerar o cronograma.</li>
        </ul>
      </section>
    </div>
  );
}

export function LinhaPrevia({ l, tipo, aplicado, escolha, escolher, conferir }: { l: LinhaPacote; tipo: string; aplicado: boolean; escolha: string; escolher: (c: string) => void; conferir: () => void }) {
  const s = SITUACAO[l.situacao];
  const notas = (l.detalhe || l.notas.length > 0) && <div className={`pequeno ${l.situacao === "erro" || l.situacao === "manual" ? "texto-erro" : "mudo"}`}>{[l.detalhe, ...l.notas].filter(Boolean).join(" · ")}</div>;
  const situacao = <td><Estado tipo={s.estado}>{s.rotulo}</Estado></td>;
  if (tipo === "itens_orcamento") {
    return (
      <tr className={l.situacao === "ja_existe" ? "apagado" : ""}>
        <td className="mono mudo">{l.n}</td>{situacao}<td>{l.etapa}{l.local && <div className="mudo pequeno">{l.local}</div>}</td>
        <td><b>{l.descricao}</b>{l.memoria && <div className="pequeno">{l.memoria}</div>}{l.observacoes && <div className="mudo pequeno">{l.observacoes}</div>}{notas}</td>
        <td className="num mono">{qtd(l.quantidade)} {l.unidade}</td>
        <td>{l.composicao ? <><span className="mono">{l.codigo}</span> <span className="pequeno">{l.composicao.slice(0, 80)}{l.composicao.length > 80 ? "…" : ""}</span></>
          : !aplicado && <input className="celula-edit mono curta" placeholder="código" value={escolha} onChange={(e) => escolher(e.target.value)}
            onBlur={() => escolha && conferir()} onKeyDown={(e) => { if (e.key === "Enter") conferir(); }} />}</td>
        <td>{l.confianca === "alta" ? <Estado tipo="ok">alta</Estado> : l.confianca === "baixa" ? <Estado tipo="erro">baixa</Estado> : <Estado tipo="atencao">média</Estado>}</td>
      </tr>);
  }
  if (tipo === "precos_mercado") {
    return (
      <tr className={l.situacao === "ja_existe" ? "apagado" : ""}>
        <td className="mono mudo">{l.n}</td>{situacao}
        <td>{l.codigo && <span className="mono">{l.codigo} </span>}<b>{l.descricao}</b> <span className="mudo">({l.unidade})</span>{l.insumo_base && <div className="mudo pequeno">na base: {l.insumo_base}</div>}{notas}</td>
        <td className="num mono">{brl(l.preco ?? null)}</td>
        <td>{FONTES[l.fonte ?? ""] ?? l.fonte}{l.link ? <div className="pequeno"><a className="link" href={l.link} target="_blank" rel="noreferrer">{l.link.replace(/^https?:\/\//, "").slice(0, 40)}</a></div> : l.fornecedor && <div className="mudo pequeno">{l.fornecedor}</div>}</td>
        <td className="mono">{diaBR(l.data)}</td><td>{l.cidade}</td>
      </tr>);
  }
  return (
    <tr><td className="mono mudo">{l.n}</td>{situacao}<td><b>{l.descricao}</b>{notas}</td>
      <td className="pequeno">{l.atividades?.join(" · ")}</td><td className="pequeno">{l.dependencias?.map((d, i) => <div key={i}>{d}</div>)}</td></tr>);
}
