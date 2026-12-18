import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import TrackingPage from "../pages/TrackingPage";
import type { PublicTracking } from "../types";

const tracking: PublicTracking = {
  reference: "MP-2026-1001",
  status: "IN_TRANSIT",
  origin: "Prague",
  destination: "Rotterdam",
  pickup_date: "2026-11-24",
  pickup_window: "08:00–12:00",
  volume_m3: 120,
};

function renderTracking() {
  return render(
    <MemoryRouter initialEntries={["/track/tok_demo"]}>
      <Routes>
        <Route path="/track/:token" element={<TrackingPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

function mockFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("TrackingPage", () => {
  it("renders the public tracking summary", async () => {
    const fetchMock = mockFetch(200, tracking);
    renderTracking();

    expect(
      await screen.findByRole("heading", { name: "MP-2026-1001" }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("In transit")).not.toHaveLength(0);
    expect(screen.getByText("Prague")).toBeInTheDocument();
    expect(screen.getByText("Rotterdam")).toBeInTheDocument();
    expect(screen.getByText("120 m³")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/tracking/tok_demo"),
      undefined,
    );
  });

  it("shows a not-found state for an unknown token", async () => {
    mockFetch(404, {
      error: { code: "not_found", message: "Shipment not found" },
    });
    renderTracking();

    expect(
      await screen.findByRole("heading", { name: /shipment not found/i }),
    ).toBeInTheDocument();
  });

  it("shows the cancellation notice", async () => {
    mockFetch(200, { ...tracking, status: "CANCELLED" });
    renderTracking();

    expect(
      await screen.findByText(/this shipment was cancelled/i),
    ).toBeInTheDocument();
  });
});
