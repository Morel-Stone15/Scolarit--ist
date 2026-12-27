import { Html5Qrcode } from "html5-qrcode";
import { extractSerial, verifyDiploma } from "../../shared/verifier-api.js";
import {
  MENTION_LABELS,
  escapeHtml,
  formatDateFr,
  getApiBase,
  getServerRoot,
} from "./api.js";

const APK_DOWNLOAD_URL =
  import.meta.env.VITE_APK_DOWNLOAD_URL || "/downloads/ist-verifier.apk";

let activeScanner = null;
let isScanning = false;

export async function stopVerifyScanner() {
  if (activeScanner && isScanning) {
    try {
      await activeScanner.stop();
    } catch {
      // ignore stop errors when DOM has changed
    }
  }
  activeScanner = null;
  isScanning = false;
}

export function renderVerifyView(container, { embedded = false } = {}) {
  const apiBase = getApiBase();
  const serverRoot = getServerRoot();

  container.innerHTML = `
    <div class="${embedded ? "embedded-verify" : "verify-shell"}">
      ${
        embedded
          ? `<div class="page-head">
               <div>
                 <h1>🔍 Vérification d'authenticité &amp; Portail Étudiant</h1>
                 <p class="muted">Vérifiez un diplôme par numéro de série, scanner QR code ou matricule étudiant.</p>
               </div>
             </div>`
          : `<section class="verify-hero">
               <div class="brand-mark-lg">IST</div>
               <div>
                 <p class="eyebrow">Institut Supérieur des Technologies</p>
                 <h1>Vérification officielle des diplômes</h1>
                 <p class="muted">Scannez le QR code d'un diplôme, saisissez son numéro de série + matricule, ou consultez le portail étudiant.</p>
               </div>
             </section>`
      }

      <section class="panel verify-card">
        <div class="tabs" role="tablist">
          <button class="tab active" data-mode="manual" type="button">Saisir le numéro</button>
          <button class="tab" data-mode="scan" type="button">Scanner le QR code</button>
          <button class="tab" data-mode="portal" type="button">Portail Étudiant (matricule)</button>
        </div>

        <form id="verification-form" class="verify-form">
          <div class="form-grid-2">
            <label>
              <span>Numéro de série</span>
              <input id="serial-input" name="serial" autocomplete="off" placeholder="Ex : DIP-IST-2026-00001" />
            </label>
            <label>
              <span>Matricule étudiant</span>
              <input id="matricule-input" name="matricule" autocomplete="off" placeholder="Ex : 001/2010" />
            </label>
          </div>
          <div class="form-actions">
            <button type="submit" class="btn btn-gold">🔍 Vérifier l'authenticité</button>
          </div>
        </form>

        <div id="scanner-panel" hidden>
          <div id="qr-reader"></div>
          <p class="muted center">Autorisez l'accès à la caméra puis placez le QR code dans le cadre.</p>
        </div>

        <form id="portal-form" class="verify-form" hidden>
          <label>
            <span>Matricule étudiant</span>
            <div class="inline-row">
              <input id="portal-matricule-input" autocomplete="off" placeholder="Ex : 001/2010" />
              <button type="submit" class="btn btn-gold">🔎 Consulter mes diplômes</button>
            </div>
          </label>
        </form>

        <div id="verify-result" aria-live="polite"></div>
      </section>

      ${
        embedded
          ? ""
          : `<section class="panel mobile-banner">
               <div>
                 <p class="eyebrow">Application Android</p>
                 <h3>Vérifier depuis votre téléphone</h3>
                 <p class="muted">Installez l'application mobile IST pour scanner les diplômes avec la caméra.</p>
               </div>
               <a class="btn btn-accent" href="${escapeHtml(APK_DOWNLOAD_URL)}">Télécharger l'APK Android</a>
             </section>`
      }
    </div>
  `;

  const tabs = container.querySelectorAll(".tab");
  const verifyForm = container.querySelector("#verification-form");
  const serialInput = container.querySelector("#serial-input");
  const matriculeInput = container.querySelector("#matricule-input");
  const scannerPanel = container.querySelector("#scanner-panel");
  const portalForm = container.querySelector("#portal-form");
  const portalInput = container.querySelector("#portal-matricule-input");
  const resultEl = container.querySelector("#verify-result");

  function showLoading(msg = "Vérification en cours…") {
    resultEl.innerHTML = `<div class="alert alert-info">${escapeHtml(msg)}</div>`;
  }

  function showError(msg) {
    resultEl.innerHTML = `<div class="alert alert-error"><strong>Vérification impossible</strong><br>${escapeHtml(msg)}</div>`;
  }

  function renderSingleResult(data) {
    if (!data.valid) {
      resultEl.innerHTML = `
        <div class="alert alert-error">
          <strong>Diplôme non authentifié</strong><br>
          ${escapeHtml(data.message || "Ce numéro ne correspond à aucun diplôme.")}
        </div>
      `;
      return;
    }
    const d = data.diploma;
    resultEl.innerHTML = `
      <div class="verify-success-card">
        <span class="badge badge-VALIDE">Authentique</span>
        <h2>${escapeHtml(d.student_name)}</h2>
        <dl class="detail-grid">
          <div><dt>Numéro de série</dt><dd>${escapeHtml(d.serial_number)}</dd></div>
          <div><dt>Matricule</dt><dd>${escapeHtml(d.matricule || "—")}</dd></div>
          <div><dt>Sexe</dt><dd>${escapeHtml(d.sexe || d.gender || "Non renseigné")}</dd></div>
          <div><dt>Né(e) le</dt><dd>${escapeHtml(formatDateFr(d.birth_date))} à ${escapeHtml(d.birth_place || "—")}</dd></div>
          <div><dt>Nationalité</dt><dd>${escapeHtml(d.nationality || "—")}</dd></div>
          <div><dt>Type</dt><dd>${escapeHtml(d.level || "—")}</dd></div>
          <div><dt>Filière</dt><dd>${escapeHtml(d.filiere || "—")}</dd></div>
          <div><dt>Spécialité</dt><dd>${escapeHtml(d.speciality || "—")}</dd></div>
          <div><dt>Mention</dt><dd>${escapeHtml(MENTION_LABELS[d.mention] || d.mention || "—")}</dd></div>
          <div><dt>Année académique</dt><dd>${escapeHtml(d.academic_year || "—")}</dd></div>
          <div><dt>Date d'obtention</dt><dd>${escapeHtml(formatDateFr(d.obtention_date))}</dd></div>
          <div><dt>Statut</dt><dd>${escapeHtml(d.status || "—")}</dd></div>
        </dl>
      </div>
    `;
  }

  async function runVerify(value) {
    showLoading();
    try {
      const serial = extractSerial(value);
      serialInput.value = serial;
      const data = await verifyDiploma(serial, apiBase, matriculeInput.value);
      renderSingleResult(data);
    } catch (err) {
      showError(err.message);
    }
  }

  function switchMode(mode) {
    tabs.forEach((item) => item.classList.toggle("active", item.dataset.mode === mode));
    verifyForm.hidden = mode !== "manual";
    scannerPanel.hidden = mode !== "scan";
    portalForm.hidden = mode !== "portal";
  }

  async function runPortalLookup(matricule) {
    const cleaned = matricule.trim();
    if (!cleaned) {
      showError("Veuillez saisir un matricule étudiant.");
      return;
    }
    showLoading("Recherche des diplômes…");
    try {
      const resp = await fetch(
        `${apiBase}/student-portal?matricule=${encodeURIComponent(cleaned)}`,
        { headers: { Accept: "application/json" } },
      );
      const data = await resp.json();
      if (!resp.ok || (!data.found && !data.valid)) {
        showError(data.message || data.detail || "Aucun diplôme trouvé pour ce matricule.");
        return;
      }
      const diplomas = data.diplomas || [];
      if (!diplomas.length) {
        showError("Aucun diplôme trouvé pour ce matricule.");
        return;
      }
      resultEl.innerHTML = diplomas
        .map((d) => {
          const qrSrc = d.qrcode_data_url || d.qrcode_data_uri || (d.qrcode_url ? `${serverRoot}${d.qrcode_url}` : "");
          const pdfHref = d.verify_pdf_url ? `${serverRoot}${d.verify_pdf_url}` : "";
          return `
            <div class="verify-success-card portal-item">
              <div class="portal-layout">
                ${
                  qrSrc
                    ? `<div class="portal-qr"><img src="${escapeHtml(qrSrc)}" alt="QR Code ${escapeHtml(d.serial_number)}" /></div>`
                    : ""
                }
                <div class="portal-info">
                  <span class="badge badge-VALIDE">${escapeHtml(d.level || "DIPLÔME")}</span>
                  <h2>${escapeHtml(d.student_name)}</h2>
                  <dl class="detail-grid">
                    <div><dt>Matricule</dt><dd>${escapeHtml(d.matricule)}</dd></div>
                    <div><dt>Sexe</dt><dd>${escapeHtml(d.sexe || d.gender || "—")}</dd></div>
                    <div><dt>Filière</dt><dd>${escapeHtml(d.filiere || "—")}</dd></div>
                    <div><dt>Spécialité</dt><dd>${escapeHtml(d.speciality || "—")}</dd></div>
                    <div><dt>Mention</dt><dd>${escapeHtml(MENTION_LABELS[d.mention] || d.mention || "—")}</dd></div>
                    <div><dt>Année</dt><dd>${escapeHtml(d.academic_year || "—")}</dd></div>
                    <div><dt>N° Série</dt><dd>${escapeHtml(d.serial_number)}</dd></div>
                    <div><dt>Date d'obtention</dt><dd>${escapeHtml(formatDateFr(d.obtention_date))}</dd></div>
                  </dl>
                  ${
                    pdfHref
                      ? `<div class="form-actions"><a class="btn btn-accent" href="${escapeHtml(pdfHref)}" target="_blank" rel="noopener">📄 Ouvrir l'attestation PDF officielle</a></div>`
                      : ""
                  }
                </div>
              </div>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      showError(err.message);
    }
  }

  verifyForm.addEventListener("submit", (e) => {
    e.preventDefault();
    runVerify(serialInput.value);
  });

  portalForm.addEventListener("submit", (e) => {
    e.preventDefault();
    runPortalLookup(portalInput.value);
  });

  tabs.forEach((tab) => {
    tab.addEventListener("click", async () => {
      const mode = tab.dataset.mode;
      switchMode(mode);
      resultEl.innerHTML = "";

      if (mode === "scan") {
        try {
          if (!isScanning) {
            activeScanner = new Html5Qrcode("qr-reader");
            await activeScanner.start(
              { facingMode: "environment" },
              { fps: 10, qrbox: { width: 240, height: 240 } },
              async (decodedText) => {
                await stopVerifyScanner();
                let serial = String(decodedText || "").trim();
                try {
                  serial = extractSerial(serial);
                } catch {
                  // fallback to raw text
                }
                switchMode("manual");
                serialInput.value = serial;
                if (matriculeInput.value.trim()) {
                  await runVerify(serial);
                } else {
                  resultEl.innerHTML = `<div class="alert alert-info"><strong>QR code scanné : ${escapeHtml(serial)}</strong><br>Saisissez maintenant le matricule de l'étudiant ci-dessus puis cliquez sur « Vérifier l'authenticité ».</div>`;
                  matriculeInput.focus();
                }
              },
            );
            isScanning = true;
          }
        } catch (err) {
          showError(`Caméra indisponible : ${err.message}`);
        }
      } else {
        await stopVerifyScanner();
      }
    });
  });
}
