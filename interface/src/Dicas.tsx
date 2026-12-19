import { useEffect, useState } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Lightbulb } from "lucide-react";

type Dica = { tela: string; titulo: string; texto: string };

/** Dicas do assistente num rodapé: uma faixa fina com a dica da vez (setas para passar) e, ao abrir, a gaveta com
 * todas — assim a tela fica com a largura inteira para as tabelas e o Gantt. Sempre presente; recolhível. */
export default function Dicas({ tela }: { tela: string }) {
  const [dicas, setDicas] = useState<Dica[]>([]);
  const [i, setI] = useState(0);
  const [aberta, setAberta] = useState(false);
  const [recolhido, setRecolhido] = useState(() => {
    try { return localStorage.getItem("dicas-recolhido") === "1"; } catch { return false; }
  });

  useEffect(() => {
    fetch(`/api/dicas?tela=${tela}`).then((r) => r.json()).then((d: Dica[]) =>
      // dicas da tela primeiro, depois as gerais
      setDicas([...d.filter((x) => x.tela === tela), ...d.filter((x) => x.tela !== tela)]),
    ).catch(() => setDicas([]));
    setI(0);
  }, [tela]);

  const guardar = (v: boolean) => {
    setRecolhido(v); setAberta(false);
    try { localStorage.setItem("dicas-recolhido", v ? "1" : "0"); } catch { /* sem armazenamento */ }
  };
  const daTela = dicas.filter((d) => d.tela === tela).length;

  if (recolhido) {
    return (
      <aside className="dicas-rodape recolhido">
        <button className="dicas-botao" onClick={() => guardar(false)} title="Mostrar as dicas do assistente">
          <Lightbulb size={14} /> Dicas{daTela > 0 && <span className="dicas-qtd">{daTela}</span>}<ChevronUp size={14} /></button>
      </aside>
    );
  }
  const d = dicas[i];
  return (
    <aside className={`dicas-rodape${aberta ? " aberta" : ""}`}>
      <div className="dicas-faixa">
        <span className="dicas-titulo"><Lightbulb size={15} /> Dicas do assistente</span>
        {!aberta && d && <>
          <button className="btn-icone" disabled={i === 0} onClick={() => setI(i - 1)} title="Dica anterior"><ChevronLeft size={15} /></button>
          <span className={`dicas-atual${d.tela === tela ? " da-tela" : ""}`} title={d.texto}><b>{d.titulo}.</b> {d.texto}</span>
          <button className="btn-icone" disabled={i >= dicas.length - 1} onClick={() => setI(i + 1)} title="Próxima dica"><ChevronRight size={15} /></button>
          <span className="mudo pequeno mono">{i + 1}/{dicas.length}</span>
        </>}
        {aberta && <span className="cresce mudo pequeno">{daTela} desta tela · {dicas.length - daTela} gerais</span>}
        <button className="btn pequeno" onClick={() => setAberta(!aberta)}>{aberta ? <>Fechar <ChevronDown size={13} /></> : <>Ver todas <ChevronUp size={13} /></>}</button>
        <button className="btn-icone" onClick={() => guardar(true)} title="Recolher as dicas"><ChevronDown size={15} /></button>
      </div>
      {aberta && (
        <div className="dicas-lista">
          {dicas.map((x, n) => (
            <article key={n} className={`dica ${x.tela === tela ? "da-tela" : ""}`}><h3>{x.titulo}</h3><p>{x.texto}</p></article>
          ))}
        </div>)}
    </aside>
  );
}
