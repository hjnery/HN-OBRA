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
  const ultimo = refs?.find((r) => r.uf === "PI" && r.mes === refs[0].mes) ?? refs?.[0];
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
              <Estado tipo="atencao">ação</Estado> Importar a primeira base SINAPI <ArrowRight size={14} />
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
          {ultimo ? (
            <>
              <div className="numero-grande mono">SINAPI {mesBR(ultimo.mes)}</div>
              <p className="mudo">{[...new Set(refs!.filter((r) => r.mes === ultimo.mes).map((r) => r.uf))].join(", ")} · {ultimo.conferidas.toLocaleString("pt-BR")} composições conferidas no {ultimo.uf}</p>
            </>
          ) : <p className="mudo">Nenhuma base importada.</p>}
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
