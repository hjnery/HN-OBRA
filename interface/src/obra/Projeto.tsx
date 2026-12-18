import { useCallback, useEffect, useRef, useState } from "react";
import { Bot, Copy, FileText, HelpCircle, ListChecks, Mic, Trash2, Upload } from "lucide-react";
import { dataBR, OPCOES_CONTEXTO, projetoApi, type Anexo, type Contexto, type Leitura, type Obra, type PreviaPacote, type SituacaoChave, type SituacaoPacote } from "../api";
import { LinhaPrevia, SITUACAO } from "../Assistente";
import Estado from "../Estado";
import Arquivos, { Planilha } from "./Arquivos";

const ROTULOS: Record<string, string> = { servico: "Tipo de serviço", fornecimento: "Fornecimento", padrao: "Padrão de acabamento", contratante: "Contratante" };
const SITUACAO_LEITURA: Record<Leitura["situacao"], { rotulo: string; estado: "ok" | "atencao" | "erro" | "neutro" }> = {
  rodando: { rotulo: "rodando", estado: "atencao" }, aguardando: { rotulo: "aguardando o Claude", estado: "atencao" },
  com_claude: { rotulo: "com o Claude", estado: "atencao" }, concluida: { rotulo: "concluída", estado: "ok" }, erro: { rotulo: "erro", estado: "erro" },
  cancelada: { rotulo: "cancelada", estado: "neutro" }, interrompida: { rotulo: "interrompida", estado: "erro" } };
/** Microfone: põe o foco no campo do mesmo rótulo e abre o ditado do Windows (Windows + H), que transcreve a fala. */
function Ditado({ erro }: { erro: (m: string) => void }) {
  return (
    <button type="button" className="btn pequeno" title="Gravar: fale e o Windows escreve no campo (Windows + H)"
      onClick={(e) => {
        const campo = e.currentTarget.closest("label")?.querySelector<HTMLTextAreaElement | HTMLInputElement>("textarea, input");
        if (campo) { campo.focus(); campo.setSelectionRange(campo.value.length, campo.value.length); }
        projetoApi.ditado().catch((x) => erro((x as Error).message));
      }}><Mic size={13} /> Gravar</button>);
}

const mb = (b: number) => `${(b / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
const usd = (v: string) => `US$ ${Number(v).toFixed(2).replace(".", ",")}`;
const PEDIDO_APP = "claude-app";
const FRASE = "atende o HN OBRA";
const emAberto = (l: Leitura) => ["rodando", "aguardando", "com_claude"].includes(l.situacao);

/** Projetos em PDF, contexto contado pelo engenheiro, perguntas da IA e proposta de itens do orçamento. */
export default function Projeto({ obra, recarregar, irPara }: { obra: Obra; recarregar: () => void; irPara: (destino: string) => void }) {
  const [ctx, setCtx] = useState<Contexto | null>(null);
  const [f, setF] = useState<Record<string, string>>({});
  const [anexos, setAnexos] = useState<Anexo[]>([]);
  const [planilhaAberta, setPlanilhaAberta] = useState<string | null>(null);
  const [leituras, setLeituras] = useState<Leitura[]>([]);
  const [chave, setChave] = useState<SituacaoChave | null>(null);
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro" | "info"; texto: string } | null>(null);
  const [enviando, setEnviando] = useState(0);
  const [sobre, setSobre] = useState(false);
  const [respostas, setRespostas] = useState<Record<string, string>>({});
  const entrada = useRef<HTMLInputElement>(null);
  const falha = (e: Error) => setAviso({ tipo: "erro", texto: e.message });

  const mostrar = (c: Contexto) => {
    setCtx(c);
    setF(Object.fromEntries(["servico", "fornecimento", "padrao", "contratante", "prazo_desejado", "inicio_previsto", "descricao", "restricoes", "exclusoes"]
      .map((k) => [k, String((c as unknown as Record<string, string>)[k] ?? "")])));
    setRespostas(Object.fromEntries(c.perguntas.map((p) => [p.id, p.resposta])));
  };
  const carregarLeituras = useCallback(() => projetoApi.leituras(obra.id).then(setLeituras).catch(() => setLeituras([])), [obra.id]);
  useEffect(() => {
    projetoApi.contexto(obra.id).then(mostrar).catch(falha);
    projetoApi.anexos(obra.id).then(setAnexos).catch(falha);
    projetoApi.chave().then(setChave).catch(() => setChave(null));
    carregarLeituras();
  }, [obra.id, carregarLeituras]);

  // enquanto uma leitura roda, acompanha a cada 2 s; ao terminar, recarrega o contexto (a análise traz perguntas)
  const rodando = leituras.find(emAberto);
  useEffect(() => {
    if (!rodando) return;
    const t = window.setInterval(async () => {
      const l = await projetoApi.leituras(obra.id).catch(() => null);
      if (!l) return;
      setLeituras(l);
      if (!l.some(emAberto)) projetoApi.contexto(obra.id).then(mostrar).catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(t);
  }, [rodando?.id, obra.id]);

  async function anexar(arquivos: FileList | File[]) {
    const lista = Array.from(arquivos);
    setEnviando(lista.length);
    for (const a of lista) {
      try { const novo = await projetoApi.anexar(obra.id, a); setAnexos((x) => [...x, novo]); }
      catch (e) { falha(new Error(`${a.name}: ${(e as Error).message}`)); }
      setEnviando((n) => n - 1);
    }
    if (entrada.current) entrada.current.value = "";
  }
  async function excluir(a: Anexo) {
    if (!window.confirm(`Tirar “${a.nome}” dos projetos desta obra?`)) return;
    await projetoApi.excluirAnexo(a.id).catch(falha);
    setAnexos((x) => x.filter((y) => y.id !== a.id));
  }
  async function salvarContexto(e?: React.FormEvent) {
    e?.preventDefault();
    try { mostrar(await projetoApi.salvarContexto(obra.id, f)); setAviso({ tipo: "ok", texto: "Contexto salvo. Se mudou algo importante, peça a análise de novo." }); }
    catch (x) { falha(x as Error); }
  }
  async function salvarRespostas() {
    try { mostrar(await projetoApi.salvarContexto(obra.id, { respostas })); setAviso({ tipo: "ok", texto: "Respostas salvas." }); }
    catch (x) { falha(x as Error); }
  }
  async function ler(etapa: "analisar" | "orcar", pelaApi = false) {
    setAviso(null);
    try {
      // guarda o que estiver digitado antes de mandar para a IA
      mostrar(await projetoApi.salvarContexto(obra.id, { ...f, respostas }));
      const l = pelaApi ? await projetoApi.ler(obra.id, etapa) : await projetoApi.pedirAoClaude(obra.id, etapa);
      setLeituras((x) => [l, ...x]);
    } catch (x) { falha(x as Error); }
  }

  if (!ctx) return <div className="pagina-aba mudo">Abrindo o projeto…</div>;
  const campo = (k: string) => ({ value: f[k] ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value }) });
  const analise = leituras.find((l) => l.etapa === "analisar" && l.situacao === "concluida");
  const proposta = leituras.find((l) => l.etapa === "orcar" && l.situacao === "concluida");
  const ultima = leituras[0];
  const semChave = chave && !chave.configurada;
  const pendentes = ctx.perguntas.filter((p) => !p.resposta).length;
  // as duas etapas leem o contexto: o aviso compara com a leitura concluída mais recente
  const ultimaLida = leituras.find((l) => l.situacao === "concluida" && l.etapa !== "cotar");
  const contextoMudou = ultimaLida && ctx.alterado_em && ctx.alterado_em > ultimaLida.alterado_em;

  return (
    <div className="pagina-aba projeto-obra">
      {aviso && <div className={`faixa ${aviso.tipo}`}>{aviso.tipo === "erro" ? "■ " : aviso.tipo === "ok" ? "● " : ""}{aviso.texto}</div>}
      <div className="grade-2">
        <div className="pilha">
        <section className="cartao">
          <div className="cartao-titulo"><FileText size={16} /> Projetos da obra (PDF)</div>
          <div className={`soltar compacto ${sobre ? "sobre" : ""}`} role="button" onClick={() => entrada.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setSobre(true); }} onDragLeave={() => setSobre(false)}
            onDrop={(e) => { e.preventDefault(); setSobre(false); anexar(e.dataTransfer.files); }}>
            <Upload size={22} />
            <b>Solte aqui as pranchas em PDF ou clique para escolher</b>
            <span className="mudo pequeno">Arquitetura, estrutura, instalações, memorial… Um arquivo por disciplina ajuda a leitura. DWG: exporte para PDF.</span>
            <input ref={entrada} type="file" accept=".pdf,application/pdf" multiple hidden onChange={(e) => e.target.files && anexar(e.target.files)} />
          </div>
          {enviando > 0 && <p className="mudo">Enviando {enviando} arquivo(s)…</p>}
          {anexos.length > 0 && (
            <table className="tabela compacta">
              <thead><tr><th>Arquivo</th><th className="num">Páginas</th><th className="num">Tamanho</th><th>Anexado</th><th></th></tr></thead>
              <tbody>{anexos.map((a) => (
                <tr key={a.id}><td><a className="link" href={projetoApi.arquivo(a.id)} target="_blank" rel="noreferrer">{a.nome}</a></td>
                  <td className="num mono">{a.paginas}</td><td className="num mono">{mb(a.tamanho)}</td><td className="mudo">{dataBR(a.criado_em)}</td>
                  <td><button className="btn icone" title="Tirar da obra" onClick={() => excluir(a)}><Trash2 size={14} /></button></td></tr>))}</tbody>
            </table>)}
        </section>
        <Arquivos obra={obra} aviso={(tipo, texto) => setAviso({ tipo, texto })} aberto={planilhaAberta} setAberto={setPlanilhaAberta} />
        </div>

        <section className="cartao">
          <div className="cartao-titulo"><Mic size={16} /> Contexto da obra</div>
          <form className="form" onSubmit={salvarContexto}>
            <div className="form-linha">
              {(["servico", "fornecimento"] as const).map((k) => (
                <label key={k}>{ROTULOS[k]}<select {...campo(k)}><option value="">—</option>
                  {Object.entries(OPCOES_CONTEXTO[k]).map(([v, r]) => <option key={v} value={v}>{r}</option>)}</select></label>))}
            </div>
            <div className="form-linha quebra">
              {(["padrao", "contratante"] as const).map((k) => (
                <label key={k}>{ROTULOS[k]}<select {...campo(k)}><option value="">—</option>
                  {Object.entries(OPCOES_CONTEXTO[k]).map(([v, r]) => <option key={v} value={v}>{r}</option>)}</select></label>))}
              <label>Prazo desejado<input {...campo("prazo_desejado")} placeholder="ex.: 4 meses" /></label>
              <label>Início previsto<input {...campo("inicio_previsto")} placeholder="ex.: jan/2027" /></label>
            </div>
            <label><span className="rotulo-ditado">Descrição da obra (escreva ou grave falando) <Ditado erro={(texto) => setAviso({ tipo: "erro", texto })} /></span>
              <textarea rows={7} {...campo("descricao")} placeholder="Conte tudo o que muda o orçamento: o que é a obra, o que a HN faz e o que não faz, quem fornece o material, acesso, horário, o que já existe no local, exigências do cliente…" /></label>
            <div className="form-linha">
              <label>Restrições (acesso, horário, vizinhos…)<textarea rows={2} {...campo("restricoes")} /></label>
              <label>Fora do escopo<textarea rows={2} {...campo("exclusoes")} /></label>
            </div>
            <div className="acoes"><button className="btn primario">Salvar contexto</button>
              {ctx.alterado_em && <span className="mudo pequeno">salvo em {dataBR(ctx.alterado_em)}</span>}</div>
          </form>
        </section>
      </div>
      {planilhaAberta && <Planilha key={planilhaAberta} anexo={planilhaAberta} obra={obra} aviso={(tipo, texto) => setAviso({ tipo, texto })}
        levado={carregarLeituras} fechar={() => setPlanilhaAberta(null)} />}

      <section className="cartao">
        <div className="cartao-titulo"><Bot size={16} /> Leitura dos projetos pelo Claude</div>
        <p className="mudo pequeno">O pedido fica guardado aqui. Para o Claude atender, abra no app do Claude uma sessão do Claude Code ligada a este computador
          e escreva <b>“{FRASE}”</b>. Ele lê os projetos e o contexto e devolve o resultado para esta tela, sem custo à parte da sua assinatura.
          {semChave && " (Com uma chave da API em Configurações, dá também para ler direto pelo programa.)"}</p>
        <div className="passos-ia">
          <div>
            <b>1. Analisar os projetos</b>
            <p className="mudo pequeno">A IA lê as pranchas e o contexto, diz o que entendeu, o que falta e faz perguntas. Rode de novo depois de responder ou mudar o contexto.</p>
            <div className="acoes">
              <button className="btn primario" disabled={!!rodando || anexos.length === 0} onClick={() => ler("analisar")}>{analise ? "Pedir nova análise ao Claude" : "Pedir análise ao Claude"}</button>
              {chave?.configurada && <button className="btn" disabled={!!rodando || anexos.length === 0} onClick={() => ler("analisar", true)} title="Lê pelo programa, com a chave da API (cobrada por uso)">Ler pela API</button>}
            </div>
          </div>
          <div>
            <b>2. Gerar os itens do orçamento</b>
            <p className="mudo pequeno">Levanta quantitativos com memória de cálculo e procura as composições na data-base da obra. Os itens só entram depois da sua prévia.</p>
            <div className="acoes">
              <button className="btn primario" disabled={!!rodando || anexos.length === 0} onClick={() => ler("orcar")}>{proposta ? "Pedir novos itens ao Claude" : "Pedir itens ao Claude"}</button>
              {chave?.configurada && <button className="btn" disabled={!!rodando || anexos.length === 0} onClick={() => ler("orcar", true)} title="Lê pelo programa, com a chave da API (cobrada por uso)">Ler pela API</button>}
            </div>
            {pendentes > 0 && <div className="mudo pequeno">▲ {pendentes} pergunta(s) sem resposta: a IA vai adotar premissas.</div>}
          </div>
        </div>
        {anexos.length === 0 && <p className="mudo pequeno">Anexe pelo menos um PDF de projeto para liberar a leitura.</p>}
        {rodando && rodando.situacao === "aguardando" && (
          <div className="faixa atencao">▲ {rodando.etapa === "analisar" ? "Análise" : rodando.etapa === "cotar" ? "Cotação na internet" : "Itens"} pedidos ao Claude. No app do Claude, numa sessão ligada a este computador, escreva: <b className="sem-quebra">“{FRASE}”</b>
            <button className="btn pequeno" onClick={() => navigator.clipboard?.writeText(FRASE)} title="Copiar a frase"><Copy size={12} /> Copiar</button>
            <button className="btn pequeno direita" onClick={() => projetoApi.cancelar(rodando.id).then(carregarLeituras)}>Cancelar pedido</button></div>)}
        {rodando && rodando.situacao !== "aguardando" && (
          <div className="faixa info"><span className="girando" /> {rodando.situacao === "com_claude" ? "Com o Claude" : rodando.etapa === "analisar" ? "Analisando" : rodando.etapa === "cotar" ? "Cotando" : "Gerando itens"}: {rodando.progresso ?? "…"}
            {rodando.modelo !== PEDIDO_APP && <span className="mudo pequeno">({usd(rodando.custo_usd)} até agora)</span>}
            <button className="btn pequeno direita" onClick={() => projetoApi.cancelar(rodando.id).then(carregarLeituras)}>Cancelar</button></div>)}
        {ultima && !rodando && ultima.situacao !== "concluida" && (
          <div className={`faixa ${ultima.situacao === "erro" || ultima.situacao === "interrompida" ? "erro" : "info"}`}>
            {ultima.situacao === "erro" || ultima.situacao === "interrompida" ? "■ " : ""}Última leitura {SITUACAO_LEITURA[ultima.situacao].rotulo}{ultima.erro ? `: ${ultima.erro}` : "."}</div>)}
        {ultima?.resultado?.aviso && <p className="mudo pequeno">▲ {ultima.resultado.aviso}</p>}
        {leituras.length > 0 && (
          <details className="historico-ia"><summary className="mudo pequeno">Histórico de leituras ({leituras.length}){leituras.some((l) => l.modelo !== PEDIDO_APP) && ` · total pela API ${usd(String(leituras.reduce((s, l) => s + Number(l.custo_usd || 0), 0)))}`}</summary>
            <table className="tabela compacta">
              <thead><tr><th>Quando</th><th>Etapa</th><th>Situação</th><th>Por</th><th className="num">Tokens (entrada / cache / saída)</th><th className="num">Custo</th></tr></thead>
              <tbody>{leituras.map((l) => (
                <tr key={l.id}><td className="mono">{new Date(l.criado_em).toLocaleString("pt-BR")}</td><td>{l.etapa === "analisar" ? "Análise" : l.etapa === "cotar" ? "Cotação (aba Mercado)" : "Itens"}</td>
                  <td><Estado tipo={SITUACAO_LEITURA[l.situacao].estado}>{SITUACAO_LEITURA[l.situacao].rotulo}</Estado></td>
                  <td>{l.modelo === PEDIDO_APP ? "Claude (app)" : l.modelo === "planilha" ? "Planilha" : "API"}</td>
                  {l.modelo === PEDIDO_APP ? <><td className="num mudo">—</td><td className="num mudo">na assinatura</td></>
                    : <><td className="num mono">{l.tokens_entrada.toLocaleString("pt-BR")} / {l.tokens_cache.toLocaleString("pt-BR")} / {l.tokens_saida.toLocaleString("pt-BR")}</td>
                      <td className="num mono">{usd(l.custo_usd)}</td></>}</tr>))}</tbody>
            </table></details>)}
      </section>

      {(ctx.entendimento || ctx.perguntas.length > 0) && (
        <div className="grade-2">
          <section className="cartao">
            <div className="cartao-titulo"><Bot size={16} /> O que a IA entendeu</div>
            {contextoMudou && <div className="faixa atencao">▲ O contexto ou as respostas mudaram depois da última leitura. Analise de novo ou gere os itens de novo para a IA considerar.</div>}
            <div className="texto-ia">{ctx.entendimento || <span className="mudo">Ainda sem análise.</span>}</div>
            {analise?.resultado?.analise?.documentos && analise.resultado.analise.documentos.length > 0 && (
              <table className="tabela compacta">
                <thead><tr><th>Disciplina</th><th>Situação</th><th>Observação</th></tr></thead>
                <tbody>{analise.resultado.analise.documentos.map((d, i) => <tr key={i}><td>{d.disciplina}</td><td>{d.situacao}</td><td className="pequeno">{d.observacao}</td></tr>)}</tbody>
              </table>)}
          </section>
          <section className="cartao">
            <div className="cartao-titulo"><HelpCircle size={16} /> Perguntas para o orçamento {pendentes > 0 && <Estado tipo="atencao">{pendentes} sem resposta</Estado>}</div>
            {ctx.perguntas.length === 0 ? <p className="mudo">Sem perguntas.</p> : (
              <div className="form perguntas-ia">
                {ctx.perguntas.map((p) => (
                  <label key={p.id}>{p.pergunta}{p.motivo && <span className="mudo pequeno normal">{p.motivo}</span>}
                    <span className="campo-ditado"><input value={respostas[p.id] ?? ""} placeholder="sua resposta (escreva ou grave)" onChange={(e) => setRespostas({ ...respostas, [p.id]: e.target.value })} /><Ditado erro={(texto) => setAviso({ tipo: "erro", texto })} /></span></label>))}
                <div className="acoes"><button className="btn primario" onClick={salvarRespostas}>Salvar respostas</button>
                  <span className="mudo pequeno">Depois de responder, analise de novo ou gere os itens.</span></div>
              </div>)}
          </section>
        </div>)}

      {proposta && <Proposta key={proposta.id} leitura={proposta} recarregar={recarregar} irPara={irPara} obra={obra} />}
    </div>
  );
}

function Proposta({ leitura, recarregar, irPara, obra }: { leitura: Leitura; recarregar: () => void; irPara: (d: string) => void; obra: Obra }) {
  const [previa, setPrevia] = useState<PreviaPacote | null>(null);
  const [escolhas, setEscolhas] = useState<Record<string, string>>({});
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const conferir = useCallback((e: Record<string, string>) => projetoApi.previa(leitura.id, e).then((p) => { setPrevia(p); setErro(null); })
    .catch((x) => setErro(x.message)), [leitura.id]);
  useEffect(() => { conferir({}); }, [conferir]);

  async function aplicar() {
    setOcupado(true);
    try { setPrevia(await projetoApi.aplicar(leitura.id, escolhas)); recarregar(); } catch (x) { setErro((x as Error).message); } finally { setOcupado(false); }
  }
  const r = previa?.resumo;
  const aGravar = r ? r.entra + r.muda : 0;
  const res = leitura.resultado;

  return (
    <section className="cartao">
      <div className="cartao-titulo"><ListChecks size={16} /> {leitura.modelo === "planilha" ? "Itens trazidos da planilha" : "Itens propostos pela IA"}
        <span className="mudo pequeno direita">gerados em {new Date(leitura.criado_em).toLocaleString("pt-BR")}</span></div>
      {erro && <div className="faixa erro">■ {erro}</div>}
      {(res?.premissas?.length || res?.pendencias?.length) ? (
        <div className="grade-2 premissas-ia">
          {res?.premissas && res.premissas.length > 0 && <div><b>Premissas adotadas</b><ul className="lista-simples">{res.premissas.map((p, i) => <li key={i}>{p}</li>)}</ul></div>}
          {res?.pendencias && res.pendencias.length > 0 && <div><b>Para você conferir</b><ul className="lista-simples">{res.pendencias.map((p, i) => <li key={i}>▲ {p}</li>)}</ul></div>}
        </div>) : null}
      {previa && r && (
        <>
          <div className="pacote-resumo">
            {(Object.keys(SITUACAO) as SituacaoPacote[]).filter((s) => r[s] > 0).map((s) => <span key={s}><Estado tipo={SITUACAO[s].estado}>{SITUACAO[s].rotulo}</Estado> <b className="mono">{r[s]}</b></span>)}
            {previa.novas_etapas && previa.novas_etapas.length > 0 && <span className="mudo">cria {previa.novas_etapas.length} etapa(s): {previa.novas_etapas.join(", ")}</span>}
          </div>
          {previa.aplicado
            ? <div className="faixa ok">● {aGravar} linha(s) gravada(s) no orçamento de venda.{r.manual > 0 && ` ${r.manual} ficaram para escolha manual e não entraram.`}
              <button className="link" onClick={() => irPara(`obra/${obra.id}/orcamento`)}>Abrir o orçamento</button></div>
            : r.manual > 0 && <div className="faixa atencao">▲ {r.manual} item(ns) sem composição: digite o código na linha (ou deixe em branco para não lançar). Para serviço fora da base, crie uma composição própria HN e lance depois.</div>}
          <div className="tabela-rolagem">
            <table className="tabela compacta pacote-previa">
              <thead><tr><th>#</th><th>Situação</th><th>Etapa</th><th>Serviço e memória de cálculo</th><th className="num">Quantidade</th><th>Composição</th><th>Confiança</th></tr></thead>
              <tbody>{previa.linhas.map((l) => <LinhaPrevia key={l.n} l={l} tipo={previa.tipo} aplicado={previa.aplicado} escolha={escolhas[String(l.n)] ?? ""}
                escolher={(c) => setEscolhas({ ...escolhas, [String(l.n)]: c })} conferir={() => conferir(escolhas)} />)}</tbody>
            </table>
          </div>
          {!previa.aplicado && (
            <div className="acoes">
              <button className="btn primario" disabled={ocupado || aGravar === 0} onClick={aplicar}>{aGravar === 0 ? "Nada novo para lançar" : `Lançar ${aGravar} item(ns) no orçamento de venda`}</button>
              <span className="mudo pequeno">Antes de gravar, o programa faz uma cópia de segurança. Itens “já existe”, “escolher” e “erro” não entram.</span>
            </div>)}
        </>)}
    </section>
  );
}
