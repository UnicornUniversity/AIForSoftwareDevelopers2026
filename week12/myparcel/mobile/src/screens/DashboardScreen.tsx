import { useCallback, useEffect, useState } from "react";
import {
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { ApiError, type ApiClient } from "../api/client";
import type { Dashboard, ShipmentStatus } from "../api/types";
import AppButton from "../components/AppButton";
import KpiCard from "../components/KpiCard";
import { ErrorState, LoadingState } from "../components/ScreenState";
import { formatDate } from "../lib/format";
import { colors, radius, spacing } from "../theme";

interface Props {
  client: ApiClient;
  onOpenShipments: (filter: ShipmentStatus | "ALL") => void;
  onOpenScout: () => void;
}

function messageForError(caught: unknown): string {
  return caught instanceof ApiError
    ? caught.message
    : "The dashboard could not be loaded.";
}

export default function DashboardScreen({
  client,
  onOpenShipments,
  onOpenScout,
}: Props) {
  const [data, setData] = useState<Dashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    async (mode: "initial" | "refresh") => {
      if (mode === "refresh") {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      try {
        const next = await client.dashboard();
        setData(next);
        setError(null);
      } catch (caught) {
        setError(messageForError(caught));
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [client],
  );

  useEffect(() => {
    void load("initial");
  }, [load]);

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={() => void load("refresh")}
          colors={[colors.teal]}
          tintColor={colors.teal}
        />
      }
    >
      <Text style={styles.eyebrow}>OVERVIEW</Text>
      <Text style={styles.title}>Dashboard</Text>
      <Text style={styles.lede}>
        {data
          ? `Fixed demo date: ${formatDate(data.demo_date)}. Counts come from the backend.`
          : "Loading the owner summary from the backend."}
      </Text>

      {error && data ? (
        <View style={styles.banner} accessibilityRole="alert">
          <Text style={styles.bannerText}>{error}</Text>
        </View>
      ) : null}

      {loading && !data ? (
        <LoadingState message="Loading dashboard…" />
      ) : error && !data ? (
        <ErrorState message={error} onRetry={() => void load("initial")} />
      ) : data ? (
        <>
          <View style={styles.grid}>
            <KpiCard
              label="Pending requests"
              value={data.pending_requests}
              hint="Waiting for capacity"
              onPress={() => onOpenShipments("REQUESTED")}
            />
            <KpiCard
              label="In progress"
              value={data.in_progress}
              hint="Assigned or on the road"
            />
            <KpiCard
              label="Completed"
              value={data.completed}
              hint="Delivered shipments"
              onPress={() => onOpenShipments("DELIVERED")}
            />
            <KpiCard
              label="Partner leads"
              value={data.partner_leads}
              hint="Scout pipeline"
              onPress={onOpenScout}
            />
          </View>

          <View style={styles.actions}>
            <AppButton
              title="Open shipment list"
              onPress={() => onOpenShipments("ALL")}
            />
            <AppButton
              title="Review Scout leads"
              variant="secondary"
              onPress={onOpenScout}
            />
          </View>

          <View style={styles.note}>
            <Text style={styles.noteTitle}>Owner-only area</Text>
            <Text style={styles.noteText}>
              This app stores a demo bearer token and the backend URL on the
              device. It is not production authentication. All shipments and
              carriers are synthetic.
            </Text>
          </View>
        </>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: colors.offWhite,
  },
  content: {
    padding: spacing.xl,
    paddingBottom: spacing.xxl,
  },
  eyebrow: {
    color: colors.teal,
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.3,
  },
  title: {
    color: colors.navy,
    fontSize: 30,
    fontWeight: "800",
    marginTop: spacing.xs,
  },
  lede: {
    color: colors.muted,
    fontSize: 14,
    lineHeight: 21,
    marginTop: spacing.xs,
    marginBottom: spacing.xl,
  },
  grid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    rowGap: spacing.md,
  },
  actions: {
    gap: spacing.sm,
    marginTop: spacing.xl,
  },
  banner: {
    backgroundColor: colors.errorWash,
    borderColor: "#e5b9b5",
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    marginBottom: spacing.lg,
  },
  bannerText: {
    color: colors.error,
    fontSize: 13,
    lineHeight: 19,
  },
  note: {
    backgroundColor: colors.tealWash,
    borderRadius: radius.md,
    padding: spacing.lg,
    marginTop: spacing.xl,
  },
  noteTitle: {
    color: colors.tealDark,
    fontSize: 14,
    fontWeight: "700",
    marginBottom: spacing.xs,
  },
  noteText: {
    color: colors.tealDark,
    fontSize: 13,
    lineHeight: 19,
  },
});
