import {
  DIPLOMA_TYPES,
  MENTION_LABELS,
  STATUS_LABELS,
  apiDelete,
  apiDownloadBlob,
  apiGet,
  apiPost,
  apiPut,
  apiUpload,
  clearSession,
  escapeHtml,
  formatDateFr,
  getApiBase,
  getLastEmail,
  getServerRoot,
  getUser,
  login,
  resetApiBase,
  setApiBase,
  testHealth,
  updateStoredUser,
} from "./api.js";
import { renderVerifyView, stopVerifyScanner } from "./verify-view.js";

const PAGE_SIZE = 50;

// ── Toast & Modal helpers ───────────────────────────────────────────────────

function ensureToastRoot() {
  let root = document.getElementById("toast-root");
  if (!root) {
    root = document.createElement("div");
    root.id = "toast-root";
    document.body.appendChild(root);
  }
  return root;
}

export function toast(message, type = "info", duration = 4200) {
  const root = ensureToastRoot();
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => {
    el.classList.add("toast-out");
    setTimeout(() => el.remove(), 260);
  }, duration);
}

function openModal({ title, bodyHtml, width = "640px", onMount }) {
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.innerHTML = `
    <div class="modal-box" style="max-width:${escapeHtml(width)}" role="dialog" aria-modal="true">
      <div class="modal-head">
        <h3>${escapeHtml(title)}</h3>
        <button type="button" class="icon-btn modal-close" aria-label="Fermer">✕</button>
      </div>
      <div class="modal-body">${bodyHtml}</div>
    </div>
  `;
  const close = () => overlay.remove();
  overlay.querySelector(".modal-close").addEventListener("click", close);
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) close();
  });
  document.body.appendChild(overlay);
  if (typeof onMount === "function") {
    onMount(overlay, close);
  }
  return { overlay, close };
}

function askPasswordModal(title, promptText, confirmLabel = "Valider") {
  return new Promise((resolve) => {
    let resolved = false;
    openModal({
      title,
      width: "440px",
      bodyHtml: `
        <p class="muted">${escapeHtml(promptText)}</p>
        <form id="pwd-form" class="stack-form">
          <label>
            <span>Mot de passe</span>
            <input type="password" name="password" required autocomplete="current-password" placeholder="Votre mot de passe…" />
          </label>
          <div class="modal-actions">
            <button type="button" class="btn btn-ghost" data-cancel>Annuler</button>
            <button type="submit" class="btn btn-gold">${escapeHtml(confirmLabel)}</button>
          </div>
        </form>
      `,
      onMount: (ov, close) => {
        const input = ov.querySelector("input[name=password]");
        input.focus();
        ov.querySelector("[data-cancel]").addEventListener("click", () => {
          resolved = true;
          close();
          resolve(null);
        });
        ov.querySelector("#pwd-form").addEventListener("submit", (e) => {
          e.preventDefault();
          const val = input.value.trim();
          if (!val) return;
          resolved = true;
          close();
          resolve(val);
        });
        const origClose = ov.querySelector(".modal-close").onclick;
        ov.querySelector(".modal-close").addEventListener("click", () => {
          if (!resolved) resolve(null);
          if (origClose) origClose();
        });
        ov.addEventListener("click", (e) => {
          if (e.target === ov && !resolved) resolve(null);
        });
      },
    });
  });
}

function statusBadge(status) {
  const s = String(status || "BROUILLON").toUpperCase();
  const label = STATUS_LABELS[s] || s.replaceAll("_", " ");
  return `<span class="badge badge-${escapeHtml(s)}">${escapeHtml(label)}</span>`;
}

function formatInputDate(val) {
  if (!val) return "";
  return String(val).slice(0, 10);
}

// ── Login View ──────────────────────────────────────────────────────────────

export function renderLoginView(container, { onLoginSuccess, onGoVerify }) {
  container.innerHTML = `
    <div class="login-page">
      <div class="login-card panel">
        <div class="login-brand">
          <div class="brand-mark-lg">IST</div>
          <h1>IST Diplômes</h1>
          <p class="muted">Système de Gestion des Diplômes Universitaires</p>
        </div>

        <form id="login-form" class="stack-form">
          <label>
            <span>Adresse Email</span>
            <input type="email" name="email" required value="${escapeHtml(getLastEmail())}" placeholder="admin@ist.edu" autocomplete="username" />
          </label>
          <label>
            <span>Mot de passe</span>
            <input type="password" name="password" required placeholder="••••••••" autocomplete="current-password" />
          </label>
          <div id="login-error"></div>
          <button type="submit" class="btn btn-gold btn-block" id="login-submit">Se connecter au logiciel</button>
        </form>

        <details class="api-config-box">
          <summary>⚙️ Configurer le serveur API</summary>
          <div class="stack-form" style="margin-top:10px">
            <label>
              <span>URL du serveur backend</span>
              <input id="login-api-input" value="${escapeHtml(getApiBase())}" placeholder="/api/v1 ou https://api.ist-ga.com/api/v1" />
            </label>
            <div class="inline-row wrap">
              <button type="button" class="btn btn-accent btn-sm" id="login-api-test">Appliquer &amp; Tester</button>
              <button type="button" class="btn btn-ghost btn-sm" id="login-api-reset">Par défaut (/api/v1)</button>
            </div>
            <div id="login-api-status" class="small muted"></div>
          </div>
        </details>

        <div class="login-footer">
          <button type="button" class="link-btn" id="go-verify-btn">
            🔍 Vérifier un diplôme ou accéder au Portail Étudiant
          </button>
        </div>
      </div>
    </div>
  `;

  const form = container.querySelector("#login-form");
  const errEl = container.querySelector("#login-error");
  const submitBtn = container.querySelector("#login-submit");
  const apiInput = container.querySelector("#login-api-input");
  const apiStatus = container.querySelector("#login-api-status");

  container.querySelector("#go-verify-btn").addEventListener("click", onGoVerify);

  container.querySelector("#login-api-test").addEventListener("click", async () => {
    const saved = setApiBase(apiInput.value);
    apiInput.value = saved;
    apiStatus.textContent = "Test de connexion…";
    apiStatus.style.color = "var(--text-muted)";
    try {
      await testHealth();
      apiStatus.textContent = `✅ Connecté à ${saved}`;
      apiStatus.style.color = "var(--success)";
    } catch (err) {
      apiStatus.textContent = `❌ Hors ligne : ${err.message}`;
      apiStatus.style.color = "var(--error)";
    }
  });

  container.querySelector("#login-api-reset").addEventListener("click", () => {
    const def = resetApiBase();
    apiInput.value = def;
    apiStatus.textContent = `URL réinitialisée : ${def}`;
    apiStatus.style.color = "var(--text-muted)";
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errEl.innerHTML = "";
    const email = form.email.value.trim();
    const password = form.password.value;
    submitBtn.disabled = true;
    submitBtn.textContent = "Connexion en cours…";
    try {
      await login(email, password);
      toast("Connexion réussie.", "success");
      onLoginSuccess();
    } catch (err) {
      errEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      submitBtn.disabled = false;
      submitBtn.textContent = "Se connecter au logiciel";
    }
  });
}

// ── Authenticated Workspace ─────────────────────────────────────────────────

export function renderWorkspace(container, { onLogout }) {
  const state = {
    page: "dashboard",
    specialities: [],
    templates: [],
    studentsPage: 0,
    studentsQuery: "",
    studentsHasNext: false,
    diplomas: [],
    diplomasPage: 0,
    diplomasType: "TOUS",
    diplomasStatus: "TOUS",
    diplomasQuery: "",
  };

  function userInfo() {
    return getUser() || { full_name: "Administrateur", role: "LECTEUR", user_id: "" };
  }

  function isAdmin() {
    return ["SUPER_ADMIN", "ADMIN"].includes(userInfo().role);
  }

  function isScolarite() {
    return ["SUPER_ADMIN", "ADMIN", "SCOLARITE"].includes(userInfo().role);
  }

  function isSuperAdmin() {
    return userInfo().role === "SUPER_ADMIN";
  }

  container.innerHTML = `
    <div class="workspace">
      <aside class="sidebar" id="sidebar">
        <div class="sidebar-brand">
          <div class="brand-mark">IST</div>
          <div>
            <strong>IST Diplômes</strong>
            <div class="small muted" id="sidebar-user">${escapeHtml(userInfo().full_name)}</div>
            <div class="role-pill">${escapeHtml(userInfo().role)}</div>
          </div>
        </div>

        <nav class="sidebar-nav">
          <button class="nav-item active" data-page="dashboard">🏠 Tableau de Bord</button>
          <button class="nav-item" data-page="students">👨‍🎓 Étudiants</button>
          <button class="nav-item" data-page="diplomas">🎓 Diplômes</button>
          <button class="nav-item" data-page="verify">🔍 Vérification QR</button>
          <button class="nav-item" data-page="config">⚙️ Configuration</button>
        </nav>

        <div class="sidebar-footer">
          <button class="nav-item nav-logout" id="btn-logout">🚪 Déconnexion</button>
        </div>
      </aside>

      <div class="workspace-main">
        <header class="mobile-bar">
          <button class="icon-btn" id="mobile-menu-btn" aria-label="Menu">☰</button>
          <strong>IST Diplômes</strong>
          <span class="small muted">${escapeHtml(userInfo().role)}</span>
        </header>
        <main id="page-content" class="page-content"></main>
      </div>
    </div>
  `;

  const sidebar = container.querySelector("#sidebar");
  const content = container.querySelector("#page-content");

  container.querySelector("#mobile-menu-btn").addEventListener("click", () => {
    sidebar.classList.toggle("open");
  });

  container.querySelector("#btn-logout").addEventListener("click", () => {
    if (!confirm("Voulez-vous vous déconnecter ?")) return;
    stopVerifyScanner();
    clearSession();
    onLogout();
  });

  async function loadMeta(force = false) {
    if (!force && state.specialities.length && state.templates.length) return;
    try {
      const [specs, tpls] = await Promise.all([
        apiGet("/specialities"),
        apiGet("/templates"),
      ]);
      state.specialities = Array.isArray(specs) ? specs : [];
      state.templates = Array.isArray(tpls) ? tpls : [];
    } catch {
      // handled in page calls
    }
  }

  function specName(id) {
    const found = state.specialities.find((s) => s.id === id);
    return found ? found.name : "—";
  }

  function diplomaLevel(d) {
    if (d.template_level) return String(d.template_level).toUpperCase();
    const tpl = state.templates.find((t) => t.id === d.template_id);
    return tpl ? String(tpl.level).toUpperCase() : "";
  }

  async function navigate(page) {
    await stopVerifyScanner();
    state.page = page;
    sidebar.classList.remove("open");
    container.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.page === page);
    });
    if (page === "dashboard") return renderDashboard();
    if (page === "students") return renderStudents();
    if (page === "diplomas") return renderDiplomas();
    if (page === "verify") return renderVerifyView(content, { embedded: true });
    if (page === "config") return renderConfig();
  }

  container.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.page));
  });

  // ── 1. Dashboard ──────────────────────────────────────────────────────────

  async function renderDashboard() {
    content.innerHTML = `
      <div class="page-head">
        <div>
          <h1>🏠 Tableau de Bord</h1>
          <p class="muted">Vue d'ensemble des étudiants et des diplômes IST.</p>
        </div>
        <div class="btn-group">
          ${isScolarite() ? `<button class="btn btn-gold" id="dash-import">📥 Importer PV / JSON</button>` : ""}
          ${isScolarite() ? `<button class="btn btn-success" id="dash-new-dip">➕ Nouveau diplôme</button>` : ""}
          <button class="btn btn-accent" id="dash-refresh">↻ Actualiser</button>
        </div>
      </div>
      <div id="dash-body"><div class="panel pad muted">Chargement des statistiques…</div></div>
    `;

    content.querySelector("#dash-refresh").addEventListener("click", renderDashboard);
    content.querySelector("#dash-import")?.addEventListener("click", async () => {
      await loadMeta();
      openImportModal(() => renderDashboard());
    });
    content.querySelector("#dash-new-dip")?.addEventListener("click", async () => {
      await loadMeta();
      openDiplomaFormModal({ onSave: () => navigate("diplomas") });
    });

    try {
      const data = await apiGet("/dashboard");
      const body = content.querySelector("#dash-body");
      if (!body) return;
      const kpis = [
        ["👨‍🎓", "Étudiants", data.total_students, "var(--accent)"],
        ["🎓", "Diplômes", data.total_diplomas, "#6EA8FE"],
        ["✅", "Validés", data.diplomas_valides, "var(--success)"],
        ["🖨️", "Imprimés", data.diplomas_imprimes, "var(--gold)"],
        ["📦", "Remis", data.diplomas_remis, "var(--warning)"],
        ["📝", "Brouillons", data.diplomas_brouillon, "var(--text-muted)"],
      ];
      body.innerHTML = `
        <div class="kpi-grid">
          ${kpis
            .map(
              ([icon, label, val, color]) => `
            <div class="panel kpi-card">
              <div class="kpi-icon">${icon}</div>
              <div class="kpi-value" style="color:${color}">${escapeHtml(val)}</div>
              <div class="kpi-label">${escapeHtml(label)}</div>
            </div>`,
            )
            .join("")}
        </div>
        <div class="two-col">
          <section class="panel pad">
            <h3>👨‍🎓 Derniers étudiants inscrits</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Matricule</th><th>Nom complet</th><th>Date</th></tr></thead>
                <tbody>
                  ${
                    (data.recent_students || []).length
                      ? data.recent_students
                          .map(
                            (s) => `<tr>
                              <td class="mono gold">${escapeHtml(s.matricule)}</td>
                              <td><strong>${escapeHtml(s.last_name)}</strong> ${escapeHtml(s.first_name)}</td>
                              <td class="muted">${escapeHtml(formatDateFr(s.created_at))}</td>
                            </tr>`,
                          )
                          .join("")
                      : `<tr><td colspan="3" class="muted center">Aucun étudiant.</td></tr>`
                  }
                </tbody>
              </table>
            </div>
          </section>
          <section class="panel pad">
            <h3>🎓 Derniers diplômes</h3>
            <div class="table-wrap">
              <table>
                <thead><tr><th>N° Série</th><th>Filière</th><th>Statut</th></tr></thead>
                <tbody>
                  ${
                    (data.recent_diplomas || []).length
                      ? data.recent_diplomas
                          .map(
                            (d) => `<tr>
                              <td class="mono gold">${escapeHtml(d.serial_number)}</td>
                              <td class="muted">${escapeHtml(d.filiere || "—")}</td>
                              <td>${statusBadge(d.status)}</td>
                            </tr>`,
                          )
                          .join("")
                      : `<tr><td colspan="3" class="muted center">Aucun diplôme.</td></tr>`
                  }
                </tbody>
              </table>
            </div>
          </section>
        </div>
      `;
    } catch (err) {
      const body = content.querySelector("#dash-body");
      if (body) body.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
    }
  }

  // ── 2. Students ───────────────────────────────────────────────────────────

  async function renderStudents() {
    await loadMeta();
    content.innerHTML = `
      <div class="page-head">
        <div>
          <h1>👨‍🎓 Gestion des Étudiants</h1>
          <p class="muted">Recherche serveur et pagination sur toute la base.</p>
        </div>
        <div class="btn-group">
          <button class="btn btn-accent" id="stu-refresh">↻ Actualiser</button>
          ${isScolarite() ? `<button class="btn btn-success" id="stu-add">➕ Ajouter Étudiant</button>` : ""}
        </div>
      </div>

      <section class="panel pad-sm toolbar">
        <input id="stu-search" placeholder="🔍 Rechercher par nom, prénom ou matricule…" value="${escapeHtml(state.studentsQuery)}" />
        <span id="stu-count" class="gold bold small"></span>
      </section>

      <section class="panel">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Matricule</th>
                <th>Nom</th>
                <th>Prénom(s)</th>
                <th>Sexe</th>
                <th>Spécialité</th>
                <th>Inscription</th>
                <th class="right">Actions</th>
              </tr>
            </thead>
            <tbody id="stu-rows"><tr><td colspan="7" class="muted center">Chargement…</td></tr></tbody>
          </table>
        </div>
        <div class="pager">
          <button class="btn btn-ghost btn-sm" id="stu-prev">◀ Précédent</button>
          <span id="stu-page-lbl" class="small muted">Page 1</span>
          <button class="btn btn-ghost btn-sm" id="stu-next">Suivant ▶</button>
        </div>
      </section>
    `;

    let debounceTimer = null;
    const searchInput = content.querySelector("#stu-search");
    searchInput.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        state.studentsQuery = searchInput.value.trim();
        state.studentsPage = 0;
        fetchStudents();
      }, 300);
    });

    content.querySelector("#stu-refresh").addEventListener("click", fetchStudents);
    content.querySelector("#stu-add")?.addEventListener("click", () => {
      openStudentFormModal({ onSave: fetchStudents });
    });
    content.querySelector("#stu-prev").addEventListener("click", () => {
      if (state.studentsPage > 0) {
        state.studentsPage -= 1;
        fetchStudents();
      }
    });
    content.querySelector("#stu-next").addEventListener("click", () => {
      if (state.studentsHasNext) {
        state.studentsPage += 1;
        fetchStudents();
      }
    });

    async function fetchStudents() {
      const tbody = content.querySelector("#stu-rows");
      const countLbl = content.querySelector("#stu-count");
      const pageLbl = content.querySelector("#stu-page-lbl");
      const prevBtn = content.querySelector("#stu-prev");
      const nextBtn = content.querySelector("#stu-next");
      if (!tbody) return;
      tbody.innerHTML = `<tr><td colspan="7" class="muted center">Chargement…</td></tr>`;
      try {
        const rows = await apiGet("/students", {
          q: state.studentsQuery,
          skip: state.studentsPage * PAGE_SIZE,
          limit: PAGE_SIZE + 1,
        });
        state.studentsHasNext = rows.length > PAGE_SIZE;
        const pageItems = rows.slice(0, PAGE_SIZE);
        const start = state.studentsPage * PAGE_SIZE + 1;
        const end = start + pageItems.length - 1;
        countLbl.textContent = pageItems.length ? `${start}–${end} affichés` : "0 résultat";
        pageLbl.textContent = `Page ${state.studentsPage + 1}`;
        prevBtn.disabled = state.studentsPage === 0;
        nextBtn.disabled = !state.studentsHasNext;

        if (!pageItems.length) {
          tbody.innerHTML = `<tr><td colspan="7" class="muted center">Aucun étudiant trouvé.</td></tr>`;
          return;
        }
        tbody.innerHTML = pageItems
          .map(
            (s) => `
          <tr>
            <td class="mono gold">${escapeHtml(s.matricule)}</td>
            <td><strong>${escapeHtml((s.last_name || "").toUpperCase())}</strong></td>
            <td>${escapeHtml(s.first_name)}</td>
            <td>${escapeHtml(s.gender || "—")}</td>
            <td class="muted">${escapeHtml(specName(s.speciality_id))}</td>
            <td class="muted">${escapeHtml(formatDateFr(s.created_at))}</td>
            <td class="right nowrap">
              ${
                isScolarite()
                  ? `<button class="btn-chip" title="Modifier" data-edit="${escapeHtml(s.id)}">✏️</button>
                     <button class="btn-chip chip-green" title="Créer diplôme" data-dip="${escapeHtml(s.id)}">🎓</button>`
                  : ""
              }
              ${
                isAdmin()
                  ? `<button class="btn-chip chip-red" title="Supprimer" data-del="${escapeHtml(s.id)}">🗑️</button>`
                  : ""
              }
            </td>
          </tr>`,
          )
          .join("");

        tbody.querySelectorAll("[data-edit]").forEach((btn) =>
          btn.addEventListener("click", async () => {
            try {
              const s = await apiGet(`/students/${btn.dataset.edit}`);
              openStudentFormModal({ student: s, onSave: fetchStudents });
            } catch (err) {
              toast(err.message, "error");
            }
          }),
        );
        tbody.querySelectorAll("[data-dip]").forEach((btn) =>
          btn.addEventListener("click", async () => {
            try {
              const s = await apiGet(`/students/${btn.dataset.dip}`);
              openDiplomaFormModal({ student: s, onSave: () => toast("Diplôme créé.", "success") });
            } catch (err) {
              toast(err.message, "error");
            }
          }),
        );
        tbody.querySelectorAll("[data-del]").forEach((btn) =>
          btn.addEventListener("click", async () => {
            if (!confirm("Supprimer cet étudiant et tous ses diplômes associés ?")) return;
            const pwd = await askPasswordModal(
              "🔒 Suppression Étudiant",
              "Entrez votre mot de passe administrateur pour confirmer la suppression :",
              "Supprimer",
            );
            if (!pwd) return;
            try {
              await apiDelete(`/students/${btn.dataset.del}`, { password: pwd });
              toast("Étudiant supprimé.", "success");
              fetchStudents();
            } catch (err) {
              toast(err.message, "error");
            }
          }),
        );
      } catch (err) {
        tbody.innerHTML = `<tr><td colspan="7"><div class="alert alert-error">${escapeHtml(err.message)}</div></td></tr>`;
      }
    }

    fetchStudents();
  }

  function openStudentFormModal({ student = null, onSave }) {
    const isEdit = Boolean(student);
    const specOptions = state.specialities
      .map(
        (sp) =>
          `<option value="${escapeHtml(sp.id)}" ${student && student.speciality_id === sp.id ? "selected" : ""}>${escapeHtml(sp.name)}</option>`,
      )
      .join("");
    const genderNorm = String(student?.gender || "").toLowerCase();
    const selGender =
      ["m", "h", "homme", "masculin", "male"].includes(genderNorm)
        ? "Masculin"
        : ["f", "femme", "feminin", "female"].includes(genderNorm)
          ? "Féminin"
          : "";

    openModal({
      title: isEdit ? "✏️ Modifier l'étudiant" : "➕ Ajouter un étudiant",
      width: "680px",
      bodyHtml: `
        <form id="stu-form" class="stack-form">
          <div class="form-grid-2">
            <label><span>Nom de famille *</span><input name="last_name" required value="${escapeHtml(student?.last_name || "")}" /></label>
            <label><span>Prénom(s) *</span><input name="first_name" required value="${escapeHtml(student?.first_name || "")}" /></label>
            <label><span>Sexe</span>
              <select name="gender">
                <option value="">Non précisé</option>
                <option value="Masculin" ${selGender === "Masculin" ? "selected" : ""}>Masculin</option>
                <option value="Féminin" ${selGender === "Féminin" ? "selected" : ""}>Féminin</option>
              </select>
            </label>
            <label><span>Date de naissance *</span><input type="date" name="birth_date" required value="${escapeHtml(formatInputDate(student?.birth_date))}" /></label>
            <label><span>Ville / Lieu de naissance *</span><input name="birth_place" required value="${escapeHtml(student?.birth_place || "")}" /></label>
            <label><span>Nationalité</span><input name="nationality" value="${escapeHtml(student?.nationality || "Gabonaise")}" /></label>
            <label><span>Matricule ${isEdit ? "" : "(auto si vide)"}</span><input name="matricule" value="${escapeHtml(student?.matricule || "")}" /></label>
            <label><span>Numéro CNI</span><input name="cin_number" value="${escapeHtml(student?.cin_number || "")}" /></label>
            <label><span>Email</span><input type="email" name="email" value="${escapeHtml(student?.email || "")}" /></label>
            <label><span>Téléphone</span><input name="phone" value="${escapeHtml(student?.phone || "")}" /></label>
          </div>
          <label><span>Spécialité *</span><select name="speciality_id" required>${specOptions}</select></label>

          <fieldset class="fieldset">
            <legend>Photo &amp; Signatures (optionnels)</legend>
            <div class="form-grid-3">
              <label><span>Photo d'identité</span><input type="file" name="photo_file" accept="image/*" /></label>
              <label><span>Signature biométrique</span><input type="file" name="bio_sig_file" accept="image/*" /></label>
              <label><span>Signature physique</span><input type="file" name="phys_sig_file" accept="image/*" /></label>
            </div>
          </fieldset>

          <div id="stu-form-err"></div>
          <div class="modal-actions">
            <button type="button" class="btn btn-ghost" data-cancel>Annuler</button>
            <button type="submit" class="btn btn-success">💾 Enregistrer</button>
          </div>
        </form>
      `,
      onMount: (ov, close) => {
        ov.querySelector("[data-cancel]").addEventListener("click", close);
        const form = ov.querySelector("#stu-form");
        const errEl = ov.querySelector("#stu-form-err");
        form.addEventListener("submit", async (e) => {
          e.preventDefault();
          errEl.innerHTML = "";
          const fd = new FormData(form);
          const payload = {
            last_name: String(fd.get("last_name") || "").trim(),
            first_name: String(fd.get("first_name") || "").trim(),
            gender: String(fd.get("gender") || "") || null,
            birth_date: String(fd.get("birth_date") || "").trim(),
            birth_place: String(fd.get("birth_place") || "").trim(),
            nationality: String(fd.get("nationality") || "").trim() || "Gabonaise",
            matricule: String(fd.get("matricule") || "").trim() || null,
            cin_number: String(fd.get("cin_number") || "").trim() || null,
            email: String(fd.get("email") || "").trim() || null,
            phone: String(fd.get("phone") || "").trim() || null,
            speciality_id: String(fd.get("speciality_id") || ""),
          };
          const submitBtn = form.querySelector("button[type=submit]");
          submitBtn.disabled = true;
          try {
            const saved = isEdit
              ? await apiPut(`/students/${student.id}`, payload)
              : await apiPost("/students", payload);
            const photo = fd.get("photo_file");
            if (photo && photo.size > 0) await apiUpload(`/students/${saved.id}/photo`, photo);
            const bio = fd.get("bio_sig_file");
            if (bio && bio.size > 0) await apiUpload(`/students/${saved.id}/biometric-signature`, bio);
            const phys = fd.get("phys_sig_file");
            if (phys && phys.size > 0) await apiUpload(`/students/${saved.id}/signature`, phys);
            toast("Étudiant enregistré avec succès.", "success");
            close();
            if (onSave) onSave(saved);
          } catch (err) {
            errEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
            submitBtn.disabled = false;
          }
        });
      },
    });
  }

  // ── 3. Diplomas ───────────────────────────────────────────────────────────

  async function renderDiplomas() {
    await loadMeta();
    content.innerHTML = `
      <div class="page-head">
        <div>
          <h1>🎓 Gestion des Diplômes</h1>
          <p class="muted">Importation PV/JSON/Excel, création, validation et téléchargement groupé PDF/ZIP.</p>
        </div>
        <div class="btn-group wrap">
          <button class="btn btn-accent" id="dip-refresh">↻ Actualiser</button>
          ${isScolarite() ? `<button class="btn btn-gold" id="dip-import">📥 Importer JSON / PDF / Excel</button>` : ""}
          ${isScolarite() ? `<button class="btn btn-primary" id="dip-promo">📦 Par promotion (PDF/ZIP)</button>` : ""}
          ${isAdmin() || userInfo().role === "VALIDATEUR" ? `<button class="btn btn-success" id="dip-validate-all">✅ Valider tout</button>` : ""}
          ${isScolarite() ? `<button class="btn btn-success" id="dip-new">➕ Nouveau</button>` : ""}
        </div>
      </div>

      <section class="panel pad-sm toolbar">
        <input id="dip-search" placeholder="🔍 Filtrer par N° série, étudiant, filière…" value="${escapeHtml(state.diplomasQuery)}" />
        <select id="dip-type-filter">
          <option value="TOUS">Tous types</option>
          ${DIPLOMA_TYPES.map((t) => `<option value="${t}" ${state.diplomasType === t ? "selected" : ""}>${t}</option>`).join("")}
        </select>
        <select id="dip-status-filter">
          <option value="TOUS">Tous statuts</option>
          ${Object.keys(STATUS_LABELS).map((s) => `<option value="${s}" ${state.diplomasStatus === s ? "selected" : ""}>${STATUS_LABELS[s]}</option>`).join("")}
        </select>
        <span id="dip-count" class="gold bold small"></span>
      </section>

      <section class="panel">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>N° Série</th>
                <th>Étudiant</th>
                <th>Type / Filière / Spécialité</th>
                <th>Mention</th>
                <th>Statut</th>
                <th>Date</th>
                <th class="right">Actions</th>
              </tr>
            </thead>
            <tbody id="dip-rows"><tr><td colspan="7" class="muted center">Chargement…</td></tr></tbody>
          </table>
        </div>
        <div class="pager">
          <button class="btn btn-ghost btn-sm" id="dip-prev">◀ Précédent</button>
          <span id="dip-page-lbl" class="small muted">Page 1</span>
          <button class="btn btn-ghost btn-sm" id="dip-next">Suivant ▶</button>
        </div>
      </section>
    `;

    const fetchDiplomas = async () => {
      const tbody = content.querySelector("#dip-rows");
      if (!tbody) return;
      tbody.innerHTML = `<tr><td colspan="7" class="muted center">Chargement…</td></tr>`;
      try {
        const list = await apiGet("/diplomas", { limit: 2000 });
        state.diplomas = Array.isArray(list) ? list : [];
        drawDiplomas();
      } catch (err) {
        tbody.innerHTML = `<tr><td colspan="7"><div class="alert alert-error">${escapeHtml(err.message)}</div></td></tr>`;
      }
    };

    const filteredDiplomas = () => {
      const q = state.diplomasQuery.toLowerCase();
      return state.diplomas.filter((d) => {
        if (state.diplomasType !== "TOUS" && diplomaLevel(d) !== state.diplomasType) return false;
        if (state.diplomasStatus !== "TOUS" && String(d.status || "").toUpperCase() !== state.diplomasStatus) return false;
        if (q) {
          const hay = `${d.serial_number || ""} ${d.student_name || ""} ${d.filiere || ""} ${d.option_name || ""} ${d.speciality_name || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
    };

    const drawDiplomas = () => {
      const tbody = content.querySelector("#dip-rows");
      const countLbl = content.querySelector("#dip-count");
      const pageLbl = content.querySelector("#dip-page-lbl");
      const prevBtn = content.querySelector("#dip-prev");
      const nextBtn = content.querySelector("#dip-next");
      if (!tbody) return;

      const list = filteredDiplomas();
      const totalPages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
      if (state.diplomasPage >= totalPages) state.diplomasPage = totalPages - 1;
      const startIdx = state.diplomasPage * PAGE_SIZE;
      const slice = list.slice(startIdx, startIdx + PAGE_SIZE);

      countLbl.textContent = `${list.length} diplôme(s)`;
      pageLbl.textContent = `Page ${state.diplomasPage + 1} / ${totalPages}`;
      prevBtn.disabled = state.diplomasPage <= 0;
      nextBtn.disabled = state.diplomasPage >= totalPages - 1;

      if (!slice.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="muted center">Aucun diplôme trouvé.</td></tr>`;
        return;
      }

      tbody.innerHTML = slice
        .map((d) => {
          const level = diplomaLevel(d) || "DIPLÔME";
          const spec = d.option_name || d.speciality_name || "—";
          return `
            <tr>
              <td class="mono gold">${escapeHtml(d.serial_number)}</td>
              <td><strong>${escapeHtml(d.student_name || "—")}</strong></td>
              <td>
                <span class="mini-tag">${escapeHtml(level)}</span>
                <span>${escapeHtml(d.filiere || "—")}</span>
                <div class="small muted">${escapeHtml(spec)}</div>
              </td>
              <td>${escapeHtml(MENTION_LABELS[d.mention] || d.mention || "—")}</td>
              <td>${statusBadge(d.status)}</td>
              <td class="muted nowrap">${escapeHtml(formatDateFr(d.obtention_date))}</td>
              <td class="right nowrap">
                ${isScolarite() ? `<button class="btn-chip" title="Modifier" data-edit="${escapeHtml(d.id)}">✏️</button>` : ""}
                <button class="btn-chip chip-blue" title="Générer &amp; télécharger PDF" data-pdf="${escapeHtml(d.id)}" data-serial="${escapeHtml(d.serial_number)}">📄</button>
                ${isAdmin() || userInfo().role === "VALIDATEUR" ? `<button class="btn-chip chip-gold" title="Valider" data-val="${escapeHtml(d.id)}">✅</button>` : ""}
                ${isAdmin() ? `<button class="btn-chip chip-green" title="Marquer imprimé" data-print="${escapeHtml(d.id)}">🖨️</button>` : ""}
                ${isAdmin() ? `<button class="btn-chip chip-red" title="Supprimer" data-del="${escapeHtml(d.id)}">🗑️</button>` : ""}
              </td>
            </tr>
          `;
        })
        .join("");

      tbody.querySelectorAll("[data-edit]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          try {
            const detail = await apiGet(`/diplomas/${btn.dataset.edit}`);
            openDiplomaFormModal({ diploma: detail, student: detail.student, onSave: fetchDiplomas });
          } catch (err) {
            toast(err.message, "error");
          }
        }),
      );
      tbody.querySelectorAll("[data-pdf]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          const id = btn.dataset.pdf;
          const serial = btn.dataset.serial;
          btn.disabled = true;
          try {
            toast("Génération du PDF…", "info", 2200);
            await apiPost(`/diplomas/${id}/generate-pdf`, {});
            await apiDownloadBlob(`/diplomas/${id}/pdf`, {}, `Diplome_${serial}.pdf`);
            toast(`PDF téléchargé : ${serial}`, "success");
            fetchDiplomas();
          } catch (err) {
            toast(err.message, "error");
          } finally {
            btn.disabled = false;
          }
        }),
      );
      tbody.querySelectorAll("[data-val]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          try {
            await apiPost(`/diplomas/${btn.dataset.val}/validate`, {});
            toast("Diplôme validé.", "success");
            fetchDiplomas();
          } catch (err) {
            toast(err.message, "error");
          }
        }),
      );
      tbody.querySelectorAll("[data-print]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          try {
            await apiPost(`/diplomas/${btn.dataset.print}/mark-printed`, {});
            toast("Diplôme marqué comme imprimé.", "success");
            fetchDiplomas();
          } catch (err) {
            toast(err.message, "error");
          }
        }),
      );
      tbody.querySelectorAll("[data-del]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          if (!confirm("Supprimer définitivement ce diplôme ?")) return;
          const pwd = await askPasswordModal(
            "🔒 Suppression Diplôme",
            "Entrez votre mot de passe administrateur pour confirmer la suppression :",
            "Supprimer",
          );
          if (!pwd) return;
          try {
            await apiDelete(`/diplomas/${btn.dataset.del}`, { password: pwd });
            toast("Diplôme supprimé.", "success");
            fetchDiplomas();
          } catch (err) {
            toast(err.message, "error");
          }
        }),
      );
    };

    content.querySelector("#dip-search").addEventListener("input", (e) => {
      state.diplomasQuery = e.target.value.trim();
      state.diplomasPage = 0;
      drawDiplomas();
    });
    content.querySelector("#dip-type-filter").addEventListener("change", (e) => {
      state.diplomasType = e.target.value;
      state.diplomasPage = 0;
      drawDiplomas();
    });
    content.querySelector("#dip-status-filter").addEventListener("change", (e) => {
      state.diplomasStatus = e.target.value;
      state.diplomasPage = 0;
      drawDiplomas();
    });
    content.querySelector("#dip-prev").addEventListener("click", () => {
      if (state.diplomasPage > 0) {
        state.diplomasPage -= 1;
        drawDiplomas();
      }
    });
    content.querySelector("#dip-next").addEventListener("click", () => {
      state.diplomasPage += 1;
      drawDiplomas();
    });
    content.querySelector("#dip-refresh").addEventListener("click", fetchDiplomas);
    content.querySelector("#dip-import")?.addEventListener("click", () => openImportModal(fetchDiplomas));
    content.querySelector("#dip-promo")?.addEventListener("click", () => openPromotionDownloadModal());
    content.querySelector("#dip-new")?.addEventListener("click", () => openDiplomaFormModal({ onSave: fetchDiplomas }));
    content.querySelector("#dip-validate-all")?.addEventListener("click", async () => {
      const level = state.diplomasType !== "TOUS" ? state.diplomasType : null;
      const scope = level ? `de type ${level}` : "(tous types)";
      if (!confirm(`Valider tous les diplômes en attente ${scope} ?`)) return;
      try {
        const res = await apiPost("/diplomas/validate-all", {
          level,
          only_unvalidated: true,
        });
        toast(res.message || "Validation terminée.", "success");
        fetchDiplomas();
      } catch (err) {
        toast(err.message, "error");
      }
    });

    fetchDiplomas();
  }

  function openDiplomaFormModal({ student = null, diploma = null, onSave }) {
    const isEdit = Boolean(diploma);
    const tplOptions = state.templates
      .map(
        (t) =>
          `<option value="${escapeHtml(t.id)}" ${diploma && diploma.template_id === t.id ? "selected" : ""}>${escapeHtml(t.name)} (${escapeHtml(t.level)})</option>`,
      )
      .join("");
    const specOptions = state.specialities
      .map(
        (sp) =>
          `<option value="${escapeHtml(sp.id)}" ${(diploma?.speciality_id || student?.speciality_id) === sp.id ? "selected" : ""}>${escapeHtml(sp.name)}</option>`,
      )
      .join("");
    const curYear = new Date().getFullYear();

    openModal({
      title: isEdit ? `✏️ Modifier diplôme — ${diploma.serial_number}` : "🎓 Nouveau diplôme",
      width: "700px",
      bodyHtml: `
        <form id="dip-form" class="stack-form">
          ${
            student || diploma
              ? `<div class="alert alert-info"><strong>Étudiant :</strong> ${escapeHtml((student?.last_name || "").toUpperCase())} ${escapeHtml(student?.first_name || diploma?.student_name || "")} (${escapeHtml(student?.matricule || diploma?.serial_number || "")})</div>`
              : `<label><span>Rechercher / Sélectionner l'étudiant *</span>
                   <input id="dip-stu-search" placeholder="Tapez un nom ou matricule pour filtrer…" />
                   <select name="student_id" id="dip-stu-select" required><option value="">Chargement…</option></select>
                 </label>`
          }
          <div class="form-grid-2">
            <label><span>Type de diplôme *</span><select name="template_id" required>${tplOptions}</select></label>
            <label><span>Spécialité (référence) *</span><select name="speciality_id" required>${specOptions}</select></label>
            <label><span>Filière *</span><input name="filiere" required value="${escapeHtml(diploma?.filiere || "Informatique")}" placeholder="Informatique, Management, GEA…" /></label>
            <label><span>Option / Spécialité imprimée</span><input name="option_name" value="${escapeHtml(diploma?.option_name || "")}" /></label>
            <label><span>Mention *</span>
              <select name="mention" required>
                ${Object.entries(MENTION_LABELS)
                  .map(([k, v]) => `<option value="${k}" ${(diploma?.mention || "TRES_BIEN") === k ? "selected" : ""}>${escapeHtml(v)}</option>`)
                  .join("")}
              </select>
            </label>
            <label><span>Note / GPA (sur 20)</span><input name="gpa_score" value="${escapeHtml(diploma?.gpa_score ?? "")}" placeholder="Ex : 15.50" /></label>
            <label><span>Date d'obtention *</span><input type="date" name="obtention_date" required value="${escapeHtml(formatInputDate(diploma?.obtention_date) || new Date().toISOString().slice(0, 10))}" /></label>
            <label><span>Année académique *</span><input name="academic_year" required value="${escapeHtml(diploma?.academic_year || `${curYear - 1}-${curYear}`)}" placeholder="2025-2026" /></label>
          </div>
          ${
            isEdit && student
              ? `<fieldset class="fieldset">
                   <legend>Informations étudiant imprimées sur le diplôme</legend>
                   <div class="form-grid-2">
                     <label><span>Nom *</span><input name="st_last_name" required value="${escapeHtml(student.last_name || "")}" /></label>
                     <label><span>Prénom(s) *</span><input name="st_first_name" required value="${escapeHtml(student.first_name || "")}" /></label>
                     <label><span>Matricule *</span><input name="st_matricule" required value="${escapeHtml(student.matricule || "")}" /></label>
                     <label><span>Sexe</span><input name="st_gender" value="${escapeHtml(student.gender || "")}" /></label>
                     <label><span>Date de naissance *</span><input type="date" name="st_birth_date" required value="${escapeHtml(formatInputDate(student.birth_date))}" /></label>
                     <label><span>Lieu de naissance *</span><input name="st_birth_place" required value="${escapeHtml(student.birth_place || "")}" /></label>
                     <label><span>Nationalité</span><input name="st_nationality" value="${escapeHtml(student.nationality || "Gabonaise")}" /></label>
                   </div>
                 </fieldset>`
              : ""
          }
          <label><span>Notes / Observations</span><textarea name="notes" rows="2">${escapeHtml(diploma?.notes || "")}</textarea></label>
          <div id="dip-form-err"></div>
          <div class="modal-actions">
            <button type="button" class="btn btn-ghost" data-cancel>Annuler</button>
            <button type="submit" class="btn btn-success">💾 ${isEdit ? "Enregistrer les modifications" : "Créer le diplôme"}</button>
          </div>
        </form>
      `,
      onMount: (ov, close) => {
        ov.querySelector("[data-cancel]").addEventListener("click", close);
        const stuSelect = ov.querySelector("#dip-stu-select");
        const stuSearch = ov.querySelector("#dip-stu-search");
        if (stuSelect) {
          const loadStu = async (q = "") => {
            try {
              const items = await apiGet("/students", { q, limit: 50 });
              stuSelect.innerHTML = items.length
                ? items
                    .map(
                      (s) =>
                        `<option value="${escapeHtml(s.id)}">${escapeHtml(s.last_name.toUpperCase())} ${escapeHtml(s.first_name)} (${escapeHtml(s.matricule)})</option>`,
                    )
                    .join("")
                : `<option value="">Aucun étudiant trouvé</option>`;
            } catch {
              stuSelect.innerHTML = `<option value="">Erreur de chargement</option>`;
            }
          };
          loadStu();
          let t = null;
          stuSearch.addEventListener("input", () => {
            clearTimeout(t);
            t = setTimeout(() => loadStu(stuSearch.value.trim()), 250);
          });
        }

        const form = ov.querySelector("#dip-form");
        const errEl = ov.querySelector("#dip-form-err");
        form.addEventListener("submit", async (e) => {
          e.preventDefault();
          errEl.innerHTML = "";
          const fd = new FormData(form);
          const payload = {
            template_id: String(fd.get("template_id") || ""),
            speciality_id: String(fd.get("speciality_id") || ""),
            filiere: String(fd.get("filiere") || "").trim(),
            option_name: String(fd.get("option_name") || "").trim() || null,
            mention: String(fd.get("mention") || "PASSABLE"),
            gpa_score: String(fd.get("gpa_score") || "").trim() || null,
            obtention_date: String(fd.get("obtention_date") || ""),
            academic_year: String(fd.get("academic_year") || "").trim(),
            notes: String(fd.get("notes") || "").trim() || null,
          };
          if (isEdit && student) {
            payload.student_updates = {
              last_name: String(fd.get("st_last_name") || "").trim(),
              first_name: String(fd.get("st_first_name") || "").trim(),
              matricule: String(fd.get("st_matricule") || "").trim(),
              gender: String(fd.get("st_gender") || "").trim() || null,
              birth_date: String(fd.get("st_birth_date") || "").trim(),
              birth_place: String(fd.get("st_birth_place") || "").trim(),
              nationality: String(fd.get("st_nationality") || "").trim() || "Gabonaise",
            };
          } else if (!isEdit) {
            payload.student_id = student ? student.id : String(fd.get("student_id") || "");
          }
          const btn = form.querySelector("button[type=submit]");
          btn.disabled = true;
          try {
            if (isEdit) {
              await apiPut(`/diplomas/${diploma.id}`, payload);
              toast("Diplôme mis à jour.", "success");
            } else {
              const res = await apiPost("/diplomas", payload);
              toast(`Diplôme créé : ${res.serial_number}`, "success");
            }
            close();
            if (onSave) onSave();
          } catch (err) {
            errEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
            btn.disabled = false;
          }
        });
      },
    });
  }

  function openImportModal(onComplete) {
    let parsedRecords = [];
    const curYear = new Date().getFullYear();
    const specOptions = state.specialities
      .map((sp) => `<option value="${escapeHtml(sp.id)}">${escapeHtml(sp.name)}</option>`)
      .join("");

    openModal({
      title: "📥 Importer PV / JSON / PDF / Word / Excel",
      width: "980px",
      bodyHtml: `
        <p class="muted">
          Sélectionnez un fichier <strong>JSON</strong> (<code>.json</code>, <code>.zip</code>, <code>.gz</code>),
          <strong>PV PDF</strong>, <strong>Word (.docx)</strong> ou <strong>Excel (.xlsx)</strong>.
          Le logiciel extrait les champs et crée automatiquement les diplômes selon leur type.
        </p>

        <div class="inline-row wrap" style="margin:12px 0">
          <input type="file" id="imp-file" accept=".json,.zip,.gz,.pdf,.docx,.xls,.xlsx" />
          <button type="button" class="btn btn-accent" id="imp-parse-btn">🔎 Analyser le fichier</button>
        </div>

        <div id="imp-summary"></div>

        <div class="form-grid-3" style="margin:12px 0">
          <label><span>Spécialité par défaut</span><select id="imp-spec">${specOptions}</select></label>
          <label><span>Date d'obtention par défaut</span><input type="date" id="imp-date" value="${new Date().toISOString().slice(0, 10)}" /></label>
          <label><span>Année académique par défaut</span><input id="imp-year" value="${curYear - 1}-${curYear}" /></label>
        </div>
        <label class="checkbox-row">
          <input type="checkbox" id="imp-gen-pdf" checked />
          <span>Générer automatiquement les PDF et QR codes à la création</span>
        </label>

        <div id="imp-preview" class="table-wrap" style="max-height:280px;overflow:auto;margin-top:12px"></div>
        <div id="imp-result" style="margin-top:12px"></div>

        <div class="modal-actions">
          <button type="button" class="btn btn-ghost" data-cancel>Fermer</button>
          <button type="button" class="btn btn-success" id="imp-create-btn" disabled>🎓 Créer les diplômes</button>
        </div>
      `,
      onMount: (ov, close) => {
        ov.querySelector("[data-cancel]").addEventListener("click", close);
        const fileInput = ov.querySelector("#imp-file");
        const parseBtn = ov.querySelector("#imp-parse-btn");
        const createBtn = ov.querySelector("#imp-create-btn");
        const summaryEl = ov.querySelector("#imp-summary");
        const previewEl = ov.querySelector("#imp-preview");
        const resultEl = ov.querySelector("#imp-result");

        parseBtn.addEventListener("click", async () => {
          const file = fileInput.files?.[0];
          if (!file) {
            toast("Choisissez d'abord un fichier.", "error");
            return;
          }
          parseBtn.disabled = true;
          parseBtn.textContent = "Analyse en cours…";
          summaryEl.innerHTML = "";
          previewEl.innerHTML = "";
          resultEl.innerHTML = "";
          createBtn.disabled = true;
          try {
            const res = await apiUpload("/diplomas/parse-file", file, "file");
            parsedRecords = res.records || [];
            const typeBadges = Object.entries(res.by_type || {})
              .map(([k, v]) => `<span class="mini-tag">${escapeHtml(k)} : ${escapeHtml(v)}</span>`)
              .join(" ");
            summaryEl.innerHTML = `<div class="alert alert-success"><strong>${escapeHtml(res.count)} enregistrement(s)</strong> extrait(s) depuis <code>${escapeHtml(res.filename)}</code> ${typeBadges}</div>`;

            const sample = parsedRecords.slice(0, 100);
            previewEl.innerHTML = `
              <table>
                <thead>
                  <tr><th>#</th><th>Nom</th><th>Prénom(s)</th><th>Sexe</th><th>Naissance</th><th>Ville</th><th>Mention</th><th>Type</th><th>Filière</th></tr>
                </thead>
                <tbody>
                  ${sample
                    .map(
                      (r, i) => `<tr>
                        <td class="muted">${i + 1}</td>
                        <td><strong>${escapeHtml(r.last_name || "⚠")}</strong></td>
                        <td>${escapeHtml(r.first_name || "⚠")}</td>
                        <td>${escapeHtml(r.gender || "—")}</td>
                        <td class="nowrap">${escapeHtml(formatDateFr(r.birth_date))}</td>
                        <td>${escapeHtml(r.birth_place || "⚠")}</td>
                        <td>${escapeHtml(MENTION_LABELS[r.mention] || r.mention || "Passable")}</td>
                        <td><span class="mini-tag">${escapeHtml(r.diploma_type || "⚠")}</span></td>
                        <td class="small muted">${escapeHtml(r.filiere || "—")}</td>
                      </tr>`,
                    )
                    .join("")}
                </tbody>
              </table>
              ${parsedRecords.length > 100 ? `<p class="small muted center">Aperçu limité aux 100 premières lignes sur ${parsedRecords.length}.</p>` : ""}
            `;
            createBtn.disabled = parsedRecords.length === 0;
          } catch (err) {
            summaryEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
          } finally {
            parseBtn.disabled = false;
            parseBtn.textContent = "🔎 Analyser le fichier";
          }
        });

        createBtn.addEventListener("click", async () => {
          if (!parsedRecords.length) return;
          createBtn.disabled = true;
          createBtn.textContent = "Création en cours…";
          resultEl.innerHTML = `<div class="alert alert-info">Création des étudiants, diplômes et PDF en cours… Cela peut prendre quelques instants sur une grosse promotion.</div>`;
          try {
            const res = await apiPost("/diplomas/import-records", {
              records: parsedRecords,
              default_speciality_id: ov.querySelector("#imp-spec").value || null,
              default_obtention_date: ov.querySelector("#imp-date").value || null,
              default_academic_year: ov.querySelector("#imp-year").value.trim() || null,
              generate_pdfs: ov.querySelector("#imp-gen-pdf").checked,
            });
            const createdIds = (res.results || [])
              .filter((x) => x.status === "created" && x.diploma_id)
              .map((x) => x.diploma_id);
            const errs = (res.results || []).filter((x) => x.status === "error").slice(0, 8);
            resultEl.innerHTML = `
              <div class="alert alert-success">
                <strong>Import terminé :</strong> ${escapeHtml(res.created_count)} diplôme(s) créé(s) |
                ${escapeHtml(res.created_students_count)} étudiant(s) créé(s) |
                ${escapeHtml(res.updated_students_count)} mis à jour |
                ${escapeHtml(res.pdf_generated_count || 0)} PDF généré(s) |
                ${escapeHtml(res.error_count)} erreur(s)
                ${
                  createdIds.length
                    ? `<div class="inline-row wrap" style="margin-top:10px">
                         <button type="button" class="btn btn-gold btn-sm" id="imp-dl-zip">📦 Télécharger tout en ZIP</button>
                         <button type="button" class="btn btn-accent btn-sm" id="imp-dl-pdf">📄 Télécharger en PDF fusionné</button>
                       </div>`
                    : ""
                }
              </div>
              ${
                errs.length
                  ? `<div class="alert alert-error" style="margin-top:8px">${errs.map((er) => `Ligne ${escapeHtml(er.index)} (${escapeHtml(er.student_name)}): ${escapeHtml(er.message)}`).join("<br>")}</div>`
                  : ""
              }
            `;
            ov.querySelector("#imp-dl-zip")?.addEventListener("click", async () => {
              try {
                toast("Préparation de l'archive ZIP…", "info");
                await apiDownloadBlob("/diplomas/bulk-pdf", {
                  method: "POST",
                  body: { diploma_ids: createdIds, mode: "zip" },
                }, "IST_Diplomes_Import.zip");
                toast("Archive ZIP téléchargée.", "success");
              } catch (err) {
                toast(err.message, "error");
              }
            });
            ov.querySelector("#imp-dl-pdf")?.addEventListener("click", async () => {
              try {
                toast("Fusion des PDF en cours…", "info");
                await apiDownloadBlob("/diplomas/bulk-pdf", {
                  method: "POST",
                  body: { diploma_ids: createdIds, mode: "merged" },
                }, "IST_Diplomes_Import.pdf");
                toast("PDF fusionné téléchargé.", "success");
              } catch (err) {
                toast(err.message, "error");
              }
            });
            if (onComplete) onComplete();
          } catch (err) {
            resultEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
          } finally {
            createBtn.disabled = false;
            createBtn.textContent = "🎓 Créer les diplômes";
          }
        });
      },
    });
  }

  async function openPromotionDownloadModal() {
    let promos = { by_obtention_year: [], by_academic_year: [], total_diplomas: 0 };
    try {
      promos = await apiGet("/diplomas/promotions");
    } catch (err) {
      toast(err.message, "error");
    }
    const years = promos.by_obtention_year || [];

    openModal({
      title: "📦 Télécharger par promotion (PDF / ZIP)",
      width: "560px",
      bodyHtml: `
        <p class="muted">Téléchargez toute une vague de promotion en un seul bloc (archive ZIP classée par année/type/filière, ou PDF unique multi-pages prêt à imprimer).</p>
        <form id="promo-form" class="stack-form">
          <label><span>Promotion (année d'obtention)</span>
            <select name="obtention_year">
              <option value="">Toutes les promotions (${escapeHtml(promos.total_diplomas)} diplômes)</option>
              ${years.map((y) => `<option value="${escapeHtml(y.year)}">Promotion ${escapeHtml(y.year)} (${escapeHtml(y.count)} diplômes)</option>`).join("")}
            </select>
          </label>
          <label><span>Type de diplôme (optionnel)</span>
            <select name="level">
              <option value="">Tous les types</option>
              ${DIPLOMA_TYPES.map((t) => `<option value="${t}">${t}</option>`).join("")}
            </select>
          </label>
          <label><span>Filière (contient, optionnel)</span>
            <input name="filiere" placeholder="Ex : Informatique, GEA, Management…" />
          </label>
          <label class="checkbox-row">
            <input type="checkbox" name="force_regenerate" />
            <span>Régénérer tous les PDF et QR codes (utile après changement de domaine ou signataires)</span>
          </label>
          <div id="promo-status"></div>
          <div class="modal-actions">
            <button type="button" class="btn btn-ghost" data-cancel>Fermer</button>
            <button type="button" class="btn btn-accent" id="promo-merged">📄 PDF unique fusionné</button>
            <button type="button" class="btn btn-gold" id="promo-zip">📦 Archive ZIP</button>
          </div>
        </form>
      `,
      onMount: (ov, close) => {
        ov.querySelector("[data-cancel]").addEventListener("click", close);
        const form = ov.querySelector("#promo-form");
        const statusEl = ov.querySelector("#promo-status");

        const runDownload = async (mode) => {
          const fd = new FormData(form);
          const payload = {
            mode,
            obtention_year: fd.get("obtention_year") ? Number(fd.get("obtention_year")) : null,
            level: fd.get("level") || null,
            filiere: String(fd.get("filiere") || "").trim() || null,
            force_regenerate: Boolean(form.force_regenerate.checked),
          };
          statusEl.innerHTML = `<div class="alert alert-info">Génération et téléchargement en cours… Merci de patienter.</div>`;
          ov.querySelector("#promo-zip").disabled = true;
          ov.querySelector("#promo-merged").disabled = true;
          try {
            const ext = mode === "zip" ? "zip" : "pdf";
            const name = await apiDownloadBlob(
              "/diplomas/bulk-pdf",
              { method: "POST", body: payload },
              `IST_Diplomes_Promotion.${ext}`,
            );
            statusEl.innerHTML = `<div class="alert alert-success">✅ Fichier téléchargé : <code>${escapeHtml(name)}</code></div>`;
          } catch (err) {
            statusEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
          } finally {
            ov.querySelector("#promo-zip").disabled = false;
            ov.querySelector("#promo-merged").disabled = false;
          }
        };

        ov.querySelector("#promo-zip").addEventListener("click", () => runDownload("zip"));
        ov.querySelector("#promo-merged").addEventListener("click", () => runDownload("merged"));
      },
    });
  }

  // ── 4. Configuration ──────────────────────────────────────────────────────

  async function renderConfig() {
    await loadMeta(true);
    content.innerHTML = `
      <div class="page-head">
        <div>
          <h1>⚙️ Configuration du Système</h1>
          <p class="muted">Profil, signataires officiels, modèles de diplômes, filières, utilisateurs et sauvegardes.</p>
        </div>
      </div>

      <div class="config-stack">
        <!-- Profil -->
        <section class="panel pad">
          <h3>👤 Mon Profil &amp; Identifiants</h3>
          <form id="cfg-profile" class="stack-form">
            <div class="form-grid-2">
              <label><span>Prénom</span><input name="first_name" required /></label>
              <label><span>Nom</span><input name="last_name" required /></label>
              <label><span>Email de connexion</span><input type="email" name="email" required /></label>
              <label><span>Nouveau mot de passe (optionnel)</span><input type="password" name="new_password" placeholder="Laisser vide si inchangé" /></label>
              <label><span>Mot de passe actuel (si changement)</span><input type="password" name="current_password" placeholder="Requis pour changer de mot de passe" /></label>
            </div>
            <div class="form-actions"><button type="submit" class="btn btn-success">💾 Enregistrer le profil</button></div>
          </form>
        </section>

        <!-- Signataires -->
        ${
          isScolarite()
            ? `<section class="panel pad">
                 <h3>🖋️ Signataires Officiels (Directeur Général &amp; Ministre)</h3>
                 <form id="cfg-signatories" class="stack-form">
                   <div class="form-grid-2">
                     <label><span>Titre du Directeur Général</span><input name="director_title" /></label>
                     <label><span>Nom du Directeur Général</span><input name="director_name" required /></label>
                     <label><span>Titre du Ministre</span><input name="minister_title" /></label>
                     <label><span>Complément du titre</span><input name="minister_subtitle" /></label>
                     <label><span>Nom du Ministre</span><input name="minister_name" required /></label>
                   </div>
                   <div class="form-actions"><button type="submit" class="btn btn-success">💾 Appliquer sur tous les modèles</button></div>
                 </form>
               </section>`
            : ""
        }

        <!-- API Server -->
        <section class="panel pad">
          <h3>🌐 Connexion Serveur API</h3>
          <div class="inline-row wrap">
            <input id="cfg-api-input" value="${escapeHtml(getApiBase())}" />
            <button type="button" class="btn btn-accent" id="cfg-api-test">Appliquer &amp; Tester</button>
            <button type="button" class="btn btn-ghost" id="cfg-api-reset">Par défaut (/api/v1)</button>
          </div>
          <p id="cfg-api-status" class="small muted" style="margin-top:8px">Serveur actif : ${escapeHtml(getServerRoot())}</p>
        </section>

        <!-- Modèles -->
        <section class="panel pad">
          <h3>📜 Contenu des Diplômes (Modèles)</h3>
          <div id="cfg-templates" class="list-stack"></div>
        </section>

        <!-- Spécialités -->
        <section class="panel pad">
          <div class="section-head">
            <h3>📚 Filières et Spécialités</h3>
            ${isAdmin() ? `<button class="btn btn-success btn-sm" id="cfg-add-spec">➕ Ajouter</button>` : ""}
          </div>
          <div id="cfg-specs" class="list-stack"></div>
        </section>

        <!-- Utilisateurs -->
        ${
          isAdmin()
            ? `<section class="panel pad">
                 <div class="section-head">
                   <h3>👥 Utilisateurs</h3>
                   ${isSuperAdmin() ? `<button class="btn btn-success btn-sm" id="cfg-add-user">➕ Nouvel utilisateur</button>` : ""}
                 </div>
                 <div id="cfg-users" class="list-stack"><p class="muted small">Chargement…</p></div>
               </section>`
            : ""
        }

        <!-- Sauvegardes & Historique -->
        ${
          isAdmin()
            ? `<section class="panel pad">
                 <h3>💾 Sauvegardes &amp; Historique</h3>
                 <div class="btn-group wrap">
                   <button class="btn btn-accent" id="cfg-bak-xlsx">📊 Sauvegarde Excel</button>
                   <button class="btn btn-accent" id="cfg-bak-json">{ } Sauvegarde JSON</button>
                   <button class="btn btn-accent" id="cfg-bak-db">🗄️ Sauvegarde Base SQLite</button>
                   <button class="btn btn-gold" id="cfg-history">🕘 Consulter l'historique</button>
                 </div>
               </section>`
            : ""
        }
      </div>
    `;

    // Profile
    const profForm = content.querySelector("#cfg-profile");
    apiGet("/auth/me")
      .then((me) => {
        if (!profForm.isConnected) return;
        profForm.first_name.value = me.first_name || "";
        profForm.last_name.value = me.last_name || "";
        profForm.email.value = me.email || "";
      })
      .catch(() => {});

    profForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = {
        first_name: profForm.first_name.value.trim(),
        last_name: profForm.last_name.value.trim(),
        email: profForm.email.value.trim(),
      };
      if (profForm.new_password.value.trim()) {
        payload.new_password = profForm.new_password.value.trim();
        payload.current_password = profForm.current_password.value.trim();
      }
      try {
        const u = await apiPut("/auth/me", payload);
        const fullName = `${u.first_name} ${u.last_name}`;
        updateStoredUser({ full_name: fullName });
        container.querySelector("#sidebar-user").textContent = fullName;
        profForm.new_password.value = "";
        profForm.current_password.value = "";
        toast("Profil mis à jour.", "success");
      } catch (err) {
        toast(err.message, "error");
      }
    });

    // Signatories
    const sigForm = content.querySelector("#cfg-signatories");
    if (sigForm) {
      apiGet("/templates/signatories")
        .then((d) => {
          if (!sigForm.isConnected) return;
          sigForm.director_title.value = d.director_title || "";
          sigForm.director_name.value = d.director_name || "";
          sigForm.minister_title.value = d.minister_title || "";
          sigForm.minister_subtitle.value = d.minister_subtitle || "";
          sigForm.minister_name.value = d.minister_name || "";
        })
        .catch(() => {});
      sigForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const res = await apiPut("/templates/signatories", {
            director_title: sigForm.director_title.value.trim(),
            director_name: sigForm.director_name.value.trim(),
            minister_title: sigForm.minister_title.value.trim(),
            minister_subtitle: sigForm.minister_subtitle.value.trim(),
            minister_name: sigForm.minister_name.value.trim(),
          });
          toast(res.message || "Signataires mis à jour.", "success");
          await loadMeta(true);
          drawTemplates();
        } catch (err) {
          toast(err.message, "error");
        }
      });
    }

    // API config
    const apiInput = content.querySelector("#cfg-api-input");
    const apiStatus = content.querySelector("#cfg-api-status");
    content.querySelector("#cfg-api-test").addEventListener("click", async () => {
      const saved = setApiBase(apiInput.value);
      apiInput.value = saved;
      try {
        await testHealth();
        apiStatus.textContent = `✅ Connecté à ${saved}`;
        apiStatus.style.color = "var(--success)";
      } catch (err) {
        apiStatus.textContent = `❌ Hors ligne : ${err.message}`;
        apiStatus.style.color = "var(--error)";
      }
    });
    content.querySelector("#cfg-api-reset").addEventListener("click", () => {
      apiInput.value = resetApiBase();
      apiStatus.textContent = `URL réinitialisée : ${apiInput.value}`;
      apiStatus.style.color = "var(--text-muted)";
    });

    // Templates
    const drawTemplates = () => {
      const host = content.querySelector("#cfg-templates");
      if (!host) return;
      host.innerHTML = state.templates
        .map(
          (tpl) => `
        <div class="list-row">
          <div><strong>${escapeHtml(tpl.name)}</strong> <span class="mini-tag">${escapeHtml(tpl.level)}</span></div>
          ${isScolarite() ? `<button class="btn btn-accent btn-sm" data-tpl="${escapeHtml(tpl.id)}">✏️ Modifier le contenu</button>` : ""}
        </div>`,
        )
        .join("");
      host.querySelectorAll("[data-tpl]").forEach((btn) =>
        btn.addEventListener("click", () => {
          const tpl = state.templates.find((t) => t.id === btn.dataset.tpl);
          if (tpl) openTemplateModal(tpl);
        }),
      );
    };
    drawTemplates();

    function openTemplateModal(tpl) {
      let cfg = {};
      try {
        cfg = JSON.parse(tpl.layout_config || "{}");
      } catch {
        cfg = {};
      }
      openModal({
        title: `📜 Modèle — ${tpl.name}`,
        width: "700px",
        bodyHtml: `
          <form id="tpl-form" class="stack-form">
            <div class="form-grid-2">
              <label><span>Nom du modèle</span><input name="name" required value="${escapeHtml(tpl.name || "")}" /></label>
              <label><span>Intitulé officiel</span><input name="full_title" required value="${escapeHtml(tpl.full_title || "")}" /></label>
              <label><span>Titre affiché</span><input name="title" value="${escapeHtml(cfg.title || "")}" /></label>
              <label><span>Lieu de délivrance</span><input name="issue_place" value="${escapeHtml(cfg.issue_place || "Libreville")}" /></label>
              <label><span>Texte sous le QR Code</span><input name="qr_label" value="${escapeHtml(cfg.qr_label || "Scannez pour vérifier")}" /></label>
              <label><span>Texte de délivrance</span><input name="body_text" value="${escapeHtml(cfg.body_text || "")}" /></label>
            </div>
            <label><span>Texte du jury</span><textarea name="jury_text" rows="2">${escapeHtml(cfg.jury_text || "")}</textarea></label>
            <label><span>Lois / textes réglementaires (un par ligne)</span><textarea name="legal_text" rows="5">${escapeHtml(cfg.legal_text || "")}</textarea></label>
            <label><span>Pied de page</span><textarea name="footer_text" rows="2">${escapeHtml(cfg.footer_text || "")}</textarea></label>
            <div class="modal-actions">
              <button type="button" class="btn btn-ghost" data-cancel>Annuler</button>
              <button type="submit" class="btn btn-success">💾 Enregistrer</button>
            </div>
          </form>
        `,
        onMount: (ov, close) => {
          ov.querySelector("[data-cancel]").addEventListener("click", close);
          const form = ov.querySelector("#tpl-form");
          form.addEventListener("submit", async (e) => {
            e.preventDefault();
            const layout_config = {
              ...cfg,
              title: form.title.value.trim(),
              jury_text: form.jury_text.value.trim(),
              legal_text: form.legal_text.value.trim(),
              body_text: form.body_text.value.trim(),
              issue_place: form.issue_place.value.trim(),
              qr_label: form.qr_label.value.trim(),
              footer_text: form.footer_text.value.trim(),
            };
            try {
              await apiPut(`/templates/${tpl.id}`, {
                name: form.name.value.trim(),
                full_title: form.full_title.value.trim(),
                layout_config,
              });
              toast("Modèle enregistré.", "success");
              await loadMeta(true);
              drawTemplates();
              close();
            } catch (err) {
              toast(err.message, "error");
            }
          });
        },
      });
    }

    // Specialities
    const drawSpecs = () => {
      const host = content.querySelector("#cfg-specs");
      if (!host) return;
      host.innerHTML = state.specialities
        .map(
          (sp) => `
        <div class="list-row">
          <div><strong class="gold">[${escapeHtml(sp.code)}]</strong> ${escapeHtml(sp.name)} <span class="small muted">(${escapeHtml(sp.department || "—")})</span></div>
          ${
            isAdmin()
              ? `<div class="inline-row">
                   <button class="btn-chip" data-spec-edit="${escapeHtml(sp.id)}">✏️</button>
                   <button class="btn-chip chip-red" data-spec-del="${escapeHtml(sp.id)}" data-spec-name="${escapeHtml(sp.name)}">🗑️</button>
                 </div>`
              : ""
          }
        </div>`,
        )
        .join("");
      host.querySelectorAll("[data-spec-edit]").forEach((btn) =>
        btn.addEventListener("click", () => {
          const sp = state.specialities.find((x) => x.id === btn.dataset.specEdit);
          if (sp) openSpecModal(sp);
        }),
      );
      host.querySelectorAll("[data-spec-del]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          if (!confirm(`Supprimer / désactiver « ${btn.dataset.specName} » ?`)) return;
          try {
            const res = await apiDelete(`/specialities/${btn.dataset.specDel}`);
            toast(res.message || "Spécialité supprimée.", "success");
            await loadMeta(true);
            drawSpecs();
          } catch (err) {
            toast(err.message, "error");
          }
        }),
      );
    };
    drawSpecs();

    function openSpecModal(sp = null) {
      openModal({
        title: sp ? "✏️ Modifier spécialité" : "➕ Nouvelle spécialité",
        width: "440px",
        bodyHtml: `
          <form id="spec-form" class="stack-form">
            <label><span>Code *</span><input name="code" required value="${escapeHtml(sp?.code || "")}" placeholder="Ex : INFO, MGE" /></label>
            <label><span>Nom *</span><input name="name" required value="${escapeHtml(sp?.name || "")}" placeholder="Ex : Génie Logiciel" /></label>
            <label><span>Filière / Département</span><input name="department" value="${escapeHtml(sp?.department || "Informatique")}" placeholder="Informatique ou Management" /></label>
            <div class="modal-actions">
              <button type="button" class="btn btn-ghost" data-cancel>Annuler</button>
              <button type="submit" class="btn btn-success">💾 Enregistrer</button>
            </div>
          </form>
        `,
        onMount: (ov, close) => {
          ov.querySelector("[data-cancel]").addEventListener("click", close);
          const form = ov.querySelector("#spec-form");
          form.addEventListener("submit", async (e) => {
            e.preventDefault();
            const payload = {
              code: form.code.value.trim().toUpperCase(),
              name: form.name.value.trim(),
              department: form.department.value.trim() || null,
            };
            try {
              if (sp) await apiPut(`/specialities/${sp.id}`, payload);
              else await apiPost("/specialities", payload);
              toast("Spécialité enregistrée.", "success");
              await loadMeta(true);
              drawSpecs();
              close();
            } catch (err) {
              toast(err.message, "error");
            }
          });
        },
      });
    }
    content.querySelector("#cfg-add-spec")?.addEventListener("click", () => openSpecModal(null));

    // Users
    const drawUsers = async () => {
      const host = content.querySelector("#cfg-users");
      if (!host) return;
      try {
        const users = await apiGet("/users");
        host.innerHTML = users
          .map((u) => {
            const active = Boolean(u.is_active);
            const canToggle = u.id !== userInfo().user_id && (isSuperAdmin() || u.role !== "SUPER_ADMIN");
            return `
              <div class="list-row">
                <div>
                  <strong>${escapeHtml(u.first_name)} ${escapeHtml(u.last_name)}</strong>
                  <span class="small muted">${escapeHtml(u.email)}</span>
                  <span class="mini-tag">${escapeHtml(u.role)}</span>
                  <span class="badge ${active ? "badge-VALIDE" : "badge-REJETE"}">${active ? "Actif" : "Inactif"}</span>
                </div>
                ${
                  canToggle
                    ? `<button class="btn btn-sm ${active ? "btn-danger" : "btn-success"}" data-utoggle="${escapeHtml(u.id)}" data-target="${active ? "0" : "1"}" data-email="${escapeHtml(u.email)}">${active ? "Désactiver" : "Activer"}</button>`
                    : ""
                }
              </div>
            `;
          })
          .join("");
        host.querySelectorAll("[data-utoggle]").forEach((btn) =>
          btn.addEventListener("click", async () => {
            const nextActive = btn.dataset.target === "1";
            if (!confirm(`${nextActive ? "Activer" : "Désactiver"} le compte ${btn.dataset.email} ?`)) return;
            try {
              await apiPut(`/users/${btn.dataset.utoggle}`, { is_active: nextActive });
              toast("Compte mis à jour.", "success");
              drawUsers();
            } catch (err) {
              toast(err.message, "error");
            }
          }),
        );
      } catch (err) {
        host.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
      }
    };
    drawUsers();

    content.querySelector("#cfg-add-user")?.addEventListener("click", () => {
      openModal({
        title: "➕ Nouvel utilisateur",
        width: "440px",
        bodyHtml: `
          <form id="user-form" class="stack-form">
            <label><span>Prénom *</span><input name="first_name" required /></label>
            <label><span>Nom *</span><input name="last_name" required /></label>
            <label><span>Email *</span><input type="email" name="email" required /></label>
            <label><span>Rôle *</span>
              <select name="role">
                <option value="SCOLARITE">SCOLARITE</option>
                <option value="VALIDATEUR">VALIDATEUR</option>
                <option value="ADMIN">ADMIN</option>
                <option value="LECTEUR">LECTEUR</option>
              </select>
            </label>
            <label><span>Mot de passe (min 6 car.) *</span><input type="password" name="password" required minlength="6" /></label>
            <div class="modal-actions">
              <button type="button" class="btn btn-ghost" data-cancel>Annuler</button>
              <button type="submit" class="btn btn-success">💾 Créer le compte</button>
            </div>
          </form>
        `,
        onMount: (ov, close) => {
          ov.querySelector("[data-cancel]").addEventListener("click", close);
          const form = ov.querySelector("#user-form");
          form.addEventListener("submit", async (e) => {
            e.preventDefault();
            try {
              await apiPost("/users", {
                first_name: form.first_name.value.trim(),
                last_name: form.last_name.value.trim(),
                email: form.email.value.trim().toLowerCase(),
                role: form.role.value,
                password: form.password.value.trim(),
              });
              toast("Utilisateur créé.", "success");
              close();
              drawUsers();
            } catch (err) {
              toast(err.message, "error");
            }
          });
        },
      });
    });

    // Backups & History
    const runBackup = async (fmt, ext) => {
      const pwd = await askPasswordModal(
        "🔒 Sauvegarde sécurisée",
        `Entrez votre mot de passe administrateur pour exporter en ${fmt.toUpperCase()} :`,
        "Exporter",
      );
      if (!pwd) return;
      try {
        await apiDownloadBlob(
          `/backups/${fmt}`,
          { method: "POST", body: { password: pwd } },
          `IST_Diplomes_sauvegarde.${ext}`,
        );
        toast(`Sauvegarde ${fmt.toUpperCase()} téléchargée.`, "success");
      } catch (err) {
        toast(err.message, "error");
      }
    };
    content.querySelector("#cfg-bak-xlsx")?.addEventListener("click", () => runBackup("excel", "xlsx"));
    content.querySelector("#cfg-bak-json")?.addEventListener("click", () => runBackup("json", "json"));
    content.querySelector("#cfg-bak-db")?.addEventListener("click", () => runBackup("db", "db"));

    content.querySelector("#cfg-history")?.addEventListener("click", async () => {
      const pwd = await askPasswordModal(
        "🔒 Historique des créations",
        "Entrez votre mot de passe administrateur pour consulter l'historique :",
        "Consulter",
      );
      if (!pwd) return;
      try {
        const records = await apiPost("/diplomas/history", { password: pwd });
        openModal({
          title: `🕘 Historique des créations (${records.length})`,
          width: "900px",
          bodyHtml: `
            <div class="table-wrap" style="max-height:460px;overflow:auto">
              <table>
                <thead><tr><th>N° Série</th><th>Étudiant</th><th>Spécialité</th><th>Type</th><th>Statut</th><th>Créé le</th></tr></thead>
                <tbody>
                  ${records
                    .slice(0, 300)
                    .map(
                      (r) => `<tr>
                        <td class="mono gold">${escapeHtml(r.serial_number)}</td>
                        <td>${escapeHtml(r.student_name)}</td>
                        <td class="muted">${escapeHtml(r.speciality_name)}</td>
                        <td>${escapeHtml(r.template_name)}</td>
                        <td>${statusBadge(r.status)}</td>
                        <td class="small muted nowrap">${escapeHtml(String(r.created_at || "").slice(0, 19).replace("T", " "))}</td>
                      </tr>`,
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          `,
        });
      } catch (err) {
        toast(err.message, "error");
      }
    });
  }

  // Start on dashboard
  navigate("dashboard");
}
