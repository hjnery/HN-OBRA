import { Fragment, type ReactNode } from "react";
import { brl, cod, type LinhaSicro, type SicroAberta } from "./api";
import Estado from "./Estado";

const SECOES: Record<string, string> = { A: "Equipamentos", B: "Mão de obra", C: "Material", D: "Atividades auxiliares", E: "Tempo fixo (carga e descarga)" };
const n4 = (v: string | null | undefined) => (v == null ? "—" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 4, maximumFractionDigits: 4 }));
const num = (v: string, casas = 5) => Number(v).toLocaleString("pt-BR", { maximumFractionDigits: casas });

/** Composição do SICRO como o DNIT publica: seções A a E, formação do custo e o que fica de fora (transporte, material sem preço).
 *  `aposTransporte` recebe cada linha de transporte e pode devolver uma ação (ex.: lançar o transporte no orçamento). */
export default function ComposicaoSicro({ c, aposTransporte }: { c: SicroAberta; aposTransporte?: ReactNode }) {
  const t = c.totais;
  const temFic = c.fic != null && Number(c.fic) > 0;
  const porSecao = (s: string) => c.linhas.filter((l) => l.secao === s);
  return (
    <div className="sicro">
      {c.nao_incluso.length > 0 && (
        <div className="faixa atencao">
          <Estado tipo="atencao">não incluso</Estado>
          <span>Este custo <b>não inclui</b> {c.nao_incluso.map((x) => `${num(x.quantidade)} ${x.unidade} de ${x.descricao} (${cod("SICRO", x.codigo)})`).join("; ")} por {c.unidade}.
            O DNIT não publica preço para {c.nao_incluso.length === 1 ? "esse material" : "esses materiais"} (ligante betuminoso é pago à parte): orce a aquisição e o transporte em itens próprios.</span>
        </div>
      )}
      <table className="tabela compacta sicro-linhas">
        <thead><tr><th>Item</th><th className="num">Quantidade</th><th className="num">Preço</th><th className="num">Total</th></tr></thead>
        <tbody>
          {Object.keys(SECOES).filter((s) => porSecao(s).length).map((s) => (
            <Fragment key={s}>
              <tr className="sicro-secao"><td colSpan={4}><b>{s}</b> {SECOES[s]}<span className="mudo"> · {s === "A" || s === "B" ? "por hora da equipe" : `por ${c.unidade}`}</span></td></tr>
              {porSecao(s).map((l, n) => <Linha key={n} l={l} />)}
            </Fragment>
          ))}
        </tbody>
      </table>

      <h3 className="secao">Como o custo é formado</h3>
      <table className="tabela compacta sicro-conta">
        <tbody>
          <tr><td>Equipamentos + mão de obra, por hora</td><td className="num mono">{n4(String(Number(t.equipamento_horario) + Number(t.mao_obra_horario)))}</td></tr>
          <tr><td>÷ Produção da equipe</td><td className="num mono">{num(c.producao)} {c.unidade}/h</td></tr>
          <tr><td>= Custo de execução</td><td className="num mono">{n4(t.execucao)}</td></tr>
          {temFic && <tr><td>+ FIC — chuva: {num(String(Number(c.fic) * 100), 3)}% sobre mão de obra e equipamento parado</td><td className="num mono">{n4(t.fic)}</td></tr>}
          {Number(t.material) > 0 && <tr><td>+ Material</td><td className="num mono">{n4(t.material)}</td></tr>}
          {Number(t.auxiliares) > 0 && <tr><td>+ Atividades auxiliares</td><td className="num mono">{n4(t.auxiliares)}</td></tr>}
          {Number(t.tempo_fixo) > 0 && <tr><td>+ Tempo fixo</td><td className="num mono">{n4(t.tempo_fixo)}</td></tr>}
          <tr className="forte"><td>= Custo unitário (2 casas)</td><td className="num mono">R$ {brl(t.custo)} / {c.unidade}</td></tr>
        </tbody>
      </table>

      {c.transporte.length > 0 && (
        <div className="sicro-transporte">
          <h3 className="secao">Transporte — não está no custo</h3>
          <p className="mudo pequeno">O DNIT separa o momento de transporte (t·km) porque depende da distância da obra. Para cada {c.unidade} deste serviço, transporte:</p>
          <ul>{c.transporte.map((x, n) => <li key={n}><b className="mono">{num(x.quantidade)} t</b> de {x.descricao} <span className="mono mudo">({cod("SICRO", x.codigo)})</span></li>)}</ul>
          {aposTransporte}
        </div>
      )}
    </div>
  );
}

function Linha({ l }: { l: LinhaSicro }) {
  if (l.tipo === "ADICIONAL") {
    return <tr><td>{l.descricao}</td><td className="num mono">{num(l.coeficiente, 2)}%</td><td /><td className="num mono">{n4(l.total)}</td></tr>;
  }
  const troca = l.trocado ? <span className="tag troca" title={`Preço trocado neste orçamento${l.preco_oficial ? ` (oficial: ${n4(l.preco_oficial)})` : ""}`}>$</span> : null;
  return (
    <tr>
      <td><span className={`tag ${l.tipo === "COMPOSICAO" ? "comp" : "ins"}`}>{l.tipo === "COMPOSICAO" ? "C" : "I"}</span> <span className="mono mudo">{cod("SICRO", l.codigo)}</span><div>{l.descricao}</div></td>
      <td className="num mono sem-quebra">{num(l.coeficiente)} {l.unidade}
        {l.secao === "A" && <div className="mudo pequeno" title="Utilização: fração da hora trabalhando (operativa) e fração da hora parado (improdutiva)">{num(l.operativa ?? "0", 2)} trab. · {num(l.improdutiva ?? "0", 2)} parado</div>}</td>
      <td className="num mono sem-quebra">{l.preco == null ? <span title="Sem preço na tabela do DNIT: entra como zero">▲ —</span> : n4(l.preco)}{troca}
        {l.secao === "A" && <div className="mudo pequeno" title="Custo da hora improdutiva (equipamento parado)">{n4(l.preco_improdutivo)}</div>}</td>
      <td className="num mono">{n4(l.total)}</td>
    </tr>
  );
}
