import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import ChatIntakePage from "../pages/ChatIntakePage";

function jsonResponse(status: number, body: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ChatIntakePage", () => {
  it("collects details, shows the summary and creates only after confirmation", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(200, {
          session_id: "chat_1",
          reply: "Please confirm the shipment summary.",
          awaiting_confirmation: true,
          draft: {
            origin: "Prague",
            destination: "Rotterdam",
            pickup_date: "2026-11-25",
            cargo_description: "Machine parts",
            volume_m3: 30,
            contact_name: "Jana Novak",
            contact_email: "jana@firma.test",
          },
          created: null,
          tool_events: [],
          trace_ids: ["tr_1"],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse(200, {
          session_id: "chat_1",
          reply: "Shipment MP-2026-1099 created.",
          awaiting_confirmation: false,
          draft: null,
          created: {
            id: "S-1099",
            reference: "MP-2026-1099",
            public_token: "tok_test",
            status: "REQUESTED",
            tracking_path: "/track/tok_test",
          },
          tool_events: [],
          trace_ids: ["tr_2"],
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <ChatIntakePage />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText("Message"), {
      target: {
        value:
          "Ship 30 m3 of machine parts from Prague to Rotterdam on 2026-11-25",
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(
      await screen.findByText("Please confirm the shipment summary."),
    ).toBeInTheDocument();
    expect(screen.getByText("Prague → Rotterdam")).toBeInTheDocument();
    expect(screen.getByText("30 m³")).toBeInTheDocument();
    expect(screen.getByText("Jana Novak (jana@firma.test)")).toBeInTheDocument();

    const firstBody = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(firstBody.confirm).toBe(false);
    expect(firstBody.session_id).toBeUndefined();

    fireEvent.click(
      screen.getByRole("button", { name: "Confirm and create shipment" }),
    );

    expect(await screen.findByText("Shipment created")).toBeInTheDocument();
    expect(screen.getByText("MP-2026-1099")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "View confirmation" }),
    ).toHaveAttribute("href", "/confirmation/tok_test");
    expect(
      screen.getByRole("link", { name: "Tracking page" }),
    ).toHaveAttribute("href", "/track/tok_test");

    const secondBody = JSON.parse(fetchMock.mock.calls[1][1].body as string);
    expect(secondBody.session_id).toBe("chat_1");
    expect(secondBody.confirm).toBe(true);
    expect(secondBody.message).toBe("Yes, create the shipment.");
  });

  it("shows an API error without creating anything", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(503, {
        error: {
          code: "INTAKE_NOT_CONFIGURED",
          message: "LLM_API_KEY is required for non-loopback endpoints.",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <ChatIntakePage />
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "Hello" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(
      await screen.findByText(
        "LLM_API_KEY is required for non-loopback endpoints.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirm/ })).toBeNull();
  });
});
