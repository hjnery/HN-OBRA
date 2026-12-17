import { useCallback, useEffect, useState } from "react";
import { Database, HardHat, Layers, LayoutDashboard, Settings, Sparkles, Store } from "lucide-react";
import Assistente from "./Assistente";
import Configuracoes from "./Configuracoes";
import ComposicoesHN from "./ComposicoesHN";
import Mercado from "./Mercado";
import Bases from "./Bases";
import Inicio from "./Inicio";
import Dicas from "./Dicas";
import Obras from "./Obras";
import ObraTela from "./Obra";

const MENU: { id: string; rotulo: string; icone: JSX.Element; fase?: string }[] = [
  { id: "inicio", rotulo: "Início", icone: <LayoutDashboard size={18} /> },
  { id: "bases", rotulo: "Bases de preços", icone: <Database size={18} /> },
  { id: "obras", rotulo: "Obras", icone: <HardHat size={18} /> },
  { id: "mercado", rotulo: "Mercado", icone: <Store size={18} /> },
  { id: "composicoes", rotulo: "Composições HN", icone: <Layers size={18} /> },
  { id: "assistente", rotulo: "Assistente", icone: <Sparkles size={18} /> },
  { id: "config", rotulo: "Configurações", icone: <Settings size={18} /> },
];

const rotaAtual = () => decodeURIComponent(location.hash.slice(1)) || "inicio";

/** Rotas: #inicio, #bases, #obras, #mercado, #composicoes, #assistente, #config, #obra/<id>/<aba>. */
export default function App() {
  const [rota, setRota] = useState(rotaAtual);
  useEffect(() => {
    const ouvir = () => setRota(rotaAtual());
    window.addEventListener("hashchange", ouvir);
    return () => window.removeEventListener("hashchange", ouvir);
  }, []);
  const ir = useCallback((destino: string) => { location.hash = destino; }, []);

  const [tela, obraId, aba = "orcamento"] = rota.split("/");
  const menu = tela === "obra" ? "obras" : tela;

  return (
    <div className={`casca ${tela === "obra" ? "compacta" : ""}`}>
      <nav className="lateral">
        <div className="marca">
          <div className="marca-nome"><span className="marca-hn">HN</span><span className="marca-resto"> OBRA</span></div>
          <div className="marca-sub">HN Engenharia</div>
        </div>
        {MENU.map((m) => (
          <button key={m.id} className={`nav ${menu === m.id ? "ativo" : ""}`} disabled={!!m.fase}
            onClick={() => !m.fase && ir(m.id)} title={m.fase ? `${m.rotulo}: chega na ${m.fase}` : m.rotulo}>
            {m.icone}<span>{m.rotulo}</span>{m.fase && <span className="em-breve">{m.fase}</span>}
          </button>
        ))}
      </nav>
      <main className="area">
        {tela === "bases" ? <Bases />
          : tela === "obras" ? <Obras abrir={(id) => ir(`obra/${id}/orcamento`)} />
          : tela === "mercado" ? <Mercado />
          : tela === "composicoes" ? <ComposicoesHN />
          : tela === "assistente" ? <Assistente irPara={ir} />
          : tela === "config" ? <Configuracoes />
          : tela === "obra" && obraId ? <ObraTela id={obraId} aba={aba} ir={ir} />
          : <Inicio irPara={ir} />}
      </main>
      <Dicas tela={tela === "obra" ? `obra-${aba}` : tela} />
    </div>
  );
}
