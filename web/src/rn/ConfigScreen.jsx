import React, { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import {
  apiDelete,
  apiDownloadBlob,
  apiGet,
  apiPost,
  apiPut,
  formatDateFr,
  getApiBase,
  getServerRoot,
  resetApiBase,
  setApiBase,
  testHealth,
  updateStoredUser,
} from "../api.js";
import {
  EmptyState,
  ISTButton,
  ISTCard,
  ISTCheckbox,
  ISTInput,
  ISTModal,
  ISTPicker,
  PasswordModal,
  SectionHeader,
  StatusBadge,
} from "./components.jsx";
import { COLORS, filiereForSpeciality } from "./theme.js";

const MANAGEMENT_SPECS = [
  { code: "MGE", name: "Management des Entreprises", department: "Management" },
  { code: "GFC", name: "Gestion Financière et Comptable", department: "Management" },
  { code: "MKT", name: "Marketing et Communication", department: "Management" },
  { code: "GRH", name: "Gestion des Ressources Humaines", department: "Management" },
  { code: "MPR", name: "Management de Projets", department: "Management" },
];

const USER_ROLES = ["SUPER_ADMIN", "ADMIN", "SCOLARITE", "VALIDATEUR", "LECTEUR"];

export default function ConfigScreen({
  specialities,
  templates,
  canEdit,
  isAdmin,
  isSuperAdmin,
  onMetaChanged,
  onUserNameChanged,
  showToast,
}) {
  // Profile
  const [pFirst, setPFirst] = useState("");
  const [pLast, setPLast] = useState("");
  const [pEmail, setPEmail] = useState("");
  const [pNewPass, setPNewPass] = useState("");
  const [pCurPass, setPCurPass] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);

  // Signatories
  const [dirTitle, setDirTitle] = useState("");
  const [dirName, setDirName] = useState("");
  const [minTitle, setMinTitle] = useState("");
  const [minSub, setMinSub] = useState("");
  const [minName, setMinName] = useState("");
  const [savingSig, setSavingSig] = useState(false);

  // API
  const [apiInput, setApiInput] = useState(getApiBase());
  const [apiStatus, setApiStatus] = useState(`Serveur actif : ${getServerRoot()}`);

  // Users
  const [users, setUsers] = useState([]);
  const [userModal, setUserModal] = useState(null); // null | { mode: "create" } | { mode: "edit", user }

  // Modals
  const [editingTpl, setEditingTpl] = useState(null);
  const [specModal, setSpecModal] = useState(null); // null | {} | spec
  const [backupFmt, setBackupFmt] = useState(null);
  const [historyPwdOpen, setHistoryPwdOpen] = useState(false);
  const [historyRecords, setHistoryRecords] = useState(null);

  // Supabase Cloud DB
  const [dbStatus, setDbStatus] = useState(null);
  const [supaDbUrl, setSupaDbUrl] = useState("");
  const [supaUrl, setSupaUrl] = useState("");
  const [supaAnonKey, setSupaAnonKey] = useState("");
  const [supaServiceKey, setSupaServiceKey] = useState("");
  const [supaBucket, setSupaBucket] = useState("ist-media");
  const [supaEnabled, setSupaEnabled] = useState(true);
  const [supaTestMsg, setSupaTestMsg] = useState("");
  const [supaTestOk, setSupaTestOk] = useState(null);
  const [testingSupa, setTestingSupa] = useState(false);
  const [supaAction, setSupaAction] = useState(null); // null | "save" | "migrate"
  const [supaReport, setSupaReport] = useState(null);

  async function loadDbStatus() {
    try {
      const s = await apiGet("/admin/database/status");
      setDbStatus(s);
      if (s?.supabase_config) {
        setSupaUrl(s.supabase_config.supabase_url || "");
        setSupaBucket(s.supabase_config.storage_bucket || "ist-media");
        setSupaEnabled(Boolean(s.supabase_config.enabled ?? true));
      }
    } catch {
      // ignore if endpoint unavailable on older server
    }
  }

  useEffect(() => {
    apiGet("/auth/me")
      .then((me) => {
        setPFirst(me.first_name || "");
        setPLast(me.last_name || "");
        setPEmail(me.email || "");
      })
      .catch(() => {});

    if (canEdit) {
      apiGet("/templates/signatories")
        .then((d) => {
          setDirTitle(d.director_title || "");
          setDirName(d.director_name || "");
          setMinTitle(d.minister_title || "");
          setMinSub(d.minister_subtitle || "");
          setMinName(d.minister_name || "");
        })
        .catch(() => {});
    }

    if (isAdmin) {
      apiGet("/users")
        .then((list) => setUsers(Array.isArray(list) ? list : []))
        .catch(() => {});
      loadDbStatus();
    }
  }, [canEdit, isAdmin]);

  async function saveProfile() {
    setSavingProfile(true);
    try {
      const payload = {
        first_name: pFirst.trim(),
        last_name: pLast.trim(),
        email: pEmail.trim(),
      };
      if (pNewPass.trim()) {
        payload.new_password = pNewPass.trim();
        payload.current_password = pCurPass.trim();
      }
      const u = await apiPut("/auth/me", payload);
      const fullName = `${u.first_name} ${u.last_name}`;
      updateStoredUser({ full_name: fullName });
      onUserNameChanged?.(fullName);
      setPNewPass("");
      setPCurPass("");
      showToast?.("Profil mis à jour.", "success");
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setSavingProfile(false);
    }
  }

  async function saveSignatories() {
    if (!dirName.trim() || !minName.trim()) {
      showToast?.("Les noms du Directeur Général et du Ministre sont obligatoires.", "error");
      return;
    }
    setSavingSig(true);
    try {
      const res = await apiPut("/templates/signatories", {
        director_title: dirTitle.trim() || "Le Directeur Général de l'IST",
        director_name: dirName.trim(),
        minister_title: minTitle.trim() || "Le Ministre de l'Enseignement Supérieur",
        minister_subtitle: minSub.trim(),
        minister_name: minName.trim(),
      });
      await onMetaChanged?.();
      showToast?.(res.message || "Signataires enregistrés.", "success");
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setSavingSig(false);
    }
  }

  async function handleTestApi(target) {
    const saved = target === "RESET" ? resetApiBase() : setApiBase(target);
    setApiInput(saved);
    setApiStatus("Test en cours…");
    try {
      const h = await testHealth();
      setApiStatus(`✅ Connecté (${h.public_url || saved})`);
      showToast?.("Connexion API réussie.", "success");
    } catch (err) {
      setApiStatus(`❌ Hors ligne : ${err.message}`);
      showToast?.(err.message, "error");
    }
  }

  async function addManagementSpecs() {
    let added = 0;
    for (const sp of MANAGEMENT_SPECS) {
      try {
        await apiPost("/specialities", sp);
        added += 1;
      } catch {
        // already exists
      }
    }
    await onMetaChanged?.();
    showToast?.(
      added > 0
        ? `${added} spécialité(s) Management ajoutée(s).`
        : "Les spécialités Management existent déjà.",
      "success",
    );
  }

  async function deleteSpec(sp) {
    try {
      const res = await apiDelete(`/specialities/${sp.id}`);
      await onMetaChanged?.();
      showToast?.(res.message || "Filière supprimée.", "success");
    } catch (err) {
      showToast?.(err.message, "error");
    }
  }

  async function runBackup(password) {
    const fmt = backupFmt;
    if (!fmt) return;
    const ext = fmt === "excel" ? "xlsx" : fmt;
    try {
      await apiDownloadBlob(
        `/backups/${fmt}`,
        { method: "POST", body: { password } },
        `IST_Diplomes_sauvegarde.${ext}`,
      );
      setBackupFmt(null);
      showToast?.(`Sauvegarde ${fmt.toUpperCase()} téléchargée.`, "success");
    } catch (err) {
      showToast?.(err.message, "error");
    }
  }

  async function loadHistory(password) {
    try {
      const records = await apiPost("/diplomas/history", { password });
      setHistoryPwdOpen(false);
      setHistoryRecords(Array.isArray(records) ? records : []);
    } catch (err) {
      showToast?.(err.message, "error");
    }
  }

  async function refreshUsers() {
    try {
      const list = await apiGet("/users");
      setUsers(Array.isArray(list) ? list : []);
    } catch {
      // ignore
    }
  }

  async function handleTestSupabase() {
    if (!supaDbUrl.trim()) {
      showToast?.("Veuillez saisir l'URL PostgreSQL Supabase (SUPABASE_DB_URL).", "error");
      return;
    }
    setTestingSupa(true);
    setSupaTestMsg("Test de connexion à Supabase…");
    setSupaTestOk(null);
    try {
      const res = await apiPost("/admin/database/test", { db_url: supaDbUrl.trim() });
      setSupaTestOk(true);
      setSupaTestMsg(
        `✅ Connexion réussie (${res.backend.toUpperCase()} • ${res.version} • ${res.latency_ms} ms • ${res.existing_tables.length} table(s))`,
      );
      showToast?.("Connexion Supabase validée !", "success");
    } catch (err) {
      setSupaTestOk(false);
      setSupaTestMsg(`❌ ${err.message}`);
      showToast?.(err.message, "error");
    } finally {
      setTestingSupa(false);
    }
  }

  async function handleSupaPasswordConfirm(password) {
    const mode = supaAction;
    if (!mode) return;
    const payload = {
      db_url: supaDbUrl.trim(),
      supabase_url: supaUrl.trim() || undefined,
      anon_key: supaAnonKey.trim() || undefined,
      service_role_key: supaServiceKey.trim() || undefined,
      storage_bucket: supaBucket.trim() || "ist-media",
      enabled: supaEnabled,
      password,
    };
    try {
      if (mode === "save") {
        const res = await apiPut("/admin/database/config", payload);
        setSupaAction(null);
        setSupaAnonKey("");
        setSupaServiceKey("");
        await loadDbStatus();
        showToast?.(res.message || "Configuration Supabase enregistrée.", "success");
      } else if (mode === "migrate") {
        const res = await apiPost("/admin/database/migrate-to-supabase", payload);
        setSupaAction(null);
        setSupaReport(res);
        showToast?.(res.message || "Migration Supabase terminée !", "success");
      }
    } catch (err) {
      showToast?.(err.message, "error");
    }
  }

  return (
    <View style={{ gap: 16 }}>
      <SectionHeader
        title="⚙️ Configuration du Système"
        subtitle="Profil, signataires officiels, modèles de diplômes, filières, utilisateurs et sauvegardes."
      />

      {/* Profile */}
      <ISTCard>
        <Text style={styles.cardTitle}>👤 Mon Profil &amp; Identifiants</Text>
        <View style={styles.grid}>
          <ISTInput label="Prénom" value={pFirst} onChangeText={setPFirst} style={styles.half} />
          <ISTInput label="Nom" value={pLast} onChangeText={setPLast} style={styles.half} />
          <ISTInput label="Email de connexion" value={pEmail} onChangeText={setPEmail} keyboardType="email-address" style={styles.half} />
          <ISTInput label="Nouveau mot de passe (optionnel)" value={pNewPass} onChangeText={setPNewPass} secureTextEntry style={styles.half} />
          <ISTInput label="Mot de passe actuel (si changement)" value={pCurPass} onChangeText={setPCurPass} secureTextEntry style={styles.half} />
        </View>
        <View style={styles.btnRow}>
          <ISTButton title="💾 Enregistrer le profil" variant="success" size="sm" loading={savingProfile} onPress={saveProfile} />
        </View>
      </ISTCard>

      {/* Signatories */}
      {canEdit && (
        <ISTCard>
          <Text style={styles.cardTitle}>🖋️ Signataires Officiels (Directeur Général &amp; Ministre)</Text>
          <View style={styles.grid}>
            <ISTInput label="Titre du Directeur Général" value={dirTitle} onChangeText={setDirTitle} style={styles.half} />
            <ISTInput label="Nom du Directeur Général" value={dirName} onChangeText={setDirName} style={styles.half} />
            <ISTInput label="Titre du Ministre" value={minTitle} onChangeText={setMinTitle} style={styles.half} />
            <ISTInput label="Complément du titre" value={minSub} onChangeText={setMinSub} style={styles.half} />
            <ISTInput label="Nom du Ministre" value={minName} onChangeText={setMinName} style={styles.half} />
          </View>
          <View style={styles.btnRow}>
            <ISTButton title="💾 Appliquer sur tous les modèles" variant="success" size="sm" loading={savingSig} onPress={saveSignatories} />
          </View>
        </ISTCard>
      )}

      {/* API Connection */}
      <ISTCard>
        <Text style={styles.cardTitle}>🌐 Connexion Serveur API</Text>
        <View style={styles.grid}>
          <ISTInput label="URL Backend" value={apiInput} onChangeText={setApiInput} style={{ flexGrow: 2, flexBasis: 260, marginBottom: 6 }} />
        </View>
        <View style={[styles.btnRow, { justifyContent: "flex-start" }]}>
          <ISTButton title="Appliquer & Tester" variant="accent" size="sm" onPress={() => handleTestApi(apiInput)} />
          <ISTButton title="ist-ga.com" variant="primary" size="sm" onPress={() => handleTestApi("https://ist-ga.com/api/v1")} />
          <ISTButton title="Local :8000" variant="subtle" size="sm" onPress={() => handleTestApi("http://127.0.0.1:8000/api/v1")} />
          <ISTButton title="Par défaut" variant="ghost" size="sm" onPress={() => handleTestApi("RESET")} />
        </View>
        <Text style={styles.statusText}>{apiStatus}</Text>
      </ISTCard>

      {/* Templates */}
      <ISTCard>
        <Text style={styles.cardTitle}>📜 Contenu des Diplômes (Modèles)</Text>
        {templates.length === 0 ? (
          <EmptyState text="Aucun modèle disponible." />
        ) : (
          templates.map((tpl) => (
            <View key={tpl.id} style={styles.listRow}>
              <View style={{ flex: 1 }}>
                <Text style={styles.itemTitle}>{tpl.name}</Text>
                <Text style={styles.itemSub}>{tpl.level}</Text>
              </View>
              {canEdit && (
                <ISTButton title="✏️ Modifier" size="xs" variant="accent" onPress={() => setEditingTpl(tpl)} />
              )}
            </View>
          ))
        )}
      </ISTCard>

      {/* Specialities */}
      <ISTCard>
        <View style={styles.headRow}>
          <Text style={[styles.cardTitle, { marginBottom: 0 }]}>📚 Filières et Spécialités</Text>
          {isAdmin && (
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
              <ISTButton title="🏢 Ajouter Management" size="xs" variant="accent" onPress={addManagementSpecs} />
              <ISTButton title="➕ Ajouter" size="xs" variant="success" onPress={() => setSpecModal({})} />
            </View>
          )}
        </View>
        {specialities.map((sp) => (
          <View key={sp.id} style={styles.listRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.itemTitle}>[{sp.code}] {sp.name}</Text>
              <Text style={styles.itemSub}>Filière : {filiereForSpeciality(sp)}</Text>
            </View>
            {isAdmin && (
              <View style={{ flexDirection: "row", gap: 6 }}>
                <ISTButton title="✏️" size="xs" variant="accent" onPress={() => setSpecModal(sp)} />
                <ISTButton title="🗑️" size="xs" variant="danger" onPress={() => deleteSpec(sp)} />
              </View>
            )}
          </View>
        ))}
      </ISTCard>

      {/* Users */}
      {isAdmin && (
        <ISTCard>
          <View style={styles.headRow}>
            <Text style={[styles.cardTitle, { marginBottom: 0 }]}>👥 Utilisateurs</Text>
            {isSuperAdmin && (
              <ISTButton
                title="➕ Nouvel utilisateur"
                size="xs"
                variant="success"
                onPress={() => setUserModal({ mode: "create" })}
              />
            )}
          </View>
          {users.length === 0 ? (
            <EmptyState text="Aucun utilisateur." />
          ) : (
            users.map((u) => (
              <View key={u.id} style={styles.listRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.itemTitle}>{u.first_name} {u.last_name}</Text>
                  <Text style={styles.itemSub}>{u.email}</Text>
                </View>
                <Text style={styles.roleTag}>{u.role}</Text>
                {isSuperAdmin && (
                  <ISTButton
                    title="✏️"
                    size="xs"
                    variant="accent"
                    onPress={() => setUserModal({ mode: "edit", user: u })}
                  />
                )}
              </View>
            ))
          )}
        </ISTCard>
      )}

      {/* Backups & History */}
      {isAdmin && (
        <ISTCard>
          <Text style={styles.cardTitle}>💾 Sauvegardes &amp; Historique</Text>
          <View style={[styles.btnRow, { justifyContent: "flex-start" }]}>
            <ISTButton title="📊 Sauvegarde Excel" variant="accent" size="sm" onPress={() => setBackupFmt("excel")} />
            <ISTButton title="{ } Sauvegarde JSON" variant="accent" size="sm" onPress={() => setBackupFmt("json")} />
            <ISTButton title="🗄️ Base SQLite" variant="accent" size="sm" onPress={() => setBackupFmt("db")} />
            <ISTButton title="🕘 Historique" variant="gold" size="sm" onPress={() => setHistoryPwdOpen(true)} />
          </View>
        </ISTCard>
      )}

      {/* Supabase Cloud Database */}
      {isAdmin && (
        <ISTCard>
          <View style={styles.headRow}>
            <Text style={[styles.cardTitle, { marginBottom: 0 }]}>
              ☁️ Base de données Cloud (Supabase)
            </Text>
            {dbStatus?.backend && (
              <View
                style={[
                  styles.dbBadge,
                  {
                    backgroundColor:
                      dbStatus.backend === "supabase"
                        ? "rgba(39, 174, 96, 0.2)"
                        : dbStatus.backend === "postgresql"
                        ? "rgba(46, 134, 171, 0.2)"
                        : "rgba(200, 169, 81, 0.2)",
                  },
                ]}
              >
                <Text
                  style={[
                    styles.dbBadgeText,
                    {
                      color:
                        dbStatus.backend === "supabase"
                          ? "#58D68D"
                          : dbStatus.backend === "postgresql"
                          ? "#6CC6EA"
                          : COLORS.gold,
                    },
                  ]}
                >
                  {String(dbStatus.backend).toUpperCase()}
                </Text>
              </View>
            )}
          </View>

          {dbStatus && (
            <View style={styles.dbInfoBox}>
              <Text style={styles.itemSub}>
                Base active : {dbStatus.active_url_masked}
              </Text>
              <Text style={styles.itemSub}>
                Données actuelles : {dbStatus.counts?.students ?? 0} étudiant(s) •{" "}
                {dbStatus.counts?.diplomas ?? 0} diplôme(s) •{" "}
                {dbStatus.counts?.specialities ?? 0} spécialité(s) •{" "}
                {dbStatus.counts?.users ?? 0} utilisateur(s)
              </Text>
              {dbStatus.supabase_config?.has_db_url && (
                <Text style={[styles.itemSub, { color: COLORS.gold }]}>
                  Config Supabase enregistrée : {dbStatus.supabase_config.db_url_masked}
                </Text>
              )}
              {dbStatus.env_override && (
                <Text style={[styles.itemSub, { color: "#F7BE59" }]}>
                  ℹ Une variable d'environnement hébergeur (SUPABASE_DB_URL / DATABASE_URL) est active et prioritaire.
                </Text>
              )}
            </View>
          )}

          <ISTInput
            label="URL PostgreSQL Supabase (SUPABASE_DB_URL)"
            value={supaDbUrl}
            onChangeText={setSupaDbUrl}
            placeholder="postgresql://postgres.[ref]:[mot_de_passe]@aws-0-eu-west-3.pooler.supabase.com:6543/postgres"
            helper="Récupérable dans Supabase → Project Settings → Database → Connection string (Transaction Pooler URI)."
          />

          <View style={styles.grid}>
            <ISTInput
              label="URL du projet Supabase (optionnel)"
              value={supaUrl}
              onChangeText={setSupaUrl}
              placeholder="https://xxxxxxxxxxxx.supabase.co"
              style={styles.half}
            />
            <ISTInput
              label="Bucket Storage (optionnel)"
              value={supaBucket}
              onChangeText={setSupaBucket}
              placeholder="ist-media"
              style={styles.half}
            />
            <ISTInput
              label={
                dbStatus?.supabase_config?.has_anon_key
                  ? "Clé Anon (déjà enregistrée — laisser vide pour conserver)"
                  : "Clé publique Anon (SUPABASE_ANON_KEY, optionnel)"
              }
              value={supaAnonKey}
              onChangeText={setSupaAnonKey}
              placeholder="eyJhbGci..."
              secureTextEntry
              style={styles.half}
            />
            <ISTInput
              label={
                dbStatus?.supabase_config?.has_service_role_key
                  ? "Clé Service Role (déjà enregistrée — laisser vide pour conserver)"
                  : "Clé Service Role (SUPABASE_SERVICE_ROLE_KEY, optionnel)"
              }
              value={supaServiceKey}
              onChangeText={setSupaServiceKey}
              placeholder="eyJhbGci..."
              secureTextEntry
              style={styles.half}
            />
          </View>

          <ISTCheckbox
            label="Activer Supabase au prochain redémarrage du serveur"
            checked={supaEnabled}
            onChange={setSupaEnabled}
            style={{ marginBottom: 12 }}
          />

          <View style={[styles.btnRow, { justifyContent: "flex-start" }]}>
            <ISTButton
              title="🔌 Tester la connexion"
              variant="accent"
              size="sm"
              loading={testingSupa}
              onPress={handleTestSupabase}
            />
            <ISTButton
              title="💾 Enregistrer les paramètres"
              variant="success"
              size="sm"
              onPress={() => {
                if (!supaDbUrl.trim() && !dbStatus?.supabase_config?.has_db_url) {
                  showToast?.("Veuillez saisir l'URL PostgreSQL Supabase.", "error");
                  return;
                }
                setSupaAction("save");
              }}
            />
            <ISTButton
              title="🚀 Migrer les données vers Supabase"
              variant="gold"
              size="sm"
              onPress={() => {
                if (!supaDbUrl.trim() && !dbStatus?.supabase_config?.has_db_url) {
                  showToast?.("Veuillez saisir l'URL PostgreSQL Supabase.", "error");
                  return;
                }
                setSupaAction("migrate");
              }}
            />
          </View>

          {!!supaTestMsg && (
            <Text
              style={[
                styles.statusText,
                {
                  color:
                    supaTestOk === true
                      ? "#58D68D"
                      : supaTestOk === false
                      ? "#F1948A"
                      : COLORS.muted,
                  fontWeight: "600",
                },
              ]}
            >
              {supaTestMsg}
            </Text>
          )}

          {supaReport && (
            <View style={styles.supaReportBox}>
              <Text style={styles.supaReportTitle}>
                ✔ {supaReport.message}
              </Text>
              {Object.entries(supaReport.migrated_counts || {}).map(([tbl, cnt]) => (
                <Text key={tbl} style={styles.itemSub}>
                  • {tbl} : {cnt} enregistrement(s)
                </Text>
              ))}
            </View>
          )}
        </ISTCard>
      )}

      {editingTpl && (
        <TemplateModal
          tpl={editingTpl}
          onClose={() => setEditingTpl(null)}
          onSaved={async () => {
            setEditingTpl(null);
            await onMetaChanged?.();
          }}
          showToast={showToast}
        />
      )}

      {specModal && (
        <SpecModal
          spec={specModal.id ? specModal : null}
          onClose={() => setSpecModal(null)}
          onSaved={async () => {
            setSpecModal(null);
            await onMetaChanged?.();
          }}
          showToast={showToast}
        />
      )}

      {userModal && (
        <UserModal
          mode={userModal.mode}
          user={userModal.user || null}
          onClose={() => setUserModal(null)}
          onSaved={async () => {
            setUserModal(null);
            await refreshUsers();
          }}
          showToast={showToast}
        />
      )}

      <PasswordModal
        visible={Boolean(backupFmt)}
        title="🔒 Sauvegarde sécurisée"
        prompt={`Entrez votre mot de passe administrateur pour télécharger la sauvegarde (${(backupFmt || "").toUpperCase()}).`}
        confirmLabel="Télécharger"
        confirmVariant="success"
        onCancel={() => setBackupFmt(null)}
        onConfirm={runBackup}
      />

      <PasswordModal
        visible={historyPwdOpen}
        title="🔒 Historique des créations"
        prompt="Entrez votre mot de passe administrateur pour consulter l'historique."
        confirmLabel="Consulter"
        confirmVariant="gold"
        onCancel={() => setHistoryPwdOpen(false)}
        onConfirm={loadHistory}
      />

      <PasswordModal
        visible={Boolean(supaAction)}
        title={
          supaAction === "migrate"
            ? "🚀 Confirmer la migration vers Supabase"
            : "☁️ Enregistrer la configuration Supabase"
        }
        prompt={
          supaAction === "migrate"
            ? "Entrez votre mot de passe administrateur pour copier toutes les tables locales (étudiants, diplômes, modèles, filières, utilisateurs) vers Supabase sans supprimer la base locale."
            : "Entrez votre mot de passe administrateur pour enregistrer les paramètres Supabase."
        }
        confirmLabel={supaAction === "migrate" ? "Lancer la migration" : "Enregistrer"}
        confirmVariant={supaAction === "migrate" ? "gold" : "success"}
        onCancel={() => setSupaAction(null)}
        onConfirm={handleSupaPasswordConfirm}
      />

      <ISTModal
        visible={Array.isArray(historyRecords)}
        title="🕘 Historique des créations de diplômes"
        onClose={() => setHistoryRecords(null)}
        maxWidth={860}
      >
        {!historyRecords || historyRecords.length === 0 ? (
          <EmptyState text="Aucun diplôme dans l'historique." />
        ) : (
          <ScrollView style={{ maxHeight: 420 }}>
            {historyRecords.map((rec) => (
              <View key={rec.id} style={styles.listRow}>
                <View style={{ flex: 1 }}>
                  <Text style={[styles.itemTitle, { color: COLORS.gold }]}>
                    {rec.serial_number} — {rec.student_name}
                  </Text>
                  <Text style={styles.itemSub}>
                    {rec.template_name} • {rec.speciality_name} • {formatDateFr(rec.created_at)}
                  </Text>
                </View>
                <StatusBadge status={rec.status} />
              </View>
            ))}
          </ScrollView>
        )}
      </ISTModal>
    </View>
  );
}

function TemplateModal({ tpl, onClose, onSaved, showToast }) {
  const initialCfg = (() => {
    try {
      const c = JSON.parse(tpl.layout_config || "{}");
      return typeof c === "object" && c ? c : {};
    } catch {
      return {};
    }
  })();

  const [name, setName] = useState(tpl.name || "");
  const [fullTitle, setFullTitle] = useState(tpl.full_title || "");
  const [title, setTitle] = useState(initialCfg.title || "");
  const [juryText, setJuryText] = useState(initialCfg.jury_text || "");
  const [legalText, setLegalText] = useState(initialCfg.legal_text || "");
  const [bodyText, setBodyText] = useState(initialCfg.body_text || "");
  const [issuePlace, setIssuePlace] = useState(initialCfg.issue_place || "Libreville");
  const [qrLabel, setQrLabel] = useState(initialCfg.qr_label || "Scannez pour vérifier");
  const [footerText, setFooterText] = useState(initialCfg.footer_text || "");
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      await apiPut(`/templates/${tpl.id}`, {
        name: name.trim(),
        full_title: fullTitle.trim(),
        layout_config: {
          ...initialCfg,
          title: title.trim(),
          jury_text: juryText.trim(),
          legal_text: legalText.trim(),
          body_text: bodyText.trim(),
          issue_place: issuePlace.trim(),
          qr_label: qrLabel.trim(),
          footer_text: footerText.trim(),
        },
      });
      showToast?.("Modèle mis à jour.", "success");
      onSaved();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <ISTModal
      visible
      title={`📜 Modifier le modèle — ${tpl.name}`}
      onClose={onClose}
      maxWidth={720}
      footer={
        <View style={styles.btnRow}>
          <ISTButton title="Annuler" variant="ghost" onPress={onClose} />
          <ISTButton title="💾 Enregistrer" variant="success" loading={saving} onPress={save} />
        </View>
      }
    >
      <ISTInput label="Nom du modèle" value={name} onChangeText={setName} />
      <ISTInput label="Intitulé officiel" value={fullTitle} onChangeText={setFullTitle} />
      <ISTInput label="Titre affiché sur le diplôme" value={title} onChangeText={setTitle} />
      <ISTInput label="Texte du jury" value={juryText} onChangeText={setJuryText} multiline numberOfLines={2} />
      <ISTInput label="Lois / textes réglementaires (1 par ligne)" value={legalText} onChangeText={setLegalText} multiline numberOfLines={5} />
      <ISTInput label="Texte de délivrance" value={bodyText} onChangeText={setBodyText} multiline numberOfLines={2} />
      <View style={styles.grid}>
        <ISTInput label="Lieu de délivrance" value={issuePlace} onChangeText={setIssuePlace} style={styles.half} />
        <ISTInput label="Texte sous le QR code" value={qrLabel} onChangeText={setQrLabel} style={styles.half} />
      </View>
      <ISTInput label="Texte de pied de page" value={footerText} onChangeText={setFooterText} multiline numberOfLines={2} />
    </ISTModal>
  );
}

function SpecModal({ spec, onClose, onSaved, showToast }) {
  const [code, setCode] = useState(spec?.code || "");
  const [name, setName] = useState(spec?.name || "");
  const [department, setDepartment] = useState(spec?.department || "Sciences et Technologies");
  const [saving, setSaving] = useState(false);

  async function save() {
    if (!code.trim() || !name.trim()) {
      showToast?.("Code et nom obligatoires.", "error");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        code: code.trim().toUpperCase(),
        name: name.trim(),
        department: department.trim() || undefined,
      };
      if (spec?.id) {
        await apiPut(`/specialities/${spec.id}`, payload);
        showToast?.("Spécialité modifiée.", "success");
      } else {
        await apiPost("/specialities", payload);
        showToast?.("Spécialité ajoutée.", "success");
      }
      onSaved();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <ISTModal
      visible
      title={spec ? "✏️ Modifier la spécialité" : "➕ Nouvelle spécialité"}
      onClose={onClose}
      maxWidth={480}
      footer={
        <View style={styles.btnRow}>
          <ISTButton title="Annuler" variant="ghost" onPress={onClose} />
          <ISTButton title="💾 Enregistrer" variant="success" loading={saving} onPress={save} />
        </View>
      }
    >
      <ISTInput label="Code *" value={code} onChangeText={setCode} autoCapitalize="characters" placeholder="INFO" />
      <ISTInput label="Nom *" value={name} onChangeText={setName} placeholder="Génie Informatique" />
      <ISTInput label="Département / Filière" value={department} onChangeText={setDepartment} />
    </ISTModal>
  );
}

function UserModal({ mode, user, onClose, onSaved, showToast }) {
  const [firstName, setFirstName] = useState(user?.first_name || "");
  const [lastName, setLastName] = useState(user?.last_name || "");
  const [email, setEmail] = useState(user?.email || "");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState(user?.role || "SCOLARITE");
  const [saving, setSaving] = useState(false);

  async function save() {
    if (!firstName.trim() || !lastName.trim() || !email.trim()) {
      showToast?.("Tous les champs obligatoires doivent être renseignés.", "error");
      return;
    }
    if (mode === "create" && !password.trim()) {
      showToast?.("Le mot de passe est obligatoire.", "error");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        email: email.trim(),
        role,
      };
      if (password.trim()) payload.password = password.trim();
      if (mode === "edit" && user?.id) {
        await apiPut(`/users/${user.id}`, payload);
        showToast?.("Utilisateur modifié.", "success");
      } else {
        await apiPost("/users", payload);
        showToast?.("Utilisateur créé.", "success");
      }
      onSaved();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <ISTModal
      visible
      title={mode === "edit" ? "✏️ Modifier l'utilisateur" : "➕ Nouvel utilisateur"}
      onClose={onClose}
      maxWidth={480}
      footer={
        <View style={styles.btnRow}>
          <ISTButton title="Annuler" variant="ghost" onPress={onClose} />
          <ISTButton title="💾 Enregistrer" variant="success" loading={saving} onPress={save} />
        </View>
      }
    >
      <ISTInput label="Prénom *" value={firstName} onChangeText={setFirstName} />
      <ISTInput label="Nom *" value={lastName} onChangeText={setLastName} />
      <ISTInput label="Email *" value={email} onChangeText={setEmail} keyboardType="email-address" />
      <ISTInput
        label={mode === "edit" ? "Nouveau mot de passe (optionnel)" : "Mot de passe *"}
        value={password}
        onChangeText={setPassword}
        secureTextEntry
      />
      <ISTPicker label="Rôle" value={role} options={USER_ROLES} onSelect={setRole} />
    </ISTModal>
  );
}

const styles = StyleSheet.create({
  cardTitle: {
    color: COLORS.text,
    fontSize: 15,
    fontWeight: "800",
    marginBottom: 12,
  },
  headRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 10,
    marginBottom: 10,
  },
  grid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  half: {
    flexGrow: 1,
    flexBasis: 240,
  },
  btnRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    flexWrap: "wrap",
    gap: 8,
    marginTop: 6,
  },
  statusText: {
    color: COLORS.muted,
    fontSize: 12,
    marginTop: 8,
  },
  listRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
    paddingVertical: 9,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  itemTitle: {
    color: COLORS.text,
    fontSize: 13,
    fontWeight: "700",
  },
  itemSub: {
    color: COLORS.muted,
    fontSize: 11,
    marginTop: 2,
  },
  roleTag: {
    color: COLORS.gold,
    fontSize: 11,
    fontWeight: "800",
  },
  dbBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: COLORS.borderLight,
  },
  dbBadgeText: {
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.5,
  },
  dbInfoBox: {
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 8,
    padding: 10,
    marginBottom: 12,
    gap: 3,
  },
  supaReportBox: {
    marginTop: 12,
    backgroundColor: "rgba(39, 174, 96, 0.14)",
    borderWidth: 1,
    borderColor: COLORS.success,
    borderRadius: 8,
    padding: 10,
    gap: 2,
  },
  supaReportTitle: {
    color: "#58D68D",
    fontSize: 12,
    fontWeight: "800",
    marginBottom: 4,
  },
});
