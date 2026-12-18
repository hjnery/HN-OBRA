import { useEffect, useState } from "react";
import { HardHat, Users } from "lucide-react";
import { diaBR, planoApi, type Equipe as EquipeT, type Obra } from "../api";

const PERIODOS: Record<string, string> = { mensal: "Mensal", quinzenal: "Quinzenal", semanal: "Semanal" };
const h = (v: string) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export default function Equipe({ obra, temMeta, versao, irPara }: { obra: Obra; temMeta: boolean; versao: unknown; irPara: (aba: string) => void }) {
  const [periodo, setPeriodo] = useState("mensal");
  const [visao, setVisao] = useState<"pessoas" | "horas">("pessoas");
  const [e, setE] = useState<EquipeT | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => { planoApi.equipe(obra.id, periodo).then((x) => { setE(x); setErro(null); }).catch((x: Error) => setErro(x.message)); }, [obra.id, periodo, versao]);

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
