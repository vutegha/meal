import type { Service } from "@/lib/services";

// Pictogrammes au trait (24 × 24), dans l'esprit du logo : simples, lisibles en petit.
const PATHS: Record<Service, string[]> = {
  meal_system: [
    "M9 4H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2",
    "M9 3h6v3H9z",
    "M9 13l2 2 4-4",
  ],
  proposal_writing: [
    "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z",
    "M14 3v6h6",
    "M8 13h8",
    "M8 17h5",
  ],
  evaluation: ["M4 20V10", "M10 20V4", "M16 20v-7", "M22 20H2"],
  impact_study: [
    "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z",
    "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z",
    "M12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2z",
  ],
  change_management: [
    "M3 12a9 9 0 0 1 15-6.7L21 8",
    "M21 3v5h-5",
    "M21 12a9 9 0 0 1-15 6.7L3 16",
    "M3 21v-5h5",
  ],
  training: ["M2 9l10-5 10 5-10 5z", "M6 11v5c3 2.5 9 2.5 12 0v-5", "M22 9v6"],
  consulting: [
    "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z",
    "M8 9h8",
    "M8 13h5",
  ],
  other: ["M12 5v14", "M5 12h14"],
};

export function ServiceIcon({ service, className }: { service: Service; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      {PATHS[service].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
