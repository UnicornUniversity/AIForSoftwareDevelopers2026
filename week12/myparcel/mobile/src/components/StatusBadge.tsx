import { StyleSheet, Text, View } from "react-native";
import type { ShipmentStatus } from "../api/types";
import { STATUS_LABELS, statusColors } from "../lib/status";
import { radius, spacing } from "../theme";

export default function StatusBadge({ status }: { status: ShipmentStatus }) {
  const palette = statusColors(status);
  const label = STATUS_LABELS[status];
  return (
    <View
      accessible
      accessibilityLabel={`Status: ${label}`}
      style={[
        styles.badge,
        { backgroundColor: palette.background, borderColor: palette.border },
      ]}
    >
      <Text style={[styles.label, { color: palette.text }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    alignSelf: "flex-start",
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm + 2,
    paddingVertical: 3,
  },
  label: {
    fontSize: 12,
    fontWeight: "700",
  },
});
