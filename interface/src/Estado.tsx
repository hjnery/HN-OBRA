import type { EstadoCor } from "./api";

/** Estado sempre com cor + forma: verde círculo, amarelo triângulo, vermelho quadrado. */
export default function Estado({ tipo, children }: { tipo: EstadoCor | "neutro"; children: React.ReactNode }) {
  return <span className={`estado ${tipo}`}>{children}</span>;
}
