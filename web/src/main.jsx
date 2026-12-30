import React from "react";
import { createRoot } from "react-dom/client";
import App from "./rn/App.jsx";
import "./style.css";

const rootEl = document.getElementById("app");
createRoot(rootEl).render(<App />);
