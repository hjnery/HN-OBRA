import { useCallback, useEffect, useState } from "react";
import { ChevronLeft } from "lucide-react";
import { brl, estabilizar, mesBR, MODOS, obrasApi, pct, REGIMES, type Obra, type Orcamento } from "./api";
import Estado from "./Estado";
import Bdi from "./obra/Bdi";
import Dados from "./obra/Dados";
import OrcamentoGrade from "./obra/Orcamento";
import Relatorios from "./obra/Relatorios";
import Revisoes from "./obra/Revisoes";

export const ABAS: { id: string; rotulo: string; fase?: string }[] = [
  { id: "orcamento", rotulo: "Orçamento de venda" }, { id: "dados", rotulo: "Dados da obra" },
  { id: "meta", rotulo: "Orçamento meta", fase: "Fase 3" }, { id: "mercado", rotulo: "Mercado", fase: "Fase 3" },
  { id: "bdi", rotulo: "BDI e encargos" }, { id: "planejamento", rotulo: "Planejamento", fase: "Fase 5" },
  { id: "fisico", rotulo: "Físico-financeiro", fase: "Fase 5" }, { id: "suprimentos", rotulo: "Suprimentos", fase: "Fase 6" },
  { id: "revisoes", rotulo: "Revisões" }, { id: "relatorios", rotulo: "Relatórios" },
];

export default function ObraTela({ id, aba, ir }: { id: string; aba: string; ir: (destino: string) => void }) {
  const [obra, setObra] = useState<Obra | null>(null);
  const [orc, definirOrc] = useState<Orcamento | null>(null);
  const setOrc = useCallback((o: Orcamento | null) => definirOrc((antes) => (o ? estabilizar(antes, o) : null)), []);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    try {
      const o = await obrasApi.obter(id);
      setObra(o);
      const venda = o.orcamentos.find((x) => x.tipo === "venda");
      if (venda) setOrc(await obrasApi.orcamento(venda.id));
    } catch (e) { setErro((e as Error).message); }
  }, [id]);
  useEffect(() => { setObra(null); setOrc(null); carregar(); }, [carregar]);

  if (erro) return <div className="pagina"><div className="faixa erro">{erro}</div><button className="btn" onClick={() => ir("obras")}>Voltar para Obras</button></div>;
  if (!obra || !orc) return <div className="pagina mudo">Abrindo a obra…</div>;
  const t = orc.totais;
  const area = obra.area ? Number(obra.area) : 0;

  return (
    <div className="obra">
      <header className="obra-topo">
        <button className="voltar" onClick={() => ir("obras")}><ChevronLeft size={16} /> Obras</button>
        <div className="obra-titulo">
          <h1>{obra.nome}</h1>
          <div className="obra-meta">
            <span className="chip">{MODOS[obra.modo]}</span>
            <span className="mono">{orc.base} {mesBR(orc.mes)} · {orc.uf} · {REGIMES[orc.regime]}</span>
            {orc.revisao && <span className="mono forte">{orc.revisao}</span>}
            {orc.pendente_revisao
              ? <button className="estado atencao clicavel" title="Ir para Revisões e emitir" onClick={() => ir(`obra/${id}/revisoes`)}>{orc.revisao ? "alterações não emitidas" : "revisão ainda não emitida"}</button>
              : orc.revisao && <Estado tipo="ok">emitida</Estado>}
          </div>
        </div>
      </header>
      <nav className="abas">
        {ABAS.filter((a) => !a.fase).map((a) => (
          <button key={a.id} className={aba === a.id ? "ativo" : ""} onClick={() => ir(`obra/${id}/${a.id}`)}>{a.rotulo}</button>
        ))}
        <span className="abas-futuras" title={ABAS.filter((a) => a.fase).map((a) => `${a.rotulo} (${a.fase})`).join(" · ")}>
          + {ABAS.filter((a) => a.fase).length} abas nas próximas fases</span>
      </nav>
      <div className="obra-corpo">
        {aba === "dados" && <Dados obra={obra} setObra={setObra} recarregar={carregar} sair={() => ir("obras")} />}
        {aba === "orcamento" && <OrcamentoGrade orc={orc} setOrc={setOrc} obra={obra} />}
        {aba === "bdi" && <Bdi orc={orc} setOrc={setOrc} obra={obra} />}
        {aba === "revisoes" && <Revisoes orc={orc} setOrc={setOrc} />}
        {aba === "relatorios" && <Relatorios orc={orc} />}
      </div>
      <footer className="rodape-totais">
        <div><span>Custo direto</span><b className="mono">{brl(t.custo_total)}</b></div>
        <div><span>BDI ({pct(orc.bdi.geral.bdi)})</span><b className="mono">{brl(t.valor_bdi)}</b></div>
        <div><span>Mão de obra</span><b className="mono">{brl(t.preco_total_mao_obra)}</b></div>
        <div><span>Material e equip.</span><b className="mono">{brl(t.preco_total_material)}</b></div>
        {area > 0 && <div><span>Por m²</span><b className="mono">{brl(String(Number(t.preco_total) / area))}</b></div>}
        <div className="principal"><span>Preço de venda</span><b className="mono">R$ {brl(t.preco_total)}</b></div>
      </footer>
    </div>
  );
}
