import React, { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import {
  DIPLOMA_TYPES,
  MENTION_LABELS,
  apiDownloadBlob,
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
  ISTCheckbox,
  ISTInput,
  ISTModal,
  ISTPicker,
  TypeBadge,
} from "./components.jsx";
import { COLORS, TYPE_COLORS, filiereForSpeciality } from "./theme.js";

const MAIN_GROUPS = ["DUT", "LICENCE", "MASTER"];
const ALL_GROUPS = ["DUT", "LICENCE", "MASTER", "AUTRES"];
const CHUNK_SIZE = 100;

function normalizeDiplomaTypeClient(raw) {
  const s = String(raw || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
  if (s.includes("doctorat") || s.includes("phd")) return "DOCTORAT";
  if (s.includes("ingenieur")) return "INGENIEUR";
  if (s.includes("management") || s.includes("mba")) return "MANAGEMENT";
  if (s.includes("master") || s.includes("m2")) return "MASTER";
  if (s.includes("licence") || s.includes("bachelor") || s.includes("l3")) return "LICENCE";
  if (s.includes("dut") || s.includes("universitaire de technologie")) return "DUT";
  if (s.includes("bts")) return "BTS";
  return "";
}

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function defaultAcademicYear() {
  const y = new Date().getFullYear();
  return `${y - 1}-${y}`;
}

/* ═══════════════════════════════════════════════════════════════════════════
   1. DIPLOMA FORM MODAL (CREATE & EDIT + STUDENT UPDATES)
   ═══════════════════════════════════════════════════════════════════════════ */

export function DiplomaFormModal({
  visible,
  student = null,
  diploma = null,
  specialities = [],
  templates = [],
  onClose,
  onSaved,
  showToast,
}) {
  const isEdit = Boolean(diploma?.id);
  const [studentsList, setStudentsList] = useState([]);
  const [loadingStudents, setLoadingStudents] = useState(false);

  const [selectedStudentId, setSelectedStudentId] = useState(
    student?.id || diploma?.student_id || "",
  );
  const [templateId, setTemplateId] = useState(
    diploma?.template_id || templates[0]?.id || "",
  );
  const [specId, setSpecId] = useState(
    diploma?.speciality_id || student?.speciality_id || specialities[0]?.id || "",
  );
  const [filiere, setFiliere] = useState(() => {
    if (diploma?.filiere) return diploma.filiere;
    const sp = specialities.find(
      (s) => s.id === (diploma?.speciality_id || student?.speciality_id),
    );
    return filiereForSpeciality(sp);
  });
  const [optionName, setOptionName] = useState(diploma?.option_name || "");
  const [mention, setMention] = useState(diploma?.mention || "PASSABLE");
  const [gpa, setGpa] = useState(
    diploma?.gpa_score != null ? String(diploma.gpa_score) : "",
  );
  const [obtentionDate, setObtentionDate] = useState(
    diploma?.obtention_date ? String(diploma.obtention_date).slice(0, 10) : todayIso(),
  );
  const [academicYear, setAcademicYear] = useState(
    diploma?.academic_year || defaultAcademicYear(),
  );
  const [notes, setNotes] = useState(diploma?.notes || "");

  // Printed student info editable when modifying an existing diploma
  const stSrc = diploma?.student || student;
  const [stLast, setStLast] = useState(stSrc?.last_name || "");
  const [stFirst, setStFirst] = useState(stSrc?.first_name || "");
  const [stMatricule, setStMatricule] = useState(stSrc?.matricule || "");
  const [stGender, setStGender] = useState(stSrc?.gender || "Masculin");
  const [stBirthDate, setStBirthDate] = useState(
    stSrc?.birth_date ? String(stSrc.birth_date).slice(0, 10) : "",
  );
  const [stBirthPlace, setStBirthPlace] = useState(stSrc?.birth_place || "");
  const [stNationality, setStNationality] = useState(stSrc?.nationality || "Gabonaise");

  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isEdit && !student) {
      setLoadingStudents(true);
      apiGet("/students", { limit: 1000 })
        .then((list) => {
          const arr = Array.isArray(list) ? list : [];
          setStudentsList(arr);
          if (!selectedStudentId && arr.length > 0) {
            setSelectedStudentId(arr[0].id);
            setSpecId(arr[0].speciality_id || specId);
          }
        })
        .catch(() => {})
        .finally(() => setLoadingStudents(false));
    }
  }, [isEdit, student]);

  const studentOptions = useMemo(
    () =>
      studentsList.map((s) => ({
        value: s.id,
        label: `${(s.last_name || "").toUpperCase()} ${s.first_name} (${s.matricule})`,
      })),
    [studentsList],
  );
  const templateOptions = templates.map((t) => ({
    value: t.id,
    label: `${t.name} (${t.level})`,
  }));
  const specOptions = specialities.map((s) => ({
    value: s.id,
    label: `[${s.code}] ${s.name}`,
  }));
  const mentionOptions = Object.entries(MENTION_LABELS).map(([k, v]) => ({
    value: k,
    label: v,
  }));

  async function handleSave() {
    if (!templateId || !specId || !filiere.trim() || !obtentionDate.trim() || !academicYear.trim()) {
      showToast?.("Veuillez remplir tous les champs obligatoires (*).", "error");
      return;
    }
    if (!isEdit && !selectedStudentId) {
      showToast?.("Veuillez sélectionner un étudiant.", "error");
      return;
    }

    setSaving(true);
    try {
      const payload = {
        speciality_id: specId,
        filiere: filiere.trim(),
        option_name: optionName.trim() || undefined,
        template_id: templateId,
        mention,
        gpa_score: gpa.trim() ? Number(gpa.replace(",", ".")) : null,
        obtention_date: obtentionDate.trim(),
        academic_year: academicYear.trim(),
        notes: notes.trim() || undefined,
      };

      if (isEdit) {
        if (stLast.trim() && stFirst.trim()) {
          payload.student_updates = {
            last_name: stLast.trim().toUpperCase(),
            first_name: stFirst.trim(),
            matricule: stMatricule.trim() || undefined,
            gender: stGender,
            birth_date: stBirthDate.trim() || undefined,
            birth_place: stBirthPlace.trim() || undefined,
            nationality: stNationality.trim() || undefined,
          };
        }
        await apiPut(`/diplomas/${diploma.id}`, payload);
        showToast?.("Diplôme mis à jour.", "success");
      } else {
        await apiPost("/diplomas", { ...payload, student_id: selectedStudentId });
        showToast?.("Diplôme créé avec succès.", "success");
      }
      onSaved?.();
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <ISTModal
      visible={visible}
      title={
        isEdit
          ? `✏️ Modifier le diplôme — ${diploma.serial_number}`
          : "🎓 Nouveau Diplôme"
      }
      onClose={onClose}
      maxWidth={720}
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
      {!isEdit && (
        student ? (
          <View style={styles.infoBanner}>
            <Text style={styles.infoBannerTitle}>
              Étudiant : {(student.last_name || "").toUpperCase()} {student.first_name}
            </Text>
            <Text style={styles.infoBannerSub}>{student.matricule}</Text>
          </View>
        ) : (
          <ISTPicker
            label={loadingStudents ? "Étudiant * (chargement…)" : "Étudiant *"}
            value={selectedStudentId}
            options={studentOptions}
            searchable
            disabled={loadingStudents}
            onSelect={(id) => {
              setSelectedStudentId(id);
              const found = studentsList.find((x) => x.id === id);
              if (found?.speciality_id) {
                setSpecId(found.speciality_id);
                const sp = specialities.find((s) => s.id === found.speciality_id);
                if (sp) setFiliere(filiereForSpeciality(sp));
              }
            }}
          />
        )
      )}

      <View style={styles.grid}>
        <ISTPicker label="Type / Modèle *" value={templateId} options={templateOptions} onSelect={setTemplateId} style={styles.half} />
        <ISTPicker
          label="Spécialité *"
          value={specId}
          options={specOptions}
          searchable
          onSelect={(id) => {
            setSpecId(id);
            const sp = specialities.find((s) => s.id === id);
            if (sp && !isEdit) setFiliere(filiereForSpeciality(sp));
          }}
          style={styles.half}
        />
        <ISTInput label="Filière *" value={filiere} onChangeText={setFiliere} placeholder="Informatique / Management" style={styles.half} />
        <ISTInput label="Option / Spécialité imprimée" value={optionName} onChangeText={setOptionName} placeholder="Option affichée sur le diplôme" style={styles.half} />
        <ISTPicker label="Mention *" value={mention} options={mentionOptions} onSelect={setMention} style={styles.half} />
        <ISTInput label="Moyenne / GPA (optionnel)" value={gpa} onChangeText={setGpa} placeholder="15.5" keyboardType="decimal-pad" style={styles.half} />
        <ISTInput label="Date d'obtention * (AAAA-MM-JJ)" value={obtentionDate} onChangeText={setObtentionDate} placeholder="2026-07-15" style={styles.half} />
        <ISTInput label="Année académique *" value={academicYear} onChangeText={setAcademicYear} placeholder="2025-2026" style={styles.half} />
      </View>

      <ISTInput label="Notes internes (optionnel)" value={notes} onChangeText={setNotes} multiline numberOfLines={2} />

      {isEdit && stSrc && (
        <View style={styles.subBox}>
          <Text style={styles.subBoxTitle}>Identité étudiant imprimée sur le diplôme</Text>
          <View style={styles.grid}>
            <ISTInput label="Nom" value={stLast} onChangeText={setStLast} autoCapitalize="characters" style={styles.half} />
            <ISTInput label="Prénom(s)" value={stFirst} onChangeText={setStFirst} style={styles.half} />
            <ISTInput label="Matricule" value={stMatricule} onChangeText={setStMatricule} autoCapitalize="characters" style={styles.half} />
            <ISTPicker label="Sexe" value={stGender} options={["Masculin", "Féminin"]} onSelect={setStGender} style={styles.half} />
            <ISTInput label="Date de naissance" value={stBirthDate} onChangeText={setStBirthDate} style={styles.half} />
            <ISTInput label="Lieu de naissance" value={stBirthPlace} onChangeText={setStBirthPlace} style={styles.half} />
            <ISTInput label="Nationalité" value={stNationality} onChangeText={setStNationality} style={styles.half} />
          </View>
        </View>
      )}
    </ISTModal>
  );
}

/* ═══════════════════════════════════════════════════════════════════════════
   2. IMPORT DIPLOMAS MODAL (AUTO + GROUPED BY DUT / LICENCE / MASTER / AUTRES)
   ═══════════════════════════════════════════════════════════════════════════ */

export function ImportDiplomasModal({
  visible,
  specialities = [],
  onClose,
  onComplete,
  showToast,
}) {
  const [groups, setGroups] = useState({ DUT: [], LICENCE: [], MASTER: [], AUTRES: [] });
  const [activeTab, setActiveTab] = useState("DUT");
  const [moveTarget, setMoveTarget] = useState("LICENCE");

  const [defaultSpecId, setDefaultSpecId] = useState(specialities[0]?.id || "");
  const [defaultFiliere, setDefaultFiliere] = useState("Auto");
  const [defaultDate, setDefaultDate] = useState(todayIso());
  const [defaultYear, setDefaultYear] = useState(defaultAcademicYear());
  const [autoValidate, setAutoValidate] = useState(false);
  const [generatePdfs, setGeneratePdfs] = useState(false);

  const [parsing, setParsing] = useState(false);
  const [importing, setImporting] = useState(false);
  const [progress, setProgress] = useState("");
  const [reportLines, setReportLines] = useState(null);

  const specOptions = specialities.map((s) => ({ value: s.id, label: `[${s.code}] ${s.name}` }));

  async function addFiles(forceGroup = null) {
    const files = await pickFiles({
      accept: ".json,.zip,.gz,.xlsx,.xls,.pdf,.docx",
      multiple: true,
    });
    if (!files.length) return;

    setParsing(true);
    setReportLines(null);
    setProgress(`Analyse de ${files.length} fichier(s)…`);
    const next = {
      DUT: [...groups.DUT],
      LICENCE: [...groups.LICENCE],
      MASTER: [...groups.MASTER],
      AUTRES: [...groups.AUTRES],
    };
    let added = 0;
    const errors = [];

    for (const file of files) {
      try {
        const res = await apiUpload("/diplomas/parse-file", file, "file");
        const recs = Array.isArray(res.records) ? res.records : [];
        for (const r of recs) {
          const item = { ...r, _source_file: file.name };
          let targetGroup = forceGroup;
          if (!targetGroup) {
            const norm = normalizeDiplomaTypeClient(item.diploma_type);
            targetGroup = MAIN_GROUPS.includes(norm) ? norm : "AUTRES";
          }
          if (forceGroup && MAIN_GROUPS.includes(forceGroup)) {
            item.diploma_type = forceGroup;
          } else if (!item.diploma_type && MAIN_GROUPS.includes(targetGroup)) {
            item.diploma_type = targetGroup;
          }
          next[targetGroup].push(item);
          added += 1;
        }
      } catch (err) {
        errors.push(`${file.name} : ${err.message}`);
      }
    }

    setGroups(next);
    setParsing(false);
    setProgress(`${added} enregistrement(s) ajouté(s).`);
    if (errors.length) {
      showToast?.(`Erreurs d'analyse : ${errors.join(" | ")}`, "error");
    } else if (added > 0) {
      showToast?.(`${added} diplôme(s) prêt(s) à importer.`, "success");
    }
  }

  function clearGroup(gKey) {
    setGroups((prev) => ({ ...prev, [gKey]: [] }));
  }

  function moveAutres() {
    if (!groups.AUTRES.length) return;
    setGroups((prev) => ({
      ...prev,
      [moveTarget]: [
        ...prev[moveTarget],
        ...prev.AUTRES.map((r) => ({ ...r, diploma_type: moveTarget })),
      ],
      AUTRES: [],
    }));
    setActiveTab(moveTarget);
  }

  async function runImport(targetGroups) {
    const active = targetGroups.filter((g) => groups[g].length > 0);
    if (!active.length) {
      showToast?.("Aucun enregistrement à importer.", "info");
      return;
    }
    if (!defaultSpecId) {
      showToast?.("Sélectionnez une spécialité par défaut.", "error");
      return;
    }

    setImporting(true);
    setReportLines(null);
    const lines = [];
    const nextGroups = { ...groups };
    let totalCreated = 0;

    try {
      for (const gKey of active) {
        const recs = groups[gKey];
        let gCreated = 0;
        let gErrors = 0;
        let gNewSt = 0;
        let gUpdSt = 0;
        let gPdfs = 0;

        for (let i = 0; i < recs.length; i += CHUNK_SIZE) {
          const chunk = recs.slice(i, i + CHUNK_SIZE);
          setProgress(`Importation ${gKey} (${Math.min(i + chunk.length, recs.length)}/${recs.length})…`);
          const res = await apiPost("/diplomas/import-records", {
            records: chunk.map((rec) => ({
              last_name: rec.last_name || "",
              first_name: rec.first_name || "",
              gender: rec.gender || null,
              birth_date: rec.birth_date || "",
              birth_place: rec.birth_place || "",
              nationality: rec.nationality || "Gabonaise",
              mention: rec.mention || "PASSABLE",
              diploma_type: rec.diploma_type || (MAIN_GROUPS.includes(gKey) ? gKey : ""),
              matricule: rec.matricule || null,
              speciality: rec.speciality || null,
              filiere: rec.filiere || null,
              option: rec.option || null,
              obtention_date: rec.obtention_date || null,
              academic_year: rec.academic_year || null,
              gpa: rec.gpa ?? null,
              cin_number: rec.cin_number || null,
              email: rec.email || null,
              phone: rec.phone || null,
            })),
            default_speciality_id: defaultSpecId,
            default_filiere: defaultFiliere === "Auto" ? null : defaultFiliere,
            default_obtention_date: defaultDate.trim() || null,
            default_academic_year: defaultYear.trim() || null,
            generate_pdfs: generatePdfs,
            auto_validate: autoValidate,
          });
          gCreated += res.created_count || 0;
          gErrors += res.error_count || 0;
          gNewSt += res.created_students_count || 0;
          gUpdSt += res.updated_students_count || 0;
          gPdfs += res.pdf_generated_count || 0;
        }

        totalCreated += gCreated;
        lines.push(
          `• ${gKey} : ${gCreated}/${recs.length} créé(s), ${gErrors} erreur(s) (étudiants créés: ${gNewSt}, MAJ: ${gUpdSt}${gPdfs ? `, PDF: ${gPdfs}` : ""})`,
        );
        if (gErrors === 0 && gCreated > 0) {
          nextGroups[gKey] = [];
        }
      }

      setGroups(nextGroups);
      setReportLines(lines);
      setProgress(`Terminé : ${totalCreated} diplôme(s) créé(s).`);
      showToast?.(`${totalCreated} diplôme(s) importé(s) !`, "success");
      onComplete?.();
    } catch (err) {
      showToast?.(err.message, "error");
      setProgress("Erreur pendant l'importation.");
    } finally {
      setImporting(false);
    }
  }

  const totalCount = ALL_GROUPS.reduce((sum, g) => sum + groups[g].length, 0);
  const currentRows = groups[activeTab] || [];

  return (
    <ISTModal
      visible={visible}
      title="📥 Importation Automatique & par Groupe (DUT / LICENCE / MASTER)"
      onClose={onClose}
      maxWidth={960}
      footer={
        <View style={styles.footerBetween}>
          <Text style={styles.mutedSmall}>{progress || `${totalCount} enregistrement(s) chargé(s)`}</Text>
          <View style={styles.footerRow}>
            <ISTButton title="Fermer" variant="ghost" onPress={onClose} disabled={importing} />
            <ISTButton
              title={`🚀 Importer tous les groupes (${totalCount})`}
              variant="success"
              loading={importing}
              disabled={totalCount === 0 || parsing}
              onPress={() => runImport(ALL_GROUPS)}
            />
          </View>
        </View>
      }
    >
      <View style={styles.topActionRow}>
        <ISTButton
          title="📂 Ajouter fichiers (Auto)"
          variant="accent"
          size="sm"
          loading={parsing}
          disabled={importing}
          onPress={() => addFiles(null)}
        />
        <ISTButton
          title="🗑 Tout vider"
          variant="danger"
          size="sm"
          disabled={importing || totalCount === 0}
          onPress={() => {
            setGroups({ DUT: [], LICENCE: [], MASTER: [], AUTRES: [] });
            setReportLines(null);
            setProgress("");
          }}
        />
      </View>

      <Text style={[styles.mutedSmall, { marginBottom: 10 }]}>
        Formats acceptés : JSON (.json, .zip, .gz), Excel (.xlsx, .xls), PDF (PV IST) et Word (.docx).
      </Text>

      <View style={styles.grid}>
        <ISTPicker label="Spécialité défaut" value={defaultSpecId} options={specOptions} searchable onSelect={setDefaultSpecId} style={styles.quarter} />
        <ISTPicker label="Filière" value={defaultFiliere} options={["Auto", "Informatique", "Management"]} onSelect={setDefaultFiliere} style={styles.quarter} />
        <ISTInput label="Date obtention" value={defaultDate} onChangeText={setDefaultDate} placeholder="2026-07-15" style={styles.quarter} />
        <ISTInput label="Année acad." value={defaultYear} onChangeText={setDefaultYear} placeholder="2025-2026" style={styles.quarter} />
      </View>

      <View style={[styles.topActionRow, { marginBottom: 12 }]}>
        <ISTCheckbox label="Valider automatiquement après import" checked={autoValidate} onChange={setAutoValidate} />
        <ISTCheckbox label="Générer aussi les PDF (plus lent)" checked={generatePdfs} onChange={setGeneratePdfs} />
      </View>

      <View style={styles.tabRow}>
        {ALL_GROUPS.map((g) => {
          const active = activeTab === g;
          const color = TYPE_COLORS[g] || COLORS.muted;
          return (
            <Pressable
              key={g}
              onPress={() => setActiveTab(g)}
              style={[
                styles.groupTab,
                active && { borderColor: color, backgroundColor: COLORS.primary },
              ]}
            >
              <Text style={[styles.groupTabText, active && { color: COLORS.white }]}>
                {g} ({groups[g].length})
              </Text>
            </Pressable>
          );
        })}
      </View>

      <View style={[styles.topActionRow, { justifyContent: "space-between", marginBottom: 10 }]}>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          {MAIN_GROUPS.includes(activeTab) ? (
            <ISTButton
              title={`📂 Ajouter fichiers ${activeTab}`}
              size="xs"
              variant="accent"
              disabled={parsing || importing}
              onPress={() => addFiles(activeTab)}
            />
          ) : (
            <>
              <ISTPicker
                value={moveTarget}
                options={MAIN_GROUPS}
                onSelect={setMoveTarget}
                style={{ width: 130, marginBottom: 0 }}
              />
              <ISTButton
                title="↪ Déplacer tout"
                size="xs"
                variant="primary"
                disabled={groups.AUTRES.length === 0 || importing}
                onPress={moveAutres}
              />
            </>
          )}
          <ISTButton
            title={`Vider ${activeTab}`}
            size="xs"
            variant="ghost"
            disabled={currentRows.length === 0 || importing}
            onPress={() => clearGroup(activeTab)}
          />
        </View>
        <ISTButton
          title={`📥 Importer ${activeTab} (${currentRows.length})`}
          size="xs"
          variant="gold"
          disabled={currentRows.length === 0 || importing || parsing}
          onPress={() => runImport([activeTab])}
        />
      </View>

      {reportLines && (
        <View style={styles.reportBox}>
          <Text style={styles.reportTitle}>Bilan de l'importation :</Text>
          {reportLines.map((l, i) => (
            <Text key={i} style={styles.reportLine}>
              {l}
            </Text>
          ))}
        </View>
      )}

      <View style={styles.previewBox}>
        {currentRows.length === 0 ? (
          <EmptyState text={`Aucun diplôme dans le groupe ${activeTab}.`} />
        ) : (
          <ScrollView style={{ maxHeight: 260 }}>
            {currentRows.slice(0, 100).map((r, i) => (
              <View
                key={`${activeTab}-${i}`}
                style={[
                  styles.previewRow,
                  { backgroundColor: i % 2 === 0 ? COLORS.bgCard : COLORS.bgMid },
                ]}
              >
                <Text style={styles.previewIdx}>{i + 1}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={styles.previewName}>
                    {(r.last_name || "⚠ Manquant")} {r.first_name || ""}
                  </Text>
                  <Text style={styles.previewSub}>
                    {r.birth_date || "?"} • {r.birth_place || "?"} • {r.filiere || r.option || "—"} • {r._source_file || ""}
                  </Text>
                </View>
                <TypeBadge type={normalizeDiplomaTypeClient(r.diploma_type) || activeTab} />
              </View>
            ))}
            {currentRows.length > 100 && (
              <Text style={[styles.mutedSmall, { textAlign: "center", padding: 10 }]}>
                … et {currentRows.length - 100} autre(s) ligne(s) (toutes seront importées).
              </Text>
            )}
          </ScrollView>
        )}
      </View>
    </ISTModal>
  );
}

/* ═══════════════════════════════════════════════════════════════════════════
   3. PROMOTION WAVES DOWNLOAD MODAL (DUT / LICENCE / MASTER / AUTRES)
   ═══════════════════════════════════════════════════════════════════════════ */

const WAVE_GROUPS = ["DUT", "LICENCE", "MASTER", "AUTRES"];

export function PromotionWavesModal({ visible, onClose, showToast }) {
  const [data, setData] = useState({
    total_diplomas: 0,
    filieres: [],
    by_obtention_year: [],
    by_academic_year: [],
  });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  const [groupMode, setGroupMode] = useState("obtention"); // "obtention" | "academic"
  const [levelFilter, setLevelFilter] = useState("Tous");
  const [filiereFilter, setFiliereFilter] = useState("Toutes");
  const [forceRegen, setForceRegen] = useState(false);

  async function loadWaves() {
    setLoading(true);
    setStatusMsg("Chargement…");
    try {
      const res = await apiGet("/diplomas/promotions");
      setData(res);
      setStatusMsg("");
    } catch (err) {
      showToast?.(err.message, "error");
      setStatusMsg("Erreur de chargement.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (visible) loadWaves();
  }, [visible]);

  const items =
    groupMode === "obtention"
      ? data.by_obtention_year || []
      : data.by_academic_year || [];

  const filiereOptions = ["Toutes", ...(data.filieres || [])];
  const levelOptions = ["Tous", "DUT", "LICENCE", "MASTER", "AUTRES", ...DIPLOMA_TYPES.filter((t) => !MAIN_GROUPS.includes(t))];

  async function downloadWave({
    mode = "zip",
    obtentionYear = null,
    academicYear = null,
    levelOverride = null,
  }) {
    if (busy) return;
    const lvl =
      levelOverride || (levelFilter !== "Tous" ? levelFilter.toUpperCase() : null);
    const fil = filiereFilter !== "Toutes" ? filiereFilter : null;

    const payload = { mode, force_regenerate: forceRegen };
    if (obtentionYear) payload.obtention_year = obtentionYear;
    if (academicYear) payload.academic_year = academicYear;
    if (lvl) payload.level = lvl;
    if (fil) payload.filiere = fil;

    const wavePart = obtentionYear
      ? `Promotion_${obtentionYear}`
      : academicYear
      ? `Annee_${String(academicYear).replace("/", "-")}`
      : "Toutes_Promotions";
    const ext = mode === "merged" ? ".pdf" : ".zip";
    const fallbackName = `IST_Diplomes_${wavePart}${lvl ? `_${lvl}` : ""}${mode === "grouped_zip" ? "_PDF_Par_Groupe" : ""}${ext}`;

    setBusy(true);
    setStatusMsg(`Préparation de ${fallbackName}…`);
    try {
      const fn = await apiDownloadBlob(
        "/diplomas/bulk-pdf",
        { method: "POST", body: payload },
        fallbackName,
      );
      setStatusMsg(`Téléchargé : ${fn}`);
      showToast?.(`Téléchargement réussi : ${fn}`, "success");
    } catch (err) {
      setStatusMsg("");
      showToast?.(err.message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <ISTModal
      visible={visible}
      title="📦 Télécharger les Diplômes par Vague de Promotion"
      onClose={onClose}
      maxWidth={980}
      footer={
        <View style={styles.footerBetween}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
            {busy && <ActivityIndicator size="small" color={COLORS.gold} />}
            <Text style={styles.mutedSmall}>
              {statusMsg || `${items.length} vague(s) • ${data.total_diplomas || 0} diplôme(s)`}
            </Text>
          </View>
          <View style={styles.footerRow}>
            <ISTButton title="↻ Actualiser" size="sm" variant="subtle" onPress={loadWaves} disabled={busy} />
            <ISTButton
              title="📚 Tout PDF/Groupe (ZIP)"
              size="sm"
              variant="gold"
              disabled={busy || items.length === 0}
              onPress={() => downloadWave({ mode: "grouped_zip" })}
            />
            <ISTButton
              title="📄 Tout en PDF"
              size="sm"
              variant="primary"
              disabled={busy || items.length === 0}
              onPress={() => downloadWave({ mode: "merged" })}
            />
            <ISTButton
              title="📦 Tout en ZIP"
              size="sm"
              variant="success"
              disabled={busy || items.length === 0}
              onPress={() => downloadWave({ mode: "zip" })}
            />
          </View>
        </View>
      }
    >
      <Text style={[styles.mutedSmall, { marginBottom: 12, lineHeight: 18 }]}>
        Cliquez directement sur un badge <Text style={{ color: COLORS.text, fontWeight: "700" }}>DUT / LICENCE / MASTER / AUTRES</Text> pour obtenir un seul PDF fusionné du groupe, ou sur <Text style={{ color: COLORS.gold, fontWeight: "700" }}>📚 PDF/Groupe</Text> pour télécharger tous les groupes de la promotion en PDF séparés.
      </Text>

      <View style={styles.grid}>
        <ISTPicker
          label="Regrouper par"
          value={groupMode}
          options={[
            { value: "obtention", label: "Année d'obtention" },
            { value: "academic", label: "Année académique" },
          ]}
          onSelect={setGroupMode}
          style={styles.third}
        />
        <ISTPicker
          label="Filtrer par type"
          value={levelFilter}
          options={levelOptions}
          onSelect={setLevelFilter}
          style={styles.third}
        />
        <ISTPicker
          label="Filtrer par filière"
          value={filiereFilter}
          options={filiereOptions}
          searchable
          onSelect={setFiliereFilter}
          style={styles.third}
        />
      </View>

      <ISTCheckbox
        label="Régénérer tous les PDF et QR codes avec la dernière mise en page avant téléchargement"
        checked={forceRegen}
        onChange={setForceRegen}
        style={{ marginBottom: 14 }}
      />

      {loading ? (
        <View style={{ padding: 36, alignItems: "center" }}>
          <ActivityIndicator size="large" color={COLORS.gold} />
        </View>
      ) : items.length === 0 ? (
        <EmptyState text="Aucune vague de promotion disponible." />
      ) : (
        <View style={styles.wavesList}>
          {items.map((item, idx) => {
            const isObt = groupMode === "obtention";
            const label = isObt
              ? `🎓 Promotion ${item.year}`
              : `🎓 Année ${item.academic_year}`;
            const kw = isObt
              ? { obtentionYear: item.year }
              : { academicYear: item.academic_year };

            return (
              <View
                key={`${groupMode}-${item.year || item.academic_year}`}
                style={[
                  styles.waveRow,
                  { backgroundColor: idx % 2 === 0 ? COLORS.bgCard : COLORS.bgMid },
                ]}
              >
                <View style={{ minWidth: 165 }}>
                  <Text style={styles.waveTitle}>{label}</Text>
                  <Text style={styles.mutedSmall}>{item.total} diplôme(s)</Text>
                </View>

                <View style={styles.groupBtnRow}>
                  {WAVE_GROUPS.map((g) => {
                    const count = Number(item[g] || 0);
                    if (count <= 0) return null;
                    return (
                      <ISTButton
                        key={g}
                        title={`${g}: ${count}`}
                        size="xs"
                        disabled={busy}
                        onPress={() => downloadWave({ mode: "merged", levelOverride: g, ...kw })}
                        style={{
                          backgroundColor: TYPE_COLORS[g] || COLORS.muted,
                          borderColor: "transparent",
                        }}
                        textStyle={{
                          color: g === "MASTER" ? COLORS.goldText : COLORS.white,
                        }}
                      />
                    );
                  })}
                </View>

                <View style={styles.waveActions}>
                  <ISTButton
                    title="📚 PDF/Groupe"
                    size="xs"
                    variant="gold"
                    disabled={busy}
                    onPress={() => downloadWave({ mode: "grouped_zip", ...kw })}
                  />
                  <ISTButton
                    title="📄 PDF"
                    size="xs"
                    variant="accent"
                    disabled={busy}
                    onPress={() => downloadWave({ mode: "merged", ...kw })}
                  />
                  <ISTButton
                    title="📦 ZIP"
                    size="xs"
                    variant="success"
                    disabled={busy}
                    onPress={() => downloadWave({ mode: "zip", ...kw })}
                  />
                </View>
              </View>
            );
          })}
        </View>
      )}
    </ISTModal>
  );
}

const styles = StyleSheet.create({
  grid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  half: {
    flexGrow: 1,
    flexBasis: 240,
  },
  third: {
    flexGrow: 1,
    flexBasis: 200,
  },
  quarter: {
    flexGrow: 1,
    flexBasis: 165,
  },
  footerRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    flexWrap: "wrap",
    gap: 8,
  },
  footerBetween: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 10,
  },
  infoBanner: {
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.gold,
    borderRadius: 8,
    padding: 10,
    marginBottom: 12,
  },
  infoBannerTitle: {
    color: COLORS.text,
    fontSize: 13,
    fontWeight: "700",
  },
  infoBannerSub: {
    color: COLORS.gold,
    fontSize: 11,
    marginTop: 2,
  },
  subBox: {
    marginTop: 10,
    padding: 12,
    borderRadius: 10,
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  subBoxTitle: {
    color: COLORS.gold,
    fontSize: 12,
    fontWeight: "700",
    marginBottom: 10,
  },
  topActionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
    alignItems: "center",
    marginBottom: 8,
  },
  tabRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    marginBottom: 10,
  },
  groupTab: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: 8,
    borderWidth: 1.5,
    borderColor: COLORS.border,
    backgroundColor: COLORS.bgMid,
  },
  groupTabText: {
    color: COLORS.muted,
    fontSize: 12,
    fontWeight: "800",
  },
  previewBox: {
    borderRadius: 10,
    borderWidth: 1,
    borderColor: COLORS.border,
    overflow: "hidden",
  },
  previewRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  previewIdx: {
    color: COLORS.muted,
    fontSize: 11,
    width: 28,
  },
  previewName: {
    color: COLORS.text,
    fontSize: 12,
    fontWeight: "700",
  },
  previewSub: {
    color: COLORS.muted,
    fontSize: 11,
  },
  reportBox: {
    backgroundColor: "rgba(39, 174, 96, 0.14)",
    borderWidth: 1,
    borderColor: COLORS.success,
    borderRadius: 8,
    padding: 10,
    marginBottom: 10,
  },
  reportTitle: {
    color: "#58D68D",
    fontSize: 12,
    fontWeight: "800",
    marginBottom: 4,
  },
  reportLine: {
    color: COLORS.text,
    fontSize: 12,
  },
  wavesList: {
    borderRadius: 10,
    borderWidth: 1,
    borderColor: COLORS.border,
    overflow: "hidden",
  },
  waveRow: {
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
  waveTitle: {
    color: COLORS.text,
    fontSize: 14,
    fontWeight: "800",
  },
  groupBtnRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    flex: 1,
    minWidth: 200,
  },
  waveActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  mutedSmall: {
    color: COLORS.muted,
    fontSize: 12,
  },
});
