import { Html5Qrcode } from "html5-qrcode";
import { extractSerial, verifyDiploma } from "../../shared/verifier-api.js";
import "./style.css";

const DEFAULT_API_BASE_URL =
  typeof window !== "undefined" && window.location.port === "5173"
    ? "http://127.0.0.1:8000/api/v1"
    : "/api/v1";
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL;
const APK_DOWNLOAD_URL =
  import.meta.env.VITE_APK_DOWNLOAD_URL || "/downloads/ist-verifier.apk";

const form = document.querySelector("#verification-form");
const serialInput = document.querySelector("#serial-input");
const matriculeInput = document.querySelector("#matricule-input");
const result = document.querySelector("#result");
const scannerPanel = document.querySelector("#scanner-panel");
const tabs = document.querySelectorAll(".tab");
const apkDownload = document.querySelector("#apk-download");
let scanner = null;
let scanning = false;

apkDownload.href = APK_DOWNLOAD_URL;

function showLoading() {
  result.className = "result loading";
  result.innerHTML = "<strong>Vérification en cours…</strong>";
}

function showError(message) {
  result.className = "result invalid";
  result.innerHTML = `<strong>Vérification impossible</strong><p>${escapeHtml(message)}</p>`;
}

function showResult(data) {
  if (!data.valid) {
    result.className = "result invalid";
    result.innerHTML = `
      <strong>Diplôme non authentifié</strong>
      <p>${escapeHtml(data.message || "Ce numéro ne correspond à aucun diplôme.")}</p>
    `;
    return;
  }

  const diploma = data.diploma;
  result.className = "result valid";
  result.innerHTML = `
    <span class="status-badge">Authentique</span>
    <h2>${escapeHtml(diploma.student_name)}</h2>
    <dl>
      <div><dt>Numéro de série</dt><dd>${escapeHtml(diploma.serial_number)}</dd></div>
      <div><dt>Matricule</dt><dd>${escapeHtml(diploma.matricule || "—")}</dd></div>
      <div><dt>Sexe</dt><dd>${escapeHtml(diploma.sexe || diploma.gender || "Non renseigné")}</dd></div>
      <div><dt>Filière</dt><dd>${escapeHtml(diploma.filiere)}</dd></div>
      <div><dt>Spécialité</dt><dd>${escapeHtml(diploma.speciality)}</dd></div>
      <div><dt>Niveau</dt><dd>${escapeHtml(diploma.level)}</dd></div>
      <div><dt>Mention</dt><dd>${escapeHtml(diploma.mention)}</dd></div>
      <div><dt>Année académique</dt><dd>${escapeHtml(diploma.academic_year)}</dd></div>
      <div><dt>Date d'obtention</dt><dd>${escapeHtml(diploma.obtention_date)}</dd></div>
    </dl>
  `;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function runVerification(value) {
  showLoading();
  try {
    const serial = extractSerial(value);
    serialInput.value = serial;
    const data = await verifyDiploma(serial, API_BASE_URL, matriculeInput.value);
    showResult(data);
  } catch (error) {
    showError(error.message);
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  runVerification(serialInput.value);
});

tabs.forEach((tab) => {
  tab.addEventListener("click", async () => {
    tabs.forEach((item) => item.classList.toggle("active", item === tab));
    const scanMode = tab.dataset.mode === "scan";
    form.hidden = scanMode;
    scannerPanel.hidden = !scanMode;

    if (scanMode && !scanning) {
      await startScanner();
    } else if (!scanMode && scanning) {
      await stopScanner();
    }
  });
});

async function startScanner() {
  try {
    scanner = scanner || new Html5Qrcode("qr-reader");
    await scanner.start(
      { facingMode: "environment" },
      { fps: 10, qrbox: { width: 250, height: 250 } },
      async (text) => {
        await stopScanner();
        await runVerification(text);
      },
    );
    scanning = true;
  } catch (error) {
    showError(`Caméra indisponible : ${error.message}`);
  }
}

async function stopScanner() {
  if (scanner && scanning) {
    await scanner.stop();
    scanning = false;
  }
}
