import { act, renderHook } from "@testing-library/react";
import { expect, it } from "vitest";

import { setOpenProject, useOpenProject } from "./openProject";

it("remembers the open project per space until it is closed", () => {
  const { result } = renderHook(() => useOpenProject("o1"));
  expect(result.current).toBeNull();
  act(() => setOpenProject("o1", { id: "p1", code: "P1", title: "Résilience" }));
  expect(result.current).toEqual({ id: "p1", code: "P1", title: "Résilience" });
  // Un autre espace n'a pas de projet ouvert.
  expect(renderHook(() => useOpenProject("o2")).result.current).toBeNull();
  act(() => setOpenProject("o1", null));
  expect(result.current).toBeNull();
});
