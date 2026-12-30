import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import {
  apiDelete,
  apiGet,
  apiPost,
  apiPut,
  apiUpload,
  formatDateFr,
  pickFiles,
} from "../api.js";
import {
  EmptyState,
  ISTButton,
  ISTCard,
  ISTInput,
  ISTModal,
  ISTPicker,
  PasswordModal,
  SectionHeader,
} from "./components.jsx";
import { COLORS } from "./theme.js";

const PAGE_SIZE = 50;

export default function StudentsScreen({
  specialities,
  canEdit,
  isAdmin,
  openNewSignal,
  onCreateDiploma,
  showToast,
}) {
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [specFilter, setSpecFilter] = useState("ALL");
  const [page, setPage] = useState(0);

  const [formOpen, setFormOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState(null);
  const [deletingStudent, setDeletingStudent] = useState(null);

  const specName = useCallback(
    (id) => specialities.find((s) => s.id === id)?.name || "—",
    [specialities],
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiGet("/students", { limit: 2000 });
      setStudents(Array.isArray(data) ? data : []);
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (openNewSignal > 0 && canEdit) {
      setEditingStudent(null);
      setFormOpen(true);
    }
  }, [openNewSignal, canEdit]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return students.filter((s) => {
      if (specFilter !== "ALL" && s.speciality_id !== specFilter) return false;
      if (!q) return true;
      return (
        String(s.last_name || "").toLowerCase().includes(q) ||
        String(s.first_name || "").toLowerCase().includes(q) ||
        String(s.matricule || "").toLowerCase().includes(q)
      );
    });
  }, [students, query, specFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const pageItems = filtered.slice(safePage * PAGE_SIZE, (safePage + 1) * PAGE_SIZE);

  const specOptions = useMemo(
    () => [
      { value: "ALL", label: "Toutes les spécialités" },
      ...specialities.map((s) => ({ value: s.id, label: s.name })),
    ],
    [specialities],
  );

  async function confirmDelete(password) {
    if (!deletingStudent) return;
    try {
      await apiDelete(`/students/${deletingStudent.id}`, { password });
      showToast?.("Étudiant et diplômes associés supprimés.", "success");
      setDeletingStudent(null);
      load();
    } catch (err) {
      showToast?.(err.message, "error");
    }
  }

  return (
    <View>
      <SectionHeader
        title="👨‍🎓 Gestion des Étudiants"
        subtitle={`${filtered.length} étudiant(s) affiché(s) sur ${students.length}`}
        right={
          <>
            <ISTButton title="↻ Actualiser" variant="accent" size="sm" onPress={load} loading={loading} />
            {canEdit && (
              <ISTButton
                title="➕ Nouvel étudiant"
                variant="success"
                size="sm"
                onPress={() => {
                  setEditingStudent(null);
                  setFormOpen(true);
                }}
              />
            )}
          </>
        }
      />

      <ISTCard style={{ marginBottom: 14 }}>
        <View style={styles.filterRow}>
          <ISTInput
            label="Rechercher"
            value={query}
            onChangeText={(v) => {
              setQuery(v);
              setPage(0);
            }}
            placeholder="Nom, prénom ou matricule…"
            style={{ flexGrow: 2, flexBasis: 240, marginBottom: 0 }}
          />
          <ISTPicker
            label="Spécialité"
            value={specFilter}
            options={specOptions}
            searchable
            onSelect={(v) => {
              setSpecFilter(v);
              setPage(0);
            }}
            style={{ flexGrow: 1, flexBasis: 220, marginBottom: 0 }}
          />
        </View>
      </ISTCard>

      <ISTCard style={{ padding: 0, overflow: "hidden" }}>
        {loading ? (
          <View style={{ padding: 40, alignItems: "center" }}>
            <ActivityIndicator size="large" color={COLORS.gold} />
          </View>
        ) : pageItems.length === 0 ? (
          <EmptyState text="Aucun étudiant trouvé." />
        ) : (
          pageItems.map((s, idx) => (
            <View
              key={s.id}
              style={[
                styles.row,
                { backgroundColor: idx % 2 === 0 ? COLORS.bgCard : COLORS.bgMid },
              ]}
            >
              <View style={{ flex: 1, minWidth: 210 }}>
                <View style={{ flexDirection: "row", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                  <Text style={styles.matricule}>{s.matricule}</Text>
                  <Text style={styles.name}>
                    {(s.last_name || "").toUpperCase()} {s.first_name}
                  </Text>
                </View>
                <Text style={styles.meta}>
                  {s.gender || "—"} • Né(e) le {formatDateFr(s.birth_date)} à {s.birth_place || "—"} • {specName(s.speciality_id)}
                </Text>
              </View>

              <View style={styles.actions}>
                {canEdit && (
                  <>
                    <ISTButton
                      title="✏️ Modifier"
                      size="xs"
                      variant="accent"
                      onPress={() => {
                        setEditingStudent(s);
                        setFormOpen(true);
                      }}
                    />
                    <ISTButton
                      title="🎓 Diplôme"
                      size="xs"
                      variant="gold"
                      onPress={() => onCreateDiploma?.(s)}
                    />
                  </>
                )}
                {isAdmin && (
                  <ISTButton
                    title="🗑️"
                    size="xs"
                    variant="danger"
                    onPress={() => setDeletingStudent(s)}
                  />
                )}
              </View>
            </View>
          ))
        )}
      </ISTCard>

      {totalPages > 1 && (
        <View style={styles.pager}>
          <ISTButton
            title="◀ Précédent"
            size="sm"
            variant="subtle"
            disabled={safePage === 0}
            onPress={() => setPage((p) => Math.max(0, p - 1))}
          />
          <Text style={styles.pagerText}>
            Page {safePage + 1} / {totalPages}
          </Text>
          <ISTButton
            title="Suivant ▶"
            size="sm"
            variant="subtle"
            disabled={safePage >= totalPages - 1}
            onPress={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
          />
        </View>
      )}

      {formOpen && (
        <StudentFormModal
          visible={formOpen}
          student={editingStudent}
          specialities={specialities}
          onClose={() => setFormOpen(false)}
          onSaved={() => {
            setFormOpen(false);
            load();
          }}
          showToast={showToast}
        />
      )}

      <PasswordModal
        visible={Boolean(deletingStudent)}
        title="🔒 Suppression d'étudiant"
        prompt={
          deletingStudent
            ? `Supprimer ${(deletingStudent.last_name || "").toUpperCase()} ${deletingStudent.first_name} et tous ses diplômes ?`
            : ""
        }
        confirmLabel="Supprimer"
        onCancel={() => setDeletingStudent(null)}
        onConfirm={confirmDelete}
      />
    </View>
  );
}

function StudentFormModal({ visible, student, specialities, onClose, onSaved, showToast }) {
  const [lastName, setLastName] = useState(student?.last_name || "");
  const [firstName, setFirstName] = useState(student?.first_name || "");
  const [matricule, setMatricule] = useState(student?.matricule || "");
  const [gender, setGender] = useState(student?.gender || "Masculin");
  const [birthDate, setBirthDate] = useState(student?.birth_date ? String(student.birth_date).slice(0, 10) : "");
  const [birthPlace, setBirthPlace] = useState(student?.birth_place || "");
  const [nationality, setNationality] = useState(student?.nationality || "Gabonaise");
  const [specId, setSpecId] = useState(student?.speciality_id || specialities[0]?.id || "");
  const [cin, setCin] = useState(student?.cin_number || "");
  const [email, setEmail] = useState(student?.email || "");
  const [phone, setPhone] = useState(student?.phone || "");

  const [photoFile, setPhotoFile] = useState(null);
  const [physSigFile, setPhysSigFile] = useState(null);
  const [bioSigFile, setBioSigFile] = useState(null);
  const [saving, setSaving] = useState(false);

  const specOptions = specialities.map((s) => ({ value: s.id, label: `[${s.code}] ${s.name}` }));

  async function handleSave() {
    if (!lastName.trim() || !firstName.trim() || !birthDate.trim() || !birthPlace.trim() || !specId) {
      showToast?.("Veuillez remplir les champs obligatoires (*).", "error");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        last_name: lastName.trim().toUpperCase(),
        first_name: firstName.trim(),
        matricule: matricule.trim() || undefined,
        gender,
        birth_date: birthDate.trim(),
        birth_place: birthPlace.trim(),
        nationality: nationality.trim() || "Gabonaise",
        speciality_id: specId,
        cin_number: cin.trim() || undefined,
        email: email.trim() || undefined,
        phone: phone.trim() || undefined,
      };
      const saved = student
        ? await apiPut(`/students/${student.id}`, payload)
        : await apiPost("/students", payload);

      if (photoFile) {
        await apiUpload(`/students/${saved.id}/photo`, photoFile);
      }
      if (physSigFile) {
        await apiUpload(`/students/${saved.id}/signature`, physSigFile);
      }
      if (bioSigFile) {
        await apiUpload(`/students/${saved.id}/biometric-signature`, bioSigFile);
      }

      showToast?.(
        student ? "Étudiant mis à jour." : "Étudiant créé avec succès.",
        "success",
      );
      onSaved();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <ISTModal
      visible={visible}
      title={student ? `✏️ Modifier — ${student.last_name} ${student.first_name}` : "➕ Nouvel étudiant"}
      onClose={onClose}
      maxWidth={680}
      footer={
        <View style={styles.footerRow}>
          <ISTButton title="Annuler" variant="ghost" onPress={onClose} disabled={saving} />
          <ISTButton
            title={saving ? "Enregistrement…" : "💾 Enregistrer"}
            variant="success"
            loading={saving}
            onPress={handleSave}
          />
        </View>
      }
    >
      <View style={styles.grid}>
        <ISTInput label="Nom *" value={lastName} onChangeText={setLastName} autoCapitalize="characters" style={styles.half} />
        <ISTInput label="Prénom(s) *" value={firstName} onChangeText={setFirstName} style={styles.half} />
        <ISTInput label="Matricule (auto si vide)" value={matricule} onChangeText={setMatricule} autoCapitalize="characters" style={styles.half} />
        <ISTPicker
          label="Sexe"
          value={gender}
          options={["Masculin", "Féminin"]}
          onSelect={setGender}
          style={styles.half}
        />
        <ISTInput label="Date de naissance * (AAAA-MM-JJ ou JJ/MM/AAAA)" value={birthDate} onChangeText={setBirthDate} placeholder="2001-05-15" style={styles.half} />
        <ISTInput label="Lieu de naissance *" value={birthPlace} onChangeText={setBirthPlace} placeholder="Libreville" style={styles.half} />
        <ISTInput label="Nationalité" value={nationality} onChangeText={setNationality} style={styles.half} />
        <ISTPicker label="Spécialité *" value={specId} options={specOptions} searchable onSelect={setSpecId} style={styles.half} />
        <ISTInput label="N° CNI" value={cin} onChangeText={setCin} style={styles.half} />
        <ISTInput label="Email" value={email} onChangeText={setEmail} keyboardType="email-address" style={styles.half} />
        <ISTInput label="Téléphone" value={phone} onChangeText={setPhone} style={styles.half} />
      </View>

      <Text style={[styles.sectionSubTitle, { marginTop: 8 }]}>Pièces &amp; Signatures (optionnel)</Text>
      <View style={styles.uploadRow}>
        <ISTButton
          title={photoFile ? `📷 ${photoFile.name}` : "📷 Choisir Photo"}
          size="sm"
          variant="subtle"
          onPress={async () => {
            const [f] = await pickFiles({ accept: "image/*" });
            if (f) setPhotoFile(f);
          }}
        />
        <ISTButton
          title={physSigFile ? `✍ ${physSigFile.name}` : "✍ Signature physique"}
          size="sm"
          variant="subtle"
          onPress={async () => {
            const [f] = await pickFiles({ accept: "image/*" });
            if (f) setPhysSigFile(f);
          }}
        />
        <ISTButton
          title={bioSigFile ? `🖐 ${bioSigFile.name}` : "🖐 Signature biométrique"}
          size="sm"
          variant="subtle"
          onPress={async () => {
            const [f] = await pickFiles({ accept: "image/*" });
            if (f) setBioSigFile(f);
          }}
        />
      </View>
    </ISTModal>
  );
}

const styles = StyleSheet.create({
  filterRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 12,
    alignItems: "flex-end",
  },
  row: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  matricule: {
    color: COLORS.gold,
    fontSize: 12,
    fontWeight: "800",
  },
  name: {
    color: COLORS.text,
    fontSize: 13,
    fontWeight: "700",
  },
  meta: {
    color: COLORS.muted,
    fontSize: 11,
    marginTop: 3,
  },
  actions: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  pager: {
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    gap: 14,
    marginTop: 14,
  },
  pagerText: {
    color: COLORS.muted,
    fontSize: 12,
    fontWeight: "600",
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
  sectionSubTitle: {
    color: COLORS.gold,
    fontSize: 12,
    fontWeight: "700",
    marginBottom: 8,
  },
  uploadRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  footerRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    gap: 8,
  },
});
