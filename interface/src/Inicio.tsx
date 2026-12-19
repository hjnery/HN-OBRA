import { useEffect, useState } from "react";
import { ArrowRight, Bell, Database, EyeOff, HardHat } from "lucide-react";
import { api, brl, mesBR, obrasApi, painelApi, sistemaApi, type Aviso, type Obra, type Painel, type Referencia } from "./api";
import Sinais, { FASE } from "./Sinais";
import Estado from "./Estado";

export default function Inicio({ irPara }: { irPara: (destino: string) => void }) {
  const [refs, setRefs] = useState<Referencia[] | null>(null);
  const [obras, setObras] = useState<Obra[]>([]);
  const [avisos, setAvisos] = useState<Aviso[] | null>(null);
  const [paineis, setPaineis] = useState<Record<string, Painel>>({});
  useEffect(() => {
    painelApi.todas().then((l) => setPaineis(Object.fromEntries(l.map((x) => [x.obra_id, x])))).catch(() => setPaineis({}));
    api.referencias().then(setRefs).catch(() => setRefs([]));
    obrasApi.listar().then(setObras).catch(() => setObras([]));
    // ao abrir: cópia do dia e resumo semanal (se houver pasta de backup); depois, as pendências já atualizadas
    sistemaApi.rotina().catch(() => undefined).then(() => sistemaApi.avisos()).then(setAvisos).catch(() => setAvisos([]));
  }, []);
  const abrirAviso = (a: Aviso) => irPara(a.obra_id ? `obra/${a.obra_id}/${a.aba ?? "orcamento"}` : a.tela ?? "inicio");
  const ESTADO = { alto: "erro", medio: "atencao", baixo: "ok" } as const;
  const ROTULO = { alto: "urgente", medio: "atenção", baixo: "aviso" } as const;
  // uma linha por base: a referência mais recente, de preferência a do Piauí
  const emUso = [...new Set((refs ?? []).map((r) => r.base))].sort().reverse().map((b) => {
    const daBase = refs!.filter((r) => r.base === b && !r.calculado);
    return daBase.find((r) => r.uf === "PI" && r.mes === daBase[0].mes) ?? daBase[0];
  }).filter(Boolean);

  return (
    <div className="pagina">
      <header className="pagina-topo">
        <div>
          <h1>Bom trabalho, Henrique</h1>
          <p className="sub">Orçamento, planejamento e suprimentos de obras da HN Engenharia.</p>
        </div>
      </header>
      <div className="grade-inicio">
        <section className="cartao pendencias">
          <div className="cartao-titulo"><Bell size={16} /> Pendências{avisos && avisos.length > 0 && <span className="contador">{avisos.length}</span>}</div>
          {refs && refs.length === 0 && (
            <button className="pendencia" onClick={() => irPara("bases")}>
              <Estado tipo="atencao">ação</Estado> Importar a primeira base (SINAPI ou SICRO) <ArrowRight size={14} />
            </button>
          )}
          {(avisos ?? []).map((a) => (
            <div className="pendencia-linha" key={a.chave}>
              <button className="pendencia" onClick={() => abrirAviso(a)}>
                <Estado tipo={ESTADO[a.gravidade]}>{ROTULO[a.gravidade]}</Estado>
                <span className="cresce">{a.obra && <b>{a.obra}: </b>}{a.texto}</span><ArrowRight size={14} />
              </button>
              <button className="btn-icone" title="Já vi: esconder até a situação mudar" onClick={() => sistemaApi.visto(a.chave).then(setAvisos).catch(() => undefined)}><EyeOff size={14} /></button>
            </div>
          ))}
          {avisos === null && <p className="mudo">Conferindo as pendências…</p>}
          {refs && refs.length > 0 && avisos && avisos.length === 0 && <p className="mudo">● Nenhuma pendência.</p>}
        </section>
        <section className="cartao destaque" onClick={() => irPara("bases")} role="button">
          <div className="cartao-titulo"><Database size={16} /> Base em uso</div>
          {emUso.length ? emUso.map((u) => (
            <div key={u.base}>
              <div className="numero-grande mono">{u.base} {mesBR(u.mes)}</div>
              <p className="mudo">{[...new Set(refs!.filter((r) => r.base === u.base && r.mes === u.mes).map((r) => r.uf))].join(", ")} · {u.conferidas.toLocaleString("pt-BR")} composições conferidas no {u.uf}</p>
            </div>
          )) : <p className="mudo">Nenhuma base importada.</p>}
        </section>
        <section className="cartao">
          <div className="cartao-titulo"><HardHat size={16} /> Obras recentes</div>
          {obras.length === 0 ? <button className="pendencia" onClick={() => irPara("obras")}>Criar a primeira obra <ArrowRight size={14} /></button> : obras.slice(0, 5).map((o) => (
            <button className="pendencia obra-linha" key={o.id} onClick={() => irPara(`obra/${o.id}/resumo`)}>
              <span className="cresce obra-linha-texto"><span>{o.nome}{paineis[o.id] && <> <span className="fase">· {FASE[paineis[o.id].fase]}</span></>}</span>
                {paineis[o.id] && <Sinais p={paineis[o.id]} irPara={() => undefined} compacto />}</span>
              <span className="mono">R$ {brl(o.preco_total ?? null)}</span><ArrowRight size={14} />
            </button>
          ))}
        </section>
      </div>
    </div>
  );
}
