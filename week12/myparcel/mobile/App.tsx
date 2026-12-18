import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  BackHandler,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import {
  SafeAreaProvider,
  useSafeAreaInsets,
} from "react-native-safe-area-context";
import { ApiClient, DEFAULT_API_BASE_URL } from "./src/api/client";
import type { ShipmentStatus } from "./src/api/types";
import {
  clearStoredSession,
  loadStoredSession,
  saveStoredSession,
  type StoredSession,
} from "./src/storage";
import LoginScreen from "./src/screens/LoginScreen";
import DashboardScreen from "./src/screens/DashboardScreen";
import ShipmentsScreen from "./src/screens/ShipmentsScreen";
import ShipmentDetailScreen from "./src/screens/ShipmentDetailScreen";
import ScoutScreen from "./src/screens/ScoutScreen";
import { colors, spacing } from "./src/theme";

type Tab = "dashboard" | "shipments" | "scout";
type ShipmentFilter = ShipmentStatus | "ALL";

const TABS: { key: Tab; label: string }[] = [
  { key: "dashboard", label: "Dashboard" },
  { key: "shipments", label: "Shipments" },
  { key: "scout", label: "Scout" },
];

function SplashScreen() {
  return (
    <View style={styles.splash}>
      <Text style={styles.splashBrand}>MyParcel</Text>
      <ActivityIndicator color={colors.tealWash} size="large" />
      <Text style={styles.splashText}>Opening owner workspace…</Text>
    </View>
  );
}

function Root() {
  const insets = useSafeAreaInsets();
  const [session, setSession] = useState<StoredSession | null | undefined>(
    undefined,
  );
  const [apiUrlHint, setApiUrlHint] = useState(DEFAULT_API_BASE_URL);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [shipmentFilter, setShipmentFilter] =
    useState<ShipmentFilter>("ALL");
  const [detailId, setDetailId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    loadStoredSession()
      .then((stored) => {
        if (!active) {
          return;
        }
        setSession(stored);
        if (stored) {
          setApiUrlHint(stored.apiBaseUrl);
        }
      })
      .catch(() => {
        if (active) {
          setSession(null);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!detailId) {
      return;
    }
    const subscription = BackHandler.addEventListener(
      "hardwareBackPress",
      () => {
        setDetailId(null);
        return true;
      },
    );
    return () => subscription.remove();
  }, [detailId]);

  const handleLoggedIn = useCallback(async (next: StoredSession) => {
    await saveStoredSession(next);
    setApiUrlHint(next.apiBaseUrl);
    setSession(next);
    setTab("dashboard");
    setDetailId(null);
  }, []);

  const signOut = useCallback(async () => {
    await clearStoredSession();
    setSession(null);
    setDetailId(null);
  }, []);

  const confirmSignOut = useCallback(() => {
    Alert.alert(
      "Sign out?",
      "The demo token and API URL will be removed from this device.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Sign out",
          style: "destructive",
          onPress: () => {
            void signOut();
          },
        },
      ],
    );
  }, [signOut]);

  const client = useMemo(
    () =>
      session
        ? new ApiClient(session.apiBaseUrl, session.token)
        : null,
    [session],
  );

  if (session === undefined) {
    return <SplashScreen />;
  }

  if (!session || !client) {
    return (
      <View style={[styles.loginWrap, { paddingTop: insets.top }]}>
        <LoginScreen
          initialApiBaseUrl={apiUrlHint}
          onLoggedIn={handleLoggedIn}
        />
      </View>
    );
  }

  function openShipments(filter: ShipmentFilter) {
    setShipmentFilter(filter);
    setTab("shipments");
    setDetailId(null);
  }

  function openTab(next: Tab) {
    if (next === "shipments") {
      openShipments("ALL");
      return;
    }
    setTab(next);
    setDetailId(null);
  }

  return (
    <View style={styles.app}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <View style={styles.headerInner}>
          <View>
            <Text style={styles.brand}>MyParcel Owner</Text>
            <Text style={styles.brandSub}>SYNTHETIC DEMO</Text>
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Sign out of the demo"
            onPress={confirmSignOut}
            style={({ pressed }) => [
              styles.signOut,
              pressed ? styles.signOutPressed : null,
            ]}
            hitSlop={8}
          >
            <Text style={styles.signOutLabel}>Sign out</Text>
          </Pressable>
        </View>
      </View>

      <View style={styles.body}>
        {detailId ? (
          <ShipmentDetailScreen
            client={client}
            shipmentId={detailId}
            onBack={() => setDetailId(null)}
          />
        ) : tab === "dashboard" ? (
          <DashboardScreen
            client={client}
            onOpenShipments={openShipments}
            onOpenScout={() => openTab("scout")}
          />
        ) : tab === "shipments" ? (
          <ShipmentsScreen
            client={client}
            initialFilter={shipmentFilter}
            onOpenShipment={setDetailId}
          />
        ) : (
          <ScoutScreen client={client} />
        )}
      </View>

      {detailId ? null : (
        <View
          style={[
            styles.tabBar,
            { paddingBottom: Math.max(insets.bottom, spacing.sm) },
          ]}
        >
          {TABS.map((item) => {
            const active = tab === item.key;
            return (
              <Pressable
                key={item.key}
                accessibilityRole="tab"
                accessibilityState={{ selected: active }}
                accessibilityLabel={`${item.label} tab`}
                onPress={() => openTab(item.key)}
                style={({ pressed }) => [
                  styles.tab,
                  pressed ? styles.tabPressed : null,
                ]}
              >
                <View
                  style={[styles.tabDot, active ? styles.tabDotActive : null]}
                />
                <Text style={[styles.tabLabel, active ? styles.tabLabelActive : null]}>
                  {item.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      )}
    </View>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      <Root />
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  splash: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.navy,
    gap: spacing.lg,
  },
  splashBrand: {
    color: colors.white,
    fontSize: 24,
    fontWeight: "800",
  },
  splashText: {
    color: "rgba(255, 255, 255, 0.65)",
    fontSize: 13,
  },
  loginWrap: {
    flex: 1,
    backgroundColor: colors.navy,
  },
  app: {
    flex: 1,
    backgroundColor: colors.offWhite,
  },
  header: {
    backgroundColor: colors.navy,
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.md,
  },
  headerInner: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  brand: {
    color: colors.white,
    fontSize: 17,
    fontWeight: "800",
  },
  brandSub: {
    color: "#9fd3cc",
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 1.2,
    marginTop: 1,
  },
  signOut: {
    minHeight: 44,
    justifyContent: "center",
    paddingHorizontal: spacing.sm,
  },
  signOutPressed: {
    opacity: 0.7,
  },
  signOutLabel: {
    color: colors.white,
    fontSize: 13,
    fontWeight: "700",
  },
  body: {
    flex: 1,
  },
  tabBar: {
    flexDirection: "row",
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderTopColor: colors.line,
    paddingTop: spacing.sm,
    paddingHorizontal: spacing.sm,
  },
  tab: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    minHeight: 48,
    gap: 3,
    borderRadius: 8,
  },
  tabPressed: {
    backgroundColor: colors.offWhite,
  },
  tabDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: "transparent",
  },
  tabDotActive: {
    backgroundColor: colors.teal,
  },
  tabLabel: {
    color: colors.muted,
    fontSize: 12,
    fontWeight: "600",
  },
  tabLabelActive: {
    color: colors.navy,
    fontWeight: "800",
  },
});
