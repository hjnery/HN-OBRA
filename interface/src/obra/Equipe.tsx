import { useEffect, useState } from "react";
import { HardHat, Scale, Users } from "lucide-react";
import { diaBR, planoApi, type Equipe as EquipeT, type Nivelamento, type Obra } from "../api";

const PERIODOS: Record<string, string> = { mensal: "Mensal", quinzenal: "Quinzenal", semanal: "Semanal" };
const h = (v: string) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export default function Equipe({ obra, temMeta, versao, irPara }: { obra: Obra; temMeta: boolean; versao: unknown; irPara: (aba: string) => void }) {
  const [periodo, setPeriodo] = useState("mensal");
  const [visao, setVisao] = useState<"pessoas" | "horas">("pessoas");
  const [e, setE] = useState<EquipeT | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  useEffect(() => { planoApi.equipe(obra.id, periodo).then((x) => { setE(x); setErro(null); }).catch((x: Error) => setErro(x.message)); }, [obra.id, periodo, versao, rev]);

  if (erro) return <div className="pagina-aba"><div className="faixa erro">{erro}</div></div>;
  if (!e) return <div className="pagina-aba mudo">Calculando a equipe…</div>;
  if (e.periodos.length === 0) {
    return (
      <div className="pagina-aba">
        <section className="cartao intro">
          <div className="cartao-titulo"><Users size={16} /> A equipe sai do orçamento meta e do cronograma</div>
          <p>Cada composição diz quantas horas de pedreiro, servente, carpinteiro… cada serviço consome. O programa soma essas horas por função e as
            espalha pelos dias de cada tarefa do cronograma: assim você vê quantas pessoas de cada função precisa em cada período.
            {temMeta ? " Gere o cronograma na aba Planejamento e este quadro aparece sozinho." : " Crie o orçamento meta e gere o cronograma."}</p>
          <div className="acoes"><button className="btn primario" onClick={() => irPara(temMeta ? "planejamento" : "meta")}>{temMeta ? "Ir para o Planejamento" : "Criar o orçamento meta"}</button></div>
        </section>
      </div>
    );
  }
  const n = e.periodos.length;
  const pessoasTotal = e.total.pessoas_periodos ?? [];
  const equivalente = (e.total.equivalente_periodos ?? []).map(Number);
  const maior = Math.max(...equivalente, 1);
  const iPico = equivalente.indexOf(Math.max(...equivalente));
  const maiorFuncao = e.funcoes[0];

  return (
    <div className="pagina-aba ff">
      <div className="ff-barra">
        <span className="segmentado normal">{Object.entries(PERIODOS).map(([k, r]) => <button key={k} className={periodo === k ? "ativo" : ""} onClick={() => setPeriodo(k)}>{r}</button>)}</span>
        <span className="segmentado normal">
          <button className={visao === "pessoas" ? "ativo" : ""} onClick={() => setVisao("pessoas")} title="Maior número de profissionais trabalhando no mesmo dia dentro do período">Pessoas (pico do período)</button>
          <button className={visao === "horas" ? "ativo" : ""} onClick={() => setVisao("horas")} title="Homem-hora consumido no período">Homem-hora</button>
        </span>
      </div>
      {e.sem_tarefa.itens > 0 && (
        <div className="faixa atencao">▲ {e.sem_tarefa.itens} ite{e.sem_tarefa.itens > 1 ? "ns" : "m"} com mão de obra ({h(e.sem_tarefa.horas)} h) sem tarefa no cronograma: fica{e.sem_tarefa.itens > 1 ? "m" : ""} fora deste quadro.
          {" "}<button className="link" onClick={() => irPara("planejamento")}>Ligar no Planejamento</button></div>)}

      <div className="cartoes-kpi">
        <div className="kpi"><span>Homem-hora da obra</span><b className="mono">{h(e.total.horas)} h</b><small>{e.funcoes.length} funç{e.funcoes.length > 1 ? "ões" : "ão"} · dia cheio de {h(e.horas_dia ?? "8")} h</small></div>
        <div className="kpi" title="Horas de todas as funções no dia de maior movimento ÷ jornada. Somando cada função já arredondada para cima (meia pessoa = 1), o pico seria maior."><span>Equipe no pico</span><b className="mono">{h(e.total.equivalente)}</b><small>{iPico >= 0 ? `em ${e.periodos[iPico].rotulo} · ${e.total.pico} somando cada função arredondada` : ""}</small></div>
        <div className="kpi"><span>Média no prazo</span><b className="mono">{h(e.total.media)}</b><small>pessoas por dia de trabalho, se o trabalho fosse uniforme</small></div>
        <div className="kpi"><span>Função com mais horas</span><b>{maiorFuncao?.nome ?? "—"}</b><small>{maiorFuncao ? `${h(maiorFuncao.horas)} h · pico ${maiorFuncao.pico}` : ""}</small></div>
      </div>

      <PorQue e={e} obra={obra} recarregar={() => setRev((x) => x + 1)} />

      <section className="cartao">
        <div className="cartao-titulo"><HardHat size={16} /> Pessoas na obra por período <span className="normal mudo pequeno">equipe equivalente no dia de maior movimento do período (horas ÷ jornada)</span></div>
        <div className="histograma" role="img" aria-label="Pessoas por período">
          {equivalente.map((p, i) => (
            <div key={i} className="hist-coluna" title={`${e.periodos[i].rotulo}: equipe equivalente ${h(String(p))} no dia de maior movimento; ${pessoasTotal[i]} somando cada função arredondada`}>
              <span className="mono pequeno">{h(String(p))}</span>
              <i style={{ height: `${Math.round((p / maior) * 100)}%` }} className={i === iPico ? "pico" : ""} />
              <small>{e.periodos[i].rotulo}</small>
            </div>))}
        </div>
      </section>

      <section className="cartao">
        <div className="cartao-titulo">{visao === "pessoas" ? "Pessoas por função (pico de cada período)" : "Homem-hora por função e período"}</div>
        <div className="tabela-rolagem ff-rolagem">
          <table className="tabela compacta ff-tabela">
            <thead><tr><th className="ff-fixa">Função</th>{e.periodos.map((p) => <th key={p.inicio} className="num" title={`${diaBR(p.inicio)} a ${diaBR(p.fim)}`}>{p.rotulo}</th>)}
              <th className="num">Horas</th><th className="num" title="Maior número de profissionais da função no mesmo dia">Pico</th></tr></thead>
            <tbody>
              {e.funcoes.map((f) => (
                <tr key={f.nome}><td className="ff-fixa">{f.nome}</td>
                  {Array.from({ length: n }, (_, i) => {
                    const valor = visao === "pessoas" ? f.pessoas_periodos[i] : Number(f.horas_periodos[i]);
                    const parte = visao === "pessoas" ? valor / Math.max(f.pico, 1) : valor / Math.max(Number(f.horas), 1);
                    return <td key={i} className="num mono ff-celula">{valor === 0 ? <span className="mudo">—</span> : <>
                      <i className="ff-fundo" style={{ width: `${Math.round(parte * 100)}%` }} /><span>{visao === "pessoas" ? valor : h(f.horas_periodos[i])}</span></>}</td>;
                  })}
                  <td className="num mono">{h(f.horas)}</td><td className="num mono forte">{f.pico}</td></tr>))}
            </tbody>
            <tfoot>
              <tr className="ff-total"><td className="ff-fixa">Total</td>
                {Array.from({ length: n }, (_, i) => <td key={i} className="num mono">{visao === "pessoas" ? pessoasTotal[i] : h(e.total.horas_periodos?.[i] ?? "0")}</td>)}
                <td className="num mono">{h(e.total.horas)}</td><td className="num mono forte">{e.total.pico}</td></tr>
            </tfoot>
          </table>
        </div>
        <p className="mudo pequeno">Pessoas num dia = horas da função naquele dia ÷ jornada do dia, arredondado para cima. Encargos complementares (EPI, alimentação, transporte) não contam como gente.</p>
      </section>

      <section className="cartao">
        <div className="cartao-titulo">Equipe de cada serviço</div>
        <div className="tabela-rolagem">
          <table className="tabela compacta">
            <thead><tr><th>Item</th><th>Tarefa</th><th>Início</th><th>Término</th><th className="num">Dias</th><th>Equipe</th></tr></thead>
            <tbody>
              {e.tarefas.map((t) => (
                <tr key={t.id}><td className="mono mudo">{t.numero}</td><td>{t.nome}</td><td className="mono">{diaBR(t.inicio)}</td><td className="mono">{diaBR(t.termino)}</td>
                  <td className="num mono">{t.dias}</td>
                  <td>{t.equipe.map((x) => <span key={x.funcao} className="tag-texto equipe-tag" title={`${h(x.horas)} h no serviço`}>{x.pessoas} {x.funcao.toLowerCase()}</span>)}</td></tr>))}
            </tbody>
          </table>
        </div>
        <p className="mudo pequeno">Para mudar a equipe de um serviço, abra a tarefa no Planejamento e altere “Equipe”: a duração e este quadro se recalculam.</p>
      </section>

      {e.sem_mao_de_obra.length > 0 && (
        <section className="cartao">
          <div className="cartao-titulo">Itens sem mão de obra na composição</div>
          <p className="mudo pequeno">Preço de mercado, verba ou composição sem horas: não entram na contagem de pessoas.</p>
          <ul className="lista-simples">{e.sem_mao_de_obra.map((i) => <li key={i.numero}><span className="mono mudo">{i.numero}</span> {i.descricao}</li>)}</ul>
        </section>)}
    </div>
  );
}

/** De onde vem o número de pessoas, a produtividade da equipe HN e o nivelamento (limite de pessoas na obra). */
function PorQue({ e, obra, recarregar }: { e: EquipeT; obra: Obra; recarregar: () => void }) {
  const media = Number(e.total.media), pico = Number(e.total.equivalente);
  const produtividade = Number(e.produtividade ?? "1");
  const [limite, setLimite] = useState(String(Math.max(1, Math.ceil(media * 1.3))));
  const [n, setN] = useState<Nivelamento | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const rodar = async (aplicar: boolean) => {
    setOcupado(true); setErro(null);
    try { const r = await planoApi.nivelar(obra.id, limite, aplicar); setN(aplicar ? null : r); if (aplicar) recarregar(); }
    catch (x) { setErro((x as Error).message); } finally { setOcupado(false); }
  };
  const salvarProdutividade = async (valor: string) => {
    const f = Number(valor) / 100;
    if (!f || f === produtividade) return;
    setErro(null);
    try { await planoApi.calendario(obra.id, { produtividade: String(f) }); setN(null); recarregar(); } catch (x) { setErro((x as Error).message); }
  };
  return (
    <section className="cartao">
      <div className="cartao-titulo"><Scale size={16} /> De onde vem esse número e como enxugar</div>
      <div className="porque">
        <div>
          <p><b>As horas</b> vêm das composições do orçamento meta (homem-hora por unidade × quantidade). O SINAPI mede a produtividade média do
            mercado, com folga para paradas: <b className="mono">{h(e.total.horas)} h</b> no total.</p>
          <p><b>A média</b> é o que a obra pediria com o trabalho bem distribuído: <b className="mono">{h(e.total.media)}</b> pessoas por dia.
            {" "}<b>O pico</b> (<b className="mono">{h(e.total.equivalente)}</b>) aparece quando várias frentes correm juntas no cronograma
            {pico > 2 * media ? " — aqui ele passa do dobro da média: há sobreposição demais." : "."}</p>
          <p className="mudo pequeno">Para enxugar: (1) informe a produtividade real da equipe HN, se ela rende mais que o SINAPI; (2) nivele a equipe,
            atrasando tarefas com folga para o pico caber num limite; (3) no Cronograma, reduza as ligações início-início entre frentes da mesma equipe.</p>
        </div>
        <div className="porque-controles">
          <label className="form-linha-unica">Produtividade da equipe HN (% do SINAPI)
            <input type="number" min={50} max={300} step={5} defaultValue={Math.round(produtividade * 100)} key={produtividade}
              onBlur={(x) => salvarProdutividade(x.target.value)} onKeyDown={(x) => { if (x.key === "Enter") (x.target as HTMLInputElement).blur(); }} />
            <small className="mudo">100% = SINAPI. 125% = a equipe faz em 8 h o que o SINAPI faz em 10 h. Muda horas e durações calculadas, não o custo.</small></label>
          <label className="form-linha-unica">Limite de pessoas na obra
            <span className="linha-botoes"><input type="number" min={1} step={1} value={limite} onChange={(x) => { setLimite(x.target.value); setN(null); }} />
              <button className="btn" disabled={ocupado || !limite} onClick={() => rodar(false)}>Simular nivelamento</button></span></label>
          {erro && <div className="faixa erro">{erro}</div>}
          {n && (
            <div className="nivelamento">
              {n.movidas.length === 0
                ? <p>{Number(n.pico_antes) <= Number(n.limite) ? "O pico já cabe nesse limite: nada a mover." : "Não dá para baixar mais: as tarefas do pico já estão sozinhas no dia."}</p>
                : <>
                  <p>Pico de <b className="mono">{h(n.pico_antes)}</b> para <b className="mono">{h(n.pico_depois)}</b> pessoas.
                    {" "}Término {n.termino_depois === n.termino_antes ? <>continua em <b className="mono">{diaBR(n.termino_antes)}</b></>
                      : <>passa de <b className="mono">{diaBR(n.termino_antes)}</b> para <b className="mono">{diaBR(n.termino_depois)}</b></>}.
                    {n.dias_acima > 0 && <> Ainda ficam {n.dias_acima} dia(s) acima do limite (uma tarefa sozinha já passa dele).</>}</p>
                  <ul className="lista-simples">{n.movidas.map((m) => <li key={m.id}><span className="mono mudo">{m.numero}</span> <span title={m.nome}>{m.nome.length > 60 ? m.nome.slice(0, 59) + "…" : m.nome}</span>: começa em
                    {" "}<span className="mono">{diaBR(m.inicio_depois)}</span> <span className="mudo">(era {diaBR(m.inicio_antes)})</span></li>)}</ul>
                  <div className="acoes"><button className="btn primario" disabled={ocupado} onClick={() => rodar(true)}>Aplicar no cronograma</button>
                    <span className="mudo pequeno">Grava “não iniciar antes de” nessas tarefas. Para voltar, apague essa data na tarefa, no Cronograma.</span></div>
                </>}
            </div>)}
        </div>
      </div>
    </section>
  );
}
