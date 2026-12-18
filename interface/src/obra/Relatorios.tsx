import { useEffect, useState } from "react";
import { BarChart3, FileSpreadsheet, FileText, ShieldCheck } from "lucide-react";
import { brl, cod, obrasApi, pct, qtd, SITUACOES_CONFERENCIA, type Conferencia, type CurvaABC, type Orcamento } from "../api";
import Estado from "../Estado";

const DETALHES: [string, string, string][] = [
  ["completo", "Tudo", "Código, unidade, quantidade, preço unitário e total de cada item."],
  ["item_total", "Itens só com o total", "Cada item com a descrição e o valor total, sem quantidade nem unitário."],
  ["item_descricao", "Valor só na etapa", "Itens listados só pela descrição; o valor aparece na etapa (ex.: estrutura de concreto armado com fôrma, armação e concreto)."],
  ["etapas", "Só as etapas", "Uma linha por etapa e subetapa com o total; os itens não aparecem."],
];

export default function Relatorios({ orc, temMeta }: { orc: Orcamento; temMeta: boolean }) {
  const [tipo, setTipo] = useState<"servicos" | "insumos">("servicos");
  const [abc, setAbc] = useState<CurvaABC | null>(null);
  const [conf, setConf] = useState<Conferencia | null>(null);
  useEffect(() => { setAbc(null); obrasApi.abc(orc.id, tipo).then(setAbc).catch(() => setAbc(null)); }, [orc, tipo]);
  useEffect(() => { obrasApi.conferencia(orc.id).then(setConf).catch(() => setConf(null)); }, [orc]);
  const conta = (f: string) => abc?.linhas.filter((l) => l.faixa === f).length ?? 0;
  const meta = orc.tipo === "meta";
  const par = (qual: string, rotulo: string, desabilitado = false, dica = "") => (
    <div className={`relatorio ${desabilitado ? "inativo" : ""}`} title={dica}>
      <span>{rotulo}</span>
      {desabilitado ? <span className="mudo pequeno">{dica}</span> : (
        <span className="pares">
          <a className="btn pequeno" href={obrasApi.pdf(orc.id, qual)} download><FileText size={13} /> PDF</a>
          {(qual !== "sintetico") && <a className="btn pequeno" href={obrasApi.excel(orc.id, qual)} download><FileSpreadsheet size={13} /> Excel</a>}
        </span>
      )}
    </div>
  );
  const divergentes = conf?.linhas.filter((l) => l.situacao !== "confere") ?? [];
  const [detalhe, setDetalhe] = useState("completo");
  const [codigo, setCodigo] = useState(true);
  const [bdi, setBdi] = useState(true);
  const opcoes = { detalhe, codigo: String(codigo), bdi: String(bdi) };
  const padrao = detalhe === "completo" && codigo && bdi;

  return (
    <div className="pagina-aba">
      <div className="grade-2">
        <section className="cartao">
          <div className="cartao-titulo"><FileSpreadsheet size={16} /> Orçamento {meta ? "meta" : "de venda"}</div>
          <div className="rotulo-grupo">O que mostrar dos itens</div>
          <div className="opcoes compactas">
            {DETALHES.map(([valor, titulo, texto]) => (
              <button key={valor} type="button" className={`opcao ${detalhe === valor ? "ativo" : ""}`} onClick={() => setDetalhe(valor)}><b>{titulo}</b><span>{texto}</span></button>))}
          </div>
          <label className="marcar"><input type="checkbox" checked={codigo} onChange={(e) => setCodigo(e.target.checked)} /> Mostrar o código da base (SINAPI/SICRO)</label>
          {!meta && <label className="marcar"><input type="checkbox" checked={bdi} onChange={(e) => setBdi(e.target.checked)} /> Mostrar custo direto e BDI no resumo (desmarcado: só o preço)</label>}
          <div className="acoes">
            <a className="btn primario" href={obrasApi.pdf(orc.id, "sintetico", opcoes)} download><FileText size={15} /> PDF padrão HN</a>
            <a className="btn" href={obrasApi.excel(orc.id, "sintetico", opcoes)} download>{padrao ? "Excel sintético" : "Excel para o cliente"}</a>
            <a className="btn" href={obrasApi.excel(orc.id, "analitico")} download>Excel analítico</a>
          </div>
          <p className="mudo pequeno">O PDF sai no padrão visual da HN, com responsável técnico, data-base e revisão. {padrao
            ? "O Excel sintético tem fórmulas vivas (células amarelas são entradas)."
            : "O Excel para o cliente traz só o que está marcado acima, com os valores prontos e sem as colunas de custo."} O analítico abre todas as composições.
            {orc.pendente_revisao && " Atenção: há alterações ainda não emitidas em revisão; os arquivos avisam isso."}</p>
        </section>
        <section className="cartao">
          <div className="cartao-titulo"><FileText size={16} /> Comparativos</div>
          {par("margem", "Venda × meta (margem por item e etapa)", !temMeta, "crie o orçamento meta")}
          {par("mercado", "Oficial × mercado")}
          {par("conferencia", "Conferência contra a base oficial")}
        </section>
      </div>

      <section className="cartao">
        <div className="cartao-titulo"><ShieldCheck size={16} /> Conferência contra a base oficial
          {conf && <span className="normal resumo-conf">{Object.entries(conf.resumo).map(([s, n]) => <Estado key={s} tipo={SITUACOES_CONFERENCIA[s].estado}>{n} {SITUACOES_CONFERENCIA[s].rotulo}</Estado>)}</span>}
        </div>
        {conf && (divergentes.length === 0
          ? <p className="mudo">Todos os {conf.linhas.length} itens têm o custo unitário igual ao publicado pela base na data-base do item.</p>
          : (
            <>
              <p className="mudo">{conf.aprovado ? "Toda diferença para a base tem motivo registrado (composição própria ou preço trocado com fonte)." : "Há itens que divergem da base sem explicação: corrija antes de emitir."} Itens que não conferem:</p>
              <table className="tabela compacta">
                <thead><tr><th>Item</th><th>Código</th><th>Descrição</th><th className="num">No orçamento</th><th className="num">Publicado</th><th>Situação</th><th>Por quê</th></tr></thead>
                <tbody>{divergentes.map((l) => (
                  <tr key={l.id}><td className="mono">{l.numero}</td><td className="mono">{cod(orc.base, l.codigo)}</td><td><span className="duas-linhas">{l.descricao}</span></td>
                    <td className="num mono forte">{brl(l.custo)}</td><td className="num mono">{brl(l.custo_oficial)}</td>
                    <td><Estado tipo={SITUACOES_CONFERENCIA[l.situacao].estado}>{SITUACOES_CONFERENCIA[l.situacao].rotulo}</Estado></td><td className="mudo pequeno">{l.motivo}</td></tr>
                ))}</tbody>
              </table>
            </>
          ))}
      </section>

      <section className="cartao">
        <div className="cartao-titulo"><BarChart3 size={16} /> Curva ABC
          <span className="segmentado normal">
            <button className={tipo === "servicos" ? "ativo" : ""} onClick={() => setTipo("servicos")}>Serviços</button>
            <button className={tipo === "insumos" ? "ativo" : ""} onClick={() => setTipo("insumos")}>Insumos</button>
          </span>
        </div>
        {abc && (
          <>
            <p className="mudo">{tipo === "servicos" ? (meta ? "Pelo custo meta de cada serviço." : "Pelo preço de venda de cada serviço.") : "Pelo custo, abrindo as composições até os insumos (a soma difere do custo direto só pelos truncamentos do SINAPI)."}{" "}
              A: até {brl(abc.limite_a)}% acumulado ({conta("A")}) · B: até {brl(abc.limite_b)}% ({conta("B")}) · C: restante ({conta("C")}). Total R$ <span className="mono">{brl(abc.total)}</span>.</p>
            <table className="tabela compacta">
              <thead><tr><th>Faixa</th><th>Código</th><th>Descrição</th><th>Un.</th><th className="num">Quantidade</th><th className="num">Valor (R$)</th><th className="num">%</th><th className="num">% acum.</th><th className="c-barra" /></tr></thead>
              <tbody>
                {abc.linhas.map((l, i) => (
                  <tr key={i}>
                    <td><span className={`faixa-abc f${l.faixa}`}>{l.faixa}</span></td><td className="mono">{cod(orc.base, l.codigo)}</td><td>{l.descricao}</td><td className="mono">{l.unidade}</td>
                    <td className="num mono">{qtd(l.quantidade)}</td><td className="num mono forte">{brl(l.valor)}</td><td className="num mono">{pct(l.percentual)}</td><td className="num mono">{pct(l.acumulado)}</td>
                    <td className="c-barra"><div className="barra"><div style={{ width: `${l.percentual}%` }} /></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>
    </div>
  );
}
