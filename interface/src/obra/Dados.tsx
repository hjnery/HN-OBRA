import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { MODOS, obrasApi, SITUACOES, TIPOLOGIAS, type Local, type Obra } from "../api";

const TIPOS_LOCAL: Record<string, string> = { pavimento: "Pavimento", bloco: "Bloco", unidade: "Unidade" };

export default function Dados({ obra, setObra, recarregar, sair }: { obra: Obra; setObra: (o: Obra) => void; recarregar: () => void; sair: () => void }) {
  const [f, setF] = useState<Record<string, string>>({});
  const [locais, setLocais] = useState<Local[]>(obra.locais);
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro"; texto: string } | null>(null);
  useEffect(() => {
    setF({ nome: obra.nome, cliente: obra.cliente ?? "", endereco: obra.endereco ?? "", municipio: obra.municipio ?? "", tipologia: obra.tipologia,
      modo: obra.modo, situacao: obra.situacao, area: obra.area ?? "", pavimentos: String(obra.pavimentos ?? ""), unidades: String(obra.unidades ?? "") });
    setLocais(obra.locais);
  }, [obra]);
  const campo = (k: string) => ({ value: f[k] ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) });
  const falha = (e: Error) => setAviso({ tipo: "erro", texto: e.message });

  function salvar(e: React.FormEvent) {
    e.preventDefault();
    const inteiro = (v: string) => (v.trim() ? Number.parseInt(v, 10) : null);
    obrasApi.atualizar(obra.id, { ...f, pavimentos: inteiro(f.pavimentos), unidades: inteiro(f.unidades) })
      .then((o) => { setObra(o); setAviso({ tipo: "ok", texto: "Dados salvos." }); }).catch(falha);
  }
  function salvarLocais() {
    obrasApi.locais(obra.id, locais).then((o) => { setObra(o); recarregar(); setAviso({ tipo: "ok", texto: "Locais salvos; quantidades por local recalculadas." }); }).catch(falha);
  }
  const mudarLocal = (i: number, dados: Partial<Local>) => setLocais(locais.map((l, n) => (n === i ? { ...l, ...dados } : l)));

  return (
    <div className="pagina-aba">
      {aviso && <div className={`faixa ${aviso.tipo}`}>{aviso.texto}</div>}
      <div className="grade-2">
        <section className="cartao">
          <div className="cartao-titulo">Cadastro</div>
          <form className="form" onSubmit={salvar}>
            <label>Nome da obra<input required {...campo("nome")} /></label>
            <label>Cliente<input {...campo("cliente")} /></label>
            <label>Endereço<input {...campo("endereco")} /></label>
            <div className="form-linha">
              <label>Município<input {...campo("municipio")} /></label>
              <label className="curto">UF<input value={obra.uf} disabled title="A UF faz parte da data-base da obra" /></label>
            </div>
            <div className="form-linha">
              <label>Tipologia<select {...campo("tipologia")}>{Object.entries(TIPOLOGIAS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
              <label>Modo<select {...campo("modo")}>{Object.entries(MODOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
              <label>Situação<select {...campo("situacao")}>{Object.entries(SITUACOES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            </div>
            <div className="form-linha">
              <label>Área construída (m²)<input inputMode="decimal" {...campo("area")} /></label>
              <label>Pavimentos<input inputMode="numeric" {...campo("pavimentos")} /></label>
              <label>Unidades<input inputMode="numeric" {...campo("unidades")} /></label>
            </div>
            <div className="acoes"><button className="btn primario">Salvar</button></div>
          </form>
        </section>

        <section className="cartao">
          <div className="cartao-titulo">Locais <span className="mudo pequeno normal">pavimentos, blocos ou unidades; opcional</span></div>
          {locais.map((l, i) => (
            <div className="form-linha alinhada" key={l.id ?? `novo${i}`}>
              <input value={l.nome} placeholder="Ex.: Pavimento tipo" onChange={(e) => mudarLocal(i, { nome: e.target.value })} />
              <select value={l.tipo} onChange={(e) => mudarLocal(i, { tipo: e.target.value })}>{Object.entries(TIPOS_LOCAL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
              <span className="mudo">×</span>
              <input className="curto num mono" type="number" min={1} value={l.repeticao} title="Repetição (ex.: pavimento tipo × 10)" onChange={(e) => mudarLocal(i, { repeticao: Math.max(1, Number(e.target.value) || 1) })} />
              <button className="btn-icone" title="Remover local" onClick={() => setLocais(locais.filter((_, n) => n !== i))}><Trash2 size={14} /></button>
            </div>
          ))}
          <div className="acoes">
            <button className="btn pequeno" onClick={() => setLocais([...locais, { nome: "", tipo: "pavimento", repeticao: 1 }])}><Plus size={14} /> Local</button>
            <button className="btn pequeno primario" onClick={salvarLocais}>Salvar locais</button>
          </div>
          <p className="mudo pequeno">Com locais cadastrados, cada item do orçamento pode ter a quantidade distribuída entre eles (botão de painel no fim da linha). A repetição multiplica a quantidade do local.</p>
        </section>
      </div>
      <section className="cartao perigo">
        <div className="cartao-titulo">Excluir obra</div>
        <p className="mudo">A obra sai das listas, mas os dados ficam guardados no banco (exclusão lógica).</p>
        <button className="btn" onClick={() => window.confirm(`Excluir a obra “${obra.nome}”?`) && obrasApi.excluir(obra.id).then(sair).catch(falha)}><Trash2 size={14} /> Excluir obra</button>
      </section>
    </div>
  );
}
