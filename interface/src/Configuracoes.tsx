import { useEffect, useState } from "react";
import { Bot, CalendarDays, FolderSync, Gauge, GitBranch, HardDriveDownload, Percent, RotateCcw, Trash2, Truck } from "lucide-react";
import { projetoApi, sistemaApi, supApi, TIPOLOGIAS, type CalendarioPadrao, type FaixasBdi, type Familia, type Limites, type ModeloSequencia, type SituacaoBackup, type SituacaoChave } from "./api";
import Estado from "./Estado";

const DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const dataHora = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)} ${iso.slice(11, 16)}`;
const tamanho = (bytes: number) => (bytes > 1048576 ? `${(bytes / 1048576).toFixed(1).replace(".", ",")} MB` : `${Math.max(1, Math.round(bytes / 1024))} kB`);

/** Configurações do programa: backup, parâmetros de compra por família, calendário padrão e modelos de sequência. */
export default function Configuracoes() {
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const tentar = async <T,>(op: () => Promise<T>, depois: (r: T) => void, ok?: string) => {
    try { depois(await op()); setErro(null); setAviso(ok ?? null); return true; } catch (e) { setErro((e as Error).message); setAviso(null); return false; }
  };
  return (
    <div className="pagina config">
      <header className="pagina-topo"><div><h1>Configurações</h1><p className="sub">Backup, regras de compra, limites de alerta, faixas de BDI, calendário padrão e modelos de sequência.</p></div></header>
      {erro && <div className="faixa erro fixa">■ {erro}</div>}
      {aviso && <div className="faixa ok">● {aviso}</div>}
      <Backup tentar={tentar} />
      <LeituraIA tentar={tentar} />
      <Familias tentar={tentar} />
      <LimitesAlerta tentar={tentar} />
      <FaixasDeBdi tentar={tentar} />
      <Calendario tentar={tentar} />
      <Modelos tentar={tentar} />
    </div>
  );
}
const ORIGEM: Record<SituacaoChave["origem"], string> = { arquivo: "chave gravada neste computador", ambiente: "variável ANTHROPIC_API_KEY do Windows",
  perfil: "login “ant auth login” deste computador", nenhuma: "nenhuma chave" };

function LeituraIA({ tentar }: { tentar: Tentar }) {
  const [s, setS] = useState<SituacaoChave | null>(null);
  const [nova, setNova] = useState("");
  const [teste, setTeste] = useState<{ ok: boolean; mensagem: string } | null>(null);
  const [testando, setTestando] = useState(false);
  useEffect(() => { projetoApi.chave().then(setS).catch(() => undefined); }, []);
  if (!s) return null;
  const testar = async () => { setTestando(true); setTeste(await projetoApi.testarChave().catch((e) => ({ ok: false, mensagem: (e as Error).message }))); setTestando(false); };
  return (
    <section className="cartao">
      <div className="cartao-titulo"><Bot size={16} /> Leitura dos projetos pela API (opcional)
        <span className="direita">{s.configurada ? <Estado tipo="ok">{ORIGEM[s.origem]}{s.final && ` (…${s.final})`}</Estado> : <Estado tipo="neutro">sem chave</Estado>}</span></div>
      <p className="mudo">Sem chave, os projetos são lidos pelo Claude do app: na aba “Projeto e contexto”, use “Pedir ao Claude” e, no app, escreva “atende o HN OBRA”.
        Com uma chave da API da Anthropic, aparece também o botão “Ler pela API”, que lê direto pelo programa ({s.modelo}). A API é cobrada à parte da assinatura do Claude,
        por uso: conta e chave em <span className="mono">console.anthropic.com</span> (Settings › API keys). A chave fica só neste computador, fora dos bancos e do backup.</p>
      <form className="form sup-nova" onSubmit={(e) => { e.preventDefault(); tentar(() => projetoApi.gravarChave(nova), (x) => { setS(x); setNova(""); setTeste(null); }, "Chave gravada."); }}>
        <label className="cresce">Chave da API<input type="password" value={nova} onChange={(e) => setNova(e.target.value)} placeholder="sk-ant-…" autoComplete="off" spellCheck={false} /></label>
        <button className="btn primario" disabled={!nova.trim()}>Gravar chave</button>
        <button type="button" className="btn" disabled={!s.configurada || testando} onClick={testar}>{testando ? "Testando…" : "Testar"}</button>
        {s.origem === "arquivo" && <button type="button" className="btn" onClick={() => tentar(projetoApi.apagarChave, (x) => { setS(x); setTeste(null); }, "Chave apagada deste computador.")}>Apagar</button>}
      </form>
      {teste && <div className={`faixa ${teste.ok ? "ok" : "erro"}`}>{teste.ok ? "● " : "■ "}{teste.mensagem}</div>}
      <p className="mudo pequeno">Estimativa para 10 pranchas A1: análise em torno de US$ 0,50 a 1,50; gerar os itens, que consulta a base muitas vezes, de US$ 1 a 5. O valor exato de cada leitura aparece no histórico da obra.</p>
    </section>
  );
}

type Tentar = <T,>(op: () => Promise<T>, depois: (r: T) => void, ok?: string) => Promise<boolean>;

function Backup({ tentar }: { tentar: Tentar }) {
  const [b, setB] = useState<SituacaoBackup | null>(null);
  const [pasta, setPasta] = useState("");
  const [confirmar, setConfirmar] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => { sistemaApi.backup().then((x) => { setB(x); setPasta(x.pasta ?? ""); }).catch(() => undefined); }, []);
  if (!b) return null;
  const fazer = async () => { setOcupado(true); await tentar(sistemaApi.fazerBackup, setB, "Cópia feita agora."); setOcupado(false); };
  const restaurar = async (arquivo: string) => {
    setOcupado(true); setConfirmar(null);
    await tentar(() => sistemaApi.restaurar(arquivo), setB, "Cópia restaurada. O estado anterior ficou guardado como “antes de restaurar”. Reabra as obras para ver os dados restaurados.");
    setOcupado(false);
  };
  const ultima = b.copias[0];
  return (
    <section className="cartao">
      <div className="cartao-titulo"><FolderSync size={16} /> Backup no Google Drive
        <span className="direita">{!b.pasta ? <Estado tipo="erro">sem pasta</Estado> : !b.pasta_ok ? <Estado tipo="erro">pasta não encontrada</Estado>
          : ultima ? <Estado tipo="ok">última cópia em {dataHora(ultima.data)}</Estado> : <Estado tipo="atencao">nenhuma cópia ainda</Estado>}</span></div>
      <p className="mudo">O programa copia os bancos uma vez por dia, ao abrir, e também antes de importar uma base e antes de emitir uma revisão. Guarda as últimas {b.manter} cópias
        e grava o <span className="mono">resumo-semanal.md</span> na mesma pasta. Escolha uma pasta dentro do Google Drive para computador (por exemplo <span className="mono">G:\Meu Drive\HN OBRA\backup</span>).</p>
      <form className="form sup-nova" onSubmit={(e) => { e.preventDefault(); tentar(() => sistemaApi.definirPasta(pasta), setB, "Pasta de backup gravada."); }}>
        <label className="cresce">Pasta de backup<input value={pasta} onChange={(e) => setPasta(e.target.value)} placeholder="Cole aqui o caminho da pasta (ela precisa existir)" spellCheck={false} /></label>
        <button className="btn" disabled={!pasta.trim() || pasta === b.pasta}>Usar esta pasta</button>
        <button type="button" className="btn primario" disabled={!b.pasta_ok || ocupado} onClick={fazer}><HardDriveDownload size={14} /> {ocupado ? "Copiando…" : "Fazer cópia agora"}</button>
      </form>
      {b.copias.length > 0 && (
        <div className="tabela-rolagem baixa">
          <table className="tabela compacta">
            <thead><tr><th>Data</th><th>Motivo</th><th className="num">Tamanho</th><th /></tr></thead>
            <tbody>{b.copias.map((c) => (
              <tr key={c.arquivo}><td className="mono">{dataHora(c.data)}</td><td>{c.motivo_nome}</td><td className="num mono">{tamanho(c.tamanho)}</td>
                <td className="direita-acoes">{confirmar === c.arquivo
                  ? <><span className="texto-erro pequeno">Trocar os dados atuais pelos desta cópia?</span> <button className="btn pequeno primario" onClick={() => restaurar(c.arquivo)}>Sim, restaurar</button> <button className="btn pequeno" onClick={() => setConfirmar(null)}>Não</button></>
                  : <button className="btn pequeno" disabled={ocupado} onClick={() => setConfirmar(c.arquivo)}><RotateCcw size={13} /> Restaurar</button>}</td></tr>))}</tbody>
          </table>
        </div>)}
      <p className="mudo pequeno">Para levar o programa a outro computador: instale, informe aqui a mesma pasta do Drive e restaure a cópia mais recente. Dados deste computador: <span className="mono">{b.pasta_dados}</span></p>
    </section>
  );
}

function Familias({ tentar }: { tentar: Tentar }) {
  const [fs, setFs] = useState<Familia[]>([]);
  useEffect(() => { supApi.familias().then(setFs).catch(() => undefined); }, []);
  const lotes = (l: Record<string, string>) => Object.entries(l).map(([u, v]) => `${u}=${v.replace(".", ",")}`).join("; ");
  const lerLotes = (texto: string) => Object.fromEntries(texto.split(";").map((p) => p.split("=").map((x) => x.trim())).filter((p) => p.length === 2 && p[0] && p[1])
    .map(([u, v]) => [u, v.replace(",", ".")]));
  const campo = (f: Familia, nome: "prazo" | "margem" | "janela" | "perda", largura = 64) => (
    <input className="celula-num" style={{ width: largura }} inputMode="decimal" defaultValue={String(f[nome]).replace(".", ",")} key={`${f.familia}-${nome}-${f[nome]}`}
      onBlur={(e) => { const v = e.target.value.trim().replace(",", "."); if (v !== String(f[nome])) tentar(() => supApi.salvarFamilia(f.familia, { [nome]: v }), setFs); }}
      onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />);
  return (
    <section className="cartao">
      <div className="cartao-titulo"><Truck size={16} /> Regras de compra por família de material</div>
      <p className="mudo">Valem para todas as obras; em cada obra dá para ajustar um material específico. São propostas iniciais, para calibrar com as compras reais da HN.
        Prazos em dias corridos. Janela 0 = comprar tudo de uma vez. Lote: um por unidade do insumo, como <span className="mono">KG=50</span>.</p>
      <table className="tabela compacta config-familias">
        <thead><tr><th>Família</th><th className="num" title="Dias entre pedir e receber">Prazo de entrega</th><th className="num" title="Folga antes do dia em que o material precisa estar na obra">Margem</th>
          <th className="num" title="Dias de consumo que cada pedido cobre">Janela</th><th title="O pedido sobe para o múltiplo do lote">Lote de compra</th>
          <th className="num" title="Acréscimo sobre o consumo da composição">Perda a mais (%)</th><th /></tr></thead>
        <tbody>{fs.map((f) => (
          <tr key={f.familia}>
            <td><b>{f.nome}</b><div className="mudo pequeno">{f.lote_nome}</div></td>
            <td className="num">{campo(f, "prazo")}</td><td className="num">{campo(f, "margem")}</td><td className="num">{campo(f, "janela")}</td>
            <td><input className="celula-edit mono" defaultValue={lotes(f.lotes)} key={`${f.familia}-${lotes(f.lotes)}`} placeholder="sem lote"
              onBlur={(e) => { if (e.target.value !== lotes(f.lotes)) tentar(() => supApi.salvarFamilia(f.familia, { lotes: lerLotes(e.target.value) }), setFs); }} /></td>
            <td className="num">{campo(f, "perda")}</td>
            <td className="direita-acoes">{f.origem === "editado"
              ? <button className="btn pequeno" title={`Padrão: prazo ${f.padrao.prazo}, margem ${f.padrao.margem}, janela ${f.padrao.janela}`} onClick={() => tentar(() => supApi.salvarFamilia(f.familia, { padrao: true }), setFs)}><RotateCcw size={13} /> Voltar ao padrão</button>
              : <span className="mudo pequeno">padrão</span>}</td>
          </tr>))}</tbody>
      </table>
    </section>
  );
}

const CAMPOS_LIMITE: [keyof Limites, string, string][] = [
  ["mercado_ok", "Mercado: verde até (± %)", "Diferença entre o preço oficial e a mediana de mercado que ainda é normal."],
  ["mercado_atencao", "Mercado: amarelo até (± %)", "Acima disso a diferença aparece em vermelho."],
  ["mercado_meses", "Preço de mercado vale por (meses)", "Fonte mais antiga que isso aparece como desatualizada."],
  ["abc_a", "Curva ABC: faixa A até (% acumulado)", "Itens que somam esse percentual do custo são faixa A."],
  ["abc_b", "Curva ABC: faixa B até (% acumulado)", "Entre o limite A e este é faixa B; o resto é C."],
];

function LimitesAlerta({ tentar }: { tentar: Tentar }) {
  const [l, setL] = useState<Limites | null>(null);
  useEffect(() => { sistemaApi.limites().then(setL).catch(() => undefined); }, []);
  if (!l) return null;
  return (
    <section className="cartao">
      <div className="cartao-titulo"><Gauge size={16} /> Limites de alerta
        <span className="direita"><button className="btn pequeno" onClick={() => tentar(() => sistemaApi.salvarLimites({ padrao: true }), setL, "Limites de volta ao padrão.")}>Voltar ao padrão</button></span></div>
      <p className="mudo">Valem para todas as obras: cores da aba Mercado, validade dos preços de mercado e faixas da curva ABC (que também define a estratégia de compra em Suprimentos). Padrão: 10 / 25 %, 6 meses, 80 / 95 %.</p>
      <div className="form limites">{CAMPOS_LIMITE.map(([campo, rotulo, dica]) => (
        <label key={campo} title={dica}>{rotulo}
          <input inputMode="decimal" defaultValue={String(l[campo]).replace(".", ",")} key={String(l[campo])}
            onBlur={(e) => { const v = e.target.value.trim().replace(",", "."); const el = e.target; const antes = String(l[campo]).replace(".", ","); if (v && v !== String(l[campo])) tentar(() => sistemaApi.salvarLimites({ [campo]: v }), setL).then((ok) => { if (!ok) el.value = antes; }); else el.value = antes; }}
            onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} /></label>))}</div>
    </section>
  );
}

const PERFIS_BDI = { edificios: "Edifícios", rodovias: "Rodovias e pavimentação", fornecimento: "Fornecimento (BDI diferenciado)" } as const;
const COMPONENTES_BDI: [string, string][] = [["adm_central", "Administração central"], ["seguro_garantia", "Seguro e garantia"], ["risco", "Risco"],
  ["despesas_financeiras", "Despesas financeiras"], ["lucro", "Lucro"], ["bdi", "BDI final"]];

function FaixasDeBdi({ tentar }: { tentar: Tentar }) {
  const [f, setF] = useState<FaixasBdi | null>(null);
  const [perfil, setPerfil] = useState<keyof typeof PERFIS_BDI>("edificios");
  useEffect(() => { sistemaApi.faixasBdi().then(setF).catch(() => undefined); }, []);
  if (!f) return null;
  const br = (v: string) => v.replace(".", ",");
  return (
    <section className="cartao">
      <div className="cartao-titulo"><Percent size={16} /> Faixas de referência do BDI
        <span className="direita">{f.proprias.length > 0
          ? <button className="btn pequeno" onClick={() => tentar(() => sistemaApi.salvarFaixasBdi({ padrao: true }), setF, "Faixas de volta às do acórdão.")}>Voltar às do TCU</button>
          : <Estado tipo="ok">faixas do Acórdão TCU 2622/2013</Estado>}</span></div>
      <p className="mudo">Mínimo (1º quartil), médio e máximo (3º quartil), em %. Componente fora da faixa aparece em amarelo na aba BDI; BDI final fora, em vermelho. <b>Confira com o acórdão antes de usar em licitação</b> e corrija aqui se houver diferença.</p>
      <div className="segmentado">{(Object.keys(PERFIS_BDI) as (keyof typeof PERFIS_BDI)[]).map((p) => (
        <button key={p} className={p === perfil ? "ativo" : ""} onClick={() => setPerfil(p)}>{PERFIS_BDI[p]}</button>))}</div>
      <table className="tabela compacta config-familias">
        <thead><tr><th>Componente</th><th className="num">Mínimo</th><th className="num">Médio</th><th className="num">Máximo</th><th /></tr></thead>
        <tbody>{COMPONENTES_BDI.map(([nome, rotulo]) => {
          const faixa = f[perfil][nome], propria = f.proprias.includes(`${perfil}.${nome}`);
          return (
            <tr key={`${perfil}-${nome}`}><td><b>{rotulo}</b></td>
              {faixa.map((v, i) => (
                <td className="num" key={i}><input className={`celula-num curta ${propria ? "proprio" : ""}`} inputMode="decimal" defaultValue={br(v)} key={v}
                  onBlur={(e) => { const novo = e.target.value.trim().replace(",", "."); const el = e.target; if (novo && Number(novo) !== Number(v)) tentar(() => sistemaApi.salvarFaixasBdi({ [perfil]: { [nome]: faixa.map((x, n) => (n === i ? novo : x)) } }), setF).then((ok) => { if (!ok) el.value = br(v); }); else el.value = br(v); }}
                  onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} /></td>))}
              <td className="direita-acoes">{propria
                ? <button className="btn pequeno" onClick={() => tentar(() => sistemaApi.salvarFaixasBdi({ [perfil]: { [nome]: null } }), setF)}><RotateCcw size={12} /> TCU</button>
                : <span className="mudo pequeno">TCU</span>}</td></tr>);
        })}</tbody>
      </table>
    </section>
  );
}

function Calendario({ tentar }: { tentar: Tentar }) {
  const [c, setC] = useState<CalendarioPadrao | null>(null);
  useEffect(() => { sistemaApi.calendario().then(setC).catch(() => undefined); }, []);
  if (!c) return null;
  const salvar = (dados: Record<string, unknown>) => tentar(() => sistemaApi.salvarCalendario(dados), setC);
  return (
    <section className="cartao">
      <div className="cartao-titulo"><CalendarDays size={16} /> Calendário padrão das obras novas</div>
      <p className="mudo">Jornada e período chuvoso com que cada obra começa; depois, cada obra tem o seu calendário (aba Planejamento). Os feriados nacionais, do Piauí e de Teresina já vêm no programa.</p>
      <div className="jornada">{DIAS.map((d, i) => (
        <label key={d}><span>{d}</span>
          <input type="number" min={0} max={24} step={0.5} defaultValue={c.jornada[i]} key={c.jornada[i]}
            onBlur={(e) => { if (e.target.value !== c.jornada[i]) salvar({ jornada: c.jornada.map((h, n) => (n === i ? e.target.value || "0" : h)) }); }} /></label>))}</div>
      <h3 className="secao">Período chuvoso</h3>
      <div className="meses">{MESES.map((m, i) => (
        <button key={m} className={c.chuva_meses.includes(i + 1) ? "ativo" : ""}
          onClick={() => salvar({ chuva_meses: c.chuva_meses.includes(i + 1) ? c.chuva_meses.filter((x) => x !== i + 1) : [...c.chuva_meses, i + 1] })}>{m}</button>))}</div>
      <div className="form curto"><label>Rendimento das tarefas a céu aberto nesses meses (%)
        <input type="number" min={1} max={100} defaultValue={Math.round(Number(c.chuva_fator) * 100)} key={c.chuva_fator}
          onBlur={(e) => { const f = String(Number(e.target.value) / 100); if (f !== c.chuva_fator) salvar({ chuva_fator: f }); }} /></label></div>
    </section>
  );
}

function Modelos({ tentar }: { tentar: Tentar }) {
  const [ms, setMs] = useState<ModeloSequencia[]>([]);
  useEffect(() => { sistemaApi.modelos().then(setMs).catch(() => undefined); }, []);
  return (
    <section className="cartao">
      <div className="cartao-titulo"><GitBranch size={16} /> Modelos de sequência</div>
      <p className="mudo">Sequência padrão das etapas por tipo de obra. O assistente monta o modelo e envia pelo pacote de troca (tela Assistente); ao gerar o cronograma de uma obra, escolha “Pelo modelo de sequência”.</p>
      {ms.length === 0 ? <p className="mudo">Nenhum modelo ainda. Peça ao assistente: “monte um modelo de sequência para casa térrea e gere o pacote”.</p> : (
        <table className="tabela compacta">
          <thead><tr><th>Modelo</th><th>Tipo de obra</th><th>Atividades</th><th className="num">Dependências</th><th /></tr></thead>
          <tbody>{ms.map((m) => (
            <tr key={m.id}><td><b>{m.nome}</b></td><td>{TIPOLOGIAS[m.tipologia] ?? m.tipologia}</td>
              <td className="mudo pequeno">{m.atividades.map((a) => a.nome).join(" → ")}</td><td className="num mono">{m.dependencias.length}</td>
              <td className="direita-acoes"><button className="btn-icone" title="Excluir o modelo" onClick={() => tentar(() => sistemaApi.excluirModelo(m.id), setMs)}><Trash2 size={14} /></button></td></tr>))}</tbody>
        </table>)}
    </section>
  );
}
