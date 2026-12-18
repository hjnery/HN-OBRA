import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Check, ClipboardPaste, Copy, FolderPlus, GripVertical, HardHat, Keyboard, PanelRight, Pencil, Plus, Search, Trash2, Truck, Undo2, Wrench, X } from "lucide-react";
import { api, brl, cod, dataBR, hnApi, mesBR, obrasApi, pct, qtd, REGIMES, truncar2, type Achado, type ItemAnalitico, type Linha, type LinhaMargem, type Margem, type NaoIncluso, type Obra, type Orcamento, type PreviaColar, type ResumoHN, type SicroAberta } from "../api";
import ComposicaoSicro from "../ComposicaoSicro";
import { pedidoDaBusca } from "../BuscaGeral";
import EditorHN from "../EditorHN";
import Estado from "../Estado";

type Campo = "quantidade" | "descricao" | "multiplicador";
type Acao = "selecionar" | "editar" | "confirmar" | "cancelar" | "detalhe" | "soltar";
type Painel = { tipo: "adicionar" } | { tipo: "colar"; texto: string } | { tipo: "detalhe"; id: string } | { tipo: "hn"; id: string | null } | null;
type Lancavel = { tipo: "COMPOSICAO" | "INSUMO"; codigo: number } | { tipo: "HN"; composicao_hn_id: string };
type Edicao = { id: string; campo: Campo; inicial?: string } | null;

/** Planilha do orçamento. Com `margem` (orçamento meta) troca BDI e preço pelas colunas de venda e margem. */
export default function OrcamentoGrade({ orc, setOrc, obra, margem, irQuantidades }: {
  orc: Orcamento; setOrc: (o: Orcamento) => void; obra: Obra; margem?: Margem | null; irQuantidades: (item: string, alt?: string) => void;
}) {
  const meta = orc.tipo === "meta";
  const margens = useMemo(() => new Map((margem?.linhas ?? []).filter((l) => l.meta_id).map((l) => [l.meta_id!, l])), [margem]);
  const soVenda = useMemo(() => (margem?.linhas ?? []).filter((l) => l.situacao === "so_venda" && l.tipo === "item"), [margem]);
  const [sel, setSel] = useState<string | null>(null);
  const [editando, setEditando] = useState<Edicao>(null);
  const [painel, setPainel] = useState<Painel>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [gravando, setGravando] = useState(0);
  const [salvo, setSalvo] = useState(false);
  const [desfazer, setDesfazer] = useState<{ id: string; descricao: string } | null>(null);
  const [ajuda, setAjuda] = useState(false);
  const arrastado = useRef<string | null>(null);
  const grade = useRef<HTMLDivElement>(null);

  const porId = useMemo(() => new Map(orc.linhas.map((l) => [l.id, l])), [orc]);
  const filhos = useMemo(() => {
    const m = new Map<string | null, string[]>();
    orc.linhas.forEach((l) => m.set(l.pai, [...(m.get(l.pai) ?? []), l.id]));
    return m;
  }, [orc]);
  /** Peso de cada linha no preço total, já com os multiplicadores das etapas acima. */
  const pesos = useMemo(() => {
    const total = Number(orc.totais.preco_total), fator = new Map<string, number>(), m = new Map<string, string>();
    orc.linhas.forEach((l) => {
      const acima = l.pai ? fator.get(l.pai) ?? 1 : 1;
      fator.set(l.id, l.tipo === "grupo" ? acima * Number(l.multiplicador) : acima);
      m.set(l.id, total > 0 ? ((Number(l.preco_total) * acima * 100) / total).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : "");
    });
    return m;
  }, [orc]);
  const selecionada = sel ? porId.get(sel) : undefined;
  // a busca geral (Ctrl+K) abre o orçamento já no item achado
  useEffect(() => {
    const pedido = pedidoDaBusca().item;
    if (pedido && porId.has(pedido)) { setSel(pedido); setTimeout(() => grade.current?.querySelector(`tr[data-id="${pedido}"]`)?.scrollIntoView({ block: "center" }), 50); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orc.id]);
  const semQuantidade = useMemo(() => orc.linhas.filter((l) => l.tipo === "item" && Number(l.quantidade) === 0).length, [orc]);

  async function executar(acao: Promise<Orcamento>, depois?: (o: Orcamento) => void) {
    setErro(null); setGravando((n) => n + 1); setSalvo(false);
    try { const o = await acao; setOrc(o); setSalvo(true); depois?.(o); }
    catch (e) { setErro((e as Error).message); obrasApi.orcamento(orc.id).then(setOrc).catch(() => {}); }
    finally { setGravando((n) => n - 1); }
  }
  useEffect(() => { if (!desfazer) return; const t = setTimeout(() => setDesfazer(null), 12000); return () => clearTimeout(t); }, [desfazer]);

  /** Onde entra um item novo: dentro do grupo selecionado, ou logo abaixo do item selecionado. */
  function destino(): { pai_id: string; posicao?: number } | null {
    if (selecionada?.tipo === "grupo") return { pai_id: selecionada.id };
    if (selecionada?.pai) return { pai_id: selecionada.pai, posicao: (filhos.get(selecionada.pai) ?? []).indexOf(selecionada.id) + 1 };
    const etapas = filhos.get(null) ?? [];
    return etapas.length ? { pai_id: etapas[etapas.length - 1] } : null;
  }

  function novoGrupo(dentro: boolean) {
    const pai = dentro ? (selecionada?.tipo === "grupo" ? selecionada.id : selecionada?.pai ?? null) : null;
    if (dentro && !pai) { setErro("Selecione a etapa que vai receber a subetapa."); return; }
    executar(obrasApi.inserir(orc.id, { tipo: "grupo", pai_id: pai, descricao: dentro ? "Nova subetapa" : "Nova etapa" }), (o) => {
      setSel(o.novo_id!); setEditando({ id: o.novo_id!, campo: "descricao" });
    });
  }

  async function adicionar(origem: Lancavel): Promise<Linha | null> {
    const d = destino();
    if (!d) { setErro("Crie uma etapa antes de lançar itens."); return null; }
    let nova: Linha | null = null;
    await executar(obrasApi.inserir(orc.id, { tipo: "item", ...d, origem }), (o) => {
      setSel(o.novo_id!); nova = o.linhas.find((l) => l.id === o.novo_id) ?? null;
    });
    return nova;
  }

  function mover(delta: number) {
    if (!selecionada) return;
    const irmaos = filhos.get(selecionada.pai) ?? [];
    const pos = irmaos.indexOf(selecionada.id) + delta;
    if (pos >= 0 && pos < irmaos.length) executar(obrasApi.mover(selecionada.id, selecionada.pai, pos));
  }

  function excluir() {
    if (!selecionada) return;
    const alvo = selecionada, i = orc.linhas.findIndex((l) => l.id === alvo.id);
    executar(obrasApi.excluirNo(alvo.id), (o) => {
      setSel(o.linhas[Math.min(i, o.linhas.length - 1)]?.id ?? null);
      setDesfazer({ id: alvo.id, descricao: `${alvo.numero} ${alvo.descricao}` });
    });
  }

  /** A quantidade é uma só, na aba Quantidades (no meta, a do item da venda de que a linha nasceu). */
  const paraQuantidades = (l: Linha) => irQuantidades(l.venda_id ?? l.id, l.id);
  function editar(l: Linha) {
    if (l.tipo === "item") paraQuantidades(l);
    else setEditando({ id: l.id, campo: "descricao" });
  }

  // as linhas são memorizadas; as ações chegam por uma função estável que lê o estado mais recente
  const tratar = useRef<(acao: Acao, id: string, valor?: string, campo?: Campo) => void>(() => {});
  tratar.current = (acao, id, valor, campo) => {
    const l = porId.get(id);
    if (!l) return;
    if (acao === "selecionar") setSel(id);
    else if (acao === "editar") { setSel(id); if (campo === "quantidade") paraQuantidades(l); else setEditando({ id, campo: campo! }); }
    else if (acao === "cancelar") { setEditando(null); grade.current?.focus(); }
    else if (acao === "detalhe") { setSel(id); setPainel({ tipo: "detalhe", id }); }
    else if (acao === "confirmar") {
      if (editando?.id !== id) return; // o blur da célula que já foi confirmada com Enter chega atrasado
      const c = editando.campo;
      setEditando(null);
      grade.current?.focus();
      if (valor === undefined) return;
      const atual = c === "descricao" ? l.descricao : c === "quantidade" ? l.quantidade : l.multiplicador;
      const texto = valor.trim();
      if (texto !== "" && texto !== atual) {
        // a célula mostra o valor na hora; os totais chegam do servidor logo em seguida
        const naHora = c === "descricao" ? { descricao: texto } : c === "quantidade" && /^\d+([.,]\d+)?$/.test(texto) ? { quantidade: texto.replace(",", ".") } : null;
        if (naHora) setOrc({ ...orc, linhas: orc.linhas.map((x) => (x.id === id ? { ...x, ...naHora } : x)) });
        executar(obrasApi.editar(id, { [c]: texto }));
      }
    } else if (acao === "soltar") {
      const origem = arrastado.current;
      arrastado.current = null;
      if (!origem || origem === id) return;
      if (l.tipo === "grupo" && porId.get(origem)?.pai !== l.pai) {
        executar(obrasApi.mover(origem, l.id, (filhos.get(l.id) ?? []).filter((x) => x !== origem).length));
      } else {
        executar(obrasApi.mover(origem, l.pai, (filhos.get(l.pai) ?? []).filter((x) => x !== origem).indexOf(id)));
      }
    }
  };
  const despachar = useCallback((acao: Acao, id: string, valor?: string, campo?: Campo) => tratar.current(acao, id, valor, campo), []);
  const aoArrastar = useCallback((id: string) => { arrastado.current = id; }, []);

  /** Ctrl+V na planilha com linhas copiadas do Excel: abre a prévia (nada entra sem confirmar). */
  function colou(e: React.ClipboardEvent) {
    if (editando || (e.target as HTMLElement).tagName === "INPUT") return;
    const texto = e.clipboardData.getData("text/plain");
    if (texto.trim()) { e.preventDefault(); setPainel({ tipo: "colar", texto }); }
  }

  function teclado(e: React.KeyboardEvent) {
    if (editando || (e.target as HTMLElement).tagName === "INPUT") return;
    const i = orc.linhas.findIndex((l) => l.id === sel);
    const feito = () => e.preventDefault();
    if (e.altKey && e.key === "ArrowUp") { mover(-1); feito(); }
    else if (e.altKey && e.key === "ArrowDown") { mover(1); feito(); }
    else if (e.key === "ArrowDown") { setSel(orc.linhas[Math.min(i + 1, orc.linhas.length - 1)]?.id ?? null); feito(); }
    else if (e.key === "ArrowUp") { setSel(orc.linhas[Math.max(i - 1, 0)]?.id ?? null); feito(); }
    else if (e.key === "Insert") { setPainel({ tipo: "adicionar" }); feito(); }
    else if ((e.key === "F2" || e.key === "Enter") && selecionada) { editar(selecionada); feito(); }
    else if (e.key === "Delete" && selecionada) { excluir(); feito(); }
    else if (e.ctrlKey && e.key.toLowerCase() === "d" && selecionada) { executar(obrasApi.duplicar(selecionada.id), (o) => setSel(o.novo_id!)); feito(); }
    else if (e.ctrlKey && e.key.toLowerCase() === "z" && desfazer) { restaurar(); feito(); }
  }

  function restaurar() {
    if (!desfazer) return;
    const id = desfazer.id;
    setDesfazer(null);
    executar(obrasApi.restaurar(id), () => setSel(id));
  }

  useEffect(() => {
    if (sel) grade.current?.querySelector(`[data-id="${sel}"]`)?.scrollIntoView({ block: "nearest" });
  }, [sel]);

  return (
    <div className="orc">
      <div className="barra-ferramentas">
        <button className="btn pequeno primario" onClick={() => setPainel({ tipo: "adicionar" })} title="Lançar composição ou insumo da base (Insert)"><Plus size={14} /> Item</button>
        <button className="btn pequeno" onClick={() => novoGrupo(false)} title="Nova etapa no fim do orçamento"><FolderPlus size={14} /> Etapa</button>
        <button className="btn pequeno" onClick={() => novoGrupo(true)} disabled={!selecionada} title="Subetapa dentro da etapa selecionada"><FolderPlus size={14} /> Subetapa</button>
        <button className="btn pequeno" onClick={() => setPainel({ tipo: "colar", texto: "" })} title="Colar linhas do Excel: código e quantidade (Ctrl+V na planilha)"><ClipboardPaste size={14} /> Colar do Excel</button>
        <span className="separador" />
        <button className="btn pequeno icone" disabled={!selecionada} onClick={() => mover(-1)} title="Subir (Alt+↑)"><ArrowUp size={14} /></button>
        <button className="btn pequeno icone" disabled={!selecionada} onClick={() => mover(1)} title="Descer (Alt+↓)"><ArrowDown size={14} /></button>
        <button className="btn pequeno icone" disabled={!selecionada} onClick={() => selecionada && executar(obrasApi.duplicar(selecionada.id), (o) => setSel(o.novo_id!))} title="Duplicar (Ctrl+D)"><Copy size={14} /></button>
        <button className="btn pequeno icone" disabled={!selecionada} onClick={excluir} title="Excluir (Delete) — dá para desfazer"><Trash2 size={14} /></button>
        <span className="direita">
          {semQuantidade > 0 && <span className="estado atencao" title="Itens lançados que ainda estão com quantidade zero">{semQuantidade} sem quantidade</span>}
          <span className={`salvo ${gravando ? "gravando" : salvo ? "ok" : ""}`}>{gravando ? "Salvando…" : salvo ? <><Check size={13} /> Salvo</> : "Salvamento automático"}</span>
          <button className={`btn pequeno icone ${ajuda ? "ligado" : ""}`} onClick={() => setAjuda(!ajuda)} title="Atalhos do teclado"><Keyboard size={14} /></button>
        </span>
      </div>
      {ajuda && (
        <div className="atalhos">
          <span><kbd>Insert</kbd> lançar item</span><span><kbd>Enter</kbd> no item abre a quantidade na aba Quantidades</span>
          <span><kbd>F2</kbd> editar</span><span><kbd>Esc</kbd> cancela</span><span><kbd>↑</kbd><kbd>↓</kbd> mudar de linha</span><span><kbd>Alt</kbd>+<kbd>↑</kbd><kbd>↓</kbd> mover</span>
          <span><kbd>Ctrl</kbd>+<kbd>V</kbd> colar do Excel</span><span><kbd>Ctrl</kbd>+<kbd>D</kbd> duplicar</span><span><kbd>Delete</kbd> excluir</span><span><kbd>Ctrl</kbd>+<kbd>Z</kbd> desfaz a exclusão</span>
          <span>duplo clique na descrição ou no ×1 da etapa para editar · arraste a linha para trocar de etapa</span>
        </div>
      )}
      {erro && <div className="faixa erro">{erro}<button className="fechar" onClick={() => setErro(null)}><X size={14} /></button></div>}
      {orc.base === "SICRO" && <AvisoNaoIncluso orc={orc} setOrc={setOrc} />}
      {meta && soVenda.length > 0 && (
        <div className="faixa info" title={soVenda.map((l) => `${l.numero} ${l.descricao}`).join("\n")}>
          {soVenda.length === 1 ? "1 item da venda não está no meta" : `${soVenda.length} itens da venda não estão no meta`} ({soVenda.slice(0, 3).map((l) => l.numero).join(", ")}{soVenda.length > 3 ? "…" : ""}):
          a margem deles conta como 100%. Lance-os aqui se a HN vai executar.
        </div>
      )}

      <div className="grade" ref={grade} tabIndex={0} onKeyDown={teclado} onPaste={colou}>
        <table className="tabela planilha">
          <thead><tr>
            <th className="c-pega" /><th className="c-item">Item</th><th className="c-cod">Código</th><th>Descrição</th><th className="c-un">Un.</th>
            <th className="num c-qtd">Quantidade</th><th className="num c-val">Custo unit.</th>
            {meta
              ? <><th className="num c-tot">Custo meta</th><th className="num c-tot" title="Preço de venda da linha correspondente no orçamento de venda">Venda</th><th className="num c-margem" title="Margem = venda − meta, em % da venda">Margem</th></>
              : <><th className="num c-bdi">BDI</th><th className="num c-val">Preço unit.</th><th className="num c-tot">Total (R$)</th></>}
            <th className="num c-peso" title={meta ? "Peso no custo total da obra" : "Peso no preço total da obra"}>%</th><th className="c-acao" />
          </tr></thead>
          <tbody>
            {orc.linhas.map((l) => (
              <LinhaGrade key={l.id} l={l} sel={sel === l.id} campo={editando?.id === l.id ? editando.campo : null}
                inicial={editando?.id === l.id ? editando.inicial : undefined} peso={pesos.get(l.id) ?? ""} despachar={despachar} aoArrastar={aoArrastar}
                meta={meta} margem={margens.get(l.id)} />
            ))}
          </tbody>
        </table>
        {orc.linhas.length === 0 && (
          <div className="vazio-grande">
            <p><b>Orçamento vazio.</b> Comece pelas etapas, na ordem da obra (serviços preliminares, fundação, estrutura…). Depois lance os itens de cada uma com <kbd>Insert</kbd>.</p>
            <button className="btn primario" onClick={() => novoGrupo(false)}><FolderPlus size={16} /> Criar a primeira etapa</button>
          </div>
        )}
      </div>

      {desfazer && (
        <div className="aviso-flutuante" role="status">
          <span>Excluído: <b>{desfazer.descricao}</b></span>
          <button className="btn pequeno" onClick={restaurar}><Undo2 size={14} /> Desfazer</button>
          <button className="fechar" onClick={() => setDesfazer(null)} title="Dispensar"><X size={14} /></button>
        </div>
      )}

      {painel?.tipo === "adicionar" && (
        <Adicionar orc={orc} onde={selecionada ? `${selecionada.tipo === "grupo" ? "dentro de" : "abaixo de"} ${selecionada.numero} ${selecionada.descricao.length > 48 ? `${selecionada.descricao.slice(0, 48)}…` : selecionada.descricao}` : "na última etapa"}
          adicionar={adicionar} quantidade={(id, q) => {
            // no meta, o item que ficou ligado ao par da venda já veio com a quantidade da venda
            if (meta && porId.get(id)?.venda_id) setErro("Este item já existe na venda: a quantidade veio de lá. Para mudar, use a aba Quantidades.");
            else executar(obrasApi.editar(id, { quantidade: q }));
          }} fechar={() => { setPainel(null); grade.current?.focus(); }}
          novaHN={() => setPainel({ tipo: "hn", id: null })} />
      )}
      {painel?.tipo === "colar" && (
        <ColarExcel orc={orc} inicial={painel.texto} etapas={orc.linhas.filter((l) => l.tipo === "grupo")} etapaInicial={destino()?.pai_id ?? ""}
          colado={(o) => { setOrc(o); setPainel(null); setSalvo(true); grade.current?.focus(); }} fechar={() => { setPainel(null); grade.current?.focus(); }} />
      )}
      {painel?.tipo === "detalhe" && porId.get(painel.id) && (
        <Detalhe l={porId.get(painel.id)!} obra={obra} orc={orc} salvar={(dados) => executar(obrasApi.editar(painel.id, dados))} fechar={() => setPainel(null)}
          setOrc={setOrc} editarHN={(id) => setPainel({ tipo: "hn", id })} quantidades={() => paraQuantidades(porId.get(painel.id)!)} />
      )}
      {painel?.tipo === "hn" && (
        <EditorHN id={painel.id} orc={orc} licitacao={obra.modo === "licitacao"} fechar={() => setPainel(null)}
          salvo={() => obrasApi.orcamento(orc.id).then(setOrc)} />
      )}
    </div>
  );
}

const LinhaGrade = memo(function LinhaGrade({ l, sel, campo, inicial, peso, despachar, aoArrastar, meta, margem }: {
  l: Linha; sel: boolean; campo: Campo | null; inicial?: string; peso: string;
  despachar: (acao: Acao, id: string, valor?: string, campo?: Campo) => void; aoArrastar: (id: string) => void; meta: boolean; margem?: LinhaMargem;
}) {
  const grupo = l.tipo === "grupo";
  const zerado = !grupo && Number(l.quantidade) === 0;
  const celula = (c: Campo, valor: string, classe = "") => (
    <input className={`celula-edit ${classe}`} autoFocus defaultValue={inicial ?? valor} onFocus={(e) => inicial === undefined && e.target.select()}
      inputMode={c === "descricao" ? "text" : "decimal"} onClick={(e) => e.stopPropagation()}
      onBlur={(e) => despachar("confirmar", l.id, e.target.value)}
      onKeyDown={(e) => {
        if (e.key === "Enter") { e.preventDefault(); despachar("confirmar", l.id, e.currentTarget.value, c); }
        else if (e.key === "Escape") { e.preventDefault(); despachar("cancelar", l.id); }
        e.stopPropagation();
      }} />
  );
  return (
    <tr data-id={l.id} className={`${grupo ? `grupo n${l.nivel}` : "item"} ${sel ? "sel" : ""}`} onClick={() => despachar("selecionar", l.id)}
      draggable={!campo} onDragStart={() => aoArrastar(l.id)} onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); despachar("soltar", l.id); }}>
      <td className="c-pega" title="Arraste para mover"><GripVertical size={12} /></td>
      <td className="mono c-item">{l.numero}</td>
      <td className="mono c-cod">{l.origem ? <span title={`${l.origem.base} ${mesBR(l.origem.mes)} ${l.origem.uf} · ${REGIMES[l.origem.regime]}`}>{cod(l.origem.base, l.origem.codigo)}{l.origem.tipo === "INSUMO" && <span className="tag ins" title="Insumo lançado direto">I</span>}{l.preco_trocado && <span className="tag troca" title="Tem preço de insumo trocado neste orçamento (veja a aba Mercado)">$</span>}</span> : ""}</td>
      <td className="c-desc" title={campo ? undefined : l.descricao} style={{ paddingLeft: 10 + (l.nivel - 1) * 16 }} onDoubleClick={() => despachar("editar", l.id, undefined, "descricao")}>
        {campo === "descricao" ? celula("descricao", l.descricao) : <span className="duas-linhas">{l.descricao}</span>}
      </td>
      <td className="mono c-un">{grupo ? "" : l.unidade}</td>
      <td className={`num mono c-qtd ${grupo ? "" : "vai-qtd"} ${zerado ? "zerado" : ""}`} title={grupo ? undefined : "A quantidade se altera na aba Quantidades: clique para ir"}
        onClick={grupo || campo ? undefined : () => despachar("editar", l.id, undefined, "quantidade")}
        onDoubleClick={grupo ? () => despachar("editar", l.id, undefined, "multiplicador") : undefined}>
        {grupo
          ? (campo === "multiplicador" ? celula("multiplicador", l.multiplicador, "num") : <span className={l.multiplicador === "1" ? "vezes fraco" : "vezes"} title="Etapa multiplicada (ex.: 10 casas iguais): duplo clique para mudar">×{qtdSimples(l.multiplicador)}</span>)
          : (campo === "quantidade" ? celula("quantidade", (l.quantidade ?? "").replace(".", ","), "num")
            : <>{l.quantidades_local?.length ? <span className="tag comp" title="Quantidade distribuída por locais">L</span> : null}{zerado ? <span title="Falta a quantidade">▲ 0,00</span> : qtd(l.quantidade)}</>)}
      </td>
      <td className="num mono">{grupo ? "" : brl(l.custo_unitario ?? null)}</td>
      {meta ? (
        <>
          <td className="num mono c-tot">{brl(l.custo_total)}</td>
          <td className="num mono mudo">{margem ? brl(margem.venda) : <span title="Linha criada só no meta: não tem venda correspondente">—</span>}</td>
          <td className={`num mono c-margem ${margem && Number(margem.margem) < 0 ? "negativo" : ""}`} title={margem ? `Margem R$ ${brl(margem.margem)}` : undefined}>
            {margem?.margem_pct != null ? <>{Number(margem.margem) < 0 ? "■ " : ""}{pct(margem.margem_pct)}</> : "—"}</td>
        </>
      ) : (
        <>
          <td className="num mono c-bdi">{grupo ? "" : l.bdi_tipo === "nenhum" ? <span className="mudo">sem</span> : <>{pct(l.bdi)}{l.bdi_tipo === "diferenciado" && <span className="tag ins" title="BDI diferenciado">D</span>}</>}</td>
          <td className="num mono">{grupo ? "" : brl(l.preco_unitario ?? null)}</td>
          <td className="num mono c-tot">{brl(l.preco_total)}</td>
        </>
      )}
      <td className="num mono c-peso">{peso}</td>
      <td className="c-acao">{!grupo && <button className="btn-icone" title="Composição aberta, BDI e preço HN" onClick={(e) => { e.stopPropagation(); despachar("detalhe", l.id); }}><PanelRight size={14} /></button>}</td>
    </tr>
  );
});

const qtdSimples = (v: string) => Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 4 });

/** Busca na base e lança: digitar → ↓↑ escolhe → Enter lança → quantidade → Enter volta para a busca. */
/** Colar do Excel: o texto copiado (código e quantidade por linha) vira itens da etapa escolhida, com prévia. */
function ColarExcel({ orc, inicial, etapas, etapaInicial, colado, fechar }: {
  orc: Orcamento; inicial: string; etapas: Linha[]; etapaInicial: string; colado: (o: Orcamento) => void; fechar: () => void }) {
  const [texto, setTexto] = useState(inicial);
  const [etapa, setEtapa] = useState(etapaInicial || etapas[0]?.id || "");
  const [previa, setPrevia] = useState<PreviaColar | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  useEsc(fechar);
  useEffect(() => {
    if (!texto.trim() || !etapa) { setPrevia(null); return; }
    let vale = true;
    const espera = setTimeout(() => obrasApi.colar(orc.id, texto, etapa).then((p) => { if (vale) { setPrevia(p); setErro(null); } })
      .catch((e) => { if (vale) { setPrevia(null); setErro((e as Error).message); } }), 250);
    return () => { vale = false; clearTimeout(espera); };
  }, [texto, etapa, orc.id]);
  async function aplicar() {
    setOcupado(true);
    try { const r = await obrasApi.colar(orc.id, texto, etapa, true); if (r.orcamento) colado(r.orcamento); }
    catch (e) { setErro((e as Error).message); } finally { setOcupado(false); }
  }
  const r = previa?.resumo;
  return (
    <div className="veu" onMouseDown={(e) => { if (e.target === e.currentTarget) fechar(); }}>
      <div className="dialogo largo">
        <h2>Colar do Excel</h2>
        <p className="mudo">Copie na planilha as linhas com o <b>código</b> da composição (ou insumo) e a <b>quantidade</b> e cole aqui. As outras colunas são ignoradas. Nada entra antes de você conferir a prévia.</p>
        {etapas.length === 0 ? <div className="faixa atencao">▲ Crie uma etapa antes de colar os itens.</div> : (
          <div className="form">
            <label>Etapa que recebe os itens
              <select value={etapa} onChange={(e) => setEtapa(e.target.value)}>{etapas.map((g) => <option key={g.id} value={g.id}>{g.numero} {g.descricao}</option>)}</select></label>
            <label>Linhas copiadas
              <textarea autoFocus rows={previa ? 3 : 6} value={texto} onChange={(e) => setTexto(e.target.value)} spellCheck={false} className="mono"
                placeholder={"103328\t412,35\n87878\t824,70\n(cole aqui com Ctrl+V)"} /></label>
          </div>)}
        {erro && <div className="faixa erro">■ {erro}</div>}
        {previa && r && (
          <>
            <div className="pacote-resumo">
              <Estado tipo="ok">entram</Estado> <b className="mono">{r.entra}</b>
              {r.erro > 0 && <><Estado tipo="erro">com erro</Estado> <b className="mono">{r.erro}</b></>}
              {r.ignorada > 0 && <span className="mudo">{r.ignorada} linha(s) sem código ignorada(s)</span>}
            </div>
            {r.erro > 0 && <div className="faixa atencao">▲ Corrija as linhas com erro no texto acima (ou apague-as): com erro, nada é colado.</div>}
            <div className="tabela-rolagem colar-previa">
              <table className="tabela compacta">
                <thead><tr><th>Linha</th><th>Situação</th><th>Código</th><th>Serviço</th><th className="num">Quantidade</th><th className="num">Custo unit.</th></tr></thead>
                <tbody>{previa.linhas.map((l) => (
                  <tr key={l.n} className={l.situacao === "ignorada" ? "apagado" : ""}>
                    <td className="mono mudo">{l.n}</td>
                    <td>{l.situacao === "entra" ? <Estado tipo="ok">entra</Estado> : l.situacao === "erro" ? <Estado tipo="erro">erro</Estado> : <span className="mudo pequeno">ignorada</span>}</td>
                    <td className="mono">{l.codigo}</td>
                    <td>{l.descricao ? <span className="uma-linha" title={l.descricao}>{l.descricao}</span> : <span className="mudo pequeno">{l.texto}</span>}
                      {l.situacao !== "entra" && l.detalhe && <div className={l.situacao === "erro" ? "texto-erro pequeno" : "mudo pequeno"}>{l.detalhe}</div>}</td>
                    <td className="num mono">{l.quantidade ? `${qtd(l.quantidade)} ${l.unidade}` : ""}</td>
                    <td className="num mono">{l.custo_unitario ? brl(l.custo_unitario) : ""}</td></tr>))}</tbody>
              </table>
            </div>
          </>)}
        <div className="acoes">
          <button className="btn" onClick={fechar}>Cancelar</button>
          <button className="btn primario" disabled={ocupado || !r || r.entra === 0 || r.erro > 0} onClick={aplicar}>
            {ocupado ? "Colando…" : r && r.entra > 0 ? `Colar ${r.entra} ${r.entra === 1 ? "item" : "itens"} em ${previa!.etapa.slice(0, 28)}` : "Colar"}</button>
        </div>
      </div>
    </div>
  );
}

function Adicionar({ orc, onde, adicionar, quantidade, fechar, novaHN }: {
  orc: Orcamento; onde: string; adicionar: (origem: Lancavel) => Promise<Linha | null>;
  quantidade: (id: string, q: string) => void; fechar: () => void; novaHN: () => void;
}) {
  const [q, setQ] = useState("");
  const [tipo, setTipo] = useState<"composicao" | "insumo" | "hn">("composicao");
  const [achados, setAchados] = useState<Achado[]>([]);
  const [proprias, setProprias] = useState<ResumoHN[]>([]);
  useEffect(() => {
    if (tipo !== "hn") return;
    const t = setTimeout(() => hnApi.listar(q).then((l) => { setProprias(l.filter((c) => c.base === orc.base)); setFoco(0); }).catch(() => setProprias([])), 150);
    return () => clearTimeout(t);
  }, [q, tipo, orc.base]);
  const [foco, setFoco] = useState(0);
  const [lancado, setLancado] = useState<Linha | null>(null);
  const [qtdNova, setQtdNova] = useState("");
  const busca = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (tipo === "hn" || q.trim().length < 2) { setAchados([]); return; }
    const t = setTimeout(() => api.busca(q, tipo, orc.uf, orc.regime, orc.mes, orc.base).then((a) => { setAchados(a); setFoco(0); }).catch(() => setAchados([])), 200);
    return () => clearTimeout(t);
  }, [q, tipo, orc.uf, orc.regime, orc.mes, orc.base]);
  useEsc(fechar);
  const semPreco = (a: Achado) => a.valor == null || Number(a.valor) === 0;

  async function lancar(a: Achado) {
    if (semPreco(a)) return;
    const nova = await adicionar({ tipo: tipo === "insumo" ? "INSUMO" : "COMPOSICAO", codigo: a.codigo });
    if (nova) { setLancado(nova); setQtdNova(""); }
  }
  async function lancarHN(c: ResumoHN) {
    const nova = await adicionar({ tipo: "HN", composicao_hn_id: c.id });
    if (nova) { setLancado(nova); setQtdNova(""); }
  }
  const total = tipo === "hn" ? proprias.length : achados.length;
  function confirmarQuantidade() {
    if (lancado && qtdNova.trim()) quantidade(lancado.id, qtdNova.trim());
    setLancado(null); setQ(""); setAchados([]);
    setTimeout(() => busca.current?.focus(), 0);
  }

  return (
    <aside className="painel-lateral">
      <div className="painel-cab">
        <div><h2>Lançar item</h2><div className="mudo pequeno">{orc.base} {mesBR(orc.mes)} · {orc.uf} · {REGIMES[orc.regime]} — entra {onde}</div></div>
        <button className="fechar" onClick={fechar} title="Fechar (Esc)"><X size={18} /></button>
      </div>
      {lancado ? (
        <div className="lancado">
          <div className="estado ok">lançado em {lancado.numero}</div>
          <div className="forte">{lancado.descricao}</div>
          <div className="mono mudo">{cod(lancado.origem?.base, lancado.origem?.codigo)} · R$ {brl(lancado.custo_unitario ?? null)} / {lancado.unidade}</div>
          <label>Quantidade ({lancado.unidade})
            <input autoFocus className="mono num" inputMode="decimal" value={qtdNova} placeholder="0,00" onChange={(e) => setQtdNova(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); confirmarQuantidade(); } }} />
          </label>
          <div className="acoes"><button className="btn primario" onClick={confirmarQuantidade}>Confirmar e lançar outro</button>
            <span className="mudo pequeno"><kbd>Enter</kbd> confirma · pode deixar em branco e preencher depois na planilha</span></div>
        </div>
      ) : (
        <>
          <div className="barra-busca"><Search size={18} />
            <input ref={busca} autoFocus placeholder={orc.base === "SICRO" ? "Código ou palavras (ex.: concreto asfáltico faixa c, transporte basculante)" : "Código ou palavras (ex.: alvenaria 9x19x19)"} value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") { e.preventDefault(); setFoco(Math.min(foco + 1, total - 1)); }
                else if (e.key === "ArrowUp") { e.preventDefault(); setFoco(Math.max(foco - 1, 0)); }
                else if (e.key === "Enter" && tipo === "hn" && proprias[foco]) { e.preventDefault(); lancarHN(proprias[foco]); }
                else if (e.key === "Enter" && achados[foco]) { e.preventDefault(); lancar(achados[foco]); }
              }} />
          </div>
          <div className="filtros">
            <div className="segmentado">
              <button className={tipo === "composicao" ? "ativo" : ""} onClick={() => setTipo("composicao")}>Composições</button>
              <button className={tipo === "insumo" ? "ativo" : ""} onClick={() => setTipo("insumo")}>Insumos</button>
              <button className={tipo === "hn" ? "ativo" : ""} onClick={() => setTipo("hn")} title="Composições próprias da HN">Próprias HN</button>
            </div>
            <span className="mudo pequeno"><kbd>↓</kbd><kbd>↑</kbd> escolhe · <kbd>Enter</kbd> lança</span>
          </div>
          <table className="tabela compacta clicavel">
            <tbody>
              {achados.map((a, i) => (
                <tr key={a.codigo} onClick={() => lancar(a)} className={`${semPreco(a) ? "inativo" : ""} ${i === foco ? "sel" : ""}`}
                  title={semPreco(a) ? "Sem preço nesta referência: falta preço de algum insumo no estado" : "Lançar no orçamento"}>
                  <td className="mono">{cod(a.base, a.codigo)}</td>
                  <td><div>{a.descricao}</div><div className="mudo pequeno">{a.classe}</div></td>
                  <td className="mono">{a.unidade}</td>
                  <td className="num mono">{semPreco(a) ? "sem preço" : brl(a.valor)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {tipo === "hn" && (
            <>
              <table className="tabela compacta clicavel">
                <tbody>
                  {proprias.map((c, i) => (
                    <tr key={c.id} onClick={() => lancarHN(c)} className={i === foco ? "sel" : ""} title="Lançar no orçamento">
                      <td className="mono">{c.codigo}</td>
                      <td><div>{c.descricao}</div><div className="mudo pequeno">{c.origem ? `cópia de ${c.origem.base} ${cod(c.origem.base, c.origem.codigo)}` : "criada do zero"} · {c.motivo}</div></td>
                      <td className="mono">{c.unidade}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {proprias.length === 0 && <p className="mudo centro">Nenhuma composição própria {q ? "com esse nome" : "ainda"}.</p>}
              <div className="acoes centro"><button className="btn pequeno" onClick={novaHN}><Plus size={14} /> Nova composição HN</button>
                <span className="mudo pequeno">{orc.base === "SICRO" ? "Só aparecem as composições HN feitas com códigos do SICRO." : "Para adaptar uma oficial, lance-a e use “Personalizar” no detalhe do item."}</span></div>
            </>
          )}
          {tipo !== "hn" && q.trim().length < 2 && <p className="mudo centro">Digite pelo menos 2 letras ou o código da composição.</p>}
          {tipo !== "hn" && q.trim().length >= 2 && achados.length === 0 && <p className="mudo centro">Nada encontrado em {orc.base} {mesBR(orc.mes)}. Tente menos palavras ou procure em Insumos.</p>}
        </>
      )}
    </aside>
  );
}

function Detalhe({ l, obra, orc, salvar, fechar, setOrc, editarHN, quantidades }: {
  l: Linha; obra: Obra; orc: Orcamento; salvar: (dados: Record<string, unknown>) => void; fechar: () => void;
  setOrc: (o: Orcamento) => void; editarHN: (id: string) => void; quantidades: () => void;
}) {
  const [itens, setItens] = useState<ItemAnalitico[]>([]);
  const [copiando, setCopiando] = useState<{ motivo: string; justificativa: string; erro?: string } | null>(null);
  const exigeJustificativa = obra.modo === "licitacao" && orc.tipo === "venda";
  async function personalizar() {
    if (!copiando) return;
    try {
      const r = await obrasApi.personalizar(l.id, copiando.motivo, copiando.justificativa);
      setOrc(r.orcamento); setCopiando(null); editarHN(r.composicao_hn_id);
    } catch (e) { setCopiando({ ...copiando, erro: (e as Error).message }); }
  }
  const [empreita, setEmpreita] = useState<{ preco: string; fonte: string; motivo: string; justificativa: string; erro?: string } | null>(null);
  const [empreitaFeita, setEmpreitaFeita] = useState<string | null>(null);
  async function empreitar() {
    if (!empreita) return;
    try {
      const r = await obrasApi.empreitada(l.id, { preco: empreita.preco.replace(/\./g, "").replace(",", "."), fonte: empreita.fonte,
        motivo: empreita.motivo, justificativa: empreita.justificativa });
      setOrc(r.orcamento); setEmpreita(null);
      setEmpreitaFeita(`Saiu do item: ${r.retirados.map((x) => x.descricao.toLowerCase()).join("; ")}.`
        + (Number(r.mao_obra_restante) > 0 ? ` Continua R$ ${brl(r.mao_obra_restante)}/${l.unidade} de mão de obra dentro de auxiliares que são quase só material (ex.: preparo de argamassa).` : ""));
    } catch (e) { setEmpreita({ ...empreita, erro: (e as Error).message }); }
  }
  const [precoHN, setPrecoHN] = useState<{ custo: string; motivo: string; erro?: string } | null>(null);
  const podePrecoHN = !(obra.modo === "licitacao" && orc.tipo === "venda");
  async function gravarPrecoHN(dados: { custo_unitario?: string; motivo?: string; remover?: boolean }) {
    try { setOrc(await obrasApi.precoHN(l.id, dados)); setPrecoHN(null); }
    catch (e) { setPrecoHN({ custo: precoHN?.custo ?? "", motivo: precoHN?.motivo ?? "", erro: (e as Error).message }); }
  }
  const [sicro, setSicro] = useState<SicroAberta | null>(null);
  const ehSicro = l.origem?.base === "SICRO" && l.origem?.tipo === "COMPOSICAO";
  useEffect(() => {
    setSicro(null);
    if (ehSicro) obrasApi.sicro(l.id).then(setSicro).catch(() => setSicro(null));
    else obrasApi.analitico(l.id).then(setItens).catch(() => setItens([]));
  }, [l.id, ehSicro, l.origem?.mes, l.origem?.regime, l.origem?.codigo, l.custo_unitario]);
  const o = l.origem!;
  useEsc(fechar);
  return (
    <aside className="painel-lateral">
      <div className="painel-cab">
        <div>
          <div className="mono mudo">{l.numero} · {o.tipo === "HN" ? "Composição própria" : o.base} {cod(o.base, o.codigo)} · {o.uf} · {REGIMES[o.regime]} · {mesBR(o.mes)}</div>
          <h2>{l.descricao}</h2>
          <div className="total mono">R$ {brl(l.custo_unitario ?? null)} / {l.unidade}</div>
          <div className="mudo pequeno mono">material {brl(l.custo_material ?? null)} · mão de obra {brl(l.custo_mao_obra ?? null)} · equipamento {brl(l.custo_equipamento ?? null)}</div>
        </div>
        <button className="fechar" onClick={fechar}><X size={18} /></button>
      </div>

      {o.preco_hn ? (
        <div className="faixa info">● <b>Preço HN</b>: {o.preco_hn.motivo} <span className="mudo pequeno">(em {dataBR(o.preco_hn.em)}; custo da base era R$ {brl(o.preco_hn.antes)})</span>
          <button className="link" onClick={() => gravarPrecoHN({ remover: true })}>Voltar ao custo da base</button></div>
      ) : podePrecoHN && !precoHN && (
        <div className="acoes"><button className="btn pequeno" title="Informe o custo unitário que a HN considera correto (cotação, empreiteiro, obra anterior). A composição oficial não muda."
          onClick={() => setPrecoHN({ custo: (l.custo_unitario ?? "").replace(".", ","), motivo: "" })}><Pencil size={13} /> Informar preço HN</button></div>
      )}
      {precoHN && (
        <div className="form caixa">
          <p className="mudo pequeno">O custo unitário passa a ser o informado, repartido entre material, mão de obra e equipamento na proporção atual. Fica marcado como <b>preço HN</b>, com o motivo, e não volta ao da base sozinho.</p>
          <div className="form-linha">
            <label>Custo unitário (R$/{l.unidade})<input autoFocus className="num mono" inputMode="decimal" value={precoHN.custo} onChange={(e) => setPrecoHN({ ...precoHN, custo: e.target.value })} /></label>
            <label>De onde vem<input value={precoHN.motivo} placeholder="Ex.: empreiteiro de Teresina, dez/2026" onChange={(e) => setPrecoHN({ ...precoHN, motivo: e.target.value })} /></label>
          </div>
          {precoHN.erro && <div className="faixa erro">{precoHN.erro}</div>}
          <div className="acoes"><button className="btn pequeno primario" onClick={() => gravarPrecoHN({ custo_unitario: precoHN.custo.replace(/\./g, "").replace(",", "."), motivo: precoHN.motivo })}>Gravar preço HN</button>
            <button className="btn pequeno" onClick={() => setPrecoHN(null)}>Cancelar</button></div>
        </div>
      )}

      <div className="form">
        {orc.tipo !== "meta" && (
          <label>BDI do item
            <select value={l.bdi_tipo} onChange={(e) => salvar({ bdi_tipo: e.target.value })}>
              <option value="geral">Geral ({pct(orc.bdi.geral.bdi)})</option>
              <option value="diferenciado">Diferenciado — fornecimento ({pct(orc.bdi.diferenciado.bdi)})</option>
              <option value="nenhum">Sem BDI</option>
            </select>
          </label>
        )}
        <div className="caixa-qtd">
          <div><span className="mudo pequeno">Quantidade</span> <b className="mono">{qtd(l.quantidade)} {l.unidade}</b>
            {l.quantidades_local?.length ? <span className="tag comp" title="Quantidade distribuída por locais">L</span> : null}</div>
          {l.memoria && <div className="mudo pequeno">{l.memoria}</div>}
          <button className="btn pequeno" onClick={quantidades} title="Quantidade, memória de cálculo e locais ficam num só lugar">Alterar na aba Quantidades</button>
        </div>
      </div>

      <h3 className="secao">Composição aberta
        {o.tipo === "HN" && <button className="btn pequeno direita" onClick={() => editarHN(o.composicao_hn_id!)}><Pencil size={13} /> Editar {o.codigo}</button>}
        {o.tipo === "COMPOSICAO" && !ehSicro && !copiando && <button className="btn pequeno direita" title="Copia esta composição para uma composição própria HN, que você pode alterar (coeficientes, perdas, itens)"
          onClick={() => setCopiando({ motivo: "", justificativa: "" })}><Wrench size={13} /> Personalizar</button>}
        {o.tipo === "COMPOSICAO" && !ehSicro && !copiando && !empreita && <button className="btn pequeno" title="Troca a mão de obra da composição pelo preço do empreiteiro por unidade do serviço; material e equipamento continuam os da base"
          onClick={() => { setEmpreitaFeita(null); setEmpreita({ preco: "", fonte: "", motivo: "", justificativa: "" }); }}><HardHat size={13} /> Empreitada</button>}
      </h3>
      {empreitaFeita && <div className="faixa ok">● Mão de obra por empreitada. {empreitaFeita}<button className="fechar" onClick={() => setEmpreitaFeita(null)}><X size={14} /></button></div>}
      {empreita && (
        <div className="form caixa">
          <p className="mudo pequeno">O item passa a usar uma <b>composição própria HN</b>: a de {o.base} {cod(o.base, o.codigo)} sem a mão de obra (pedreiro, servente…),
            mais um item com o preço do empreiteiro. Material e equipamento continuam os da base. O outro orçamento da obra não muda.</p>
          <div className="form-linha">
            <label>Empreiteiro (R$/{l.unidade})<input autoFocus className="curto num mono" inputMode="decimal" placeholder="0,00" value={empreita.preco}
              onChange={(e) => setEmpreita({ ...empreita, preco: e.target.value })} /></label>
            <label className="cresce">Fonte (empreiteiro, proposta, data)<input value={empreita.fonte} placeholder="Ex.: José da Silva, proposta de 10/12/2026"
              onChange={(e) => setEmpreita({ ...empreita, fonte: e.target.value })} /></label>
          </div>
          <label>Motivo<input value={empreita.motivo} placeholder="Ex.: alvenaria por empreitada, como nas últimas obras" onChange={(e) => setEmpreita({ ...empreita, motivo: e.target.value })}
            onKeyDown={(e) => { if (e.key === "Enter" && !exigeJustificativa) empreitar(); }} /></label>
          {exigeJustificativa && (
            <label>Justificativa técnica (obrigatória em licitação)
              <textarea rows={2} value={empreita.justificativa} onChange={(e) => setEmpreita({ ...empreita, justificativa: e.target.value })} /></label>
          )}
          {empreita.erro && <div className="faixa erro">{empreita.erro}</div>}
          <div className="acoes"><button className="btn pequeno primario" onClick={empreitar}>Usar empreitada</button><button className="btn pequeno" onClick={() => setEmpreita(null)}>Cancelar</button></div>
        </div>
      )}
      {copiando && (
        <div className="form caixa">
          <p className="mudo pequeno">O item passa a usar uma <b>composição própria HN</b>, cópia de {o.base} {cod(o.base, o.codigo)}. A oficial não muda, e a origem fica registrada.</p>
          <label>Motivo (o que vai mudar e por quê)
            <input autoFocus value={copiando.motivo} placeholder="Ex.: perda de bloco medida nas obras da HN" onChange={(e) => setCopiando({ ...copiando, motivo: e.target.value })}
              onKeyDown={(e) => { if (e.key === "Enter" && !exigeJustificativa) personalizar(); }} />
          </label>
          {exigeJustificativa && (
            <label>Justificativa técnica (obrigatória em licitação)
              <textarea rows={2} value={copiando.justificativa} onChange={(e) => setCopiando({ ...copiando, justificativa: e.target.value })} />
            </label>
          )}
          {copiando.erro && <div className="faixa erro">{copiando.erro}</div>}
          <div className="acoes"><button className="btn pequeno primario" onClick={personalizar}>Criar cópia e editar</button><button className="btn pequeno" onClick={() => setCopiando(null)}>Cancelar</button></div>
        </div>
      )}
      {ehSicro ? (
        <>
          {sicro && <ComposicaoSicro c={sicro} aposTransporte={<LancarTransporte c={sicro} l={l} orc={orc} setOrc={setOrc} />} />}
          <p className="mudo pequeno">Preços da data-base em que o item foi orçado{l.preco_trocado ? "; os marcados com $ foram trocados neste orçamento (aba Mercado)" : ""}. Composição do SICRO não é copiada para composição HN
            (o custo depende da produção da equipe e do FIC): ajuste preços na aba Mercado ou monte uma composição HN usando esta como item. O Excel analítico traz estas contas com fórmulas.</p>
        </>
      ) : <>
      <table className="tabela compacta">
        <thead><tr><th>Item</th><th className="num">Coef.</th><th className="num">Preço</th><th className="num">Total</th></tr></thead>
        <tbody>
          {itens.map((i, n) => {
            const total = truncar2(i.coeficiente, i.preco);
            return (
              <tr key={n}>
                <td><span className={`tag ${i.tipo === "COMPOSICAO" ? "comp" : "ins"}`} title={i.tipo === "LIVRE" ? "Item próprio da HN" : undefined}>{i.tipo === "COMPOSICAO" ? "C" : i.tipo === "LIVRE" ? "H" : "I"}</span> <span className="mono mudo">{cod(o.base, i.codigo)}</span><div>{i.descricao}</div>
                  {i.fonte && <div className="mudo pequeno">Fonte: {i.fonte}</div>}</td>
                <td className="num mono">{Number(i.coeficiente).toLocaleString("pt-BR", { maximumFractionDigits: 7 })} {i.unidade}</td>
                <td className="num mono">{brl(i.preco)}{i.trocado ? <span className="tag troca" title={`Preço trocado neste orçamento${i.preco_oficial ? ` (oficial: ${brl(i.preco_oficial)})` : ""}`}>$</span>
                  : i.atribuido_sp ? <span className="sp" title="Sem coleta no estado: preço de São Paulo, como faz a Caixa">SP</span> : null}</td>
                <td className="num mono">{total == null ? "—" : brl(String(total))}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mudo pequeno">Preços da data-base em que o item foi orçado{l.preco_trocado ? "; os marcados com $ foram trocados neste orçamento (aba Mercado)" : ""}. O Excel analítico traz estas contas com fórmulas.</p>
      </>}
    </aside>
  );
}

/** SICRO: materiais que as composições consomem e o DNIT não precifica (ligantes betuminosos). Não estão no total. */
function AvisoNaoIncluso({ orc, setOrc }: { orc: Orcamento; setOrc: (o: Orcamento) => void }) {
  const [faltam, setFaltam] = useState<NaoIncluso[]>([]);
  const [lancando, setLancando] = useState<{ codigo: number; preco: string; fonte: string; erro?: string } | null>(null);
  useEffect(() => { obrasApi.naoIncluso(orc.id).then(setFaltam).catch(() => setFaltam([])); }, [orc.id, orc.totais.custo_total, orc.linhas.length]);
  if (!faltam.length) return null;
  const pendentes = faltam.filter((x) => Number(x.falta) > 0);
  const alvo = lancando && faltam.find((x) => x.codigo === lancando.codigo);
  async function lancar() {
    if (!lancando) return;
    try { setOrc(await obrasApi.lancarAquisicao(orc.id, { insumo: lancando.codigo, preco: lancando.preco.replace(",", "."), fonte: lancando.fonte })); setLancando(null); }
    catch (e) { setLancando({ ...lancando, erro: (e as Error).message }); }
  }
  return (
    <div className={`faixa coluna ${pendentes.length ? "atencao" : "info"}`}>
      <span><Estado tipo={pendentes.length ? "atencao" : "ok"}>{pendentes.length ? "fora do total" : "aquisição lançada"}</Estado>{" "}
        O SICRO não publica preço para {faltam.length === 1 ? "este material" : "estes materiais"}, que as composições consomem. A aquisição entra como item próprio, com preço e fonte; o transporte, pelo painel do serviço.</span>
      <div className="ligantes">
        {faltam.map((x) => (
          <span key={x.codigo} className="ligante" title={`Consumido em: ${x.itens.map((n) => `${n.numero} ${n.descricao}`).join(" · ")}`}>
            <b>{qtd(x.quantidade)} {x.unidade}</b> de {x.descricao} <span className="mono mudo">({cod("SICRO", x.codigo)})</span>
            {Number(x.adquirido) > 0 && <span className="mudo"> · lançado {qtd(x.adquirido)} {x.unidade}</span>}
            {Number(x.falta) > 0
              ? <button className="btn pequeno" onClick={() => setLancando({ codigo: x.codigo, preco: "", fonte: "" })}><Plus size={12} /> Lançar aquisição{Number(x.adquirido) > 0 ? ` (${qtd(x.falta)} ${x.unidade})` : ""}</button>
              : <Estado tipo="ok">ok</Estado>}
          </span>))}
      </div>
      {lancando && alvo && (
        <form className="form sup-nova" onSubmit={(e) => { e.preventDefault(); lancar(); }}>
          <label>Preço de aquisição (R$/{alvo.unidade})<input autoFocus inputMode="decimal" value={lancando.preco} onChange={(e) => setLancando({ ...lancando, preco: e.target.value })} placeholder="0,00" /></label>
          <label className="cresce">Fonte do preço<input value={lancando.fonte} onChange={(e) => setLancando({ ...lancando, fonte: e.target.value })} placeholder="ex.: ANP, preço médio de distribuição no PI, 07/2026" /></label>
          <button className="btn primario" disabled={!lancando.preco.trim() || !lancando.fonte.trim()}>Lançar {qtd(alvo.falta)} {alvo.unidade}</button>
          <button type="button" className="btn" onClick={() => setLancando(null)}>Cancelar</button>
          {lancando.erro && <span className="texto-erro pequeno">{lancando.erro}</span>}
        </form>)}
    </div>
  );
}

const VIAS: Record<"pav" | "rp" | "ln", string> = { pav: "rodovia pavimentada", rp: "revestimento primário", ln: "leito natural" };

/** O SICRO deixa o transporte fora do custo do serviço. Aqui ele vira item do orçamento: quantidade do serviço × t por unidade × DMT. */
function LancarTransporte({ c, l, orc, setOrc }: { c: SicroAberta; l: Linha; orc: Orcamento; setOrc: (o: Orcamento) => void }) {
  const [dmt, setDmt] = useState("");
  const [via, setVia] = useState<"pav" | "rp" | "ln">("pav");
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro"; texto: string } | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const quantidade = Number(l.quantidade ?? 0);
  const km = Number(dmt.replace(",", "."));
  const lancaveis = c.transporte.filter((x) => x[via] != null);
  const tkm = (x: (typeof lancaveis)[number]) => Math.round(quantidade * Number(x.quantidade) * km * 100) / 100;
  const n = (v: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
  const pronto = quantidade > 0 && km > 0 && lancaveis.length > 0;

  async function lancar() {
    setOcupado(true); setAviso(null);
    try {
      let ultimo: Orcamento | null = null;
      for (const x of lancaveis) {
        ultimo = await obrasApi.inserir(orc.id, {
          tipo: "item", pai_id: l.pai, quantidade: String(tkm(x)), origem: { tipo: "COMPOSICAO", codigo: x[via] },
          descricao: `Transporte de ${x.descricao.toLowerCase()} — ${VIAS[via]}, DMT ${n(km)} km`,
          memoria: `${n(quantidade)} ${l.unidade} do item ${l.numero} × ${n(Number(x.quantidade))} t/${l.unidade} × ${n(km)} km = ${n(tkm(x))} t·km`,
        });
      }
      if (ultimo) setOrc(ultimo);
      setAviso({ tipo: "ok", texto: `${lancaveis.length === 1 ? "Transporte lançado" : `${lancaveis.length} transportes lançados`} na mesma etapa, com a memória de cálculo. Se a quantidade deste item mudar, ajuste a do transporte.` });
    } catch (e) { setAviso({ tipo: "erro", texto: (e as Error).message }); }
    finally { setOcupado(false); }
  }

  return (
    <div className="form caixa transporte">
      <div className="form-linha">
        <label>Distância média de transporte (km)
          <input className="curto num mono" inputMode="decimal" placeholder="0" value={dmt} onChange={(e) => setDmt(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && pronto && !ocupado) lancar(); }} /></label>
        <label>Tipo de via
          <select value={via} onChange={(e) => setVia(e.target.value as "pav" | "rp" | "ln")}>{Object.entries(VIAS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      </div>
      {quantidade <= 0 ? <p className="mudo pequeno">▲ Preencha antes a quantidade deste item: o transporte é calculado a partir dela.</p>
        : km > 0 && lancaveis.map((x, i) => (
          <p className="mudo pequeno mono" key={i}>{n(quantidade)} {l.unidade} × {n(Number(x.quantidade))} t × {n(km)} km = <b>{n(tkm(x))} t·km</b> · composição {cod("SICRO", x[via])}</p>
        ))}
      {aviso && <div className={`faixa ${aviso.tipo}`}>{aviso.texto}</div>}
      <div className="acoes"><button className="btn pequeno primario" disabled={!pronto || ocupado} onClick={lancar}><Truck size={13} /> Lançar transporte no orçamento</button></div>
    </div>
  );
}

/** Esc fecha o painel lateral, onde quer que esteja o foco. */
export function useEsc(fechar: () => void) {
  const atual = useRef(fechar);
  atual.current = fechar;
  useEffect(() => {
    const ouvir = (e: KeyboardEvent) => { if (e.key === "Escape") atual.current(); };
    window.addEventListener("keydown", ouvir);
    return () => window.removeEventListener("keydown", ouvir);
  }, []);
}
