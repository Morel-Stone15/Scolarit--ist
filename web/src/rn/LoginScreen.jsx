import React, { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import {
  getApiBase,
  getLastEmail,
  login,
  resetApiBase,
  setApiBase,
  testHealth,
} from "../api.js";
import { ISTButton, ISTCard, ISTInput } from "./components.jsx";
import { COLORS } from "./theme.js";

export default function LoginScreen({ onLoginSuccess, onGoVerify, showToast }) {
  const [email, setEmail] = useState(getLastEmail());
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const [showServer, setShowServer] = useState(false);
  const [apiInput, setApiInput] = useState(getApiBase());
  const [serverStatus, setServerStatus] = useState("");
  const [serverOk, setServerOk] = useState(null);
  const [testing, setTesting] = useState(false);

  async function handleLogin() {
    if (!email.trim() || !password) {
      setError("Veuillez saisir votre adresse email et votre mot de passe.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      showToast?.("Connexion réussie.", "success");
      onLoginSuccess?.();
    } catch (err) {
      setError(err.message || "Identifiants incorrects.");
    } finally {
      setLoading(false);
    }
  }

  async function applyAndTest(targetUrl) {
    const saved = targetUrl === "DEFAULT" ? resetApiBase() : setApiBase(targetUrl);
    setApiInput(saved);
    setTesting(true);
    setServerStatus("Test de connexion…");
    setServerOk(null);
    try {
      const h = await testHealth();
      setServerOk(true);
      setServerStatus(`✅ Connecté (${h.public_url || saved})`);
    } catch (err) {
      setServerOk(false);
      setServerStatus(`❌ Hors ligne : ${err.message}`);
    } finally {
      setTesting(false);
    }
  }

  return (
    <ScrollView
      style={styles.root}
      contentContainerStyle={styles.scrollContent}
      keyboardShouldPersistTaps="handled"
    >
      <View style={styles.container}>
        <View style={styles.hero}>
          <View style={styles.brandCircle}>
            <Text style={styles.brandText}>IST</Text>
          </View>
          <Text style={styles.eyebrow}>INSTITUT SUPÉRIEUR DE TECHNOLOGIE</Text>
          <Text style={styles.title}>Système de Gestion des Diplômes</Text>
          <Text style={styles.subtitle}>
            Interface React Native Web &amp; Mobile — Scolarité, Validation, Vagues PDF et Vérification QR.
          </Text>
        </View>

        <ISTCard style={styles.card}>
          <Text style={styles.cardTitle}>Connexion Scolarité</Text>

          <ISTInput
            label="Adresse Email"
            value={email}
            onChangeText={setEmail}
            placeholder="admin@ist.edu"
            keyboardType="email-address"
          />

          <ISTInput
            label="Mot de passe"
            value={password}
            onChangeText={setPassword}
            placeholder="••••••••"
            secureTextEntry
            onSubmitEditing={handleLogin}
          />

          {!!error && (
            <View style={styles.errorBox}>
              <Text style={styles.errorText}>{error}</Text>
            </View>
          )}

          <ISTButton
            title={loading ? "Connexion…" : "Se connecter"}
            variant="gold"
            onPress={handleLogin}
            loading={loading}
            fullWidth
            style={{ marginTop: 6 }}
          />

          <View style={styles.divider} />

          <ISTButton
            title="🔍 Vérification publique & Portail Étudiant"
            variant="ghost"
            onPress={onGoVerify}
            fullWidth
          />

          <ISTButton
            title={showServer ? "▲ Masquer le serveur API" : "⚙ Configurer le serveur API"}
            variant="subtle"
            size="sm"
            onPress={() => setShowServer((v) => !v)}
            fullWidth
            style={{ marginTop: 10 }}
          />

          {showServer && (
            <View style={styles.serverPanel}>
              <ISTInput
                label="URL API Backend"
                value={apiInput}
                onChangeText={setApiInput}
                placeholder="https://ist-ga.com/api/v1"
              />
              <View style={styles.presetRow}>
                <ISTButton
                  title="Par défaut"
                  size="xs"
                  variant="ghost"
                  onPress={() => applyAndTest("DEFAULT")}
                />
                <ISTButton
                  title="ist-ga.com"
                  size="xs"
                  variant="primary"
                  onPress={() => applyAndTest("https://ist-ga.com/api/v1")}
                />
                <ISTButton
                  title="Local :8000"
                  size="xs"
                  variant="primary"
                  onPress={() => applyAndTest("http://127.0.0.1:8000/api/v1")}
                />
                <ISTButton
                  title="Tester"
                  size="xs"
                  variant="accent"
                  loading={testing}
                  onPress={() => applyAndTest(apiInput)}
                />
              </View>
              {!!serverStatus && (
                <Text
                  style={[
                    styles.serverStatus,
                    {
                      color:
                        serverOk === true
                          ? COLORS.success
                          : serverOk === false
                          ? COLORS.danger
                          : COLORS.muted,
                    },
                  ]}
                >
                  {serverStatus}
                </Text>
              )}
            </View>
          )}
        </ISTCard>

        <Text style={styles.footer}>© 2026 IST — Tous droits réservés</Text>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: COLORS.bgDark,
  },
  scrollContent: {
    flexGrow: 1,
    justifyContent: "center",
    alignItems: "center",
    padding: 20,
  },
  container: {
    width: "100%",
    maxWidth: 460,
    alignItems: "stretch",
  },
  hero: {
    alignItems: "center",
    marginBottom: 22,
  },
  brandCircle: {
    width: 68,
    height: 68,
    borderRadius: 34,
    backgroundColor: COLORS.primary,
    borderWidth: 2,
    borderColor: COLORS.gold,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 12,
  },
  brandText: {
    color: COLORS.gold,
    fontSize: 22,
    fontWeight: "900",
    letterSpacing: 2,
  },
  eyebrow: {
    color: COLORS.gold,
    fontSize: 11,
    fontWeight: "700",
    letterSpacing: 1.2,
    marginBottom: 6,
    textAlign: "center",
  },
  title: {
    color: COLORS.text,
    fontSize: 24,
    fontWeight: "800",
    textAlign: "center",
  },
  subtitle: {
    color: COLORS.muted,
    fontSize: 13,
    textAlign: "center",
    marginTop: 6,
    lineHeight: 19,
  },
  card: {
    padding: 22,
  },
  cardTitle: {
    color: COLORS.text,
    fontSize: 18,
    fontWeight: "800",
    marginBottom: 16,
  },
  errorBox: {
    backgroundColor: "rgba(231, 76, 60, 0.16)",
    borderWidth: 1,
    borderColor: COLORS.danger,
    borderRadius: 8,
    padding: 10,
    marginBottom: 10,
  },
  errorText: {
    color: "#F5B7B1",
    fontSize: 12,
    fontWeight: "600",
  },
  divider: {
    height: 1,
    backgroundColor: COLORS.border,
    marginVertical: 16,
  },
  serverPanel: {
    marginTop: 12,
    padding: 12,
    borderRadius: 10,
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  presetRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  serverStatus: {
    fontSize: 12,
    fontWeight: "600",
    marginTop: 8,
  },
  footer: {
    color: COLORS.muted,
    fontSize: 11,
    textAlign: "center",
    marginTop: 18,
  },
});
