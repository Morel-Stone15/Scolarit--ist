import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from "react-native";
import {
  apiGet,
  clearSession,
  getUser,
  isAuthenticated,
  setOnUnauthorized,
} from "../api.js";
import { ToastBanner } from "./components.jsx";
import ConfigScreen from "./ConfigScreen.jsx";
import DashboardScreen from "./DashboardScreen.jsx";
import DiplomasScreen from "./DiplomasScreen.jsx";
import LoginScreen from "./LoginScreen.jsx";
import StudentsScreen from "./StudentsScreen.jsx";
import { COLORS } from "./theme.js";
import VerifyScreen from "./VerifyScreen.jsx";

function parseHashRoute() {
  const hash = window.location.hash.replace(/^#/, "").trim().toLowerCase();
  if (hash === "verification" || hash === "verify") return "verify";
  if (hash === "login") return "login";
  if (hash === "logiciel" || hash === "app") return "app";
  return isAuthenticated() ? "app" : "login";
}

const NAV_ITEMS = [
  { key: "dashboard", icon: "🏠", label: "Tableau de bord" },
  { key: "students", icon: "👨‍🎓", label: "Étudiants" },
  { key: "diplomas", icon: "🎓", label: "Diplômes" },
  { key: "verify", icon: "🔍", label: "Vérification QR" },
  { key: "config", icon: "⚙️", label: "Configuration" },
];

export default function App() {
  const { width } = useWindowDimensions();
  const isWide = width >= 840;

  const [route, setRoute] = useState(parseHashRoute);
  const [activePage, setActivePage] = useState("dashboard");
  const [user, setUser] = useState(() => getUser());
  const [specialities, setSpecialities] = useState([]);
  const [templates, setTemplates] = useState([]);

  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  const [newStudentSignal, setNewStudentSignal] = useState(0);
  const [diplomaAction, setDiplomaAction] = useState(null);

  const showToast = useCallback((message, type = "info", duration = 4200) => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setToast({ message: String(message || ""), type });
    toastTimerRef.current = setTimeout(() => {
      setToast(null);
    }, duration);
  }, []);

  const loadMeta = useCallback(async () => {
    try {
      const [specs, tpls] = await Promise.all([
        apiGet("/specialities"),
        apiGet("/templates"),
      ]);
      setSpecialities(Array.isArray(specs) ? specs : []);
      setTemplates(Array.isArray(tpls) ? tpls : []);
    } catch {
      // ignore meta errors if offline
    }
  }, []);

  useEffect(() => {
    const onHash = () => setRoute(parseHashRoute());
    window.addEventListener("hashchange", onHash);
    setOnUnauthorized(() => {
      setUser(null);
      showToast("Session expirée. Veuillez vous reconnecter.", "error");
      window.location.hash = "#login";
      setRoute("login");
    });
    return () => {
      window.removeEventListener("hashchange", onHash);
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    };
  }, [showToast]);

  useEffect(() => {
    if (route === "app" && isAuthenticated()) {
      setUser(getUser());
      loadMeta();
    }
  }, [route, loadMeta]);

  const role = String(user?.role || "").toUpperCase();
  const isSuperAdmin = role === "SUPER_ADMIN";
  const isAdmin = role === "SUPER_ADMIN" || role === "ADMIN";
  const canEdit = isAdmin || role === "SCOLARITE";
  const canValidate = isAdmin || role === "VALIDATEUR";

  function goRoute(next) {
    window.location.hash =
      next === "verify" ? "#verification" : next === "app" ? "#logiciel" : "#login";
    setRoute(next);
  }

  function handleLogout() {
    clearSession();
    setUser(null);
    setActivePage("dashboard");
    showToast("Déconnexion réussie.", "info");
    goRoute("login");
  }

  function handleQuickAction(actionType) {
    if (actionType === "new_student") {
      setActivePage("students");
      setNewStudentSignal((n) => n + 1);
    } else if (actionType === "new_diploma") {
      setActivePage("diplomas");
      setDiplomaAction({ type: "new_diploma", student: null });
    } else if (actionType === "import") {
      setActivePage("diplomas");
      setDiplomaAction({ type: "import" });
    } else if (actionType === "waves") {
      setActivePage("diplomas");
      setDiplomaAction({ type: "waves" });
    }
  }

  // Public views: Login or Public Verification / Student Portal
  if (route !== "app" || !isAuthenticated()) {
    const publicMode = route === "verify" ? "verify" : "login";
    return (
      <View style={styles.root}>
        <View style={styles.publicTopbar}>
          <View style={styles.brandRow}>
            <View style={styles.brandMarkSm}>
              <Text style={styles.brandMarkSmText}>IST</Text>
            </View>
            <Text style={styles.brandTitle}>IST Diplômes</Text>
          </View>
          <View style={styles.topLinks}>
            <Pressable
              onPress={() => goRoute(isAuthenticated() ? "app" : "login")}
              style={[
                styles.topLink,
                publicMode === "login" && styles.topLinkActive,
              ]}
            >
              <Text
                style={[
                  styles.topLinkText,
                  publicMode === "login" && styles.topLinkTextActive,
                ]}
              >
                🎓 Logiciel Scolarité
              </Text>
            </Pressable>
            <Pressable
              onPress={() => goRoute("verify")}
              style={[
                styles.topLink,
                publicMode === "verify" && styles.topLinkActive,
              ]}
            >
              <Text
                style={[
                  styles.topLinkText,
                  publicMode === "verify" && styles.topLinkTextActive,
                ]}
              >
                🔍 Vérification publique
              </Text>
            </Pressable>
          </View>
        </View>

        <View style={{ flex: 1 }}>
          {publicMode === "verify" ? (
            <VerifyScreen embedded={false} />
          ) : (
            <LoginScreen
              onLoginSuccess={() => {
                setUser(getUser());
                setActivePage("dashboard");
                goRoute("app");
              }}
              onGoVerify={() => goRoute("verify")}
              showToast={showToast}
            />
          )}
        </View>

        <ToastBanner toast={toast} onDismiss={() => setToast(null)} />
      </View>
    );
  }

  // Authenticated Workspace
  const pageContent = (
    <>
      {activePage === "dashboard" && (
        <DashboardScreen
          onNavigate={setActivePage}
          onQuickAction={handleQuickAction}
          canEdit={canEdit}
          showToast={showToast}
        />
      )}
      {activePage === "students" && (
        <StudentsScreen
          specialities={specialities}
          canEdit={canEdit}
          isAdmin={isAdmin}
          openNewSignal={newStudentSignal}
          onCreateDiploma={(student) => {
            setActivePage("diplomas");
            setDiplomaAction({ type: "new_diploma", student });
          }}
          showToast={showToast}
        />
      )}
      {activePage === "diplomas" && (
        <DiplomasScreen
          specialities={specialities}
          templates={templates}
          canEdit={canEdit}
          canValidate={canValidate}
          isAdmin={isAdmin}
          initialAction={diplomaAction}
          clearInitialAction={() => setDiplomaAction(null)}
          showToast={showToast}
        />
      )}
      {activePage === "verify" && <VerifyScreen embedded />}
      {activePage === "config" && (
        <ConfigScreen
          specialities={specialities}
          templates={templates}
          canEdit={canEdit}
          isAdmin={isAdmin}
          isSuperAdmin={isSuperAdmin}
          onMetaChanged={loadMeta}
          onUserNameChanged={(fullName) =>
            setUser((prev) => ({ ...(prev || {}), full_name: fullName }))
          }
          showToast={showToast}
        />
      )}
    </>
  );

  return (
    <View style={[styles.root, isWide && styles.rootWide]}>
      {isWide ? (
        <View style={styles.sidebar}>
          <View style={styles.sidebarBrand}>
            <View style={styles.brandCircle}>
              <Text style={styles.brandCircleText}>IST</Text>
            </View>
            <Text style={styles.sidebarTitle}>IST Diplômes</Text>
            <Text style={styles.sidebarUser} numberOfLines={1}>
              {user?.full_name || "Utilisateur"}
            </Text>
            <Text style={styles.sidebarRole}>{role || "LECTEUR"}</Text>
          </View>

          <View style={styles.sep} />

          <View style={{ flex: 1, gap: 4 }}>
            {NAV_ITEMS.map((item) => {
              const active = activePage === item.key;
              return (
                <Pressable
                  key={item.key}
                  onPress={() => setActivePage(item.key)}
                  style={({ hovered }) => [
                    styles.navBtn,
                    active && styles.navBtnActive,
                    hovered && !active && styles.navBtnHover,
                  ]}
                >
                  <Text style={styles.navIcon}>{item.icon}</Text>
                  <Text
                    style={[
                      styles.navLabel,
                      active && styles.navLabelActive,
                    ]}
                  >
                    {item.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <View style={styles.sep} />

          <Pressable
            onPress={() => goRoute("verify")}
            style={styles.sidebarFooterBtn}
          >
            <Text style={styles.sidebarFooterText}>🌐 Page publique</Text>
          </Pressable>

          <Pressable
            onPress={handleLogout}
            style={[styles.sidebarFooterBtn, styles.logoutBtn]}
          >
            <Text style={[styles.sidebarFooterText, { color: "#F1948A" }]}>
              🚪 Déconnexion
            </Text>
          </Pressable>
        </View>
      ) : (
        <View style={styles.mobileHeader}>
          <View style={styles.mobileTopRow}>
            <View style={styles.brandRow}>
              <View style={styles.brandMarkSm}>
                <Text style={styles.brandMarkSmText}>IST</Text>
              </View>
              <View>
                <Text style={styles.brandTitle}>IST Diplômes</Text>
                <Text style={styles.mobileUser}>{user?.full_name || ""}</Text>
              </View>
            </View>
            <Pressable onPress={handleLogout} style={styles.mobileLogoutBtn}>
              <Text style={{ color: "#F1948A", fontSize: 12, fontWeight: "700" }}>
                Déconnexion
              </Text>
            </Pressable>
          </View>

          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.mobileNavRow}
          >
            {NAV_ITEMS.map((item) => {
              const active = activePage === item.key;
              return (
                <Pressable
                  key={item.key}
                  onPress={() => setActivePage(item.key)}
                  style={[
                    styles.mobileNavBtn,
                    active && styles.mobileNavBtnActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.mobileNavText,
                      active && styles.mobileNavTextActive,
                    ]}
                  >
                    {item.icon} {item.label}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </View>
      )}

      <ScrollView
        style={styles.mainScroll}
        contentContainerStyle={[
          styles.mainContent,
          !isWide && { padding: 14 },
        ]}
      >
        {pageContent}
      </ScrollView>

      <ToastBanner toast={toast} onDismiss={() => setToast(null)} />
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: COLORS.bgDark,
  },
  rootWide: {
    flexDirection: "row",
  },
  publicTopbar: {
    backgroundColor: COLORS.bgMid,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    paddingHorizontal: 18,
    paddingVertical: 10,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 10,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  brandMarkSm: {
    width: 34,
    height: 34,
    borderRadius: 9,
    backgroundColor: COLORS.primary,
    borderWidth: 1.5,
    borderColor: COLORS.gold,
    alignItems: "center",
    justifyContent: "center",
  },
  brandMarkSmText: {
    color: COLORS.gold,
    fontSize: 11,
    fontWeight: "900",
    letterSpacing: 1,
  },
  brandTitle: {
    color: COLORS.text,
    fontSize: 15,
    fontWeight: "800",
  },
  topLinks: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  topLink: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.bgCard,
  },
  topLinkActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.gold,
  },
  topLinkText: {
    color: COLORS.muted,
    fontSize: 12,
    fontWeight: "700",
  },
  topLinkTextActive: {
    color: COLORS.gold,
  },
  sidebar: {
    width: 240,
    backgroundColor: COLORS.bgMid,
    borderRightWidth: 1,
    borderRightColor: COLORS.border,
    paddingHorizontal: 12,
    paddingVertical: 18,
  },
  sidebarBrand: {
    alignItems: "center",
    paddingVertical: 6,
  },
  brandCircle: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: COLORS.primary,
    borderWidth: 2,
    borderColor: COLORS.gold,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 8,
  },
  brandCircleText: {
    color: COLORS.gold,
    fontSize: 17,
    fontWeight: "900",
    letterSpacing: 1.5,
  },
  sidebarTitle: {
    color: COLORS.text,
    fontSize: 15,
    fontWeight: "800",
  },
  sidebarUser: {
    color: COLORS.muted,
    fontSize: 11,
    marginTop: 3,
  },
  sidebarRole: {
    color: COLORS.gold,
    fontSize: 10,
    fontWeight: "800",
    marginTop: 2,
    letterSpacing: 0.6,
  },
  sep: {
    height: 1,
    backgroundColor: COLORS.border,
    marginVertical: 12,
  },
  navBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 12,
    paddingVertical: 11,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: "transparent",
  },
  navBtnActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.gold,
  },
  navBtnHover: {
    backgroundColor: COLORS.bgCard,
  },
  navIcon: {
    fontSize: 15,
  },
  navLabel: {
    color: COLORS.muted,
    fontSize: 13,
    fontWeight: "600",
  },
  navLabelActive: {
    color: COLORS.gold,
    fontWeight: "700",
  },
  sidebarFooterBtn: {
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: 8,
    backgroundColor: COLORS.bgCard,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 6,
    alignItems: "center",
  },
  logoutBtn: {
    backgroundColor: "rgba(231, 76, 60, 0.14)",
    borderColor: "rgba(231, 76, 60, 0.45)",
    marginBottom: 0,
  },
  sidebarFooterText: {
    color: COLORS.text,
    fontSize: 12,
    fontWeight: "700",
  },
  mobileHeader: {
    backgroundColor: COLORS.bgMid,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    paddingTop: 10,
  },
  mobileTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 14,
    paddingBottom: 8,
  },
  mobileUser: {
    color: COLORS.muted,
    fontSize: 10,
  },
  mobileLogoutBtn: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 7,
    backgroundColor: "rgba(231, 76, 60, 0.15)",
    borderWidth: 1,
    borderColor: "rgba(231, 76, 60, 0.45)",
  },
  mobileNavRow: {
    paddingHorizontal: 12,
    paddingBottom: 10,
    gap: 6,
  },
  mobileNavBtn: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 8,
    backgroundColor: COLORS.bgCard,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  mobileNavBtnActive: {
    backgroundColor: COLORS.primary,
    borderColor: COLORS.gold,
  },
  mobileNavText: {
    color: COLORS.muted,
    fontSize: 12,
    fontWeight: "700",
  },
  mobileNavTextActive: {
    color: COLORS.gold,
  },
  mainScroll: {
    flex: 1,
    backgroundColor: COLORS.bgDark,
  },
  mainContent: {
    padding: 24,
    paddingBottom: 48,
    maxWidth: 1320,
    width: "100%",
    alignSelf: "center",
  },
});
