import AsyncStorage from "@react-native-async-storage/async-storage";

const STORAGE_KEY = "@myparcel/owner-session/v1";

/**
 * Only non-sensitive demo data is persisted: the API URL and the shared demo
 * owner token. The access code and any shipment data are never stored.
 */
export interface StoredSession {
  apiBaseUrl: string;
  token: string;
}

function isStoredSession(value: unknown): value is StoredSession {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.apiBaseUrl === "string" &&
    candidate.apiBaseUrl.length > 0 &&
    typeof candidate.token === "string" &&
    candidate.token.length > 0
  );
}

export async function loadStoredSession(): Promise<StoredSession | null> {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return null;
    }
    const parsed: unknown = JSON.parse(raw);
    return isStoredSession(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export async function saveStoredSession(session: StoredSession): Promise<void> {
  try {
    await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    // Persistence is a convenience; an in-memory session still works.
  }
}

export async function clearStoredSession(): Promise<void> {
  try {
    await AsyncStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing else to clear.
  }
}
