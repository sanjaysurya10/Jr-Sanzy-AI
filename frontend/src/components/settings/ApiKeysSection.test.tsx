import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiKeysSection } from "@/components/settings/ApiKeysSection";
import { apiFetch } from "@/lib/api/client";
import { renderWithQuery } from "@/test/helpers";

vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiFetch: vi.fn(),
}));

const request = vi.mocked(apiFetch);
const KEY = {
  id: "key-1",
  name: "iPhone Siri",
  key_prefix: "abcd1234",
  scopes: ["assistant:write"],
  last_used_at: null,
  created_at: "2030-01-01T00:00:00Z",
};

afterEach(() => vi.resetAllMocks());

describe("ApiKeysSection", () => {
  it("creates a key, shows it once and revokes it", async () => {
    request.mockImplementation((path, options) => {
      if (options?.method === "POST") {
        return Promise.resolve({ ...KEY, key: "jrs_live_example" });
      }
      if (options?.method === "DELETE") return Promise.resolve(undefined);
      return Promise.resolve({ items: [KEY] });
    });
    renderWithQuery(<ApiKeysSection />);

    fireEvent.change(screen.getByLabelText("Key name"), { target: { value: "iPhone Siri" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    await screen.findByText("jrs_live_example");
    fireEvent.click(await screen.findByRole("button", { name: "Revoke iPhone Siri" }));

    await vi.waitFor(() =>
      expect(request).toHaveBeenCalledWith("/api/v1/api-keys/key-1", { method: "DELETE" }),
    );
  });
});
