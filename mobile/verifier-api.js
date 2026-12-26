export function normalizeApiBaseUrl(apiBaseUrl) {
  return apiBaseUrl.trim().replace(/\/+$/, "");
}

export function extractSerial(value) {
  const trimmed = value.trim();
  if (!trimmed) {
    throw new Error("Veuillez saisir le numéro de série.");
  }

  try {
    const url = new URL(trimmed);
    const segments = url.pathname.split("/").filter(Boolean);
    const verifyIndex = segments.findIndex((segment) => segment === "verify");
    if (verifyIndex >= 0 && segments[verifyIndex + 1]) {
      return decodeURIComponent(segments[verifyIndex + 1]);
    }
  } catch {
    // The value is not a URL; it is handled as a direct serial.
  }

  return trimmed;
}

export async function verifyDiploma(serial, apiBaseUrl, matricule, fetchImpl = fetch) {
  const normalizedSerial = extractSerial(serial);
  const normalizedApiBaseUrl = normalizeApiBaseUrl(apiBaseUrl);
  const normalizedMatricule = (matricule || "").trim();
  if (!normalizedMatricule) {
    throw new Error("Veuillez saisir le matricule de l'étudiant.");
  }
  const params = new URLSearchParams({ matricule: normalizedMatricule });
  const response = await fetchImpl(
    `${normalizedApiBaseUrl}/verify/${encodeURIComponent(normalizedSerial)}?${params}`,
    {
      headers: { Accept: "application/json" },
    },
  );

  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error("Réponse invalide reçue depuis le serveur.");
  }

  if (!response.ok) {
    throw new Error(data.message || `Erreur serveur (${response.status}).`);
  }

  return data;
}
