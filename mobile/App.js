import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import { extractSerial, verifyDiploma } from "./verifier-api.js";

const API_BASE_URL =
  process.env.EXPO_PUBLIC_API_BASE_URL ||
  "https://ist-ga.com/api/v1";

export default function App() {
  const [permission, requestPermission] = useCameraPermissions();
  const [scannerVisible, setScannerVisible] = useState(false);
  const [serial, setSerial] = useState("");
  const [matricule, setMatricule] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!permission?.granted && permission?.canAskAgain) {
      requestPermission();
    }
  }, [permission, requestPermission]);

  async function runVerification(value) {
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const normalizedSerial = extractSerial(value);
      setSerial(normalizedSerial);
      setResult(await verifyDiploma(normalizedSerial, API_BASE_URL, matricule));
    } catch (exception) {
      setError(exception.message);
    } finally {
      setLoading(false);
    }
  }

  function handleBarcode({ data }) {
    setScannerVisible(false);
    runVerification(data);
  }

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="light-content" />
      <ScrollView contentContainerStyle={styles.container}>
        <View style={styles.brand}>
          <Text style={styles.brandText}>IST</Text>
        </View>
        <Text style={styles.eyebrow}>Vérification d'authenticité</Text>
        <Text style={styles.title}>Vérifier un diplôme</Text>
        <Text style={styles.copy}>
          Scannez le QR code ou saisissez le numéro de série. Les données sont
          vérifiées directement dans la base IST.
        </Text>

        {scannerVisible ? (
          <View style={styles.scannerContainer}>
            <CameraView
              style={styles.camera}
              barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
              onBarcodeScanned={handleBarcode}
            />
            <Pressable
              style={styles.cancelButton}
              onPress={() => setScannerVisible(false)}
            >
              <Text style={styles.buttonText}>Fermer la caméra</Text>
            </Pressable>
          </View>
        ) : (
          <Pressable
            style={styles.scanButton}
            onPress={() => {
              if (permission?.granted) {
                setScannerVisible(true);
              } else {
                requestPermission();
              }
            }}
          >
            <Text style={styles.buttonText}>Scanner le QR code</Text>
          </Pressable>
        )}

        <Text style={styles.label}>Numéro de série</Text>
        <TextInput
          style={styles.input}
          value={serial}
          onChangeText={setSerial}
          placeholder="DIP-IST-2026-00001"
          autoCapitalize="characters"
          autoCorrect={false}
        />
        <Text style={[styles.label, { marginTop: 14 }]}>Matricule étudiant</Text>
        <TextInput
          style={styles.input}
          value={matricule}
          onChangeText={setMatricule}
          placeholder="Exemple : 001/2010"
          autoCapitalize="characters"
          autoCorrect={false}
        />
        <Pressable
          style={styles.verifyButton}
          onPress={() => runVerification(serial)}
          disabled={loading}
        >
          <Text style={styles.buttonText}>
            {loading ? "Vérification…" : "Vérifier"}
          </Text>
        </Pressable>

        {loading && <ActivityIndicator color="#C8A951" size="large" />}
        {!!error && (
          <View style={styles.invalidCard}>
            <Text style={styles.invalidTitle}>Vérification impossible</Text>
            <Text style={styles.cardCopy}>{error}</Text>
          </View>
        )}
        {result && (
          <View style={result.valid ? styles.validCard : styles.invalidCard}>
            <Text style={result.valid ? styles.validTitle : styles.invalidTitle}>
              {result.valid ? "Diplôme authentique" : "Diplôme non authentifié"}
            </Text>
            {result.valid ? (
              <>
                <Text style={styles.studentName}>
                  {result.diploma.student_name}
                </Text>
                <Detail label="Numéro" value={result.diploma.serial_number} />
                <Detail
                  label="Matricule"
                  value={result.diploma.matricule || "—"}
                />
                <Detail
                  label="Sexe"
                  value={result.diploma.sexe || result.diploma.gender || "Non renseigné"}
                />
                <Detail label="Filière" value={result.diploma.filiere} />
                <Detail label="Spécialité" value={result.diploma.speciality} />
                <Detail label="Niveau" value={result.diploma.level} />
                <Detail label="Mention" value={result.diploma.mention} />
                <Detail
                  label="Date d'obtention"
                  value={result.diploma.obtention_date || "—"}
                />
                <Detail
                  label="Année académique"
                  value={result.diploma.academic_year}
                />
              </>
            ) : (
              <Text style={styles.cardCopy}>{result.message}</Text>
            )}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function Detail({ label, value }) {
  return (
    <View style={styles.detail}>
      <Text style={styles.detailLabel}>{label}</Text>
      <Text style={styles.detailValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: "#0A1F3F" },
  container: { padding: 24, paddingBottom: 48 },
  brand: {
    width: 54,
    height: 54,
    borderRadius: 16,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#FFFFFF",
  },
  brandText: { color: "#0A1F3F", fontWeight: "900", letterSpacing: 2 },
  eyebrow: {
    marginTop: 24,
    color: "#C8A951",
    fontSize: 12,
    fontWeight: "800",
    letterSpacing: 1,
    textTransform: "uppercase",
  },
  title: { color: "#FFFFFF", fontSize: 34, fontWeight: "900", marginTop: 8 },
  copy: { color: "#CAD5E3", lineHeight: 22, marginTop: 12, marginBottom: 24 },
  scannerContainer: { height: 360, borderRadius: 18, overflow: "hidden" },
  camera: { flex: 1 },
  cancelButton: {
    position: "absolute",
    bottom: 14,
    left: 14,
    right: 14,
    borderRadius: 12,
    padding: 14,
    backgroundColor: "#0A1F3F",
  },
  scanButton: {
    borderRadius: 12,
    padding: 15,
    backgroundColor: "#C8A951",
    alignItems: "center",
    marginBottom: 22,
  },
  label: { color: "#FFFFFF", fontWeight: "700", marginBottom: 8 },
  input: {
    borderRadius: 12,
    padding: 15,
    backgroundColor: "#FFFFFF",
    fontSize: 16,
  },
  verifyButton: {
    borderRadius: 12,
    padding: 15,
    backgroundColor: "#C8A951",
    alignItems: "center",
    marginTop: 12,
  },
  buttonText: { color: "#0A1F3F", fontWeight: "800" },
  validCard: {
    borderRadius: 18,
    padding: 20,
    backgroundColor: "#E7F7EE",
    marginTop: 22,
  },
  invalidCard: {
    borderRadius: 18,
    padding: 20,
    backgroundColor: "#FFF0EE",
    marginTop: 22,
  },
  validTitle: { color: "#16834A", fontSize: 18, fontWeight: "900" },
  invalidTitle: { color: "#B83A31", fontSize: 18, fontWeight: "900" },
  studentName: { color: "#0A1F3F", fontSize: 22, fontWeight: "900", marginTop: 12 },
  cardCopy: { color: "#52667D", lineHeight: 20, marginTop: 8 },
  detail: {
    borderRadius: 10,
    backgroundColor: "rgba(255,255,255,0.75)",
    padding: 10,
    marginTop: 10,
  },
  detailLabel: { color: "#66788D", fontSize: 12 },
  detailValue: { color: "#0A1F3F", fontWeight: "700", marginTop: 3 },
});
