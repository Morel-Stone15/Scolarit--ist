import React, { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { STATUS_LABELS } from "../api.js";
import { COLORS, STATUS_COLORS, TYPE_COLORS } from "./theme.js";

export function ISTCard({ children, style }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function ISTButton({
  title,
  onPress,
  variant = "primary",
  size = "md",
  disabled = false,
  loading = false,
  style,
  textStyle,
  fullWidth = false,
}) {
  const palette = useMemo(() => {
    switch (variant) {
      case "gold":
        return { bg: COLORS.gold, border: COLORS.goldDark, text: COLORS.goldText };
      case "accent":
        return { bg: COLORS.accent, border: "#246D8B", text: COLORS.white };
      case "success":
        return { bg: COLORS.success, border: "#1E8449", text: COLORS.white };
      case "danger":
        return { bg: COLORS.danger, border: "#B03A2E", text: COLORS.white };
      case "warning":
        return { bg: COLORS.warning, border: "#C87F0A", text: COLORS.goldText };
      case "ghost":
        return { bg: "transparent", border: COLORS.border, text: COLORS.text };
      case "subtle":
        return { bg: COLORS.bgMid, border: COLORS.border, text: COLORS.text };
      case "primary":
      default:
        return { bg: COLORS.primary, border: COLORS.borderLight, text: COLORS.white };
    }
  }, [variant]);

  const isDisabled = disabled || loading;

  return (
    <Pressable
      onPress={isDisabled ? undefined : onPress}
      disabled={isDisabled}
      style={({ pressed, hovered }) => [
        styles.button,
        size === "sm" && styles.buttonSm,
        size === "xs" && styles.buttonXs,
        fullWidth && styles.fullWidth,
        {
          backgroundColor: palette.bg,
          borderColor: palette.border,
          opacity: isDisabled ? 0.5 : pressed ? 0.84 : hovered ? 0.92 : 1,
        },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator size="small" color={palette.text} />
      ) : (
        <Text
          numberOfLines={1}
          style={[
            styles.buttonText,
            size === "sm" && styles.buttonTextSm,
            size === "xs" && styles.buttonTextXs,
            { color: palette.text },
            textStyle,
          ]}
        >
          {title}
        </Text>
      )}
    </Pressable>
  );
}

export function ISTInput({
  label,
  value,
  onChangeText,
  placeholder,
  secureTextEntry = false,
  multiline = false,
  numberOfLines = 1,
  keyboardType = "default",
  autoCapitalize = "none",
  editable = true,
  onSubmitEditing,
  style,
  inputStyle,
  helper,
}) {
  return (
    <View style={[styles.fieldWrap, style]}>
      {!!label && <Text style={styles.fieldLabel}>{label}</Text>}
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={COLORS.muted}
        secureTextEntry={secureTextEntry}
        multiline={multiline}
        numberOfLines={multiline ? numberOfLines : 1}
        keyboardType={keyboardType}
        autoCapitalize={autoCapitalize}
        editable={editable}
        onSubmitEditing={onSubmitEditing}
        style={[
          styles.input,
          multiline && { minHeight: Math.max(76, numberOfLines * 22), textAlignVertical: "top" },
          !editable && { opacity: 0.65 },
          inputStyle,
        ]}
      />
      {!!helper && <Text style={styles.fieldHelper}>{helper}</Text>}
    </View>
  );
}

/**
 * Pure React Native dropdown picker backed by a Modal + ScrollView (no HTML <select>).
 */
export function ISTPicker({
  label,
  value,
  options = [],
  onSelect,
  placeholder = "Sélectionner…",
  searchable = false,
  disabled = false,
  style,
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  const normalizedOptions = useMemo(
    () =>
      options.map((opt) =>
        typeof opt === "string"
          ? { value: opt, label: opt }
          : { value: opt.value, label: opt.label ?? String(opt.value) },
      ),
    [options],
  );

  const selectedLabel = useMemo(() => {
    const match = normalizedOptions.find((o) => String(o.value) === String(value));
    return match ? match.label : placeholder;
  }, [normalizedOptions, value, placeholder]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return normalizedOptions;
    return normalizedOptions.filter(
      (o) =>
        o.label.toLowerCase().includes(q) ||
        String(o.value).toLowerCase().includes(q),
    );
  }, [normalizedOptions, query]);

  return (
    <View style={[styles.fieldWrap, style]}>
      {!!label && <Text style={styles.fieldLabel}>{label}</Text>}
      <Pressable
        disabled={disabled}
        onPress={() => {
          setQuery("");
          setOpen(true);
        }}
        style={({ hovered }) => [
          styles.pickerTrigger,
          hovered && !disabled && { borderColor: COLORS.accent },
          disabled && { opacity: 0.55 },
        ]}
      >
        <Text
          numberOfLines={1}
          style={[
            styles.pickerText,
            (value === "" || value === undefined || value === null) && { color: COLORS.muted },
          ]}
        >
          {selectedLabel}
        </Text>
        <Text style={styles.pickerArrow}>▾</Text>
      </Pressable>

      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <Pressable style={styles.modalBackdrop} onPress={() => setOpen(false)}>
          <Pressable style={styles.pickerSheet} onPress={() => {}}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>{label || "Choisir une option"}</Text>
              <Pressable onPress={() => setOpen(false)} style={styles.modalCloseBtn}>
                <Text style={styles.modalCloseText}>✕</Text>
              </Pressable>
            </View>
            {searchable && (
              <View style={{ paddingHorizontal: 14, paddingTop: 10 }}>
                <TextInput
                  value={query}
                  onChangeText={setQuery}
                  placeholder="Rechercher…"
                  placeholderTextColor={COLORS.muted}
                  style={styles.input}
                  autoFocus
                />
              </View>
            )}
            <ScrollView style={{ maxHeight: 340 }} contentContainerStyle={{ padding: 10 }}>
              {filtered.length === 0 ? (
                <Text style={[styles.mutedText, { textAlign: "center", padding: 18 }]}>
                  Aucun élément correspondant.
                </Text>
              ) : (
                filtered.map((opt) => {
                  const active = String(opt.value) === String(value);
                  return (
                    <Pressable
                      key={String(opt.value)}
                      onPress={() => {
                        setOpen(false);
                        onSelect(opt.value);
                      }}
                      style={({ hovered }) => [
                        styles.pickerItem,
                        active && styles.pickerItemActive,
                        hovered && !active && { backgroundColor: COLORS.bgCard },
                      ]}
                    >
                      <Text
                        style={[
                          styles.pickerItemText,
                          active && { color: COLORS.gold, fontWeight: "700" },
                        ]}
                      >
                        {opt.label}
                      </Text>
                      {active && <Text style={{ color: COLORS.gold, fontWeight: "700" }}>✓</Text>}
                    </Pressable>
                  );
                })
              )}
            </ScrollView>
          </Pressable>
        </Pressable>
      </Modal>
    </View>
  );
}

export function ISTCheckbox({ label, checked, onChange, style }) {
  return (
    <Pressable
      onPress={() => onChange(!checked)}
      style={[styles.checkboxRow, style]}
    >
      <View style={[styles.checkboxBox, checked && styles.checkboxBoxChecked]}>
        {checked && <Text style={styles.checkboxMark}>✓</Text>}
      </View>
      <Text style={styles.checkboxLabel}>{label}</Text>
    </Pressable>
  );
}

export function StatusBadge({ status }) {
  const key = String(status || "").toUpperCase();
  const palette = STATUS_COLORS[key] || STATUS_COLORS.BROUILLON;
  return (
    <View
      style={[
        styles.badge,
        { backgroundColor: palette.bg, borderColor: palette.border },
      ]}
    >
      <Text style={[styles.badgeText, { color: palette.text }]}>
        {STATUS_LABELS[key] || key || "—"}
      </Text>
    </View>
  );
}

export function TypeBadge({ type }) {
  const key = String(type || "AUTRES").toUpperCase();
  const bg = TYPE_COLORS[key] || TYPE_COLORS.AUTRES;
  return (
    <View style={[styles.typeBadge, { backgroundColor: bg }]}>
      <Text
        style={[
          styles.typeBadgeText,
          { color: key === "MASTER" ? COLORS.goldText : COLORS.white },
        ]}
      >
        {key}
      </Text>
    </View>
  );
}

export function ISTModal({
  visible,
  title,
  onClose,
  children,
  footer,
  maxWidth = 680,
}) {
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <View style={styles.modalBackdrop}>
        <View style={[styles.modalContainer, { maxWidth }]}>
          <View style={styles.modalHeader}>
            <Text style={styles.modalTitle} numberOfLines={2}>
              {title}
            </Text>
            <Pressable onPress={onClose} style={styles.modalCloseBtn}>
              <Text style={styles.modalCloseText}>✕</Text>
            </Pressable>
          </View>
          <ScrollView
            style={styles.modalBody}
            contentContainerStyle={styles.modalBodyContent}
          >
            {children}
          </ScrollView>
          {!!footer && <View style={styles.modalFooter}>{footer}</View>}
        </View>
      </View>
    </Modal>
  );
}

export function PasswordModal({
  visible,
  title,
  prompt,
  confirmLabel = "Confirmer",
  confirmVariant = "danger",
  onCancel,
  onConfirm,
}) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  const handleConfirm = async () => {
    if (!password.trim()) return;
    setBusy(true);
    try {
      await onConfirm(password);
      setPassword("");
    } finally {
      setBusy(false);
    }
  };

  const handleClose = () => {
    setPassword("");
    onCancel();
  };

  return (
    <ISTModal
      visible={visible}
      title={title}
      onClose={handleClose}
      maxWidth={460}
      footer={
        <View style={styles.footerRow}>
          <ISTButton title="Annuler" variant="ghost" onPress={handleClose} disabled={busy} />
          <ISTButton
            title={confirmLabel}
            variant={confirmVariant}
            onPress={handleConfirm}
            loading={busy}
            disabled={!password.trim()}
          />
        </View>
      }
    >
      <Text style={[styles.mutedText, { marginBottom: 14, lineHeight: 20 }]}>{prompt}</Text>
      <ISTInput
        label="Mot de passe administrateur"
        value={password}
        onChangeText={setPassword}
        placeholder="••••••••"
        secureTextEntry
        onSubmitEditing={handleConfirm}
      />
    </ISTModal>
  );
}

export function ConfirmModal({
  visible,
  title,
  message,
  confirmLabel = "Confirmer",
  confirmVariant = "success",
  onCancel,
  onConfirm,
  loading = false,
}) {
  return (
    <ISTModal
      visible={visible}
      title={title}
      onClose={onCancel}
      maxWidth={460}
      footer={
        <View style={styles.footerRow}>
          <ISTButton title="Annuler" variant="ghost" onPress={onCancel} disabled={loading} />
          <ISTButton
            title={confirmLabel}
            variant={confirmVariant}
            onPress={onConfirm}
            loading={loading}
          />
        </View>
      }
    >
      <Text style={{ color: COLORS.text, fontSize: 14, lineHeight: 21 }}>{message}</Text>
    </ISTModal>
  );
}

export function ToastBanner({ toast, onDismiss }) {
  if (!toast) return null;
  const color =
    toast.type === "success"
      ? COLORS.success
      : toast.type === "error"
      ? COLORS.danger
      : COLORS.accent;
  return (
    <Pressable onPress={onDismiss} style={[styles.toast, { borderLeftColor: color }]}>
      <Text style={styles.toastText}>{toast.message}</Text>
      <Text style={styles.toastClose}>✕</Text>
    </Pressable>
  );
}

export function KPICard({ icon, label, value, color = COLORS.gold }) {
  return (
    <ISTCard style={styles.kpiCard}>
      <Text style={[styles.kpiIcon, { color }]}>{icon}</Text>
      <Text style={[styles.kpiValue, { color }]}>{String(value ?? 0)}</Text>
      <Text style={styles.kpiLabel}>{label}</Text>
    </ISTCard>
  );
}

export function SectionHeader({ title, subtitle, right }) {
  return (
    <View style={styles.pageHead}>
      <View style={{ flex: 1, minWidth: 200 }}>
        <Text style={styles.pageTitle}>{title}</Text>
        {!!subtitle && <Text style={styles.pageSubtitle}>{subtitle}</Text>}
      </View>
      {!!right && <View style={styles.pageHeadRight}>{right}</View>}
    </View>
  );
}

export function EmptyState({ text }) {
  return (
    <View style={styles.emptyState}>
      <Text style={styles.emptyText}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.bgCard,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 12,
    padding: 16,
  },
  button: {
    minHeight: 38,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 8,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
    flexDirection: "row",
  },
  buttonSm: {
    minHeight: 32,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 7,
  },
  buttonXs: {
    minHeight: 28,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  fullWidth: {
    width: "100%",
  },
  buttonText: {
    fontSize: 13,
    fontWeight: "700",
  },
  buttonTextSm: {
    fontSize: 12,
  },
  buttonTextXs: {
    fontSize: 11,
  },
  fieldWrap: {
    marginBottom: 12,
  },
  fieldLabel: {
    color: COLORS.muted,
    fontSize: 12,
    fontWeight: "600",
    marginBottom: 5,
  },
  fieldHelper: {
    color: COLORS.muted,
    fontSize: 11,
    marginTop: 4,
  },
  input: {
    backgroundColor: COLORS.bgInput,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 9,
    color: COLORS.text,
    fontSize: 13,
    minHeight: 38,
  },
  pickerTrigger: {
    backgroundColor: COLORS.bgInput,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 9,
    minHeight: 38,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
  },
  pickerText: {
    color: COLORS.text,
    fontSize: 13,
    flex: 1,
  },
  pickerArrow: {
    color: COLORS.muted,
    fontSize: 12,
  },
  pickerSheet: {
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.borderLight,
    borderRadius: 12,
    width: "100%",
    maxWidth: 440,
    overflow: "hidden",
  },
  pickerItem: {
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: 8,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 2,
  },
  pickerItemActive: {
    backgroundColor: "rgba(200, 169, 81, 0.14)",
  },
  pickerItemText: {
    color: COLORS.text,
    fontSize: 13,
    flex: 1,
  },
  checkboxRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  checkboxBox: {
    width: 18,
    height: 18,
    borderRadius: 4,
    borderWidth: 1.5,
    borderColor: COLORS.borderLight,
    backgroundColor: COLORS.bgInput,
    alignItems: "center",
    justifyContent: "center",
  },
  checkboxBoxChecked: {
    backgroundColor: COLORS.success,
    borderColor: COLORS.success,
  },
  checkboxMark: {
    color: COLORS.white,
    fontSize: 12,
    fontWeight: "900",
    lineHeight: 14,
  },
  checkboxLabel: {
    color: COLORS.text,
    fontSize: 12,
    flexShrink: 1,
  },
  badge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    borderWidth: 1,
    alignSelf: "flex-start",
  },
  badgeText: {
    fontSize: 10,
    fontWeight: "700",
    letterSpacing: 0.3,
  },
  typeBadge: {
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 5,
    alignSelf: "flex-start",
  },
  typeBadgeText: {
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 0.4,
  },
  modalBackdrop: {
    flex: 1,
    backgroundColor: COLORS.overlay,
    justifyContent: "center",
    alignItems: "center",
    padding: 16,
  },
  modalContainer: {
    width: "100%",
    maxHeight: "90%",
    backgroundColor: COLORS.bgDark,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: COLORS.borderLight,
    overflow: "hidden",
    display: "flex",
  },
  modalHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 18,
    paddingVertical: 14,
    backgroundColor: COLORS.bgMid,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    gap: 12,
  },
  modalTitle: {
    color: COLORS.text,
    fontSize: 16,
    fontWeight: "700",
    flex: 1,
  },
  modalCloseBtn: {
    width: 30,
    height: 30,
    borderRadius: 15,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: COLORS.bgCard,
  },
  modalCloseText: {
    color: COLORS.muted,
    fontSize: 14,
    fontWeight: "700",
  },
  modalBody: {
    flexGrow: 0,
    flexShrink: 1,
  },
  modalBodyContent: {
    padding: 18,
  },
  modalFooter: {
    paddingHorizontal: 18,
    paddingVertical: 12,
    backgroundColor: COLORS.bgMid,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  footerRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8,
  },
  toast: {
    position: "fixed",
    right: 18,
    bottom: 18,
    zIndex: 9999,
    maxWidth: 420,
    backgroundColor: COLORS.bgMid,
    borderWidth: 1,
    borderColor: COLORS.borderLight,
    borderLeftWidth: 4,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    shadowColor: "#000",
    shadowOpacity: 0.35,
    shadowRadius: 10,
  },
  toastText: {
    color: COLORS.text,
    fontSize: 13,
    fontWeight: "600",
    flex: 1,
  },
  toastClose: {
    color: COLORS.muted,
    fontSize: 13,
    fontWeight: "700",
  },
  kpiCard: {
    flexGrow: 1,
    flexBasis: 150,
    alignItems: "center",
    paddingVertical: 18,
    paddingHorizontal: 12,
    gap: 4,
  },
  kpiIcon: {
    fontSize: 22,
  },
  kpiValue: {
    fontSize: 28,
    fontWeight: "800",
  },
  kpiLabel: {
    color: COLORS.muted,
    fontSize: 11,
    fontWeight: "600",
  },
  pageHead: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 12,
    marginBottom: 18,
  },
  pageTitle: {
    color: COLORS.text,
    fontSize: 22,
    fontWeight: "800",
  },
  pageSubtitle: {
    color: COLORS.muted,
    fontSize: 13,
    marginTop: 3,
  },
  pageHeadRight: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8,
  },
  emptyState: {
    paddingVertical: 36,
    paddingHorizontal: 16,
    alignItems: "center",
    justifyContent: "center",
  },
  emptyText: {
    color: COLORS.muted,
    fontSize: 13,
    textAlign: "center",
  },
  mutedText: {
    color: COLORS.muted,
    fontSize: 13,
  },
});
