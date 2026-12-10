import type { Messages } from "./fr";

type DeepPartial<T> = T extends string
  ? string
  : { [K in keyof T]?: DeepPartial<T[K]> } & { [key: string]: unknown };

/** Traduction partielle de l'interface : les clés absentes s'affichent dans la langue de repli
 * (français, ou anglais puis français pour le portugais). Les variantes de pluriel propres à une
 * langue (« _many » en portugais) sont admises en plus des clés françaises. */
export type PartialMessages = DeepPartial<Messages>;
