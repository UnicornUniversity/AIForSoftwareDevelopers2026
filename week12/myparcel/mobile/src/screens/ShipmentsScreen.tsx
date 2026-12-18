import { useCallback, useEffect, useRef, useState } from "react";
import {
  FlatList,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { ApiError, type ApiClient } from "../api/client";
import type { Shipment, ShipmentStatus } from "../api/types";
import { EmptyState, ErrorState, LoadingState } from "../components/ScreenState";
import StatusBadge from "../components/StatusBadge";
import { formatDate, formatVolume } from "../lib/format";
import { FILTER_OPTIONS } from "../lib/status";
import { colors, radius, spacing } from "../theme";

interface Props {
  client: ApiClient;
  onOpenShipment: (shipmentId: string) => void;
  initialFilter?: Filter;
}

type Filter = ShipmentStatus | "ALL";

function messageForError(caught: unknown): string {
  return caught instanceof ApiError
    ? caught.message
    : "The shipment list could not be loaded.";
}

export default function ShipmentsScreen({
  client,
  onOpenShipment,
  initialFilter = "ALL",
}: Props) {
  const [filter, setFilter] = useState<Filter>(initialFilter);
  const [items, setItems] = useState<Shipment[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestSequence = useRef(0);

  const load = useCallback(
    async (mode: "initial" | "refresh") => {
      const sequence = ++requestSequence.current;
      if (mode === "refresh") {
        setRefreshing(true);
      } else {
        setLoading(true);
        setItems(null);
      }
      try {
        const result = await client.listShipments(
          filter === "ALL" ? undefined : filter,
        );
        if (sequence === requestSequence.current) {
          setItems(result.items);
          setError(null);
        }
      } catch (caught) {
        if (sequence === requestSequence.current) {
          setError(messageForError(caught));
        }
      } finally {
        if (sequence === requestSequence.current) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    },
    [client, filter],
  );

  useEffect(() => {
    void load("initial");
  }, [load]);

  return (
    <View style={styles.screen}>
      <View style={styles.header}>
        <Text style={styles.eyebrow}>OPERATIONS</Text>
        <Text style={styles.title}>Shipments</Text>
        <Text style={styles.lede}>
          Filter by status and open a shipment to assign capacity or update its
          state.
        </Text>
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.chips}
          accessibilityRole="tablist"
        >
          {FILTER_OPTIONS.map((option) => {
            const active = filter === option.value;
            return (
              <Pressable
                key={option.value}
                accessibilityRole="tab"
                accessibilityState={{ selected: active }}
                onPress={() => setFilter(option.value)}
                style={({ pressed }) => [
                  styles.chip,
                  active ? styles.chipActive : null,
                  pressed ? styles.chipPressed : null,
                ]}
              >
                <Text
                  style={[styles.chipLabel, active ? styles.chipLabelActive : null]}
                >
                  {option.label}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      {error && items ? (
        <View style={styles.banner} accessibilityRole="alert">
          <Text style={styles.bannerText}>{error}</Text>
        </View>
      ) : null}

      {loading && !items ? (
        <LoadingState message="Loading shipments…" />
      ) : error && !items ? (
        <ErrorState message={error} onRetry={() => void load("initial")} />
      ) : (
        <FlatList
          data={items ?? []}
          keyExtractor={(item) => item.id}
          contentContainerStyle={
            items && items.length === 0 ? styles.emptyList : styles.list
          }
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => void load("refresh")}
              colors={[colors.teal]}
              tintColor={colors.teal}
            />
          }
          ListHeaderComponent={
            items && items.length > 0 ? (
              <Text style={styles.count}>
                {items.length} shipment{items.length === 1 ? "" : "s"}
              </Text>
            ) : undefined
          }
          ListEmptyComponent={
            <EmptyState
              title="No shipments in this filter"
              message="Choose another status or refresh the list."
            />
          }
          renderItem={({ item }) => (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`${item.reference}, ${item.origin} to ${item.destination}, status ${item.status}`}
              onPress={() => onOpenShipment(item.id)}
              style={({ pressed }) => [
                styles.row,
                pressed ? styles.rowPressed : null,
              ]}
            >
              <View style={styles.rowBody}>
                <Text style={styles.reference}>{item.reference}</Text>
                <Text style={styles.route}>
                  {item.origin} → {item.destination}
                </Text>
                <Text style={styles.meta}>
                  {formatDate(item.pickup_date)} · {formatVolume(item.volume_m3)}
                </Text>
                {item.assignment ? (
                  <Text style={styles.carrier}>
                    {item.assignment.carrier_name}
                  </Text>
                ) : null}
              </View>
              <StatusBadge status={item.status} />
            </Pressable>
          )}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: colors.offWhite,
  },
  header: {
    paddingHorizontal: spacing.xl,
    paddingTop: spacing.xl,
    paddingBottom: spacing.md,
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
    marginBottom: spacing.lg,
  },
  chips: {
    gap: spacing.sm,
    paddingRight: spacing.xl,
  },
  chip: {
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.surface,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    minHeight: 36,
    justifyContent: "center",
  },
  chipActive: {
    backgroundColor: colors.navy,
    borderColor: colors.navy,
  },
  chipPressed: {
    opacity: 0.8,
  },
  chipLabel: {
    color: colors.ink,
    fontSize: 13,
    fontWeight: "600",
  },
  chipLabelActive: {
    color: colors.white,
  },
  list: {
    paddingHorizontal: spacing.xl,
    paddingBottom: spacing.xxl,
  },
  emptyList: {
    flexGrow: 1,
    paddingHorizontal: spacing.xl,
  },
  count: {
    color: colors.muted,
    fontSize: 12,
    marginBottom: spacing.sm,
  },
  row: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.md,
    padding: spacing.lg,
    flexDirection: "row",
    alignItems: "flex-start",
    gap: spacing.md,
  },
  rowPressed: {
    opacity: 0.82,
  },
  rowBody: {
    flex: 1,
    gap: 2,
  },
  reference: {
    color: colors.navy,
    fontSize: 15,
    fontWeight: "800",
  },
  route: {
    color: colors.ink,
    fontSize: 14,
    fontWeight: "600",
  },
  meta: {
    color: colors.muted,
    fontSize: 12,
  },
  carrier: {
    color: colors.tealDark,
    fontSize: 12,
    fontWeight: "600",
    marginTop: 2,
  },
  separator: {
    height: spacing.md,
  },
  banner: {
    marginHorizontal: spacing.xl,
    marginBottom: spacing.md,
    backgroundColor: colors.errorWash,
    borderColor: "#e5b9b5",
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  bannerText: {
    color: colors.error,
    fontSize: 13,
    lineHeight: 19,
  },
});
