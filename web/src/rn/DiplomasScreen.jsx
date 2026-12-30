import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import {
  DIPLOMA_TYPES,
  MENTION_LABELS,
  STATUS_LABELS,
  apiDelete,
  apiDownloadBlob,
  apiGet,
  apiPost,
  apiPreviewBlob,
  formatDateFr,
} from "../api.js";
import {
  ConfirmModal,
  EmptyState,
  ISTButton,
  ISTCard,
  ISTInput,
  ISTPicker,
  PasswordModal,
  SectionHeader,
  StatusBadge,
  TypeBadge,
} from "./components.jsx";
import {
  DiplomaFormModal,
  ImportDiplomasModal,
  PromotionWavesModal,
} from "./DiplomaModals.jsx";
import { COLORS } from "./theme.js";

const PAGE_SIZE = 50;

export default function DiplomasScreen({
  specialities,
  templates,
  canEdit,
  canValidate,
  isAdmin,
  initialAction,
  clearInitialAction,
  showToast,
}) {
  const [diplomas, setDiplomas] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("Tous");
  const [statusFilter, setStatusFilter] = useState("Tous");
  const [page, setPage] = useState(0);

  const [formOpen, setFormOpen] = useState(false);
  const [editingDiploma, setEditingDiploma] = useState(null);
  const [editingStudent, setEditingStudent] = useState(null);
  const [importOpen, setImportOpen] = useState(false);
  const [wavesOpen, setWavesOpen] = useState(false);
  const [validateAllOpen, setValidateAllOpen] = useState(false);
  const [validatingAll, setValidatingAll] = useState(false);
  const [deletingDiploma, setDeletingDiploma] = useState(null);
  const [busyId, setBusyId] = useState(null);

  const diplomaLevel = useCallback(
    (d) => {
      const direct = String(d.template_level || "").toUpperCase();
      if (direct) return direct;
      const tpl = templates.find((t) => t.id === d.template_id);
      return String(tpl?.level || "").toUpperCase();
    },
    [templates],
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiGet("/diplomas", { limit: 2000 });
      setDiplomas(Array.isArray(res) ? res : []);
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
    if (!initialAction) return;
    if (initialAction.type === "new_diploma" && canEdit) {
      setEditingDiploma(null);
      setEditingStudent(initialAction.student || null);
      setFormOpen(true);
    } else if (initialAction.type === "import" && canEdit) {
      setImportOpen(true);
    } else if (initialAction.type === "waves" && canEdit) {
      setWavesOpen(true);
    }
    clearInitialAction?.();
  }, [initialAction, canEdit, clearInitialAction]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return diplomas.filter((d) => {
      if (typeFilter !== "Tous" && diplomaLevel(d) !== typeFilter) return false;
      if (statusFilter !== "Tous" && String(d.status || "").toUpperCase() !== statusFilter) {
        return false;
      }
      if (!q) return true;
      return (
        String(d.serial_number || "").toLowerCase().includes(q) ||
        String(d.student_name || "").toLowerCase().includes(q) ||
        String(d.filiere || "").toLowerCase().includes(q) ||
        String(d.option_name || d.speciality_name || "").toLowerCase().includes(q)
      );
    });
  }, [diplomas, query, typeFilter, statusFilter, diplomaLevel]);

  const pendingInScope = useMemo(
    () =>
      diplomas.filter(
        (d) =>
          ["BROUILLON", "EN_VALIDATION"].includes(String(d.status || "").toUpperCase()) &&
          (typeFilter === "Tous" || diplomaLevel(d) === typeFilter),
      ).length,
    [diplomas, typeFilter, diplomaLevel],
  );

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const pageItems = filtered.slice(safePage * PAGE_SIZE, (safePage + 1) * PAGE_SIZE);

  async function openEditDiploma(d) {
    setBusyId(d.id);
    try {
      const detail = await apiGet(`/diplomas/${d.id}`);
      setEditingDiploma(detail);
      setEditingStudent(detail.student || null);
      setFormOpen(true);
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setBusyId(null);
    }
  }

  async function handlePdfAction(d, preview = false) {
    setBusyId(d.id);
    try {
      await apiPost(`/diplomas/${d.id}/generate-pdf`, {});
      if (preview) {
        await apiPreviewBlob(`/diplomas/${d.id}/pdf`, { method: "GET" });
      } else {
        await apiDownloadBlob(
          `/diplomas/${d.id}/pdf`,
          { method: "GET" },
          `Diplome_${d.serial_number}.pdf`,
        );
        showToast?.(`PDF téléchargé : ${d.serial_number}`, "success");
      }
      load();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setBusyId(null);
    }
  }

  async function handleStatusAction(d, endpoint, successMsg) {
    setBusyId(d.id);
    try {
      await apiPost(`/diplomas/${d.id}/${endpoint}`, {});
      showToast?.(successMsg, "success");
      load();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setBusyId(null);
    }
  }

  async function handleValidateAll() {
    setValidatingAll(true);
    try {
      const payload = { only_unvalidated: true };
      if (typeFilter !== "Tous") payload.level = typeFilter;
      const res = await apiPost("/diplomas/validate-all", payload);
      setValidateAllOpen(false);
      showToast?.(res.message || "Validation groupée terminée.", "success");
      load();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setValidatingAll(false);
    }
  }

  async function handleDelete(password) {
    if (!deletingDiploma) return;
    try {
      await apiDelete(`/diplomas/${deletingDiploma.id}`, { password });
      setDeletingDiploma(null);
      showToast?.("Diplôme supprimé.", "success");
      load();
    } catch (err) {
      showToast?.(err.message, "error");
    }
  }

  const statusOptions = [
    { value: "Tous", label: "Tous les statuts" },
    ...Object.entries(STATUS_LABELS).map(([k, v]) => ({ value: k, label: v })),
  ];

  return (
    <View>
      <SectionHeader
        title="🎓 Gestion des Diplômes"
        subtitle={`${filtered.length} diplôme(s) • ${pendingInScope} en attente de validation`}
        right={
          <>
            <ISTButton title="↻ Actualiser" size="sm" variant="accent" onPress={load} loading={loading} />
            {canEdit && (
              <>
                <ISTButton
                  title="📥 Importer"
                  size="sm"
                  variant="gold"
                  onPress={() => setImportOpen(true)}
                />
                <ISTButton
                  title="📦 Vagues PDF"
                  size="sm"
                  variant="primary"
                  onPress={() => setWavesOpen(true)}
                />
                <ISTButton
                  title="➕ Nouveau"
                  size="sm"
                  variant="success"
                  onPress={() => {
                    setEditingDiploma(null);
                    setEditingStudent(null);
                    setFormOpen(true);
                  }}
                />
              </>
            )}
            {canValidate && (
              <ISTButton
                title={typeFilter !== "Tous" ? `✅ Valider tout (${typeFilter})` : "✅ Valider tout"}
                size="sm"
                variant="success"
                disabled={pendingInScope === 0}
                onPress={() => setValidateAllOpen(true)}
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
            placeholder="N° série, étudiant, filière, spécialité…"
            style={{ flexGrow: 2, flexBasis: 240, marginBottom: 0 }}
          />
          <ISTPicker
            label="Type"
            value={typeFilter}
            options={["Tous", ...DIPLOMA_TYPES]}
            onSelect={(v) => {
              setTypeFilter(v);
              setPage(0);
            }}
            style={{ flexGrow: 1, flexBasis: 150, marginBottom: 0 }}
          />
          <ISTPicker
            label="Statut"
            value={statusFilter}
            options={statusOptions}
            onSelect={(v) => {
              setStatusFilter(v);
              setPage(0);
            }}
            style={{ flexGrow: 1, flexBasis: 170, marginBottom: 0 }}
          />
        </View>
      </ISTCard>

      <ISTCard style={{ padding: 0, overflow: "hidden" }}>
        {loading ? (
          <View style={{ padding: 40, alignItems: "center" }}>
            <ActivityIndicator size="large" color={COLORS.gold} />
          </View>
        ) : pageItems.length === 0 ? (
          <EmptyState
            text={
              diplomas.length === 0
                ? "Aucun diplôme enregistré. Cliquez sur « ➕ Nouveau » ou « 📥 Importer »."
                : "Aucun diplôme ne correspond aux filtres sélectionnés."
            }
          />
        ) : (
          pageItems.map((d, idx) => {
            const lvl = diplomaLevel(d);
            const rowBusy = busyId === d.id;
            return (
              <View
                key={d.id}
                style={[
                  styles.row,
                  { backgroundColor: idx % 2 === 0 ? COLORS.bgCard : COLORS.bgMid },
                ]}
              >
                <View style={{ flex: 1, minWidth: 230 }}>
                  <View style={styles.titleLine}>
                    <TypeBadge type={lvl} />
                    <Text style={styles.serial}>{d.serial_number}</Text>
                    <StatusBadge status={d.status} />
                  </View>
                  <Text style={styles.studentName}>{d.student_name || "—"}</Text>
                  <Text style={styles.meta}>
                    {d.filiere || "Informatique"} / {d.option_name || d.speciality_name || "—"} •{" "}
                    {MENTION_LABELS[d.mention] || d.mention} • {formatDateFr(d.obtention_date)}
                  </Text>
                </View>

                <View style={styles.actions}>
                  {canEdit && (
                    <>
                      <ISTButton
                        title="✏️"
                        size="xs"
                        variant="accent"
                        disabled={rowBusy}
                        onPress={() => openEditDiploma(d)}
                      />
                      <ISTButton
                        title="📄 PDF"
                        size="xs"
                        variant="primary"
                        loading={rowBusy}
                        onPress={() => handlePdfAction(d, false)}
                      />
                      <ISTButton
                        title="👁 Aperçu"
                        size="xs"
                        variant="subtle"
                        disabled={rowBusy}
                        onPress={() => handlePdfAction(d, true)}
                      />
                    </>
                  )}
                  {canValidate && (
                    <ISTButton
                      title="✅ Valider"
                      size="xs"
                      variant="gold"
                      disabled={rowBusy}
                      onPress={() => handleStatusAction(d, "validate", "Diplôme validé !")}
                    />
                  )}
                  {isAdmin && (
                    <>
                      <ISTButton
                        title="🖨 Impr."
                        size="xs"
                        variant="success"
                        disabled={rowBusy}
                        onPress={() => handleStatusAction(d, "mark-printed", "Marqué comme imprimé.")}
                      />
                      <ISTButton
                        title="🏅 Remis"
                        size="xs"
                        variant="subtle"
                        disabled={rowBusy}
                        onPress={() => handleStatusAction(d, "mark-remis", "Marqué comme remis.")}
                      />
                      <ISTButton
                        title="🗑️"
                        size="xs"
                        variant="danger"
                        disabled={rowBusy}
                        onPress={() => setDeletingDiploma(d)}
                      />
                    </>
                  )}
                </View>
              </View>
            );
          })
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
            Page {safePage + 1} / {totalPages} ({filtered.length} diplômes)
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
        <DiplomaFormModal
          visible={formOpen}
          student={editingStudent}
          diploma={editingDiploma}
          specialities={specialities}
          templates={templates}
          onClose={() => setFormOpen(false)}
          onSaved={() => {
            setFormOpen(false);
            load();
          }}
          showToast={showToast}
        />
      )}

      {importOpen && (
        <ImportDiplomasModal
          visible={importOpen}
          specialities={specialities}
          onClose={() => setImportOpen(false)}
          onComplete={load}
          showToast={showToast}
        />
      )}

      {wavesOpen && (
        <PromotionWavesModal
          visible={wavesOpen}
          onClose={() => setWavesOpen(false)}
          showToast={showToast}
        />
      )}

      <ConfirmModal
        visible={validateAllOpen}
        title="✅ Validation groupée"
        message={`Voulez-vous valider ${
          typeFilter !== "Tous" ? `tous les diplômes du groupe ${typeFilter}` : "l'ensemble des diplômes"
        } en attente (${pendingInScope} diplôme(s)) ?\n\nLes diplômes déjà validés, imprimés, remis ou rejetés ne seront pas modifiés.`}
        confirmLabel="Valider tout"
        loading={validatingAll}
        onCancel={() => setValidateAllOpen(false)}
        onConfirm={handleValidateAll}
      />

      <PasswordModal
        visible={Boolean(deletingDiploma)}
        title="🔒 Suppression de diplôme"
        prompt={
          deletingDiploma
            ? `Supprimer définitivement le diplôme ${deletingDiploma.serial_number} et ses fichiers PDF / QR code ?`
            : ""
        }
        confirmLabel="Supprimer"
        onCancel={() => setDeletingDiploma(null)}
        onConfirm={handleDelete}
      />
    </View>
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
  titleLine: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8,
    marginBottom: 3,
  },
  serial: {
    color: COLORS.gold,
    fontSize: 12,
    fontWeight: "800",
  },
  studentName: {
    color: COLORS.text,
    fontSize: 13,
    fontWeight: "700",
  },
  meta: {
    color: COLORS.muted,
    fontSize: 11,
    marginTop: 2,
  },
  actions: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 5,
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
});
