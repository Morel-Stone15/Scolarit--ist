import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { apiGet, formatDateFr } from "../api.js";
import {
  EmptyState,
  ISTButton,
  ISTCard,
  KPICard,
  SectionHeader,
  StatusBadge,
} from "./components.jsx";
import { COLORS } from "./theme.js";

export default function DashboardScreen({
  onNavigate,
  onQuickAction,
  canEdit,
  showToast,
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiGet("/dashboard");
      setData(res);
    } catch (err) {
      showToast?.(err.message, "error");
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <View>
      <SectionHeader
        title="🏠 Tableau de Bord"
        subtitle="Vue d'ensemble des étudiants, diplômes et activités récentes."
        right={
          <ISTButton
            title="↻ Actualiser"
            variant="accent"
            size="sm"
            onPress={load}
            loading={loading}
          />
        }
      />

      {loading && !data ? (
        <View style={{ padding: 48, alignItems: "center" }}>
          <ActivityIndicator size="large" color={COLORS.gold} />
          <Text style={[styles.muted, { marginTop: 10 }]}>Chargement des statistiques…</Text>
        </View>
      ) : !data ? (
        <ISTCard>
          <EmptyState text="Impossible de charger le tableau de bord." />
        </ISTCard>
      ) : (
        <>
          <View style={styles.kpiGrid}>
            <KPICard icon="👨‍🎓" label="Étudiants" value={data.total_students} color="#6CC6EA" />
            <KPICard icon="🎓" label="Diplômes" value={data.total_diplomas} color={COLORS.gold} />
            <KPICard icon="📝" label="Brouillons" value={data.diplomas_brouillon} color={COLORS.muted} />
            <KPICard icon="✅" label="Validés" value={data.diplomas_valides} color={COLORS.success} />
            <KPICard icon="🖨️" label="Imprimés" value={data.diplomas_imprimes} color={COLORS.accent} />
            <KPICard icon="🏅" label="Remis" value={data.diplomas_remis} color={COLORS.gold} />
          </View>

          <ISTCard style={{ marginTop: 16 }}>
            <Text style={styles.blockTitle}>Actions rapides</Text>
            <View style={styles.quickRow}>
              {canEdit && (
                <>
                  <ISTButton
                    title="➕ Nouvel étudiant"
                    variant="accent"
                    size="sm"
                    onPress={() => onQuickAction?.("new_student")}
                  />
                  <ISTButton
                    title="🎓 Nouveau diplôme"
                    variant="success"
                    size="sm"
                    onPress={() => onQuickAction?.("new_diploma")}
                  />
                  <ISTButton
                    title="📥 Importer (groupe)"
                    variant="gold"
                    size="sm"
                    onPress={() => onQuickAction?.("import")}
                  />
                  <ISTButton
                    title="📦 Vagues PDF"
                    variant="primary"
                    size="sm"
                    onPress={() => onQuickAction?.("waves")}
                  />
                </>
              )}
              <ISTButton
                title="🔍 Vérification QR"
                variant="subtle"
                size="sm"
                onPress={() => onNavigate?.("verify")}
              />
            </View>
          </ISTCard>

          <View style={styles.twoCols}>
            <ISTCard style={styles.colCard}>
              <Text style={styles.blockTitle}>👨‍🎓 Derniers étudiants</Text>
              {(data.recent_students || []).length === 0 ? (
                <EmptyState text="Aucun étudiant récent." />
              ) : (
                data.recent_students.map((s) => (
                  <View key={s.id} style={styles.listRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.rowTitle}>
                        {(s.last_name || "").toUpperCase()} {s.first_name}
                      </Text>
                      <Text style={styles.rowSub}>
                        {s.matricule} • {formatDateFr(s.birth_date)}
                      </Text>
                    </View>
                  </View>
                ))
              )}
            </ISTCard>

            <ISTCard style={styles.colCard}>
              <Text style={styles.blockTitle}>🎓 Derniers diplômes</Text>
              {(data.recent_diplomas || []).length === 0 ? (
                <EmptyState text="Aucun diplôme récent." />
              ) : (
                data.recent_diplomas.map((d) => (
                  <View key={d.id} style={styles.listRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={[styles.rowTitle, { color: COLORS.gold }]}>
                        {d.serial_number}
                      </Text>
                      <Text style={styles.rowSub}>
                        {d.student_name || "—"} • {formatDateFr(d.obtention_date)}
                      </Text>
                    </View>
                    <StatusBadge status={d.status} />
                  </View>
                ))
              )}
            </ISTCard>
          </View>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  kpiGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 12,
  },
  blockTitle: {
    color: COLORS.text,
    fontSize: 15,
    fontWeight: "800",
    marginBottom: 12,
  },
  quickRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  twoCols: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 14,
    marginTop: 16,
  },
  colCard: {
    flexGrow: 1,
    flexBasis: 320,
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
  rowTitle: {
    color: COLORS.text,
    fontSize: 13,
    fontWeight: "700",
  },
  rowSub: {
    color: COLORS.muted,
    fontSize: 11,
    marginTop: 2,
  },
  muted: {
    color: COLORS.muted,
    fontSize: 13,
  },
});
