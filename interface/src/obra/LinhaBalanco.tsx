import { useEffect, useMemo, useState } from "react";
import { Layers } from "lucide-react";
import { cronoExtraApi, diaBR, diaNum, numDia, type LinhaBalanco as LB, type Obra } from "../api";

const CORES = ["#1f6f5c", "#c0702a", "#3b62a8", "#8a4f9e", "#a8323e", "#4f8a2e", "#2f8f9d", "#9a7b1c", "#5c5c8a", "#b04f7a"];
const LINHA = 44; // altura de cada local
const ESQ = 150; // coluna dos nomes dos locais
const TOPO = 28;

/** Linha de balanço: tempo na horizontal, locais na vertical; cada serviço é uma faixa que sobe de local em local.
 * Faixas que se aproximam mostram equipes que vão se atropelar; faixas paralelas, ritmo constante. */
export default function LinhaBalanco({ obra, versao, irPara }: { obra: Obra; versao: unknown; irPara: (aba: string) => void }) {
  const [d, setD] = useState<LB | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [foco, setFoco] = useState<string | null>(null);
  useEffect(() => { cronoExtraApi.linhaBalanco(obra.id).then((x) => { setD(x); setErro(null); }).catch((e: Error) => setErro(e.message)); }, [obra.id, versao]);

  const geo = useMemo(() => {
    if (!d?.inicio || !d.termino) return null;
    const ini = diaNum(d.inicio), fim = diaNum(d.termino) + 1;
    const dias = Math.max(fim - ini, 1);
    const largura = Math.max(640, Math.min(1400, dias * 9));
    const px = largura / dias;
    const meses: { x: number; rotulo: string }[] = [];
    for (let n = ini; n <= fim; n++) {
      const iso = numDia(n);
      if (n === ini || iso.endsWith("-01")) meses.push({ x: ESQ + (n - ini) * px, rotulo: `${iso.slice(5, 7)}/${iso.slice(2, 4)}` });
    }
    return { ini, px, largura, meses };
  }, [d]);

  if (erro) return <div className="pagina-aba"><div className="faixa erro">{erro}</div></div>;
  if (!d) return <div className="pagina-aba mudo">Montando a linha de balanço…</div>;
  if (!geo || d.servicos.length === 0) {
    return (
      <div className="pagina-aba">
        <section className="cartao intro">
          <div className="cartao-titulo"><Layers size={16} /> Linha de balanço: para obras que se repetem por local</div>
          <p>Serve para obra com pavimentos, blocos, casas ou baias que repetem os mesmos serviços: cada serviço vira uma faixa que anda de local em
            local ao longo do tempo. Faixas paralelas mostram ritmo constante; faixas que se aproximam mostram equipes que vão se atropelar.</p>
          <p>Para usar: cadastre os locais em <b>Dados da obra › Locais</b> (ex.: Bloco A, Bloco B), distribua as quantidades por local no orçamento
            e gere o cronograma de novo. O programa cria uma tarefa por serviço e local, e o gráfico aparece aqui.</p>
          <div className="acoes">
            <button className="btn primario" onClick={() => irPara("dados")}>Ir para Dados da obra</button>
            <button className="btn" onClick={() => irPara("planejamento")}>Ir para o Cronograma</button>
          </div>
        </section>
      </div>
    );
  }

  const n = d.locais.length;
  const altura = TOPO + n * LINHA + 8;
  const yLocal = (i: number) => TOPO + (n - 1 - i) * LINHA; // primeiro local embaixo, como a obra sobe
  const x = (iso: string) => ESQ + (diaNum(iso) - geo.ini) * geo.px;
  const indice = Object.fromEntries(d.locais.map((l, i) => [l.id, i]));

  return (
    <div className="pagina-aba">
      <div className="lb-legenda">
        {d.servicos.map((s, i) => (
          <button key={s.nome} className={`lb-chave${foco === s.nome ? " ativo" : ""}`} onClick={() => setFoco(foco === s.nome ? null : s.nome)}>
            <i style={{ background: CORES[i % CORES.length] }} /> {s.nome}</button>))}
      </div>
      <div className="lb-rolagem">
        <svg className="lb" width={ESQ + geo.largura + 12} height={altura} role="img" aria-label="Linha de balanço">
          {geo.meses.map((m) => <g key={m.x}><line x1={m.x} x2={m.x} y1={TOPO - 6} y2={altura - 8} className="lb-grade" />
            <text x={m.x + 3} y={TOPO - 10} className="lb-mes">{m.rotulo}</text></g>)}
          {d.locais.map((l, i) => <g key={l.id}>
            <line x1={ESQ} x2={ESQ + geo.largura} y1={yLocal(i) + LINHA} y2={yLocal(i) + LINHA} className="lb-grade" />
            <text x={ESQ - 8} y={yLocal(i) + LINHA / 2 + 4} className="lb-local" textAnchor="end">{l.nome}</text></g>)}
          {d.servicos.map((s, i) => {
            const cor = CORES[i % CORES.length];
            const apagado = foco && foco !== s.nome;
            const ritmo = s.trechos.map((t) => `${x(t.inicio)},${yLocal(indice[t.local_id]) + LINHA / 2}`).join(" ");
            return (
              <g key={s.nome} opacity={apagado ? 0.18 : 1}>
                {s.trechos.length > 1 && <polyline points={ritmo} fill="none" stroke={cor} strokeWidth={1.5} strokeDasharray="4 3" />}
                {s.trechos.map((t) => {
                  const y = yLocal(indice[t.local_id]) + 10;
                  const w = Math.max(x(t.termino) + geo.px - x(t.inicio), 3);
                  return <rect key={t.tarefa_id} x={x(t.inicio)} y={y} width={w} height={LINHA - 20} rx={3} fill={cor}
                    stroke={t.critica ? "var(--erro)" : "none"} strokeWidth={t.critica ? 2 : 0}>
                    <title>{`${t.numero} ${s.nome} — ${d.locais[indice[t.local_id]].nome}\n${diaBR(t.inicio)} a ${diaBR(t.termino)}${t.critica ? "\n■ crítica" : ""}`}</title></rect>;
                })}
              </g>
            );
          })}
        </svg>
      </div>
      <p className="mudo pequeno">Cada cor é um serviço; a linha tracejada liga o início dele em cada local. Faixas que se aproximam = equipes que se
        atropelam; contorno vermelho ■ = tarefa crítica. Clique num serviço na legenda para destacá-lo. Período: {diaBR(d.inicio!)} a {diaBR(d.termino!)}.</p>
    </div>
  );
}
