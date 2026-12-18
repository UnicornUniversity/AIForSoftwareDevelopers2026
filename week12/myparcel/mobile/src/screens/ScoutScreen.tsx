import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
  Pressable,
} from "react-native";
import { ApiError, type ApiClient } from "../api/client";
import type {
  CampaignDetail,
  Conversation,
  Draft,
  ExtractedTerms,
  Lead,
} from "../api/types";
import AppButton from "../components/AppButton";
import { EmptyState, ErrorState, LoadingState } from "../components/ScreenState";
import {
  formatRate,
  formatScore,
  formatVolume,
} from "../lib/format";
import { colors, radius, spacing } from "../theme";

interface Props {
  client: ApiClient;
}

function messageForError(caught: unknown, fallback: string): string {
  return caught instanceof ApiError ? caught.message : fallback;
}

function formatRoutes(
  routes: { origin: string; destination: string }[],
): string {
  if (routes.length === 0) {
    return "No routes recorded";
  }
  return routes
    .map((route) => `${route.origin} → ${route.destination}`)
    .join(", ");
}

function labelize(value: string): string {
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function statusTone(status: string): "neutral" | "active" | "good" | "bad" {
  if (status === "QUALIFIED") {
    return "good";
  }
  if (status === "DECLINED") {
    return "bad";
  }
  if (
    status === "AWAITING_APPROVAL" ||
    status === "CONTACTED" ||
    status === "REPLIED" ||
    status === "SCORED"
  ) {
    return "active";
  }
  return "neutral";
}

function StatusPill({ status }: { status: string }) {
  const tone = statusTone(status);
  return (
    <View
      style={[
        styles.pill,
        tone === "good"
          ? styles.pillGood
          : tone === "bad"
            ? styles.pillBad
            : tone === "active"
              ? styles.pillActive
              : null,
      ]}
    >
      <Text
        style={[
          styles.pillText,
          tone === "good"
            ? styles.pillTextGood
            : tone === "bad"
              ? styles.pillTextBad
              : tone === "active"
                ? styles.pillTextActive
                : null,
        ]}
      >
        {labelize(status)}
      </Text>
    </View>
  );
}

function Fact({
  label,
  value,
  width = "50%",
}: {
  label: string;
  value: string;
  width?: "50%" | "100%";
}) {
  return (
    <View style={{ width }}>
      <Text style={styles.factLabel}>{label}</Text>
      <Text style={styles.factValue}>{value}</Text>
    </View>
  );
}

function TermsView({ terms }: { terms: ExtractedTerms }) {
  return (
    <View style={styles.terms}>
      <Text style={styles.subhead}>Extracted terms</Text>
      <Fact label="Routes" value={formatRoutes(terms.routes)} width="100%" />
      <View style={styles.factGrid}>
        <Fact label="Rate" value={formatRate(terms.rate_eur_per_m3)} />
        <Fact
          label="Capacity"
          value={
            terms.capacity_m3 === null ? "Not given" : formatVolume(terms.capacity_m3)
          }
        />
        <Fact
          label="Lead time"
          value={
            terms.lead_time_text ??
            (terms.lead_time_days === null
              ? "Not given"
              : `${terms.lead_time_days} days`)
          }
        />
        <Fact label="Frequency" value={terms.frequency ?? "Not given"} />
        <Fact
          label="Minimum volume"
          value={
            terms.minimum_volume_m3 === null
              ? "Not given"
              : formatVolume(terms.minimum_volume_m3)
          }
        />
        <Fact
          label="Groupage"
          value={
            terms.groupage === null ? "Unknown" : terms.groupage ? "Yes" : "No"
          }
        />
      </View>
      {terms.conditions.length > 0 ? (
        <Text style={styles.conditionText}>
          Conditions: {terms.conditions.join(" · ")}
        </Text>
      ) : null}
    </View>
  );
}

function DraftView({ draft }: { draft: Draft }) {
  return (
    <View style={styles.draft}>
      <View style={styles.draftHead}>
        <Text style={styles.subhead}>Simulated outreach draft</Text>
        <Text style={styles.mode}>{draft.mode}</Text>
      </View>
      <Text style={styles.draftNotice}>
        {draft.notice ??
          "Both languages are generated from the same deterministic facts. Nothing has been sent."}
      </Text>

      <Text style={styles.languageLabel}>DUTCH · SUBJECT</Text>
      <Text style={styles.subject}>{draft.subject_nl}</Text>
      <Text style={styles.emailBody}>{draft.dutch}</Text>

      <Text style={styles.languageLabel}>ENGLISH TRANSLATION · SUBJECT</Text>
      <Text style={styles.subject}>{draft.subject_en}</Text>
      <Text style={styles.emailBody}>{draft.english}</Text>
    </View>
  );
}

function ConversationCard({ item }: { item: Conversation }) {
  return (
    <View style={styles.message}>
      <View style={styles.messageHead}>
        <Text style={styles.messageDirection}>
          {item.direction === "OUTBOUND" ? "OUTBOUND · SIMULATED" : "INBOUND · SIMULATED"}
        </Text>
        <Text style={styles.messageMeta}>
          {item.message_id ?? "no id"}
          {item.classification ? ` · ${labelize(item.classification)}` : ""}
        </Text>
      </View>
      <Text style={styles.messageSubject}>{item.subject ?? "(no subject)"}</Text>
      <Text style={styles.messageBody}>{item.body}</Text>
      {item.extracted_terms_json ? (
        <TermsView terms={item.extracted_terms_json} />
      ) : null}
    </View>
  );
}

function LeadCard({
  lead,
  selected,
  onSelect,
}: {
  lead: Lead;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Open ${lead.carrier_name}, score ${Math.round(lead.score)}`}
      onPress={onSelect}
      style={({ pressed }) => [
        styles.card,
        selected ? styles.cardSelected : null,
        pressed ? styles.cardPressed : null,
      ]}
    >
      <View style={styles.cardHead}>
        <View style={styles.cardTitleBlock}>
          <Text style={styles.carrier}>{lead.carrier_name}</Text>
          <Text style={styles.location}>
            {lead.city ?? "Location unknown"}
            {lead.domain ? ` · ${lead.domain}` : ""}
          </Text>
        </View>
        <View style={styles.scoreBlock}>
          <Text style={styles.score}>{formatScore(lead.score)}</Text>
          <Text style={styles.scoreLabel}>score</Text>
        </View>
      </View>

      <Text style={styles.routes}>{formatRoutes(lead.routes_json)}</Text>

      <View style={styles.cardFooter}>
        <StatusPill status={lead.status} />
        <Text style={styles.messages}>
          {lead.evidence_json.length} evidence · {lead.conversations.length}{" "}
          message{lead.conversations.length === 1 ? "" : "s"}
        </Text>
      </View>
    </Pressable>
  );
}

export default function ScoutScreen({ client }: Props) {
  const [campaign, setCampaign] = useState<CampaignDetail | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const applyDetail = useCallback((detail: CampaignDetail) => {
    setCampaign(detail);
    setSelectedId((current) =>
      current && detail.leads.some((lead) => lead.id === current)
        ? current
        : (detail.leads[0]?.id ?? null),
    );
  }, []);

  const load = useCallback(
    async (mode: "initial" | "refresh") => {
      if (mode === "refresh") {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      try {
        const list = await client.listCampaigns();
        const latest = list.items[list.items.length - 1];
        if (latest) {
          applyDetail(await client.getCampaign(latest.id));
        } else {
          setCampaign(null);
          setSelectedId(null);
        }
        setError(null);
      } catch (caught) {
        setError(messageForError(caught, "Partner Scout could not be loaded."));
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [applyDetail, client],
  );

  useEffect(() => {
    void load("initial");
  }, [load]);

  const refreshCurrent = useCallback(async () => {
    if (!campaign) {
      return;
    }
    applyDetail(await client.getCampaign(campaign.id));
  }, [applyDetail, campaign, client]);

  const perform = useCallback(
    async (key: string, action: () => Promise<unknown>) => {
      setBusy(key);
      setActionError(null);
      try {
        await action();
        await refreshCurrent();
      } catch (caught) {
        setActionError(
          messageForError(caught, "The Partner Scout action failed."),
        );
      } finally {
        setBusy(null);
      }
    },
    [refreshCurrent],
  );

  const createCampaign = useCallback(async () => {
    setBusy("create");
    setActionError(null);
    try {
      const created = await client.createCampaign();
      applyDetail(await client.getCampaign(created.id));
    } catch (caught) {
      setActionError(
        messageForError(caught, "The demo campaign could not be created."),
      );
    } finally {
      setBusy(null);
    }
  }, [applyDetail, client]);

  const confirmApproveOutreach = useCallback(() => {
    if (!selectedId) {
      return;
    }
    Alert.alert(
      "Approve simulated outreach?",
      "This writes the labelled Dutch draft to the local mock sent folder. No email is sent, no website is contacted and no real carrier sees it.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Approve simulation",
          onPress: () => {
            void perform("approve", () => client.approveOutreach(selectedId, true));
          },
        },
      ],
    );
  }, [client, perform, selectedId]);

  const confirmDecision = useCallback(
    (decision: "APPROVED" | "REJECTED") => {
      if (!selectedId) {
        return;
      }
      const approved = decision === "APPROVED";
      Alert.alert(
        approved ? "Approve this partner?" : "Reject this partner?",
        approved
          ? "This is a human decision based on the simulated reply and extracted terms. It marks the lead QUALIFIED; it does not contact the carrier."
          : "The lead is marked DECLINED and no further outreach happens in this campaign.",
        [
          { text: "Cancel", style: "cancel" },
          {
            text: approved ? "Approve partner" : "Reject partner",
            style: approved ? "default" : "destructive",
            onPress: () => {
              void perform("decision", () =>
                client.decideLead(selectedId, decision),
              );
            },
          },
        ],
      );
    },
    [client, perform, selectedId],
  );

  const selectedLead =
    campaign?.leads.find((lead) => lead.id === selectedId) ??
    campaign?.leads[0] ??
    null;
  const pendingApproval =
    campaign?.leads.filter((lead) => lead.status === "AWAITING_APPROVAL").length ??
    0;

  const canReject =
    selectedLead !== null &&
    ["SCORED", "AWAITING_APPROVAL", "CONTACTED", "REPLIED"].includes(
      selectedLead.status,
    );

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
      <Text style={styles.eyebrow}>PARTNER SCOUT</Text>
      <Text style={styles.title}>Agentic carrier discovery</Text>
      <Text style={styles.lede}>
        Local synthetic carrier websites, a mock mailbox and transparent scoring.
        Dutch outreach and English translation are drafts. Every outbound message
        needs human approval and stays inside this demo.
      </Text>

      {error && campaign ? (
        <View style={styles.banner} accessibilityRole="alert">
          <Text style={styles.bannerText}>{error}</Text>
        </View>
      ) : null}

      {loading && !campaign ? (
        <LoadingState message="Loading Partner Scout campaign…" />
      ) : error && !campaign ? (
        <ErrorState message={error} onRetry={() => void load("initial")} />
      ) : !campaign ? (
        <View style={styles.emptyWrap}>
          <EmptyState
            title="No campaign yet"
            message="Create the Rotterdam/Amsterdam/Utrecht → Prague/Brno demo campaign. Discovery reads only the local fictional corpus."
          />
          <AppButton
            title="Create demo campaign"
            loading={busy === "create"}
            onPress={() => void createCampaign()}
          />
        </View>
      ) : (
        <>
          <View style={styles.campaignCard}>
            <View style={styles.campaignHead}>
              <View style={styles.cardTitleBlock}>
                <Text style={styles.campaignId}>{campaign.id}</Text>
                <Text style={styles.campaignRoutes}>
                  {formatRoutes(campaign.target_routes_json)}
                </Text>
              </View>
              <StatusPill status={campaign.status} />
            </View>
            <Text style={styles.criteria}>
              Groupage {campaign.criteria_json.groupage_required ? "required" : "optional"} ·{" "}
              min {campaign.criteria_json.min_capacity_m3 ?? "—"} m³ · max{" "}
              {campaign.criteria_json.max_lead_time_days ?? "—"} days
            </Text>
            {campaign.status === "DRAFT" ? (
              <AppButton
                title="Run local corpus scan"
                loading={busy === "run"}
                onPress={() =>
                  void perform("run", () => client.runCampaign(campaign.id))
                }
              />
            ) : (
              <AppButton
                title="Refresh campaign"
                variant="secondary"
                loading={refreshing}
                onPress={() => void load("refresh")}
              />
            )}
          </View>

          {actionError ? (
            <View style={styles.banner} accessibilityRole="alert">
              <Text style={styles.bannerText}>{actionError}</Text>
            </View>
          ) : null}

          {campaign.leads.length === 0 ? (
            <EmptyState
              title="No leads yet"
              message="Run the local corpus scan to score the seven fictional carriers."
            />
          ) : (
            <>
              <View style={styles.summary}>
                <View style={styles.summaryItem}>
                  <Text style={styles.summaryValue}>{campaign.leads.length}</Text>
                  <Text style={styles.summaryLabel}>leads</Text>
                </View>
                <View style={styles.summaryItem}>
                  <Text style={styles.summaryValue}>{pendingApproval}</Text>
                  <Text style={styles.summaryLabel}>awaiting approval</Text>
                </View>
                <View style={styles.summaryItem}>
                  <Text style={styles.summaryValue}>
                    {Math.round(
                      campaign.leads.reduce((total, lead) => total + lead.score, 0) /
                        campaign.leads.length,
                    )}
                  </Text>
                  <Text style={styles.summaryLabel}>avg. score</Text>
                </View>
              </View>

              <View style={styles.leads}>
                {campaign.leads.map((lead) => (
                  <LeadCard
                    key={lead.id}
                    lead={lead}
                    selected={lead.id === selectedLead?.id}
                    onSelect={() => setSelectedId(lead.id)}
                  />
                ))}
              </View>
            </>
          )}

          {selectedLead ? (
            <View style={styles.detail}>
              <View style={styles.detailHead}>
                <View style={styles.cardTitleBlock}>
                  <Text style={styles.detailTitle}>{selectedLead.carrier_name}</Text>
                  <Text style={styles.location}>
                    {selectedLead.city ?? "Location unknown"}
                    {selectedLead.contact_email
                      ? ` · ${selectedLead.contact_email}`
                      : ""}
                  </Text>
                </View>
                <StatusPill status={selectedLead.status} />
              </View>

              {selectedLead.fit_note ? (
                <Text style={styles.fitNote}>{selectedLead.fit_note}</Text>
              ) : null}

              <View style={styles.factGrid}>
                <Fact
                  label="Capacity"
                  value={
                    selectedLead.capacity_m3 === null
                      ? "Unknown"
                      : formatVolume(selectedLead.capacity_m3)
                  }
                />
                <Fact
                  label="Rate"
                  value={formatRate(selectedLead.rate_eur_per_m3)}
                />
                <Fact
                  label="Lead time"
                  value={
                    selectedLead.lead_time_text ??
                    (selectedLead.lead_time_days === null
                      ? "Unknown"
                      : `${selectedLead.lead_time_days} days`)
                  }
                />
                <Fact
                  label="Frequency"
                  value={selectedLead.frequency ?? "Unknown"}
                />
                <Fact
                  label="Groupage"
                  value={
                    selectedLead.groupage === null
                      ? "Unknown"
                      : selectedLead.groupage
                        ? selectedLead.groupage_min_m3
                          ? `Yes · from ${formatVolume(selectedLead.groupage_min_m3)}`
                          : "Yes"
                        : "No"
                  }
                />
                <Fact
                  label="Minimum volume"
                  value={
                    selectedLead.minimum_volume_m3 === null
                      ? "Unknown"
                      : formatVolume(selectedLead.minimum_volume_m3)
                  }
                />
              </View>

              {selectedLead.conditions_json.length > 0 ? (
                <Text style={styles.conditionText}>
                  Conditions: {selectedLead.conditions_json.join(" · ")}
                </Text>
              ) : null}

              {selectedLead.missing_facts_json.length > 0 ? (
                <Text style={styles.missing}>
                  Missing facts: {selectedLead.missing_facts_json.join(", ")}
                </Text>
              ) : null}

              <View style={styles.breakdown}>
                <Text style={styles.subhead}>Score breakdown</Text>
                {Object.entries(selectedLead.score_breakdown_json).map(
                  ([key, value]) => (
                    <View key={key} style={styles.breakdownRow}>
                      <Text style={styles.breakdownLabel}>{labelize(key)}</Text>
                      <Text style={styles.breakdownValue}>{value}</Text>
                    </View>
                  ),
                )}
              </View>

              {selectedLead.next_action ? (
                <Text style={styles.nextAction}>
                  Next action: {selectedLead.next_action}
                </Text>
              ) : null}

              <View style={styles.actions}>
                {selectedLead.status === "SCORED" ? (
                  <AppButton
                    title="Generate simulated draft"
                    loading={busy === "draft"}
                    onPress={() =>
                      void perform("draft", () => client.draftLead(selectedLead.id))
                    }
                  />
                ) : null}

                {selectedLead.status === "AWAITING_APPROVAL" ? (
                  <>
                    <AppButton
                      title="Approve simulated send"
                      loading={busy === "approve"}
                      onPress={confirmApproveOutreach}
                    />
                    <AppButton
                      title="Regenerate draft"
                      variant="secondary"
                      loading={busy === "draft"}
                      onPress={() =>
                        void perform("draft", () => client.draftLead(selectedLead.id))
                      }
                    />
                  </>
                ) : null}

                {selectedLead.status === "CONTACTED" ? (
                  <AppButton
                    title="Load simulated reply"
                    loading={busy === "reply"}
                    onPress={() =>
                      void perform("reply", () =>
                        client.simulateReply(selectedLead.id),
                      )
                    }
                  />
                ) : null}

                {selectedLead.status === "REPLIED" ? (
                  <AppButton
                    title="Approve partner"
                    loading={busy === "decision"}
                    onPress={() => confirmDecision("APPROVED")}
                  />
                ) : null}

                {canReject ? (
                  <AppButton
                    title="Reject partner"
                    variant="danger"
                    disabled={busy !== null}
                    onPress={() => confirmDecision("REJECTED")}
                  />
                ) : null}
              </View>

              {selectedLead.draft_json ? (
                <DraftView draft={selectedLead.draft_json} />
              ) : null}

              <View style={styles.evidence}>
                <Text style={styles.subhead}>Evidence from the local corpus</Text>
                {selectedLead.evidence_json.map((item, index) => (
                  <View key={`${item.field}-${index}`} style={styles.evidenceItem}>
                    <Text style={styles.evidenceField}>
                      {labelize(item.field)}
                    </Text>
                    <Text style={styles.evidenceQuote}>“{item.quote}”</Text>
                    <Text style={styles.evidenceSource}>{item.source}</Text>
                  </View>
                ))}
              </View>

              <View style={styles.thread}>
                <Text style={styles.subhead}>
                  Mock thread · {selectedLead.conversations.length} message
                  {selectedLead.conversations.length === 1 ? "" : "s"}
                </Text>
                <Text style={styles.threadNote}>
                  Simulated mailbox only. No message was sent to or received from a
                  real company.
                </Text>
                {selectedLead.conversations.map((item) => (
                  <ConversationCard key={item.id} item={item} />
                ))}
              </View>
            </View>
          ) : null}
        </>
      )}

      <View style={styles.note}>
        <Text style={styles.noteTitle}>Human approval required</Text>
        <Text style={styles.noteText}>
          Partner Scout may discover, score and draft, but outreach and partner
          approval are explicit owner actions. Discovery uses only local fictional
          pages and fixtures. Deterministic rules work without a model or paid API
          key.
        </Text>
      </View>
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
    marginBottom: spacing.lg,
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
  emptyWrap: {
    gap: spacing.md,
  },
  campaignCard: {
    backgroundColor: colors.navy,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.md,
    marginBottom: spacing.lg,
  },
  campaignHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: spacing.md,
  },
  campaignId: {
    color: colors.white,
    fontSize: 18,
    fontWeight: "800",
  },
  campaignRoutes: {
    color: "rgba(255, 255, 255, 0.75)",
    fontSize: 13,
    lineHeight: 19,
    marginTop: 3,
  },
  criteria: {
    color: "rgba(255, 255, 255, 0.65)",
    fontSize: 12,
    lineHeight: 18,
  },
  summary: {
    flexDirection: "row",
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.md,
    paddingVertical: spacing.lg,
    marginBottom: spacing.lg,
  },
  summaryItem: {
    flex: 1,
    alignItems: "center",
  },
  summaryValue: {
    color: colors.navy,
    fontSize: 24,
    fontWeight: "800",
  },
  summaryLabel: {
    color: colors.muted,
    fontSize: 10,
    fontWeight: "600",
    letterSpacing: 0.4,
    textTransform: "uppercase",
    textAlign: "center",
  },
  leads: {
    gap: spacing.md,
  },
  card: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.md,
    padding: spacing.lg,
  },
  cardSelected: {
    borderColor: colors.teal,
    borderWidth: 2,
  },
  cardPressed: {
    opacity: 0.9,
  },
  cardHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: spacing.md,
  },
  cardTitleBlock: {
    flex: 1,
  },
  carrier: {
    color: colors.navy,
    fontSize: 17,
    fontWeight: "800",
  },
  location: {
    color: colors.muted,
    fontSize: 12,
    marginTop: 2,
  },
  scoreBlock: {
    alignItems: "flex-end",
  },
  score: {
    color: colors.tealDark,
    fontSize: 15,
    fontWeight: "800",
  },
  scoreLabel: {
    color: colors.muted,
    fontSize: 10,
    textTransform: "uppercase",
    letterSpacing: 0.8,
  },
  routes: {
    color: colors.ink,
    fontSize: 13,
    fontWeight: "600",
    marginTop: spacing.md,
  },
  cardFooter: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.sm,
    marginTop: spacing.md,
    flexWrap: "wrap",
  },
  pill: {
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
    backgroundColor: colors.offWhite,
  },
  pillActive: {
    backgroundColor: colors.tealWash,
  },
  pillGood: {
    backgroundColor: colors.successWash,
  },
  pillBad: {
    backgroundColor: colors.errorWash,
  },
  pillText: {
    color: colors.muted,
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 0.4,
    textTransform: "uppercase",
  },
  pillTextActive: {
    color: colors.tealDark,
  },
  pillTextGood: {
    color: colors.success,
  },
  pillTextBad: {
    color: colors.error,
  },
  messages: {
    color: colors.muted,
    fontSize: 11,
  },
  detail: {
    marginTop: spacing.lg,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.lineStrong,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.md,
  },
  detailHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: spacing.md,
  },
  detailTitle: {
    color: colors.navy,
    fontSize: 20,
    fontWeight: "800",
  },
  fitNote: {
    color: colors.tealDark,
    backgroundColor: colors.tealWash,
    borderRadius: radius.sm,
    padding: spacing.sm,
    fontSize: 12,
    lineHeight: 18,
  },
  factGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    rowGap: spacing.sm,
  },
  factLabel: {
    color: colors.muted,
    fontSize: 10,
    textTransform: "uppercase",
    letterSpacing: 0.7,
  },
  factValue: {
    color: colors.ink,
    fontSize: 13,
    fontWeight: "600",
    lineHeight: 19,
  },
  conditionText: {
    color: colors.ink,
    fontSize: 12,
    lineHeight: 18,
  },
  missing: {
    color: colors.amber,
    backgroundColor: colors.amberWash,
    borderRadius: radius.sm,
    padding: spacing.sm,
    fontSize: 12,
    lineHeight: 17,
  },
  breakdown: {
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.line,
    paddingTop: spacing.md,
    gap: 3,
  },
  breakdownRow: {
    flexDirection: "row",
    justifyContent: "space-between",
  },
  breakdownLabel: {
    color: colors.muted,
    fontSize: 12,
  },
  breakdownValue: {
    color: colors.ink,
    fontSize: 12,
    fontWeight: "700",
  },
  nextAction: {
    color: colors.tealDark,
    fontSize: 12,
    lineHeight: 18,
  },
  actions: {
    gap: spacing.sm,
  },
  draft: {
    backgroundColor: colors.offWhite,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.sm,
  },
  draftHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.sm,
  },
  mode: {
    color: colors.muted,
    fontSize: 10,
    textTransform: "uppercase",
    letterSpacing: 0.7,
  },
  draftNotice: {
    color: colors.muted,
    fontSize: 12,
    lineHeight: 18,
  },
  languageLabel: {
    color: colors.teal,
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 1,
    marginTop: spacing.sm,
  },
  subject: {
    color: colors.navy,
    fontSize: 13,
    fontWeight: "800",
  },
  emailBody: {
    color: colors.ink,
    fontSize: 12,
    lineHeight: 19,
    backgroundColor: colors.surface,
    borderRadius: radius.sm,
    padding: spacing.md,
  },
  subhead: {
    color: colors.navy,
    fontSize: 13,
    fontWeight: "800",
  },
  evidence: {
    gap: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.line,
    paddingTop: spacing.md,
  },
  evidenceItem: {
    backgroundColor: colors.offWhite,
    borderRadius: radius.sm,
    padding: spacing.sm,
    gap: 2,
  },
  evidenceField: {
    color: colors.teal,
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 0.6,
    textTransform: "uppercase",
  },
  evidenceQuote: {
    color: colors.ink,
    fontSize: 12,
    lineHeight: 18,
  },
  evidenceSource: {
    color: colors.muted,
    fontSize: 10,
  },
  thread: {
    gap: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.line,
    paddingTop: spacing.md,
  },
  threadNote: {
    color: colors.muted,
    fontSize: 11,
    lineHeight: 17,
  },
  message: {
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.sm,
    padding: spacing.md,
    gap: spacing.xs,
  },
  messageHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: spacing.sm,
    flexWrap: "wrap",
  },
  messageDirection: {
    color: colors.teal,
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 0.6,
  },
  messageMeta: {
    color: colors.muted,
    fontSize: 9,
  },
  messageSubject: {
    color: colors.navy,
    fontSize: 12,
    fontWeight: "800",
  },
  messageBody: {
    color: colors.ink,
    fontSize: 11,
    lineHeight: 17,
  },
  terms: {
    backgroundColor: colors.offWhite,
    borderRadius: radius.sm,
    padding: spacing.sm,
    gap: spacing.xs,
    marginTop: spacing.xs,
  },
  note: {
    backgroundColor: colors.tealWash,
    borderRadius: radius.md,
    padding: spacing.lg,
    marginTop: spacing.lg,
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
