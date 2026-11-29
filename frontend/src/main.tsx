/// <reference types="vite/client" />
import React, { lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./style.css";
const Preview = import.meta.env.DEV ? lazy(() => import("./Preview")) : null;
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {Preview && new URLSearchParams(location.search).has("preview") ? (
      <Suspense fallback={<p>Loading development preview…</p>}>
        <Preview />
      </Suspense>
    ) : (
      <App />
    )}
  </React.StrictMode>,
);
