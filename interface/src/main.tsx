import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./estilos/hn-tokens.css";
import "./app.css";
import App from "./App";

createRoot(document.getElementById("raiz")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
