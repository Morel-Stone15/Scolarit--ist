import { isAuthenticated, setOnUnauthorized } from "./api.js";
import { renderLoginView, renderWorkspace, toast } from "./app-views.js";
import { renderVerifyView, stopVerifyScanner } from "./verify-view.js";
import "./style.css";

const appEl = document.getElementById("app");

function currentRoute() {
  const hash = window.location.hash.replace(/^#/, "").trim().toLowerCase();
  if (hash === "verification" || hash === "verify") return "verify";
  if (hash === "login") return "login";
  if (hash === "logiciel" || hash === "app") return "app";
  return isAuthenticated() ? "app" : "login";
}

function renderTopSwitch(activeMode) {
  return `
    <div class="public-topbar">
      <div class="public-topbar-brand">
        <span class="brand-mark-sm">IST</span>
        <span>IST Diplômes</span>
      </div>
      <div class="public-topbar-nav">
        <button type="button" class="topbar-link ${activeMode === "login" ? "active" : ""}" id="nav-to-login">
          🎓 Logiciel Scolarité
        </button>
        <button type="button" class="topbar-link ${activeMode === "verify" ? "active" : ""}" id="nav-to-verify">
          🔍 Vérification publique
        </button>
      </div>
    </div>
  `;
}

async function render() {
  await stopVerifyScanner();
  const route = currentRoute();

  if (route === "app" && isAuthenticated()) {
    renderWorkspace(appEl, {
      onLogout: () => {
        window.location.hash = "#login";
      },
    });
    return;
  }

  const mode = route === "verify" ? "verify" : "login";
  appEl.innerHTML = `${renderTopSwitch(mode)}<div id="public-content"></div>`;
  const host = document.getElementById("public-content");

  document.getElementById("nav-to-login").addEventListener("click", () => {
    window.location.hash = isAuthenticated() ? "#logiciel" : "#login";
  });
  document.getElementById("nav-to-verify").addEventListener("click", () => {
    window.location.hash = "#verification";
  });

  if (mode === "verify") {
    renderVerifyView(host, { embedded: false });
  } else {
    renderLoginView(host, {
      onLoginSuccess: () => {
        window.location.hash = "#logiciel";
        render();
      },
      onGoVerify: () => {
        window.location.hash = "#verification";
      },
    });
  }
}

setOnUnauthorized(() => {
  toast("Session expirée. Veuillez vous reconnecter.", "error");
  window.location.hash = "#login";
  render();
});

window.addEventListener("hashchange", render);
render();
