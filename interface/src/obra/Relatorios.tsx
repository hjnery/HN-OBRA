import { useEffect, useState } from "react";
import { BarChart3, FileSpreadsheet } from "lucide-react";
import { brl, obrasApi, pct, qtd, type CurvaABC, type Orcamento } from "../api";

export default function Relatorios({ orc }: { orc: Orcamento }) {
  const [tipo, setTipo] = useState<"servicos" | "insumos">("servicos");
  const [abc, setAbc] = useState<CurvaABC | null>(null);
  useEffect(() => { setAbc(null); obrasApi.abc(orc.id, tipo).then(setAbc).catch(() => setAbc(null)); }, [orc, tipo]);
  const conta = (f: string) => abc?.linhas.filter((l) => l.faixa === f).length ?? 0;

  return (
    <div className="pagina-aba">
      <section className="cartao">
        <div className="cartao-titulo"><FileSpreadsheet size={16} /> Excel com fórmulas vivas</div>
        <div className="acoes">
          <a className="btn primario" href={obrasApi.excel(orc.id, "sintetico")} download>Orçamento sintético</a>
          <a className="btn" href={obrasApi.excel(orc.id, "analitico")} download>Orçamento analítico (composições abertas)</a>
        </div>
        <p className="mudo pequeno">O sintético traz custo e preço (sem e com BDI), separação de material e mão de obra e uma aba de parâmetros com o BDI calculado. Células amarelas são entradas; o resto é fórmula.
          {orc.pendente_revisao && " Atenção: há alterações ainda não emitidas em revisão; o cabeçalho do arquivo avisa isso."}</p>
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
            <p className="mudo">{tipo === "servicos" ? "Pelo preço de venda de cada serviço." : "Pelo custo, abrindo as composições até os insumos (a soma difere do custo direto só pelos truncamentos do SINAPI)."}{" "}
              A: até {brl(abc.limite_a)}% acumulado ({conta("A")} itens) · B: até {brl(abc.limite_b)}% ({conta("B")}) · C: restante ({conta("C")}). Total R$ <span className="mono">{brl(abc.total)}</span>.</p>
            <table className="tabela compacta">
              <thead><tr><th>Faixa</th><th>Código</th><th>Descrição</th><th>Un.</th><th className="num">Quantidade</th><th className="num">Valor (R$)</th><th className="num">%</th><th className="num">% acum.</th><th className="c-barra" /></tr></thead>
              <tbody>
                {abc.linhas.map((l, i) => (
                  <tr key={i}>
                    <td><span className={`faixa-abc f${l.faixa}`}>{l.faixa}</span></td><td className="mono">{l.codigo}</td><td>{l.descricao}</td><td className="mono">{l.unidade}</td>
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
