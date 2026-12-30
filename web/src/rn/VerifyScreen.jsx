import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Image,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Html5Qrcode } from "html5-qrcode";
import { extractSerial, verifyDiploma } from "../../../shared/verifier-api.js";
import {
  MENTION_LABELS,
  formatDateFr,
  getApiBase,
  getServerRoot,
} from "../api.js";
import {
  ISTButton,
  ISTCard,
  ISTInput,
  SectionHeader,
  StatusBadge,
  TypeBadge,
} from "./components.jsx";
import { COLORS } from "./theme.js";

const APK_DOWNLOAD_URL =
  import.meta.env.VITE_APK_DOWNLOAD_URL || "/downloads/ist-verifier.apk";

export default function VerifyScreen({ embedded = false }) {
  const [mode, setMode] = useState("manual"); // "manual" | "scan" | "portal"
  const [serial, setSerial] = useState("");
  const [matricule, setMatricule] = useState("");
  const [portalMatricule, setPortalMatricule] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [verifyResult, setVerifyResult] = useState(null);
  const [portalResult, setPortalResult] = useState(null);
  const [expandedJson, setExpandedJson] = useState({});

  const scannerRef = useRef(null);
  const apiBase = getApiBase();
  const serverRoot = getServerRoot();

  useEffect(() => {
    let cancelled = false;

    async function stopScanner() {
      const sc = scannerRef.current;
      scannerRef.current = null;
      if (sc) {
        try {
          await sc.stop();
        } catch {
          // ignore stop error when unmounted
        }
        try {
          sc.clear();
        } catch {
          // ignore clear error
        }
      }
    }

    async function startScanner() {
      if (mode !== "scan") {
        await stopScanner();
        return;
      }
      await new Promise((r) => setTimeout(r, 120));
      if (cancelled) return;
      const el = document.getElementById("qr-reader");
      if (!el) return;
      try {
        const html5Qr = new Html5Qrcode("qr-reader");
        scannerRef.current = html5Qr;
        await html5Qr.start(
          { facingMode: "environment" },
          { fps: 10, qrbox: { width: 240, height: 240 } },
          async (decodedText) => {
            await stopScanner();
            try {
              const extracted = extractSerial(decodedText);
              setSerial(extracted);
              setMode("manual");
              if (matricule.trim()) {
                runVerify(extracted, matricule.trim());
              } else {
                setError(
                  `QR code détecté (${extracted}). Veuillez saisir le matricule de l'étudiant puis cliquer sur Vérifier.`,
                );
              }
            } catch (e) {
              setMode("manual");
              setError(e.message);
            }
          },
          () => {},
        );
      } catch {
        if (!cancelled) {
          setError(
            "Impossible d'accéder à la caméra. Vérifiez les permissions du navigateur ou saisissez le numéro manuellement.",
          );
        }
      }
    }

    startScanner();

    return () => {
      cancelled = true;
      stopScanner();
    };
  }, [mode]);

  async function runVerify(targetSerial, targetMatricule) {
    setError("");
    setVerifyResult(null);
    setPortalResult(null);
    setLoading(true);
    try {
      const normalized = extractSerial(targetSerial);
      setSerial(normalized);
      const data = await verifyDiploma(normalized, apiBase, targetMatricule);
      setVerifyResult(data);
    } catch (err) {
      setError(err.message || "Vérification impossible.");
    } finally {
      setLoading(false);
    }
  }

  async function runPortalLookup() {
    const cleaned = portalMatricule.trim();
    if (!cleaned) {
      setError("Veuillez saisir votre matricule.");
      return;
    }
    setError("");
    setVerifyResult(null);
    setPortalResult(null);
    setLoading(true);
    try {
      const res = await fetch(
        `${apiBase}/student-portal?matricule=${encodeURIComponent(cleaned)}`,
        { headers: { Accept: "application/json" } },
      );
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || `Erreur serveur (${res.status})`);
      }
      setPortalResult(data);
    } catch (err) {
      setError(err.message || "Impossible de consulter le portail étudiant.");
    } finally {
      setLoading(false);
    }
  }

  function downloadDataUrl(url, filename) {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  const tabs = [
    { key: "manual", label: "Saisir le numéro" },
    { key: "scan", label: "Scanner le QR code" },
    { key: "portal", label: "Portail Étudiant (matricule)" },
  ];

  const content = (
    <View style={[styles.wrap, !embedded && styles.publicWrap]}>
      {embedded ? (
        <SectionHeader
          title="🔍 Vérification d'authenticité & Portail Étudiant"
          subtitle="Vérifiez un diplôme par numéro de série, scanner QR code ou matricule étudiant."
        />
      ) : (
        <View style={styles.heroRow}>
          <View style={styles.brandLg}>
            <Text style={styles.brandLgText}>IST</Text>
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.eyebrow}>INSTITUT SUPÉRIEUR DES TECHNOLOGIES</Text>
            <Text style={styles.heroTitle}>Vérification officielle des diplômes</Text>
            <Text style={styles.muted}>
              Scannez le QR code d'un diplôme, saisissez son numéro de série + matricule, ou consultez le portail étudiant.
            </Text>
          </View>
        </View>
      )}

      <ISTCard style={{ marginBottom: 16 }}>
        <View style={styles.tabRow}>
          {tabs.map((t) => {
            const active = mode === t.key;
            return (
              <Pressable
                key={t.key}
                onPress={() => {
                  setError("");
                  setMode(t.key);
                }}
                style={[styles.tabBtn, active && styles.tabBtnActive]}
              >
                <Text style={[styles.tabText, active && styles.tabTextActive]}>
                  {t.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {mode === "manual" && (
          <View style={styles.formBlock}>
            <View style={styles.rowWrap}>
              <ISTInput
                label="Numéro de série"
                value={serial}
                onChangeText={setSerial}
                placeholder="Ex : DIP-IST-2026-00001"
                autoCapitalize="characters"
                style={styles.flexField}
              />
              <ISTInput
                label="Matricule étudiant"
                value={matricule}
                onChangeText={setMatricule}
                placeholder="Ex : 001/2010"
                autoCapitalize="characters"
                onSubmitEditing={() => runVerify(serial, matricule)}
                style={styles.flexField}
              />
            </View>
            <View style={styles.actionRow}>
              <ISTButton
                title="🔍 Vérifier l'authenticité"
                variant="gold"
                loading={loading}
                onPress={() => runVerify(serial, matricule)}
              />
            </View>
          </View>
        )}

        {mode === "scan" && (
          <View style={styles.formBlock}>
            <View nativeID="qr-reader" style={styles.scannerBox} />
            <Text style={[styles.muted, { textAlign: "center", marginTop: 10 }]}>
              Autorisez l'accès à la caméra puis placez le QR code dans le cadre.
            </Text>
          </View>
        )}

        {mode === "portal" && (
          <View style={styles.formBlock}>
            <View style={styles.rowWrap}>
              <ISTInput
                label="Matricule étudiant"
                value={portalMatricule}
                onChangeText={setPortalMatricule}
                placeholder="Ex : 001/2010 ou IST-2026-INFO-00001"
                autoCapitalize="characters"
                onSubmitEditing={runPortalLookup}
                style={styles.flexField}
              />
              <View style={{ justifyContent: "flex-end", marginBottom: 12 }}>
                <ISTButton
                  title="🔎 Consulter mes diplômes"
                  variant="gold"
                  loading={loading}
                  onPress={runPortalLookup}
                />
              </View>
            </View>
          </View>
        )}

        {loading && (
          <View style={{ paddingVertical: 18, alignItems: "center" }}>
            <ActivityIndicator size="large" color={COLORS.gold} />
            <Text style={[styles.muted, { marginTop: 8 }]}>Recherche en cours…</Text>
          </View>
        )}

        {!!error && (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>{error}</Text>
          </View>
        )}

        {verifyResult && (
          <View style={[styles.resultBox, verifyResult.valid ? styles.resultOk : styles.resultKo]}>
            <Text
              style={[
                styles.resultTitle,
                { color: verifyResult.valid ? "#58D68D" : "#F1948A" },
              ]}
            >
              {verifyResult.valid
                ? "✔ Diplôme authentique et valide"
                : "✘ Diplôme non authentifié"}
            </Text>

            {verifyResult.valid && verifyResult.diploma ? (
              <View style={styles.verifyBody}>
                {!!verifyResult.diploma.student_photo_url && (
                  <Image
                    source={{
                      uri: `${serverRoot}${verifyResult.diploma.student_photo_url}`,
                    }}
                    style={styles.studentPhoto}
                    resizeMode="cover"
                  />
                )}
                <View style={{ flex: 1, minWidth: 220 }}>
                  <Text style={styles.studentName}>
                    {verifyResult.diploma.student_name}
                  </Text>
                  <View style={styles.detailGrid}>
                    <DetailTile label="N° de série" value={verifyResult.diploma.serial_number} />
                    <DetailTile label="Matricule" value={verifyResult.diploma.matricule} />
                    <DetailTile
                      label="Sexe"
                      value={verifyResult.diploma.sexe || verifyResult.diploma.gender || "Non renseigné"}
                    />
                    <DetailTile label="Niveau" value={verifyResult.diploma.level} />
                    <DetailTile label="Filière" value={verifyResult.diploma.filiere} />
                    <DetailTile label="Spécialité" value={verifyResult.diploma.speciality} />
                    <DetailTile
                      label="Mention"
                      value={MENTION_LABELS[verifyResult.diploma.mention] || verifyResult.diploma.mention}
                    />
                    <DetailTile
                      label="Date d'obtention"
                      value={formatDateFr(verifyResult.diploma.obtention_date)}
                    />
                    <DetailTile label="Année académique" value={verifyResult.diploma.academic_year} />
                    <DetailTile label="Statut" value={verifyResult.diploma.status} />
                  </View>
                </View>
              </View>
            ) : (
              <Text style={styles.muted}>{verifyResult.message}</Text>
            )}
          </View>
        )}

        {portalResult && (
          <View style={{ marginTop: 14 }}>
            {!portalResult.found ? (
              <View style={styles.errorBox}>
                <Text style={styles.errorText}>
                  {portalResult.message || "Matricule introuvable."}
                </Text>
              </View>
            ) : !portalResult.diplomas || portalResult.diplomas.length === 0 ? (
              <View style={styles.infoBox}>
                <Text style={styles.infoText}>
                  {portalResult.message || "Aucun diplôme enregistré pour ce matricule."}
                </Text>
              </View>
            ) : (
              portalResult.diplomas.map((d) => {
                const qrUri = d.qrcode_data_url || `${serverRoot}${d.qrcode_url}`;
                const pdfUrl = `${serverRoot}${d.verify_pdf_url}`;
                const jsonOpen = Boolean(expandedJson[d.id]);
                return (
                  <View key={d.id} style={styles.portalCard}>
                    <View style={styles.portalTop}>
                      <View style={{ flexDirection: "row", alignItems: "center", gap: 8, flex: 1 }}>
                        <TypeBadge type={d.level} />
                        <Text style={styles.portalTitle}>
                          {d.full_title || d.template_name || d.level}
                        </Text>
                      </View>
                      <StatusBadge status={d.status} />
                    </View>
                    <View style={styles.portalBody}>
                      <View style={styles.qrBox}>
                        <Image
                          source={{ uri: qrUri }}
                          style={styles.qrImg}
                          resizeMode="contain"
                        />
                        <Text style={styles.qrCaption}>{d.serial_number}</Text>
                        <ISTButton
                          title="Télécharger QR"
                          size="xs"
                          variant="accent"
                          onPress={() => downloadDataUrl(qrUri, `QR_${d.serial_number}.png`)}
                          fullWidth
                        />
                      </View>

                      <View style={{ flex: 1, minWidth: 230 }}>
                        <View style={styles.detailGrid}>
                          <DetailTile label="Nom & prénom(s)" value={d.student_name} />
                          <DetailTile label="Matricule" value={d.matricule} />
                          <DetailTile label="Sexe" value={d.sexe || d.gender} />
                          <DetailTile label="Date de naissance" value={formatDateFr(d.birth_date)} />
                          <DetailTile label="Lieu de naissance" value={d.birth_place} />
                          <DetailTile label="Nationalité" value={d.nationality} />
                          <DetailTile label="Filière" value={d.filiere} />
                          <DetailTile label="Spécialité" value={d.speciality} />
                          <DetailTile
                            label="Mention"
                            value={MENTION_LABELS[d.mention] || d.mention}
                          />
                          <DetailTile label="Année académique" value={d.academic_year} />
                          <DetailTile label="Date d'obtention" value={formatDateFr(d.obtention_date)} />
                          <DetailTile
                            label="Moyenne"
                            value={d.gpa_score != null ? `${d.gpa_score} / 20` : "—"}
                          />
                        </View>

                        <View style={[styles.actionRow, { marginTop: 12, justifyContent: "flex-start" }]}>
                          <ISTButton
                            title="📄 Attestation PDF officielle"
                            size="sm"
                            variant="gold"
                            onPress={() => Linking.openURL(pdfUrl)}
                          />
                          <ISTButton
                            title={jsonOpen ? "Masquer JSON QR" : "Voir données QR (JSON)"}
                            size="sm"
                            variant="ghost"
                            onPress={() =>
                              setExpandedJson((prev) => ({ ...prev, [d.id]: !prev[d.id] }))
                            }
                          />
                        </View>

                        {jsonOpen && (
                          <View style={styles.jsonBox}>
                            <Text style={styles.jsonText}>
                              {JSON.stringify(d.qr_payload || {}, null, 2)}
                            </Text>
                          </View>
                        )}
                      </View>
                    </View>
                  </View>
                );
              })
            )}
          </View>
        )}
      </ISTCard>

      {!embedded && (
        <ISTCard style={styles.apkBanner}>
          <View style={{ flex: 1, minWidth: 220 }}>
            <Text style={styles.eyebrow}>APPLICATION ANDROID</Text>
            <Text style={styles.apkTitle}>Vérifier depuis votre téléphone</Text>
            <Text style={styles.muted}>
              Installez l'application mobile IST pour scanner les diplômes avec la caméra.
            </Text>
          </View>
          <ISTButton
            title="Télécharger l'APK Android"
            variant="accent"
            onPress={() => Linking.openURL(APK_DOWNLOAD_URL)}
          />
        </ISTCard>
      )}
    </View>
  );

  if (embedded) return content;

  return (
    <ScrollView style={{ flex: 1, backgroundColor: COLORS.bgDark }}>
      {content}
    </ScrollView>
  );
}

function DetailTile({ label, value }) {
  return (
    <View style={styles.tile}>
      <Text style={styles.tileLabel}>{label}</Text>
      <Text style={styles.tileValue}>{value || "—"}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    width: "100%",
  },
  publicWrap: {
    maxWidth: 960,
    alignSelf: "center",
    padding: 20,
    paddingBottom: 44,
  },
  heroRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 16,
    marginBottom: 18,
    flexWrap: "wrap",
  },
  brandLg: {
    width: 64,
    height: 64,
    borderRadius: 16,
    backgroundColor: COLORS.primary,
    borderWidth: 2,
    borderColor: COLORS.gold,
    alignItems: "center",
    justifyContent: "center",
  },
  brandLgText: {
    color: COLORS.gold,
    fontSize: 22,
    fontWeight: "900",
    letterSpacing: 2,
  },
  eyebrow: {
    color: COLORS.gold,
    fontSize: 11,
    fontWeight: "700",
    letterSpacing: 1,
    marginBottom: 3,
  },
  heroTitle: {
    color: COLORS.text,
    fontSize: 24,
    fontWeight: "800",
    marginBottom: 4,
  },
  muted: {
    color: COLORS.muted,
    fontSize: 13,
    lineHeight: 19,
  },
  tabRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    paddingBottom: 12,
    marginBottom: 14,
  },
  tabBtn: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 8,
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  tabBtnActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.gold,
  },
  tabText: {
    color: COLORS.muted,
    fontSize: 12,
    fontWeight: "700",
  },
  tabTextActive: {
    color: COLORS.gold,
  },
  formBlock: {
    marginBottom: 6,
  },
  rowWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 12,
  },
  flexField: {
    flexGrow: 1,
    flexBasis: 240,
  },
  actionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    justifyContent: "flex-end",
  },
  scannerBox: {
    minHeight: 260,
    justifyContent: "center",
  },
  errorBox: {
    marginTop: 12,
    backgroundColor: "rgba(231, 76, 60, 0.16)",
    borderWidth: 1,
    borderColor: COLORS.danger,
    borderRadius: 10,
    padding: 12,
  },
  errorText: {
    color: "#F5B7B1",
    fontSize: 13,
    fontWeight: "600",
  },
  infoBox: {
    marginTop: 12,
    backgroundColor: "rgba(46, 134, 171, 0.16)",
    borderWidth: 1,
    borderColor: COLORS.accent,
    borderRadius: 10,
    padding: 12,
  },
  infoText: {
    color: COLORS.text,
    fontSize: 13,
  },
  resultBox: {
    marginTop: 14,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
  },
  resultOk: {
    backgroundColor: "rgba(39, 174, 96, 0.12)",
    borderColor: COLORS.success,
  },
  resultKo: {
    backgroundColor: "rgba(231, 76, 60, 0.12)",
    borderColor: COLORS.danger,
  },
  resultTitle: {
    fontSize: 17,
    fontWeight: "800",
    marginBottom: 12,
  },
  verifyBody: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 16,
    alignItems: "flex-start",
  },
  studentPhoto: {
    width: 110,
    height: 132,
    borderRadius: 10,
    borderWidth: 2,
    borderColor: COLORS.gold,
    backgroundColor: COLORS.bgMid,
  },
  studentName: {
    color: COLORS.text,
    fontSize: 19,
    fontWeight: "800",
    marginBottom: 10,
  },
  detailGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  tile: {
    flexGrow: 1,
    flexBasis: 165,
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 8,
  },
  tileLabel: {
    color: COLORS.muted,
    fontSize: 10,
    fontWeight: "700",
    textTransform: "uppercase",
    letterSpacing: 0.3,
  },
  tileValue: {
    color: COLORS.text,
    fontSize: 13,
    fontWeight: "700",
    marginTop: 2,
  },
  portalCard: {
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.borderLight,
    borderRadius: 12,
    overflow: "hidden",
    marginBottom: 14,
  },
  portalTop: {
    backgroundColor: COLORS.primary,
    borderBottomWidth: 2,
    borderBottomColor: COLORS.gold,
    paddingHorizontal: 14,
    paddingVertical: 11,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8,
  },
  portalTitle: {
    color: COLORS.text,
    fontSize: 14,
    fontWeight: "800",
    flexShrink: 1,
  },
  portalBody: {
    padding: 14,
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 16,
    alignItems: "flex-start",
  },
  qrBox: {
    width: 176,
    backgroundColor: COLORS.bgDark,
    borderWidth: 1.5,
    borderColor: COLORS.gold,
    borderRadius: 10,
    padding: 10,
    alignItems: "center",
    gap: 8,
  },
  qrImg: {
    width: 148,
    height: 148,
    backgroundColor: "#FFFFFF",
    borderRadius: 6,
  },
  qrCaption: {
    color: COLORS.gold,
    fontSize: 10,
    fontWeight: "700",
    textAlign: "center",
  },
  jsonBox: {
    marginTop: 10,
    backgroundColor: "#09131F",
    borderRadius: 8,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 10,
  },
  jsonText: {
    color: "#B9D3EE",
    fontSize: 11,
    fontFamily: "monospace",
  },
  apkBanner: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 14,
  },
  apkTitle: {
    color: COLORS.text,
    fontSize: 17,
    fontWeight: "800",
    marginBottom: 4,
  },
});
