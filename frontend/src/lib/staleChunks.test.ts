import { describe, expect, it, vi } from "vitest";

import { isStaleChunkError, reloadForNewVersion } from "./staleChunks";

describe("ancienne version du site", () => {
  it("reconnaît un morceau introuvable", () => {
    expect(
      isStaleChunkError(
        new TypeError(
          "Failed to fetch dynamically imported module: https://x/assets/RichEditor-CsgXvcYe.js",
        ),
      ),
    ).toBe(true);
    expect(isStaleChunkError(new Error("Network error"))).toBe(false);
  });

  it("recharge une seule fois par minute", () => {
    const store = new Map<string, string>();
    const storage = {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
    };
    const reload = vi.fn();
    expect(reloadForNewVersion(storage, reload, 1_000_000)).toBe(true);
    expect(reloadForNewVersion(storage, reload, 1_030_000)).toBe(false);
    expect(reloadForNewVersion(storage, reload, 1_070_000)).toBe(true);
    expect(reload).toHaveBeenCalledTimes(2);
  });
});
