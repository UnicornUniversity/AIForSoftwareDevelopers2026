import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { ApiError, type ApiClient } from "../api/client";
import type {
  MatchItem,
  MatchResponse,
  Shipment,
  ShipmentStatus,
} from "../api/types";
import AppButton from "../components/AppButton";
import { ErrorState, LoadingState } from "../components/ScreenState";
import StatusBadge from "../components/StatusBadge";
import {
  formatDate,
  formatDateTime,
  formatRate,
  formatVolume,
  formatWeight,
} from "../lib/format";
import {
  availableStatusActions,
  canAssign,
  STATUS_LABELS,
} from "../lib/status";
import { colors, radius, spacing } from "../theme";

interface Props {
  client: ApiClient;
  shipmentId: string;
  onBack: () => void;
}

function messageForError(caught: unknown): string {
  return caught instanceof ApiError
    ? caught.message
    : "The shipment could not be loaded.";
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.detailRow}>
      <Text style={styles.detailLabel}>{label}</Text>
      <Text style={styles.detailValue}>{value}</Text>
    </View>
  );
}

function MatchCard({
  match,
  disabled,
  onAssign,
}: {
  match: MatchItem;
  disabled: boolean;
  onAssign: () => void;
}) {
  return (
    <View style={styles.match}>
      <View style={styles.matchHead}>
        <View style={styles.matchTitleBlock}>
          <Text style={styles.matchRank}>#{match.rank}</Text>
          <Text style={styles.matchCarrier}>{match.carrier.name}</Text>
        </View>
        <Text style={styles.matchRate}>
          {formatRate(match.offer.rate_eur_per_m3)}
        </Text>
      </View>
      <Text style={styles.matchMeta}>
        {formatVolume(match.offer.capacity_m3)} capacity ·{" "}
        {match.offer.lead_time_days} day lead time ·{" "}
        {match.offer.groupage ? "Groupage" : "Full load"}
      </Text>
      {match.reasons.length > 0 ? (
        <Text style={styles.matchReasons}>{match.reasons.join(" · ")}</Text>
      ) : null}
      <AppButton
        title={`Assign ${match.carrier.name}`}
        variant="secondary"
        onPress={onAssign}
        disabled={disabled}
        style={styles.matchButton}
      />
    </View>
  );
}

export default function ShipmentDetailScreen({
  client,
  shipmentId,
  onBack,
}: Props) {
  const [shipment, setShipment] = useState<Shipment | null>(null);
  const [matches, setMatches] = useState<MatchResponse | null>(null);
  const [matchesError, setMatchesError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    setActionError(null);
    try {
      const detail = await client.getShipment(shipmentId);
      setShipment(detail);
      try {
        const nextMatches = await client.getMatches(shipmentId);
        setMatches(nextMatches);
        setMatchesError(null);
      } catch (caught) {
        setMatches(null);
        setMatchesError(messageForError(caught));
      }
    } catch (caught) {
      setError(messageForError(caught));
    } finally {
      setLoading(false);
    }
  }, [client, shipmentId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runUpdate(action: () => Promise<Shipment>) {
    setBusy(true);
    setActionError(null);
    try {
      const updated = await action();
      setShipment(updated);
    } catch (caught) {
      setActionError(messageForError(caught));
    } finally {
      setBusy(false);
    }
  }

  function askAssign(match: MatchItem) {
    if (!shipment) {
      return;
    }
    Alert.alert(
      "Assign carrier?",
      `${match.carrier.name} for ${shipment.reference}.\n\n` +
        `${formatRate(match.offer.rate_eur_per_m3)} · ` +
        `${formatVolume(match.offer.capacity_m3)} capacity · ` +
        `${match.offer.lead_time_days} day lead time.\n\n` +
        "Synthetic demo — no real booking or outreach is made.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Assign",
          onPress: () => {
            void runUpdate(() =>
              client.assignOffer(shipment.id, match.offer.id),
            );
          },
        },
      ],
    );
  }

  function askStatus(next: ShipmentStatus) {
    if (!shipment) {
      return;
    }
    const label = STATUS_LABELS[next];
    Alert.alert(
      `Mark as ${label}?`,
      `Update ${shipment.reference} to “${label}” in the demo database? The backend validates allowed transitions and records an audit event.`,
      [
        { text: "Cancel", style: "cancel" },
        {
          text: label,
          style: next === "CANCELLED" ? "destructive" : "default",
          onPress: () => {
            void runUpdate(() => client.updateStatus(shipment.id, next));
          },
        },
      ],
    );
  }

  const backButton = (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="Back to shipments"
      onPress={onBack}
      style={styles.backButton}
      hitSlop={8}
    >
      <Text style={styles.backLabel}>‹ Shipments</Text>
    </Pressable>
  );

  if (loading && !shipment) {
    return (
      <View style={styles.screen}>
        <View style={styles.topBar}>{backButton}</View>
        <LoadingState message="Loading shipment…" />
      </View>
    );
  }

  if (error || !shipment) {
    return (
      <View style={styles.screen}>
        <View style={styles.topBar}>{backButton}</View>
        <ErrorState
          message={error ?? "The shipment could not be loaded."}
          onRetry={() => void load()}
        />
      </View>
    );
  }

  const statusActions = availableStatusActions(shipment.status);
  const showOffers = canAssign(
    shipment.status,
    shipment.assignment !== null,
  );

  return (
    <View style={styles.screen}>
      <View style={styles.topBar}>{backButton}</View>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrow}>{shipment.reference}</Text>
        <View style={styles.routeRow}>
          <Text style={styles.route}>{shipment.origin}</Text>
          <Text style={styles.routeArrow}>→</Text>
          <Text style={styles.route}>{shipment.destination}</Text>
        </View>
        <View style={styles.statusRow}>
          <StatusBadge status={shipment.status} />
          <Text style={styles.statusMeta}>
            Pickup {formatDate(shipment.pickup_date)}
          </Text>
        </View>

        {actionError ? (
          <View style={styles.banner} accessibilityRole="alert">
            <Text style={styles.bannerText}>{actionError}</Text>
          </View>
        ) : null}

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Carrier</Text>
          {shipment.assignment ? (
            <>
              <DetailRow
                label="Assigned carrier"
                value={shipment.assignment.carrier_name}
              />
              <DetailRow
                label="Assigned at"
                value={formatDateTime(shipment.assignment.assigned_at)}
              />
              <DetailRow
                label="Assignment status"
                value={shipment.assignment.status}
              />
              <Text style={styles.cardHint}>
                Capacity is locked to this carrier. No real booking was made.
              </Text>
            </>
          ) : (
            <Text style={styles.cardHint}>
              No carrier assigned yet. Matching uses the exact route, pickup
              window and available volume.
            </Text>
          )}
        </View>

        {showOffers ? (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Carrier offers</Text>
            {matchesError ? (
              <Text style={styles.warning} accessibilityRole="alert">
                {matchesError}
              </Text>
            ) : null}
            {matches && matches.matches.length > 0 ? (
              <View style={styles.matchList}>
                {matches.matches.map((match) => (
                  <MatchCard
                    key={match.offer.id}
                    match={match}
                    disabled={busy}
                    onAssign={() => askAssign(match)}
                  />
                ))}
              </View>
            ) : matches ? (
              <Text style={styles.cardHint}>
                {matches.no_match_reason ??
                  "No capacity matches this shipment yet."}
              </Text>
            ) : null}
          </View>
        ) : null}

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Update status</Text>
          {statusActions.length > 0 ? (
            <View style={styles.actions}>
              {statusActions.map((next) => (
                <AppButton
                  key={next}
                  title={`Mark as ${STATUS_LABELS[next]}`}
                  variant={next === "CANCELLED" ? "danger" : "primary"}
                  onPress={() => askStatus(next)}
                  disabled={busy}
                />
              ))}
            </View>
          ) : (
            <Text style={styles.cardHint}>
              This shipment is in a terminal state; no further transitions are
              allowed.
            </Text>
          )}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Shipment details</Text>
          <DetailRow label="Reference" value={shipment.reference} />
          <DetailRow
            label="Pickup"
            value={`${formatDate(shipment.pickup_date)}${
              shipment.pickup_window ? ` · ${shipment.pickup_window}` : ""
            }`}
          />
          <DetailRow
            label="Volume"
            value={formatVolume(shipment.volume_m3)}
          />
          <DetailRow
            label="Dimensions"
            value={shipment.dimensions ?? "Not specified"}
          />
          <DetailRow
            label="Weight"
            value={formatWeight(shipment.weight_kg)}
          />
          <DetailRow
            label="Cargo"
            value={shipment.cargo_description}
          />
          <DetailRow
            label="Handling notes"
            value={shipment.handling_notes ?? "None"}
          />
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Contact</Text>
          <DetailRow label="Name" value={shipment.contact_name} />
          <DetailRow label="Email" value={shipment.contact_email} />
          <Text style={styles.cardHint}>
            Owner-only data. Contact details never appear on the public tracking
            page.
          </Text>
        </View>

        <Text style={styles.footnote}>
          Demo data only. Status changes and assignments update the local SQLite
          database and are captured as audit events.
        </Text>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: colors.offWhite,
  },
  topBar: {
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    paddingBottom: spacing.sm,
    backgroundColor: colors.offWhite,
  },
  backButton: {
    alignSelf: "flex-start",
    minHeight: 44,
    justifyContent: "center",
    paddingRight: spacing.md,
  },
  backLabel: {
    color: colors.tealDark,
    fontSize: 15,
    fontWeight: "700",
  },
  content: {
    paddingHorizontal: spacing.xl,
    paddingBottom: spacing.xxl,
  },
  eyebrow: {
    color: colors.teal,
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.2,
  },
  routeRow: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: spacing.sm,
    marginTop: spacing.xs,
  },
  route: {
    color: colors.navy,
    fontSize: 26,
    fontWeight: "800",
  },
  routeArrow: {
    color: colors.teal,
    fontSize: 22,
    fontWeight: "700",
  },
  statusRow: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: spacing.md,
    marginTop: spacing.sm,
    marginBottom: spacing.lg,
  },
  statusMeta: {
    color: colors.muted,
    fontSize: 13,
  },
  banner: {
    backgroundColor: colors.errorWash,
    borderColor: "#e5b9b5",
    borderWidth: 1,
    borderRadius: radius.sm,
    padding: spacing.md,
    marginBottom: spacing.md,
  },
  bannerText: {
    color: colors.error,
    fontSize: 13,
    lineHeight: 19,
  },
  card: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.md,
    padding: spacing.lg,
    marginBottom: spacing.md,
  },
  cardTitle: {
    color: colors.navy,
    fontSize: 16,
    fontWeight: "800",
    marginBottom: spacing.sm,
  },
  cardHint: {
    color: colors.muted,
    fontSize: 13,
    lineHeight: 20,
  },
  warning: {
    color: colors.amber,
    backgroundColor: colors.amberWash,
    borderRadius: radius.sm,
    padding: spacing.sm,
    fontSize: 13,
    lineHeight: 19,
    marginBottom: spacing.sm,
  },
  detailRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: spacing.md,
    paddingVertical: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.line,
  },
  detailLabel: {
    color: colors.muted,
    fontSize: 13,
    flexShrink: 0,
  },
  detailValue: {
    color: colors.ink,
    fontSize: 13,
    fontWeight: "600",
    flex: 1,
    textAlign: "right",
  },
  matchList: {
    gap: spacing.md,
  },
  match: {
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.sm,
    padding: spacing.md,
    backgroundColor: colors.offWhite,
  },
  matchHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: spacing.sm,
  },
  matchTitleBlock: {
    flex: 1,
    flexDirection: "row",
    alignItems: "baseline",
    gap: spacing.sm,
  },
  matchRank: {
    color: colors.teal,
    fontSize: 13,
    fontWeight: "800",
  },
  matchCarrier: {
    color: colors.navy,
    fontSize: 15,
    fontWeight: "700",
    flexShrink: 1,
  },
  matchRate: {
    color: colors.navy,
    fontSize: 14,
    fontWeight: "800",
  },
  matchMeta: {
    color: colors.muted,
    fontSize: 12,
    marginTop: spacing.xs,
  },
  matchReasons: {
    color: colors.tealDark,
    fontSize: 12,
    lineHeight: 18,
    marginTop: spacing.xs,
  },
  matchButton: {
    marginTop: spacing.sm,
  },
  actions: {
    gap: spacing.sm,
  },
  footnote: {
    color: colors.muted,
    fontSize: 12,
    lineHeight: 18,
    marginTop: spacing.sm,
  },
});
