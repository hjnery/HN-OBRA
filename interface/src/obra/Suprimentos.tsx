import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarClock, Check, FileSpreadsheet, FileText, Handshake, PackageCheck, Plus, Trash2, Truck, X } from "lucide-react";
import { brl, diaBR, hojeISO, pct, qtd, ROTULO_PRAZO, supApi, type Contratacao, type InsumoSup, type ItemAgenda, type Obra,
  type PlanoSup, type PrazoEstado } from "../api";
import Estado from "../Estado";

type Visao = "agenda" | "insumos" | "contratacoes";
type Aplicar = (op: () => Promise<PlanoSup>) => Promise<boolean>;
const GRUPOS: { prazo: PrazoEstado; titulo: string }[] = [
  { prazo: "atrasado", titulo: "Atrasados — a data de pedir já passou" }, { prazo: "7dias", titulo: "Próximos 7 dias" },
  { prazo: "14dias", titulo: "De 8 a 14 dias" }, { prazo: "adiante", titulo: "Mais adiante" }];

/** Plano de suprimentos: o que pedir, quando, quanto e quanto falta. Nasce do orçamento meta e do cronograma. */
export default function Suprimentos({ obra, temMeta, versao, irPara }: { obra: Obra; temMeta: boolean; versao: unknown; irPara: (aba: string) => void }) {
  const [plano, setPlano] = useState<PlanoSup | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [visao, setVisao] = useState<Visao>("agenda");
  const [aberto, setAberto] = useState<string | null>(null);        // insumo com o painel aberto ("base|insumo")
  const [pedindo, setPedindo] = useState<{ insumo: InsumoSup; quantidade: string } | null>(null);
  const [busca, setBusca] = useState("");

  useEffect(() => { supApi.obter(obra.id).then((p) => { setPlano(p); setErro(null); }).catch((e: Error) => setErro(e.message)); }, [obra.id, versao]);
  const aplicar: Aplicar = useCallback(async (op) => {
    try { setPlano(await op()); setErro(null); return true; } catch (e) { setErro((e as Error).message); return false; }
  }, []);
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === "Escape") { if (pedindo) setPedindo(null); else setAberto(null); } };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [pedindo]);

  const chave = (i: { base?: string; insumo?: string }) => `${i.base}|${i.insumo}`;
  const porChave = useMemo(() => new Map((plano?.insumos ?? []).map((i) => [chave(i), i])), [plano]);
  const filtrados = useMemo(() => {
    const termos = busca.toLowerCase().split(/\s+/).filter(Boolean);
    return (plano?.insumos ?? []).filter((i) => termos.every((t) => `${i.codigo} ${i.descricao} ${i.familia_nome}`.toLowerCase().includes(t)));
  }, [plano, busca]);

  if (!plano) return <div className="pagina-aba mudo">{erro ? <div className="faixa erro">{erro}</div> : "Calculando o plano de suprimentos…"}</div>;
  if (!plano.tem_meta || plano.insumos.length === 0) {
    return (
      <div className="pagina-aba">
        <section className="cartao intro">
          <div className="cartao-titulo"><Truck size={16} /> O plano de compras sai do orçamento meta e do cronograma</div>
          <p>Para cada material, o programa soma o que cada tarefa consome, semana a semana, e diz <b>quando pedir</b> (descontando o prazo de entrega),
            <b> quanto pedir</b> (no lote de compra: saco, milheiro, m³) e <b>quanto ainda falta comprar</b>.</p>
          <div className="acoes"><button className="btn primario" onClick={() => irPara(temMeta ? "planejamento" : "meta")}>
            {temMeta ? "Ir para o Planejamento" : "Criar o orçamento meta"}</button></div>
        </section>
      </div>
    );
  }
  const r = plano.resumo;
  const selecionado = aberto ? porChave.get(aberto) ?? null : null;
  const pedir = (a: ItemAgenda) => { const i = porChave.get(chave(a)); if (i) setPedindo({ insumo: i, quantidade: a.quantidade ?? "" }); };

  return (
    <div className="pagina-aba sup">
      <div className="ff-barra">
        <span className="segmentado normal">
          <button className={visao === "agenda" ? "ativo" : ""} onClick={() => setVisao("agenda")}><CalendarClock size={14} /> O que fazer agora</button>
          <button className={visao === "insumos" ? "ativo" : ""} onClick={() => setVisao("insumos")}><PackageCheck size={14} /> Materiais ({r.insumos})</button>
          <button className={visao === "contratacoes" ? "ativo" : ""} onClick={() => setVisao("contratacoes")}><Handshake size={14} /> Contratações ({plano.contratacoes.length})</button>
        </span>
        <span className="direita pares">
          <a className="btn pequeno" href={supApi.pdf(obra.id)} download><FileText size={13} /> PDF</a>
          <a className="btn pequeno" href={supApi.excel(obra.id)} download><FileSpreadsheet size={13} /> Excel</a>
        </span>
      </div>
      {erro && <div className="faixa erro">{erro} <button className="btn-icone" onClick={() => setErro(null)}><X size={14} /></button></div>}
      {plano.avisos.map((a) => (
        <div className="faixa atencao" key={a.tipo}>▲ {a.texto} {a.tipo !== "contratacao_sem_tarefa" && <button className="link" onClick={() => irPara("planejamento")}>Abrir o Planejamento</button>}</div>))}

      <div className="cartoes-kpi">
        <div className="kpi"><span>Atrasados</span><b className={`mono ${r.atrasados ? "texto-erro" : ""}`}>{r.atrasados ? "■ " : "● "}{r.atrasados}</b>
          <small>{r.atrasados ? "data de pedir já vencida" : "nada vencido"}</small></div>
        <div className="kpi"><span>Próximos 7 dias</span><b className="mono">{r.em_7_dias ? "▲ " : ""}{r.em_7_dias}</b><small>pedidos e contratações a fazer</small></div>
        <div className="kpi"><span>Até 14 dias</span><b className="mono">{r.em_14_dias}</b><small>inclui os dos próximos 7 dias</small></div>
        <div className="kpi"><span>Materiais já pedidos</span><b className="mono">{pct(r.pct_pedido)}</b>
          <div className="barra-progresso" title={`R$ ${brl(r.valor_pedido)} de R$ ${brl(r.valor_material)}`}><i style={{ width: `${Math.min(Number(r.pct_pedido), 100)}%` }} /></div>
          <small>R$ {brl(r.valor_pedido)} de R$ {brl(r.valor_material)}</small></div>
      </div>

      {visao === "agenda" && (
        plano.agenda.length === 0
          ? <p className="mudo">● Nenhum pedido ou contratação a fazer{plano.tem_cronograma ? ": tudo já foi pedido." : " — falta o cronograma."}</p>
          : GRUPOS.map((g) => {
            const itens = plano.agenda.filter((a) => a.prazo === g.prazo);
            if (itens.length === 0) return null;
            return (
              <section key={g.prazo} className="sup-grupo">
                <h3 className="secao"><Estado tipo={ROTULO_PRAZO[g.prazo].estado}>{g.titulo}</Estado> <span className="mudo normal">{itens.length}</span></h3>
                <table className="tabela sup-agenda">
                  <thead><tr><th className="c-data">Fazer até</th><th>O quê</th><th className="num">Quantidade</th><th className="c-data">Na obra em</th><th className="num">Valor (R$)</th><th /></tr></thead>
                  <tbody>{itens.map((a, n) => (
                    <tr key={n}>
                      <td className="mono c-data">{diaBR(a.data)}</td>
                      <td>{a.tipo === "pedido"
                        ? <button className="link forte" onClick={() => setAberto(chave(a))} title="Ver o material"><span className={`faixa-abc f${a.faixa}`}>{a.faixa}</span> <span className="duas-linhas" title={a.descricao}>{a.descricao}</span></button>
                        : <><Handshake size={13} /> <b>Contratar:</b> {a.descricao} <span className="mudo pequeno" title={a.tarefa ?? ""}>— para {(a.tarefa ?? "").length > 60 ? `${(a.tarefa ?? "").slice(0, 60)}…` : a.tarefa}</span></>}</td>
                      <td className="num mono">{a.tipo === "pedido" ? `${qtd(a.quantidade)} ${a.unidade}` : ""}{a.local && <div className="mudo pequeno" title="Quantidade pequena antes do consumo principal: compra no balcão, um dia antes">compra local</div>}</td>
                      <td className="mono c-data">{diaBR(a.na_obra)}</td>
                      <td className="num mono">{a.valor ? brl(a.valor) : ""}</td>
                      <td className="direita-acoes">{a.tipo === "pedido"
                        ? <button className="btn pequeno" onClick={() => pedir(a)}><Check size={13} /> Registrar pedido</button>
                        : <button className="btn pequeno" onClick={() => aplicar(() => supApi.editarContratacao(a.id!, { situacao: "contratado", contratado_em: hojeISO() }))}><Check size={13} /> Contratado</button>}</td>
                    </tr>))}</tbody>
                </table>
              </section>);
          }))}

      {visao === "insumos" && (
        <>
          <div className="barra-ferramentas solta">
            <div className="barra-busca curta"><input placeholder="Filtrar por material, código ou família" value={busca} onChange={(e) => setBusca(e.target.value)} /></div>
            <span className="legenda"><span className="faixa-abc fA">A</span> programada, cotar com 3 fornecedores · <span className="faixa-abc fB">B</span> por etapa · <span className="faixa-abc fC">C</span> agrupada por mês</span>
          </div>
          <table className="tabela clicavel sup-insumos">
            <thead><tr><th>ABC</th><th>Código</th><th>Material</th><th className="num">Total previsto</th><th className="num">Já pedido</th><th className="num">Saldo a comprar</th>
              <th className="c-prog">Falta</th><th className="c-data">Próximo pedido</th></tr></thead>
            <tbody>{filtrados.map((i) => {
              const prox = i.proximos[0];
              return (
                <tr key={chave(i)} className={aberto === chave(i) ? "sel" : ""} onClick={() => setAberto(chave(i))}>
                  <td><span className={`faixa-abc f${i.faixa}`}>{i.faixa}</span></td>
                  <td className="mono">{i.codigo}</td>
                  <td><div className="uma-linha" title={i.descricao}>{i.descricao}</div><div className="mudo pequeno">{i.familia_nome} · R$ {brl(i.valor)}</div></td>
                  <td className="num mono">{qtd(i.total)} {i.unidade}</td>
                  <td className="num mono">{Number(i.pedido) ? qtd(i.pedido) : "—"}</td>
                  <td className="num mono forte">{qtd(i.saldo)}</td>
                  <td className="c-prog"><div className="barra-progresso" title={`${pct(i.pct_pedido)} já pedido`}><i style={{ width: `${i.pct_pedido}%` }} /></div><span className="mono pequeno">{pct(i.pct_falta)}</span></td>
                  <td className="c-data">{prox ? <><span className="mono">{diaBR(prox.pedir_em)}</span> <Estado tipo={ROTULO_PRAZO[prox.prazo].estado}>{ROTULO_PRAZO[prox.prazo].rotulo}</Estado></>
                    : Number(i.saldo) === 0 ? <Estado tipo="ok">tudo pedido</Estado> : <span className="mudo">sem data</span>}</td>
                </tr>);
            })}</tbody>
          </table>
        </>)}

      {visao === "contratacoes" && <Contratacoes plano={plano} obra={obra} aplicar={aplicar} />}

      {selecionado && <PainelInsumo i={selecionado} plano={plano} obra={obra} aplicar={aplicar} fechar={() => setAberto(null)}
        pedir={(quantidade) => setPedindo({ insumo: selecionado, quantidade })} />}
      {pedindo && <FormPedido {...pedindo} obra={obra} aplicar={aplicar} fechar={() => setPedindo(null)} />}
    </div>
  );
}

/** Janela pequena para registrar um pedido já feito: data, quantidade e fornecedor. */
function FormPedido({ insumo, quantidade, obra, aplicar, fechar }: { insumo: InsumoSup; quantidade: string; obra: Obra; aplicar: Aplicar; fechar: () => void }) {
  const [f, setF] = useState({ data: hojeISO(), quantidade, fornecedor: "", observacao: "" });
  const salvar = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await aplicar(() => supApi.registrarPedido(obra.id, { ...f, quantidade: f.quantidade.replace(",", "."), base: insumo.base, insumo: insumo.insumo,
      descricao: insumo.descricao, unidade: insumo.unidade }))) fechar();
  };
  return (
    <div className="veu" onClick={fechar}>
      <form className="dialogo form" onClick={(e) => e.stopPropagation()} onSubmit={salvar}>
        <h2>Registrar pedido feito</h2>
        <p className="mudo">{insumo.descricao}</p>
        <p className="pequeno">Falta comprar <b className="mono">{qtd(insumo.saldo)} {insumo.unidade}</b> de {qtd(insumo.total)} previstos.</p>
        <div className="form-linha">
          <label>Data do pedido<input type="date" value={f.data} onChange={(e) => setF({ ...f, data: e.target.value })} required /></label>
          <label>Quantidade ({insumo.unidade})<input autoFocus inputMode="decimal" value={f.quantidade} onChange={(e) => setF({ ...f, quantidade: e.target.value })} required /></label>
        </div>
        <label>Fornecedor<input value={f.fornecedor} onChange={(e) => setF({ ...f, fornecedor: e.target.value })} placeholder="opcional" /></label>
        <label>Observação<input value={f.observacao} onChange={(e) => setF({ ...f, observacao: e.target.value })} placeholder="nº do pedido, condição, entrega parcelada…" /></label>
        <div className="acoes"><button type="button" className="btn" onClick={fechar}>Cancelar</button><button className="btn primario">Registrar pedido</button></div>
      </form>
    </div>
  );
}

function PainelInsumo({ i, plano, obra, aplicar, fechar, pedir }: { i: InsumoSup; plano: PlanoSup; obra: Obra; aplicar: Aplicar; fechar: () => void; pedir: (quantidade: string) => void }) {
  const p = i.parametros;
  const maior = Math.max(...i.semanas.map((s) => Number(s.quantidade)), 1e-9);
  const ajustar = (campo: string, valor: string) => aplicar(() => supApi.ajustarInsumo(obra.id, {
    base: i.base, insumo: i.insumo, familia: p.familia_propria ? i.familia : "",
    ...Object.fromEntries(p.proprios.map((c) => [c, (p as unknown as Record<string, unknown>)[c]])), [campo]: valor }));
  const campo = (nome: "prazo" | "margem" | "janela" | "lote", rotulo: string, dica: string) => (
    <label title={dica}>{rotulo}
      <input inputMode="decimal" defaultValue={String(p[nome]).replace(".", ",")} key={`${nome}-${p[nome]}`} className={p.proprios.includes(nome) ? "proprio" : ""}
        onBlur={(e) => { const v = e.target.value.trim().replace(",", "."); if (v !== String(p[nome])) ajustar(nome, v); }}
        onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} /></label>);
  return (
    <aside className="painel-lateral">
      <div className="painel-cab"><div style={{ flex: 1 }}>
        <div className="mono mudo pequeno"><span className={`faixa-abc f${i.faixa}`}>{i.faixa}</span> {i.codigo} · {i.familia_nome}</div>
        <h2 className="painel-titulo">{i.descricao}</h2></div>
        <button className="btn-icone" onClick={fechar} title="Fechar (Esc)"><X size={18} /></button></div>

      <div className="quadro-datas valores">
        <div><span>Total previsto</span><b className="mono">{qtd(i.total)} {i.unidade}</b></div>
        <div><span>Já pedido</span><b className="mono">{qtd(i.pedido)}</b></div>
        <div><span>Saldo a comprar</span><b className="mono">{qtd(i.saldo)}</b></div>
        <div><span>Falta</span><b className="mono">{pct(i.pct_falta)}</b></div>
      </div>
      <div className="barra-progresso grande" title={`${pct(i.pct_pedido)} já pedido`}><i style={{ width: `${i.pct_pedido}%` }} /></div>
      <p className="mudo pequeno">Curva {i.faixa}: compra {i.estrategia}. Valor previsto R$ {brl(i.valor)} (R$ {brl(i.preco)} por {i.unidade}).
        {" "}Pede-se {i.parametros.prazo + i.parametros.margem} dias antes de precisar na obra ({i.parametros.prazo} de entrega + {i.parametros.margem} de segurança{i.faixa === "A" ? ", com tempo para cotar" : ""}).
        {Number(i.sem_data) > 0 && <b className="texto-erro"> ▲ {qtd(i.sem_data)} {i.unidade} em item sem tarefa no cronograma: sem data de pedido.</b>}</p>

      <h3 className="secao">Pedidos a fazer</h3>
      {i.proximos.length === 0 ? <p className="mudo">{Number(i.saldo) === 0 ? "● Tudo pedido." : "Sem datas: falta ligar o item a uma tarefa do cronograma."}</p> : (
        <table className="tabela compacta">
          <thead><tr><th>Pedir até</th><th>Na obra em</th><th className="num">Quantidade</th><th className="num">% do total</th><th /></tr></thead>
          <tbody>{i.proximos.map((q, n) => (
            <tr key={n}><td className="mono">{diaBR(q.pedir_em)} <Estado tipo={ROTULO_PRAZO[q.prazo].estado}>{ROTULO_PRAZO[q.prazo].rotulo}</Estado></td>
              <td className="mono">{diaBR(q.na_obra)}{q.local && <span className="mudo pequeno" title="Quantidade pequena antes do consumo principal: compra no balcão, um dia antes"> · compra local</span>}</td><td className="num mono">{qtd(q.quantidade)}</td><td className="num mono">{pct(q.percentual)}</td>
              <td className="direita-acoes"><button className="btn pequeno" onClick={() => pedir(q.quantidade)} title="Registrar este pedido como feito"><Check size={13} /> Pedido feito</button></td></tr>))}</tbody>
        </table>)}
      <div className="acoes"><button className="btn pequeno" onClick={() => pedir("")}><Plus size={13} /> Registrar outro pedido</button></div>

      {i.feitos.length > 0 && <>
        <h3 className="secao">Pedidos feitos</h3>
        <table className="tabela compacta">
          <tbody>{i.feitos.map((f) => (
            <tr key={f.id}><td className="mono">{diaBR(f.data)}</td><td className="num mono">{qtd(f.quantidade)} {i.unidade}</td><td>{f.fornecedor || <span className="mudo">sem fornecedor</span>}{f.observacao && <div className="mudo pequeno">{f.observacao}</div>}</td>
              <td className="direita-acoes"><button className="btn-icone" title="Excluir este pedido" onClick={() => aplicar(() => supApi.excluirPedido(f.id))}><Trash2 size={14} /></button></td></tr>))}</tbody>
        </table></>}

      {i.semanas.length > 0 && <>
        <h3 className="secao">Consumo por semana <span className="mudo normal">— {i.unidade}</span></h3>
        <div className="consumo">{i.semanas.map((s) => (
          <div key={s.inicio} title={`Semana de ${diaBR(s.inicio)}: ${qtd(s.quantidade)} ${i.unidade}`}>
            <i style={{ height: `${Math.max((Number(s.quantidade) / maior) * 100, Number(s.quantidade) > 0 ? 3 : 0)}%` }} /><span>{s.inicio.slice(8, 10)}/{s.inicio.slice(5, 7)}</span></div>))}</div></>}

      <h3 className="secao">Regras de compra deste material</h3>
      <div className="form">
        <label>Família
          <select value={i.familia} onChange={(e) => aplicar(() => supApi.ajustarInsumo(obra.id, { base: i.base, insumo: i.insumo, familia: e.target.value,
            ...Object.fromEntries(p.proprios.map((c) => [c, (p as unknown as Record<string, unknown>)[c]])) }))}>
            {(plano.familias ?? []).map((f) => <option key={f.familia} value={f.familia}>{f.nome}</option>)}</select></label>
        <div className="form-linha">
          {campo("prazo", "Prazo de entrega (dias)", "Dias corridos entre pedir e receber")}
          {campo("margem", "Margem (dias)", "Folga de segurança antes do dia em que o material precisa estar na obra")}
        </div>
        <div className="form-linha">
          {campo("janela", "Janela de consumo (dias)", "Quantos dias de consumo cada pedido cobre. 0 = compra tudo de uma vez")}
          {campo("lote", `Lote de compra (${i.unidade})`, "O pedido sobe para o múltiplo do lote. 0 = sem arredondar")}
        </div>
        <p className="mudo pequeno">Valem os da família (ajustáveis em Configurações). O que você mudar aqui{p.proprios.length ? " (em destaque)" : ""} vale só para este material nesta obra.
          {(p.proprios.length > 0 || p.familia_propria) && <> <button type="button" className="link" onClick={() => aplicar(() => supApi.ajustarInsumo(obra.id, { base: i.base, insumo: i.insumo }))}>Voltar aos da família</button></>}</p>
      </div>
    </aside>
  );
}

function Contratacoes({ plano, obra, aplicar }: { plano: PlanoSup; obra: Obra; aplicar: Aplicar }) {
  const vazio = { servico: "", tarefa_id: "", antecedencia: "7", prazo: "0" };
  const [f, setF] = useState(vazio);
  const criar = async (e: React.FormEvent) => { e.preventDefault(); if (await aplicar(() => supApi.criarContratacao(obra.id, f))) setF(vazio); };
  const editar = (c: Contratacao, dados: Record<string, unknown>) => aplicar(() => supApi.editarContratacao(c.id, dados));
  const numero = (c: Contratacao, campo: "antecedencia" | "prazo") => (
    <input className="celula-num curta" inputMode="numeric" defaultValue={c[campo]} key={`${c.id}-${campo}-${c[campo]}`}
      onBlur={(e) => { if (e.target.value !== String(c[campo])) editar(c, { [campo]: e.target.value }); }}
      onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />);
  return (
    <>
      <p className="mudo">Empreiteiros e itens sob encomenda (esquadria sob medida, estrutura metálica, concreto usinado, elevador). <b>Contratar em</b> = início da tarefa − antecedência para contratar − prazo de fabricação ou mobilização, em dias corridos.</p>
      <form className="form caixa sup-nova" onSubmit={criar}>
        <label className="cresce">Serviço ou empreiteiro<input value={f.servico} onChange={(e) => setF({ ...f, servico: e.target.value })} placeholder="ex.: Esquadrias de alumínio sob medida" required /></label>
        <label className="cresce">Começa na tarefa
          <select value={f.tarefa_id} onChange={(e) => setF({ ...f, tarefa_id: e.target.value })} required>
            <option value="">Escolha a tarefa do cronograma…</option>
            {(plano.tarefas ?? []).map((t) => <option key={t.id} value={t.id}>{t.numero} {t.nome.slice(0, 70)}</option>)}</select></label>
        <label>Antecedência (dias)<input inputMode="numeric" value={f.antecedencia} onChange={(e) => setF({ ...f, antecedencia: e.target.value })} /></label>
        <label>Fabricação ou mobilização (dias)<input inputMode="numeric" value={f.prazo} onChange={(e) => setF({ ...f, prazo: e.target.value })} /></label>
        <button className="btn primario" disabled={!plano.tem_cronograma} title={plano.tem_cronograma ? "" : "Gere o cronograma primeiro"}><Plus size={14} /> Incluir</button>
      </form>
      {plano.contratacoes.length > 0 && (
        <table className="tabela sup-contr">
          <thead><tr><th>Serviço ou empreiteiro</th><th>Tarefa</th><th className="c-data">Início</th><th className="num">Antecedência</th><th className="num">Fabricação</th>
            <th className="c-data">Contratar em</th><th>Situação</th><th>Fornecedor</th><th /></tr></thead>
          <tbody>{plano.contratacoes.map((c) => (
            <tr key={c.id} className={c.situacao === "contratado" ? "feito" : ""}>
              <td className="forte">{c.servico}</td>
              <td>{c.tarefa ? <div className="uma-linha" title={c.tarefa}>{c.tarefa}</div> : <span className="texto-erro">■ tarefa excluída</span>}</td>
              <td className="mono c-data">{diaBR(c.inicio)}</td>
              <td className="num">{numero(c, "antecedencia")}</td><td className="num">{numero(c, "prazo")}</td>
              <td className="mono c-data forte">{diaBR(c.contratar_em)}</td>
              <td>{c.situacao === "contratado" ? <Estado tipo="ok">contratado em {diaBR(c.contratado_em)}</Estado>
                : c.prazo_estado ? <Estado tipo={ROTULO_PRAZO[c.prazo_estado].estado}>{ROTULO_PRAZO[c.prazo_estado].rotulo}</Estado> : <span className="mudo">—</span>}</td>
              <td><input className="celula-edit" defaultValue={c.fornecedor} key={`${c.id}-${c.fornecedor}`} placeholder="—"
                onBlur={(e) => { if (e.target.value !== c.fornecedor) editar(c, { fornecedor: e.target.value }); }} /></td>
              <td className="direita-acoes">
                {c.situacao === "contratado"
                  ? <button className="btn pequeno" onClick={() => editar(c, { situacao: "a_contratar" })}>Desfazer</button>
                  : <button className="btn pequeno" onClick={() => editar(c, { situacao: "contratado", contratado_em: hojeISO() })}><Check size={13} /> Contratado</button>}
                <button className="btn-icone" title="Excluir" onClick={() => aplicar(() => supApi.excluirContratacao(c.id))}><Trash2 size={14} /></button></td>
            </tr>))}</tbody>
        </table>)}
    </>
  );
}
