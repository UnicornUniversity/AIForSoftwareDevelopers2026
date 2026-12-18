import { useState } from "react";
import {
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { ApiClient, ApiError, normalizeBaseUrl, validateBaseUrl } from "../api/client";
import type { StoredSession } from "../storage";
import { colors, radius, spacing } from "../theme";
import AppButton from "../components/AppButton";

interface Props {
  initialApiBaseUrl: string;
  onLoggedIn: (session: StoredSession) => void | Promise<void>;
}

export default function LoginScreen({ initialApiBaseUrl, onLoggedIn }: Props) {
  const [apiUrl, setApiUrl] = useState(initialApiBaseUrl);
  const [accessCode, setAccessCode] = useState("demo-owner");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    Keyboard.dismiss();
    if (!accessCode.trim()) {
      setError("Enter the demo owner access code.");
      return;
    }
    const urlError = validateBaseUrl(apiUrl);
    if (urlError) {
      setError(urlError);
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const baseUrl = normalizeBaseUrl(apiUrl);
      const session = await new ApiClient(baseUrl).login(accessCode.trim());
      await onLoggedIn({ apiBaseUrl: baseUrl, token: session.token });
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Sign-in failed. Check the backend URL and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScrollView
        contentContainerStyle={styles.scroll}
        keyboardShouldPersistTaps="handled"
      >
        <View style={styles.badgeRow}>
          <Text style={styles.demoBadge}>SYNTHETIC DEMO</Text>
        </View>
        <Text style={styles.brand}>MyParcel</Text>
        <Text style={styles.title}>Owner workspace</Text>
        <Text style={styles.lede}>
          Sign in with the demo owner code to manage shipment requests, assign
          carrier capacity and review Partner Scout leads.
        </Text>

        {error ? (
          <View style={styles.alert} accessibilityRole="alert">
            <Text style={styles.alertText}>{error}</Text>
          </View>
        ) : null}

        <View style={styles.card}>
          <View style={styles.field}>
            <Text style={styles.label}>Backend API URL</Text>
            <TextInput
              accessibilityLabel="Backend API URL"
              style={styles.input}
              value={apiUrl}
              onChangeText={setApiUrl}
              placeholder="http://10.0.2.2:8000/api"
              placeholderTextColor={colors.muted}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
              editable={!busy}
            />
            <Text style={styles.hint}>
              In the Android Studio emulator keep the default
              10.0.2.2:8000/api (it maps to the laptop). On a physical phone
              enter the laptop's LAN address, not localhost. Include the /api
              suffix.
            </Text>
          </View>

          <View style={styles.field}>
            <Text style={styles.label}>Demo owner access code</Text>
            <TextInput
              accessibilityLabel="Demo owner access code"
              style={styles.input}
              value={accessCode}
              onChangeText={setAccessCode}
              placeholder="Enter the configured demo code"
              placeholderTextColor={colors.muted}
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
              editable={!busy}
              onSubmitEditing={() => void submit()}
              returnKeyType="go"
            />
            <Text style={styles.hint}>
              Configured on the backend as OWNER_ACCESS_CODE. The default demo
              value is documented in .env.example.
            </Text>
          </View>

          <AppButton
            title="Sign in"
            onPress={() => void submit()}
            loading={busy}
          />
        </View>

        <Text style={styles.footnote}>
          Only a non-sensitive demo token and the API URL are stored on this
          device. No real credentials, customers or freight data are used.
        </Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: {
    flex: 1,
    backgroundColor: colors.navy,
  },
  scroll: {
    flexGrow: 1,
    justifyContent: "center",
    padding: spacing.xl,
    paddingBottom: spacing.xxl,
  },
  badgeRow: {
    alignItems: "flex-start",
    marginBottom: spacing.md,
  },
  demoBadge: {
    color: "#9fd3cc",
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.4,
    borderWidth: 1,
    borderColor: "rgba(159, 211, 204, 0.4)",
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 4,
  },
  brand: {
    color: colors.white,
    fontSize: 18,
    fontWeight: "800",
    letterSpacing: 0.3,
  },
  title: {
    color: colors.white,
    fontSize: 32,
    fontWeight: "800",
    marginTop: spacing.sm,
  },
  lede: {
    color: "rgba(255, 255, 255, 0.78)",
    fontSize: 15,
    lineHeight: 22,
    marginTop: spacing.sm,
    marginBottom: spacing.xl,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    padding: spacing.xl,
    gap: spacing.lg,
  },
  field: {
    gap: spacing.xs,
  },
  label: {
    color: colors.navy,
    fontSize: 14,
    fontWeight: "700",
  },
  input: {
    borderWidth: 1,
    borderColor: colors.lineStrong,
    borderRadius: radius.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    fontSize: 15,
    color: colors.ink,
    backgroundColor: colors.white,
    minHeight: 46,
  },
  hint: {
    color: colors.muted,
    fontSize: 12,
    lineHeight: 17,
  },
  alert: {
    backgroundColor: colors.errorWash,
    borderColor: "#e5b9b5",
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    marginBottom: spacing.lg,
  },
  alertText: {
    color: colors.error,
    fontSize: 14,
    lineHeight: 20,
  },
  footnote: {
    color: "rgba(255, 255, 255, 0.55)",
    fontSize: 12,
    lineHeight: 18,
    marginTop: spacing.lg,
  },
});
