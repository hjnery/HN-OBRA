import { useEffect, useState } from "react";
import { ArrowRight, Bell, Database } from "lucide-react";
import { api, mesBR, type Referencia } from "./api";

export default function Inicio({ irPara }: { irPara: (t: "bases") => void }) {
  const [refs, setRefs] = useState<Referencia[] | null>(null);
  useEffect(() => { api.referencias().then(setRefs).catch(() => setRefs([])); }, []);
  const ultimo = refs?.find((r) => r.uf === "PI" && r.mes === refs[0].mes) ?? refs?.[0];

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
          {refs && refs.length === 0 ? (
            <button className="pendencia" onClick={() => irPara("bases")}>
              <span className="estado atencao">ação</span> Importar a primeira base SINAPI <ArrowRight size={14} />
            </button>
          ) : <p className="mudo">Nenhuma pendência.</p>}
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
      </div>
    </div>
  );
}
