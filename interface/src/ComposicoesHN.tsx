import { useCallback, useEffect, useState } from "react";
import { Plus, Search, Trash2 } from "lucide-react";
import { cod, hnApi, type ResumoHN } from "./api";
import EditorHN from "./EditorHN";

/** Biblioteca de composições próprias da HN, usada por todas as obras. */
export default function ComposicoesHN() {
  const [lista, setLista] = useState<ResumoHN[]>([]);
  const [termo, setTermo] = useState("");
  const [editor, setEditor] = useState<{ id: string | null } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = useCallback(() => hnApi.listar(termo).then(setLista).catch(() => setLista([])), [termo]);
  useEffect(() => { const t = setTimeout(carregar, 150); return () => clearTimeout(t); }, [carregar]);
  async function excluir(c: ResumoHN) {
    if (!confirm(`Excluir ${c.codigo} — ${c.descricao}?`)) return;
    try { await hnApi.excluir(c.id); setErro(null); carregar(); } catch (e) { setErro((e as Error).message); }
  }
  return (
    <div className="pagina">
      <div className="pagina-topo">
        <div><h1>Composições HN</h1><p className="sub">Composições próprias da HN Engenharia: criadas do zero ou copiadas de uma oficial, sempre com a origem e o motivo registrados.</p></div>
        <div className="acoes"><button className="btn primario" onClick={() => setEditor({ id: null })}><Plus size={16} /> Nova composição</button></div>
      </div>
      {erro && <div className="faixa erro">{erro}</div>}
      <section className="cartao">
        <div className="barra-busca"><Search size={18} /><input autoFocus placeholder="Código (HN-0001) ou palavras" value={termo} onChange={(e) => setTermo(e.target.value)} /></div>
        <table className="tabela clicavel">
          <thead><tr><th>Código</th><th>Descrição</th><th>Un.</th><th>Origem</th><th>Motivo</th><th className="num">Em uso</th><th /></tr></thead>
          <tbody>
            {lista.map((c) => (
              <tr key={c.id} onClick={() => setEditor({ id: c.id })} title="Abrir para editar">
                <td className="mono forte">{c.codigo}</td><td>{c.descricao}</td><td className="mono">{c.unidade}</td>
                <td className="sem-quebra">{c.origem ? <>cópia de {c.origem.base} <span className="mono">{cod(c.origem.base, c.origem.codigo)}</span></> : <>criada do zero <span className="mudo">· {c.base}</span></>}</td>
                <td className="mudo">{c.motivo}</td><td className="num mono">{c.usos || ""}</td>
                <td>{c.usos === 0 && <button className="btn-icone" title="Excluir" onClick={(e) => { e.stopPropagation(); excluir(c); }}><Trash2 size={14} /></button>}</td>
              </tr>
            ))}
            {lista.length === 0 && <tr><td colSpan={7} className="mudo centro">{termo ? "Nada encontrado." : "Nenhuma composição própria ainda. Para adaptar uma composição oficial, abra o item no orçamento e use “Personalizar”."}</td></tr>}
          </tbody>
        </table>
      </section>
      {editor && <EditorHN id={editor.id} fechar={() => setEditor(null)} salvo={carregar} />}
    </div>
  );
}
