import { CalendarClock, ShoppingCart, Wallet } from "lucide-react";
import type { Painel, Sinal } from "./api";
import Estado from "./Estado";

const COR = { ok: "ok", atencao: "atencao", problema: "erro" } as const;
export const FASE = { orcamento: "em orçamento", planejada: "planejada", em_obra: "em obra" } as const;

/** Os três sinais da obra (prazo, custo, compras e restrições), cada um com cor + forma e a aba onde agir. */
export default function Sinais({ p, irPara, compacto = false }: { p: Painel; irPara: (aba: string) => void; compacto?: boolean }) {
  const itens: [string, Sinal, JSX.Element][] = [
    ["Prazo", p.prazo, <CalendarClock size={14} key="p" />],
    ["Custo", p.custo, <Wallet size={14} key="c" />],
    ["Compras e restrições", p.compras, <ShoppingCart size={14} key="s" />],
  ];
  if (compacto) {
    return (
      <span className="sinais-compactos">
        {itens.map(([rotulo, s]) => (
          <span key={rotulo} title={`${rotulo}: ${s.valor} — ${s.texto}`}>
            {s.estado ? <Estado tipo={COR[s.estado]}>{rotulo.split(" ")[0].toLowerCase()}</Estado> : <span className="mudo pequeno">— {rotulo.split(" ")[0].toLowerCase()}</span>}
          </span>))}
      </span>
    );
  }
  return (
    <div className="sinais">
      {itens.map(([rotulo, s, icone]) => (
        <button key={rotulo} className={`sinal ${s.estado ?? "nenhum"}`} onClick={() => irPara(s.aba)} title="Abrir onde agir">
          <span className="sinal-rotulo">{icone} {rotulo}</span>
          <b>{s.estado ? <Estado tipo={COR[s.estado]}>{s.valor}</Estado> : <span className="mudo">{s.valor}</span>}</b>
          <small>{s.texto}</small>
        </button>))}
    </div>
  );
}
