import { useEffect, useState } from "react";
import { Database, FolderOpen, Bell } from "lucide-react";

type Saude = { programa: string; versao: string; bancos: Record<string, boolean> };

function Logo() {
  // Regra HN: só o arquivo oficial. Copie logo-hn-completo-branco.svg para interface/public/marca/.
  const [temLogo, setTemLogo] = useState(true);
  if (!temLogo) return <span className="nome-empresa">HN Engenharia</span>;
  return (
    <img
      className="logo"
      src="./marca/logo-hn-completo-branco.svg"
      alt="HN Engenharia"
      onError={() => setTemLogo(false)}
    />
  );
}

export default function App() {
  const [saude, setSaude] = useState<Saude | null>(null);
  const [erro, setErro] = useState(false);

  useEffect(() => {
    fetch("/api/saude")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setSaude)
      .catch(() => setErro(true));
  }, []);

  const bancosOk = saude && Object.values(saude.bancos).every(Boolean);

  return (
    <div className="app">
      <header className="hn-faixa topo">
        <div className="topo-linha">
          <Logo />
          <span className="hn-rotulo topo-rotulo">Orçamento · Planejamento · Suprimentos</span>
        </div>
        <h1 className="hn-titulo">HN OBRA</h1>
        <span className="hn-cota" />
        <span className="hn-marca" />
      </header>

      <main className="conteudo">
        <section className="hn-frame painel">
          <span className="hn-rotulo">Pendências</span>
          <p className="vazio">
            <Bell size={18} aria-hidden /> Nenhuma pendência. As bases e as obras aparecem aqui a partir da Fase 1.
          </p>
        </section>

        <section className="hn-frame painel">
          <span className="hn-rotulo">Sistema</span>
          <table className="hn-tabela">
            <tbody>
              <tr>
                <td>Serviço local</td>
                <td>
                  {erro ? (
                    <span className="hn-estado critico">sem resposta</span>
                  ) : saude ? (
                    <span className="hn-estado ok">ativo</span>
                  ) : (
                    <span className="hn-estado atencao">verificando</span>
                  )}
                </td>
              </tr>
              <tr>
                <td>
                  <Database size={16} aria-hidden /> Bancos (bases e obras)
                </td>
                <td>{bancosOk ? <span className="hn-estado ok">prontos</span> : <span className="hn-estado atencao">—</span>}</td>
              </tr>
              <tr>
                <td>
                  <FolderOpen size={16} aria-hidden /> Versão
                </td>
                <td className="hn-num">{saude?.versao ?? "—"}</td>
              </tr>
            </tbody>
          </table>
        </section>
      </main>
    </div>
  );
}
