import { describe, expect, it } from "vitest";

import type { AppNotification, ProjectPerson } from "./api";
import { canWriteTasks, commentTarget, mentionedIds, suggest, TRIGGER } from "./mentions";

const people: ProjectPerson[] = [
  { user_id: "1", full_name: "Marie Kabila", role: "field_agent" },
  { user_id: "2", full_name: "Marie", role: "meal_officer" },
  { user_id: "3", full_name: "Éric Mbuyi", role: "project_manager" },
];

describe("mentions", () => {
  it("suggère les personnes d'après le début d'un mot, sans accents", () => {
    expect(suggest(people, "eri").map((p) => p.user_id)).toEqual(["3"]);
    expect(suggest(people, "kab").map((p) => p.user_id)).toEqual(["1"]);
    expect(suggest(people, "").length).toBe(3);
  });

  it("repère le @ en cours de saisie", () => {
    expect(TRIGGER.exec("Voir avec @Mar")?.[1]).toBe("Mar");
    expect(TRIGGER.exec("Voir avec @Marie K")?.[1]).toBe("Marie K");
    expect(TRIGGER.exec("adresse a@b")).toBeNull();
  });

  it("retrouve les personnes citées, le nom le plus long d'abord", () => {
    expect(mentionedIds("@Éric Mbuyi et @Marie Kabila", people)).toEqual(["3", "1"]);
    expect(mentionedIds("@Marie seule", people)).toEqual(["2"]);
    expect(mentionedIds("personne", people)).toEqual([]);
  });

  it("le lecteur n'écrit pas", () => {
    expect(canWriteTasks("viewer")).toBe(false);
    expect(canWriteTasks("finance")).toBe(true);
  });

  it("trouve l'activité ou la tâche d'une notification", () => {
    const base: AppNotification = {
      id: "n",
      kind: "activity_assigned",
      text: "",
      project_id: "p",
      project_code: "P",
      tab: "schedule",
      entity_id: "e",
      urgent: true,
      created_at: "",
      read_at: null,
    };
    expect(commentTarget(base)).toEqual({ activity_id: "e" });
    expect(commentTarget({ ...base, kind: "comment_added", tab: "tasks" })).toEqual({
      task_id: "e",
    });
    expect(commentTarget({ ...base, kind: "feedback_overdue", tab: "feedback" })).toBeNull();
  });
});
