import { useEffect, useState } from "react";
import { Lightbulb, ChevronRight, ChevronLeft } from "lucide-react";

type Dica = { tela: string; titulo: string; texto: string };

export default function Dicas({ tela }: { tela: string }) {
  const [dicas, setDicas] = useState<Dica[]>([]);
  const [recolhido, setRecolhido] = useState(() => {
    try { return localStorage.getItem("dicas-recolhido") === "1"; } catch { return false; }
  });

  useEffect(() => {
    fetch(`/api/dicas?tela=${tela}`).then((r) => r.json()).then((d: Dica[]) =>
      // dicas da tela primeiro, depois as gerais
      setDicas([...d.filter((x) => x.tela === tela), ...d.filter((x) => x.tela !== tela)]),
    ).catch(() => setDicas([]));
  }, [tela]);

  const alternar = () => {
    setRecolhido(!recolhido);
    try { localStorage.setItem("dicas-recolhido", recolhido ? "0" : "1"); } catch { /* sem armazenamento */ }
  };

  if (recolhido) {
    return (
      <aside className="dicas recolhido" onClick={alternar} title="Mostrar dicas">
        <ChevronLeft size={16} /><Lightbulb size={18} /><span className="dicas-vertical">Dicas</span>
      </aside>
    );
  }
  return (
    <aside className="dicas">
      <div className="dicas-cab">
        <Lightbulb size={18} /><span>Dicas do assistente</span>
        <button className="fechar" onClick={alternar} title="Recolher"><ChevronRight size={16} /></button>
      </div>
      <div className="dicas-lista">
        {dicas.map((d, i) => (
          <article key={i} className={`dica ${d.tela === tela ? "da-tela" : ""}`}>
            <h3>{d.titulo}</h3>
            <p>{d.texto}</p>
          </article>
        ))}
      </div>
    </aside>
  );
}
