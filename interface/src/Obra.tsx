import { useCallback, useEffect, useState } from "react";
import { ChevronLeft, Target } from "lucide-react";
import { brl, estabilizar, mesBR, MODOS, obrasApi, pct, REGIMES, type Margem, type Obra, type Orcamento } from "./api";
import Estado from "./Estado";
import Bdi from "./obra/Bdi";
import Dados from "./obra/Dados";
import Equipe from "./obra/Equipe";
import LinhaBalanco from "./obra/LinhaBalanco";
import Acompanhamento from "./obra/Acompanhamento";
import CurtoPrazo from "./obra/CurtoPrazo";
import CaminhoCritico from "./obra/CaminhoCritico";
import FisicoFinanceiro from "./obra/FisicoFinanceiro";
import Mercado from "./obra/Mercado";
import OrcamentoGrade from "./obra/Orcamento";
import Planejamento from "./obra/Planejamento";
import Projeto from "./obra/Projeto";
import Quantidades from "./obra/Quantidades";
import { PEDIDO_DA_BUSCA } from "./BuscaGeral";
import ResumoObra from "./obra/Resumo";
import Relatorios from "./obra/Relatorios";
import Revisoes from "./obra/Revisoes";
import Suprimentos from "./obra/Suprimentos";

export const ABAS: { id: string; rotulo: string; fase?: string; grupo: string; curto?: string }[] = [
  { id: "projeto", rotulo: "Projeto e contexto", grupo: "Projeto e contexto" },
  { id: "resumo", rotulo: "Resumo", grupo: "Resumo" },
  { id: "quantidades", rotulo: "Quantidades", grupo: "Orçamento" },
  { id: "orcamento", rotulo: "Orçamento de venda", curto: "Venda", grupo: "Orçamento" },
  { id: "meta", rotulo: "Orçamento meta", curto: "Meta", grupo: "Orçamento" },
  { id: "mercado", rotulo: "Mercado", grupo: "Orçamento" },
  { id: "bdi", rotulo: "BDI e encargos", grupo: "Orçamento" },
  { id: "revisoes", rotulo: "Revisões", grupo: "Orçamento" },
  { id: "planejamento", rotulo: "Planejamento", curto: "Cronograma", grupo: "Planejamento" },
  { id: "critico", rotulo: "Caminho crítico", grupo: "Planejamento" },
  { id: "fisico", rotulo: "Físico-financeiro", grupo: "Planejamento" },
  { id: "equipe", rotulo: "Equipe", grupo: "Planejamento" },
  { id: "linha-balanco", rotulo: "Linha de balanço", grupo: "Planejamento" },
  { id: "analise", rotulo: "Análise do cronograma", curto: "Análise", grupo: "Planejamento" },
  { id: "curto-prazo", rotulo: "Curto prazo", grupo: "Planejamento" },
  { id: "acompanhamento", rotulo: "Acompanhamento", grupo: "Planejamento" },
  { id: "suprimentos", rotulo: "Suprimentos", grupo: "Suprimentos" },
  { id: "relatorios", rotulo: "Relatórios", grupo: "Relatórios" },
  { id: "dados", rotulo: "Dados da obra", grupo: "Dados da obra" },
];
const GRUPOS = [...new Set(ABAS.map((a) => a.grupo))];

export default function ObraTela({ id, aba, ir }: { id: string; aba: string; ir: (destino: string) => void }) {
  const [obra, setObra] = useState<Obra | null>(null);
  const [orc, definirOrc] = useState<Orcamento | null>(null);
  const [meta, definirMeta] = useState<Orcamento | null>(null);
  const [margem, setMargem] = useState<Margem | null>(null);
  const [qual, setQual] = useState<"venda" | "meta">("venda"); // orçamento mostrado em Revisões e Relatórios
  const setOrc = useCallback((o: Orcamento | null) => definirOrc((antes) => (o ? estabilizar(antes, o) : null)), []);
  const setMeta = useCallback((o: Orcamento | null) => definirMeta((antes) => (o ? estabilizar(antes, o) : null)), []);
  const [erro, setErro] = useState<string | null>(null);
  const [criando, setCriando] = useState(false);

  const carregar = useCallback(async () => {
    try {
      const o = await obrasApi.obter(id);
      setObra(o);
      const venda = o.orcamentos.find((x) => x.tipo === "venda"), m = o.orcamentos.find((x) => x.tipo === "meta");
      if (venda) setOrc(await obrasApi.orcamento(venda.id));
      setMeta(m ? await obrasApi.orcamento(m.id) : null);
    } catch (e) { setErro((e as Error).message); }
  }, [id, setOrc, setMeta]);
  useEffect(() => { setObra(null); setOrc(null); setMeta(null); setMargem(null); carregar(); }, [carregar, setOrc, setMeta]);
  // a margem acompanha qualquer mudança na venda ou no meta
  useEffect(() => { if (meta && orc) obrasApi.margem(id).then(setMargem).catch(() => setMargem(null)); else setMargem(null); }, [id, orc, meta]);

  async function criarMeta() {
    setCriando(true);
    try { await obrasApi.criarMeta(id); await carregar(); } catch (e) { setErro((e as Error).message); } finally { setCriando(false); }
  }

  /** A quantidade se muda só na aba Quantidades: abre a aba já no item (no meta, pelo item da venda de que nasceu). */
  function irQuantidades(item: string, alt?: string) {
    try { sessionStorage.setItem(PEDIDO_DA_BUSCA, JSON.stringify({ item, ...(alt ? { alt } : {}) })); } catch { /* sem armazenamento */ }
    ir(`obra/${id}/quantidades`);
  }

  if (erro) return <div className="pagina"><div className="faixa erro">{erro}</div><button className="btn" onClick={() => ir("obras")}>Voltar para Obras</button></div>;
  if (!obra || !orc) return <div className="pagina mudo">Abrindo a obra…</div>;
  const t = orc.totais;
  const area = obra.area ? Number(obra.area) : 0;
  const escolhido = qual === "meta" && meta ? meta : orc;
  const seletor = meta && (
    <div className="seletor-orc">
      <span className="mudo">Orçamento:</span>
      <span className="segmentado normal">
        <button className={escolhido === orc ? "ativo" : ""} onClick={() => setQual("venda")}>Venda</button>
        <button className={escolhido === meta ? "ativo" : ""} onClick={() => setQual("meta")}>Meta</button>
      </span>
    </div>
  );

  return (
    <div className="obra">
      <header className="obra-topo">
        <button className="voltar" onClick={() => ir("obras")}><ChevronLeft size={16} /> Obras</button>
        <div className="obra-titulo">
          <h1>{obra.nome}</h1>
          <div className="obra-meta">
            <span className={`chip ${obra.modo === "licitacao" ? "licitacao" : ""}`} title={obra.modo === "licitacao" ? "Preço de referência pela base oficial (art. 23, § 2º, Lei 14.133/2021)" : undefined}>{MODOS[obra.modo]}</span>
            <span className="mono">{orc.base} {mesBR(orc.mes)} · {orc.uf} · {REGIMES[orc.regime]}</span>
            {orc.revisao && <span className="mono forte">{orc.revisao}</span>}
            {orc.pendente_revisao
              ? <button className="estado atencao clicavel" title="Ir para Revisões e emitir" onClick={() => { setQual("venda"); ir(`obra/${id}/revisoes`); }}>{orc.revisao ? "alterações não emitidas" : "revisão ainda não emitida"}</button>
              : orc.revisao && <Estado tipo="ok">emitida</Estado>}
          </div>
        </div>
      </header>
      <nav className="abas">
        {GRUPOS.map((g) => {
          const dentro = ABAS.filter((a) => a.grupo === g && !a.fase);
          const ativo = dentro.some((a) => a.id === aba);
          const ultima = (() => { try { return localStorage.getItem(`aba-${g}`); } catch { return null; } })();
          const destino = dentro.find((a) => a.id === ultima) ?? dentro[0];
          return (
            <button key={g} className={ativo ? "ativo" : ""} onClick={() => ir(`obra/${id}/${destino.id}`)}>
              {g}{g === "Orçamento" && !meta && <span className="ponto-novo" title="Orçamento meta ainda não criado" />}</button>);
        })}
      </nav>
      {(() => {
        const atual = ABAS.find((a) => a.id === aba);
        const irmas = atual ? ABAS.filter((a) => a.grupo === atual.grupo && !a.fase) : [];
        if (irmas.length < 2) return null;
        try { localStorage.setItem(`aba-${atual!.grupo}`, aba); } catch { /* sem armazenamento */ }
        return (
          <nav className="subabas">
            {irmas.map((a) => (
              <button key={a.id} className={aba === a.id ? "ativo" : ""} onClick={() => ir(`obra/${id}/${a.id}`)}>
                {a.curto ?? a.rotulo}{a.id === "meta" && !meta && <span className="ponto-novo" title="Ainda não criado" />}</button>))}
          </nav>);
      })()}
      <div className="obra-corpo">
        {aba === "projeto" && <Projeto obra={obra} recarregar={carregar} irPara={ir} />}
        {aba === "resumo" && <ResumoObra key={`${orc.totais.preco_total}-${meta?.totais.custo_total ?? ""}`} obra={obra} recarregar={carregar} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "dados" && <Dados obra={obra} setObra={setObra} recarregar={carregar} sair={() => ir("obras")} />}
        {aba === "quantidades" && <Quantidades obra={obra} setVenda={setOrc} setMeta={setMeta} />}
        {aba === "orcamento" && <OrcamentoGrade orc={orc} setOrc={setOrc} obra={obra} irQuantidades={irQuantidades} />}
        {aba === "meta" && (meta
          ? <OrcamentoGrade orc={meta} setOrc={setMeta} obra={obra} margem={margem} irQuantidades={irQuantidades} />
          : (
            <div className="pagina-aba">
              <section className="cartao intro">
                <div className="cartao-titulo"><Target size={16} /> Orçamento meta: o custo que a HN pretende gastar de fato</div>
                <p>O orçamento de venda é o preço para o cliente (base oficial + BDI). O <b>meta</b> nasce como cópia dele, sem BDI, e recebe os ajustes da HN:
                  preço de mercado dos insumos, perdas e produtividades próprias, quantidades de compra. É o meta que vai comandar compras, cronograma e controle.</p>
                <ul className="lista-simples">
                  <li>Mexer no meta <b>nunca altera</b> o orçamento de venda.</li>
                  <li>A margem (venda − meta) aparece por item, por etapa e no rodapé.</li>
                  <li>Crie quando a venda estiver razoavelmente fechada: itens lançados na venda depois disso precisam ser lançados também no meta.</li>
                </ul>
                <div className="acoes">
                  <button className="btn primario" disabled={criando || orc.linhas.length === 0} onClick={criarMeta}>{criando ? "Criando…" : "Criar orçamento meta a partir da venda"}</button>
                  {orc.linhas.length === 0 && <span className="mudo pequeno">Lance primeiro os itens do orçamento de venda.</span>}
                </div>
              </section>
            </div>
          ))}
        {aba === "mercado" && <Mercado obra={obra} venda={orc} meta={meta} setVenda={setOrc} setMeta={setMeta} />}
        {aba === "bdi" && <Bdi orc={orc} setOrc={setOrc} obra={obra} />}
        {aba === "planejamento" && <Planejamento obra={obra} temMeta={!!meta} irParaMeta={() => ir(`obra/${id}/meta`)} />}
        {(aba === "critico" || aba === "analise") && <CaminhoCritico obra={obra} vista={aba} versao={meta ?? orc} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "equipe" && <Equipe obra={obra} temMeta={!!meta} versao={meta ?? orc} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "linha-balanco" && <LinhaBalanco obra={obra} versao={meta ?? orc} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "curto-prazo" && <CurtoPrazo obra={obra} versao={meta ?? orc} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "acompanhamento" && <Acompanhamento obra={obra} versao={meta ?? orc} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "fisico" && <FisicoFinanceiro obra={obra} temMeta={!!meta} versao={meta ?? orc} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "suprimentos" && <Suprimentos obra={obra} temMeta={!!meta} versao={meta ?? orc} irPara={(a) => ir(`obra/${id}/${a}`)} />}
        {aba === "revisoes" && <>{seletor}<Revisoes key={escolhido.id} orc={escolhido} setOrc={escolhido === orc ? setOrc : setMeta} /></>}
        {aba === "relatorios" && <>{seletor}<Relatorios key={escolhido.id} orc={escolhido} temMeta={!!meta} /></>}
      </div>
      <footer className="rodape-totais">
        <div><span>Custo direto</span><b className="mono">{brl(t.custo_total)}</b></div>
        <div><span>BDI ({pct(orc.bdi.geral.bdi)})</span><b className="mono">{brl(t.valor_bdi)}</b></div>
        {!margem && <div><span>Mão de obra</span><b className="mono">{brl(t.preco_total_mao_obra)}</b></div>}
        {!margem && <div><span>Material e equip.</span><b className="mono">{brl(t.preco_total_material)}</b></div>}
        {area > 0 && <div><span>Venda por m²</span><b className="mono">{brl(String(Number(t.preco_total) / area))}</b></div>}
        {margem && <div className="separado"><span>Custo meta</span><b className="mono">{brl(margem.meta)}</b></div>}
        {margem && <div title="Preço de venda menos custo meta. Não é o lucro: daqui ainda saem as despesas indiretas e os tributos (veja o lucro previsto na aba Resumo)."><span>Venda − meta ({pct(margem.margem_pct)})</span><b className={`mono ${Number(margem.margem) < 0 ? "negativo" : "positivo"}`}>{Number(margem.margem) < 0 ? "■ " : "● "}{brl(margem.margem)}</b></div>}
        <div className="principal"><span>Preço de venda</span><b className="mono">R$ {brl(t.preco_total)}</b></div>
      </footer>
    </div>
  );
}
