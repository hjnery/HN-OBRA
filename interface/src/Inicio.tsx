import { useEffect, useState } from "react";
import { ArrowRight, Bell, Database, HardHat } from "lucide-react";
import { api, brl, mesBR, obrasApi, type Obra, type Referencia } from "./api";
import Estado from "./Estado";

export default function Inicio({ irPara }: { irPara: (destino: string) => void }) {
  const [refs, setRefs] = useState<Referencia[] | null>(null);
  const [obras, setObras] = useState<Obra[]>([]);
  useEffect(() => {
    api.referencias().then(setRefs).catch(() => setRefs([]));
    obrasApi.listar().then(setObras).catch(() => setObras([]));
  }, []);
  // uma linha por base: a referência mais recente, de preferência a do Piauí
  const emUso = [...new Set((refs ?? []).map((r) => r.base))].sort().reverse().map((b) => {
    const daBase = refs!.filter((r) => r.base === b && !r.calculado);
    return daBase.find((r) => r.uf === "PI" && r.mes === daBase[0].mes) ?? daBase[0];
  }).filter(Boolean);
  const pendentes = obras.filter((o) => o.pendente_revisao);

  return (
    <div className="pagina">
      <header className="pagina-topo">
        <div>
          <h1>Bom trabalho, Henrique</h1>
          <p className="sub">Orçamento, planejamento e suprimentos de obras da HN Engenharia.</p>
        </div>
      </header>
      <div className="grade-inicio">
        <section className="cartao">
          <div className="cartao-titulo"><Bell size={16} /> Pendências</div>
          {refs && refs.length === 0 && (
            <button className="pendencia" onClick={() => irPara("bases")}>
              <Estado tipo="atencao">ação</Estado> Importar a primeira base (SINAPI ou SICRO) <ArrowRight size={14} />
            </button>
          )}
          {pendentes.map((o) => (
            <button className="pendencia" key={o.id} onClick={() => irPara(`obra/${o.id}/revisoes`)}>
              <Estado tipo="atencao">revisão</Estado> {o.nome}: alterações não emitidas <ArrowRight size={14} />
            </button>
          ))}
          {refs && refs.length > 0 && pendentes.length === 0 && <p className="mudo">Nenhuma pendência.</p>}
        </section>
        <section className="cartao destaque" onClick={() => irPara("bases")} role="button">
          <div className="cartao-titulo"><Database size={16} /> Base em uso</div>
          {emUso.length ? emUso.map((u) => (
            <div key={u.base}>
              <div className="numero-grande mono">{u.base} {mesBR(u.mes)}</div>
              <p className="mudo">{[...new Set(refs!.filter((r) => r.base === u.base && r.mes === u.mes).map((r) => r.uf))].join(", ")} · {u.conferidas.toLocaleString("pt-BR")} composições conferidas no {u.uf}</p>
            </div>
          )) : <p className="mudo">Nenhuma base importada.</p>}
        </section>
        <section className="cartao">
          <div className="cartao-titulo"><HardHat size={16} /> Obras recentes</div>
          {obras.length === 0 ? <button className="pendencia" onClick={() => irPara("obras")}>Criar a primeira obra <ArrowRight size={14} /></button> : obras.slice(0, 5).map((o) => (
            <button className="pendencia" key={o.id} onClick={() => irPara(`obra/${o.id}/orcamento`)}>
              <span className="cresce">{o.nome}</span><span className="mono">R$ {brl(o.preco_total ?? null)}</span><ArrowRight size={14} />
            </button>
          ))}
        </section>
      </div>
    </div>
  );
}
