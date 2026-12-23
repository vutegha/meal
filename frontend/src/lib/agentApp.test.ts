import { agentRole } from "./agentApp";

test("les responsables ont les écrans de l'agent, les autres gardent les leurs", () => {
  expect(agentRole("admin")).toBe("field_agent");
  expect(agentRole("project_manager")).toBe("field_agent");
  expect(agentRole("meal_officer")).toBe("field_agent");
  expect(agentRole("field_agent")).toBe("field_agent");
  expect(agentRole("finance")).toBe("finance");
  expect(agentRole("viewer")).toBe("viewer");
  expect(agentRole(undefined)).toBeUndefined();
});
