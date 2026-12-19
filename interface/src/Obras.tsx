import { useEffect, useMemo, useState } from "react";
import { HardHat, Plus, X } from "lucide-react";
import { api, BASES, brl, calendarioCidade, type CalendarioCidade, dataBR, mesBR, MODOS, obrasApi, OPCOES_CONTEXTO, projetoApi, REGIMES, SITUACOES, TIPOLOGIAS, type Obra, type Referencia } from "./api";
import Estado from "./Estado";

export default function Obras({ abrir }: { abrir: (id: string, aba?: string) => void }) {
  const [obras, setObras] = useState<Obra[] | null>(null);
  const [refs, setRefs] = useState<Referencia[]>([]);
  const [nova, setNova] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    obrasApi.listar().then(setObras).catch((e) => setErro(e.message));
    api.referencias().then(setRefs).catch(() => setRefs([]));
  }, []);

  return (
    <div className="pagina">
      <header className="pagina-topo">
        <div>
          <h1>Obras</h1>
          <p className="sub">Cada obra tem o orçamento de venda preso à data-base em que foi feito.</p>
        </div>
        <div className="acoes">
          <button className="btn primario" onClick={() => setNova(true)} disabled={!refs.length}
            title={refs.length ? undefined : "Importe uma base de preços primeiro"}>
            <Plus size={16} /> Nova obra
          </button>
        </div>
      </header>
      {erro && <div className="faixa erro">{erro}</div>}
      {!refs.length && obras && <div className="faixa info">Para criar uma obra, importe antes o SINAPI ou o SICRO em “Bases de preços”.</div>}

      <section className="cartao">
        {obras && obras.length === 0 ? (
          <div className="vazio-grande"><HardHat size={28} /><p>Nenhuma obra ainda. Clique em <b>Nova obra</b> para começar o primeiro orçamento.</p></div>
        ) : (
          <div className="rolagem-x"><table className="tabela">
            <thead><tr><th>Obra</th><th>Tipo</th><th>Data-base</th><th>Situação</th><th>Revisão</th><th className="num">Preço de venda (R$)</th><th>Alterada</th></tr></thead>
            <tbody>
              {(obras ?? []).map((o) => {
                const orc = o.orcamentos.find((x) => x.tipo === "venda");
                return (
                  <tr key={o.id} onClick={() => abrir(o.id)}>
                    <td><div className="forte">{o.nome}</div><div className="mudo pequeno">{[o.cliente, o.municipio && `${o.municipio}/${o.uf}`].filter(Boolean).join(" · ")}</div></td>
                    <td>{TIPOLOGIAS[o.tipologia]}<div className="mudo pequeno">{MODOS[o.modo]}</div></td>
                    <td className="mono">{orc ? `${orc.base} ${mesBR(orc.mes)} ${orc.uf}` : "—"}<div className="mudo pequeno">{orc && REGIMES[orc.regime]}</div></td>
                    <td>{SITUACOES[o.situacao]}</td>
                    <td>{o.revisao ? <span className="mono">{o.revisao}</span> : <span className="mudo">—</span>}{" "}
                      {o.pendente_revisao && <Estado tipo="atencao">não emitida</Estado>}</td>
                    <td className="num mono forte">{brl(o.preco_total ?? null)}</td>
                    <td className="mudo">{dataBR(o.alterado_em)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table></div>
        )}
      </section>
      {nova && <NovaObra refs={refs} fechar={() => setNova(false)} criada={(o) => abrir(o.id, "projeto")} />}
    </div>
  );
}

function NovaObra({ refs, fechar, criada }: { refs: Referencia[]; fechar: () => void; criada: (o: Obra) => void }) {
  const basesImportadas = useMemo(() => [...new Set(refs.map((r) => r.base))].sort().reverse(), [refs]);
  const [f, setF] = useState({ nome: "", cliente: "", municipio: "Teresina", uf: "PI", tipologia: "residencial",
    modo: "privado", area: "", mes: "", regime: "SD", base: basesImportadas[0] ?? "SINAPI" });
  const ufs = useMemo(() => [...new Set(refs.filter((r) => r.base === f.base).map((r) => r.uf))].sort(), [refs, f.base]);
  const uf = ufs.includes(f.uf) ? f.uf : ufs[0] ?? "";
  const meses = useMemo(() => [...new Set(refs.filter((r) => r.base === f.base && r.uf === uf).map((r) => r.mes))].sort().reverse(), [refs, f.base, uf]);
  const mes = meses.includes(f.mes) ? f.mes : meses[0] ?? "";
  // pavimentação pede SICRO; as demais tipologias, SINAPI — quando a base está importada. O usuário pode trocar.
  const tipologia = (t: string) => {
    const sugerida = t === "pavimentacao" ? "SICRO" : "SINAPI";
    setF({ ...f, tipologia: t, base: basesImportadas.includes(sugerida) ? sugerida : f.base });
  };
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [cal, setCal] = useState<CalendarioCidade | null>(null);
  useEffect(() => {   // calendário que a cidade traz: feriados e chuva
    const t = setTimeout(() => { if (uf) calendarioCidade(uf, f.municipio).then(setCal).catch(() => setCal(null)); }, 300);
    return () => clearTimeout(t);
  }, [uf, f.municipio]);
  const [ctx, setCtx] = useState({ servico: "", fornecimento: "", padrao: "", prazo_desejado: "", descricao: "" });
  const [pdfs, setPdfs] = useState<File[]>([]);
  const campoCtx = (k: keyof typeof ctx) => ({ value: ctx[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setCtx({ ...ctx, [k]: e.target.value }) });
  const campo = (k: keyof typeof f) => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) });

  useEffect(() => {
    const ouvir = (e: KeyboardEvent) => { if (e.key === "Escape") fechar(); };
    window.addEventListener("keydown", ouvir);
    return () => window.removeEventListener("keydown", ouvir);
  }, [fechar]);

  async function salvar(e: React.FormEvent) {
    e.preventDefault();
    setSalvando(true); setErro(null);
    let obra: Obra;
    try { obra = await obrasApi.criar({ ...f, uf, mes }); }
    catch (x) { setErro((x as Error).message); setSalvando(false); return; }
    // a obra já existe: contexto e projetos que falharem ficam para a aba “Projeto e contexto”
    await projetoApi.salvarContexto(obra.id, { ...ctx, contratante: f.modo === "licitacao" ? "publico" : "privado" }).catch(() => undefined);
    for (const p of pdfs) await projetoApi.anexar(obra.id, p).catch(() => undefined);
    criada(obra);
  }

  return (
    <aside className="painel-lateral estreito">
      <div className="painel-cab"><h2>Nova obra</h2><button className="fechar" onClick={fechar}><X size={18} /></button></div>
      <form className="form" onSubmit={salvar}>
        <label>Nome da obra<input autoFocus required {...campo("nome")} placeholder="Ex.: Residência Silva" /></label>
        <label>Cliente<input {...campo("cliente")} /></label>
        <div className="form-linha">
          <label>Município<input {...campo("municipio")} list="cidades-obra" /></label>
          <datalist id="cidades-obra">{(cal?.cidades ?? []).map((c) => <option key={c} value={c} />)}</datalist>
          <label className="curto">UF<select value={uf} onChange={(e) => setF({ ...f, uf: e.target.value })}>{ufs.map((u) => <option key={u}>{u}</option>)}</select></label>
        </div>
        {cal && (
          <p className="mudo pequeno">Calendário: {cal.chuva_texto}; feriados {cal.feriados.length
            ? [...new Set(cal.feriados.map((x) => x.nome))].join(", ") : "nacionais (cadastre os municipais na obra)"}.</p>)}
        <div className="form-linha">
          <label>Tipologia<select value={f.tipologia} onChange={(e) => tipologia(e.target.value)}>{Object.entries(TIPOLOGIAS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Modo<select {...campo("modo")}>{Object.entries(MODOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        </div>
        <label>{f.tipologia === "pavimentacao" ? "Área pavimentada (m²)" : "Área construída (m²)"}<input {...campo("area")} inputMode="decimal" placeholder="opcional" /></label>
        <fieldset>
          <legend>Data-base (fica congelada na obra)</legend>
          {basesImportadas.length > 1 && (
            <label>Base de preços
              <select {...campo("base")}>{basesImportadas.map((b) => <option key={b} value={b}>{BASES[b] ?? b}</option>)}</select>
            </label>
          )}
          <div className="form-linha">
            <label>{f.base} — mês<select value={mes} onChange={(e) => setF({ ...f, mes: e.target.value })}>{meses.map((m) => <option key={m} value={m}>{mesBR(m)}</option>)}</select></label>
            <label>Encargos<select {...campo("regime")}><option value="SD">Não desonerado</option><option value="CD">Desonerado</option></select></label>
          </div>
          {f.base === "SICRO" && f.regime === "CD" && <p className="mudo pequeno">SICRO desonerado: custos calculados pelo programa com a regra do DNIT e os preços desonerados (o DNIT só publica as composições sem desoneração).</p>}
          <p className="mudo pequeno">O orçamento usa uma base só: {f.base === "SICRO" ? "serviços de edificação entram como composição própria HN" : "para pavimentação, escolha o SICRO"}. Só aparecem os meses já importados para {uf}. Para mudar depois, use “Atualizar data-base” em Revisões: gera revisão nova.</p>
        </fieldset>
        <fieldset>
          <legend>Contexto e projetos (pode completar depois)</legend>
          <div className="form-linha">
            <label>Tipo de serviço<select {...campoCtx("servico")}><option value="">—</option>{Object.entries(OPCOES_CONTEXTO.servico).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label>Fornecimento<select {...campoCtx("fornecimento")}><option value="">—</option>{Object.entries(OPCOES_CONTEXTO.fornecimento).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          </div>
          <div className="form-linha">
            <label>Padrão<select {...campoCtx("padrao")}><option value="">—</option>{Object.entries(OPCOES_CONTEXTO.padrao).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label>Prazo desejado<input {...campoCtx("prazo_desejado")} placeholder="ex.: 4 meses" /></label>
          </div>
          <label>Descrição da obra (escreva ou dite com Windows + H)<textarea rows={4} {...campoCtx("descricao")} placeholder="O que é a obra, o que a HN faz e não faz, quem fornece o material…" /></label>
          <label>Projetos em PDF<input type="file" accept=".pdf,application/pdf" multiple onChange={(e) => setPdfs(Array.from(e.target.files ?? []))} /></label>
          <p className="mudo pequeno">Ao criar, a obra abre em “Projeto e contexto”: lá a IA lê os projetos, faz perguntas e propõe os itens do orçamento.</p>
        </fieldset>
        {erro && <div className="faixa erro">{erro}</div>}
        <div className="acoes"><button type="button" className="btn" onClick={fechar}>Cancelar</button>
          <button className="btn primario" disabled={salvando || !mes}>{salvando ? (pdfs.length ? "Criando e enviando projetos…" : "Criando…") : "Criar obra"}</button></div>
      </form>
    </aside>
  );
}
