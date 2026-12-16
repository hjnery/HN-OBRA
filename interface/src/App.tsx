import { useEffect, useState } from "react";
import { Database, HardHat, LayoutDashboard, Settings, CalendarRange, Truck } from "lucide-react";
import Bases from "./Bases";
import Inicio from "./Inicio";
import Dicas from "./Dicas";

type Tela = "inicio" | "bases";

const MENU: { id: Tela | string; rotulo: string; icone: JSX.Element; fase?: string }[] = [
  { id: "inicio", rotulo: "Início", icone: <LayoutDashboard size={18} /> },
  { id: "bases", rotulo: "Bases de preços", icone: <Database size={18} /> },
  { id: "obras", rotulo: "Obras", icone: <HardHat size={18} />, fase: "Fase 2" },
  { id: "plan", rotulo: "Planejamento", icone: <CalendarRange size={18} />, fase: "Fase 5" },
  { id: "sup", rotulo: "Suprimentos", icone: <Truck size={18} />, fase: "Fase 6" },
  { id: "config", rotulo: "Configurações", icone: <Settings size={18} />, fase: "Fase 6" },
];

export default function App() {
  const [tela, setTela] = useState<Tela>(() => (location.hash.slice(1) as Tela) || "inicio");
  useEffect(() => { location.hash = tela; }, [tela]);

  return (
    <div className="casca">
      <nav className="lateral">
        <div className="marca">
          <div className="marca-nome">HN OBRA</div>
          <div className="marca-sub">HN Engenharia</div>
        </div>
        {MENU.map((m) => (
          <button key={m.id} className={`nav ${tela === m.id ? "ativo" : ""}`} disabled={!!m.fase}
            onClick={() => !m.fase && setTela(m.id as Tela)} title={m.fase ? `Chega na ${m.fase}` : undefined}>
            {m.icone}<span>{m.rotulo}</span>{m.fase && <span className="em-breve">{m.fase}</span>}
          </button>
        ))}
      </nav>
      <main className="area">{tela === "bases" ? <Bases /> : <Inicio irPara={setTela} />}</main>
      <Dicas tela={tela} />
    </div>
  );
}
