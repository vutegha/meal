/**
 * Chiffrement de ce que l'application mobile garde sur le téléphone : saisies en attente et
 * réponses de l'API. La clé vit dans le coffre du système (src/agent/secure.ts). Sur le site,
 * aucun coffre n'est ouvert et les données sont gardées telles quelles, comme avant.
 */
export interface Vault {
  seal: (data: Uint8Array<ArrayBuffer>) => Promise<ArrayBuffer>;
  open: (sealed: ArrayBuffer) => Promise<ArrayBuffer>;
}

let vault: Vault | null = null;

export function setVault(next: Vault | null) {
  vault = next;
}

const IV_BYTES = 12;

/** AES-GCM du système (WebCrypto) ; chaque enregistrement a son propre vecteur initial. */
export async function vaultFrom(raw: Uint8Array<ArrayBuffer>): Promise<Vault> {
  const key = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
  return {
    seal: async (data) => {
      const iv = crypto.getRandomValues(new Uint8Array(IV_BYTES));
      const body = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, data);
      const sealed = new Uint8Array(IV_BYTES + body.byteLength);
      sealed.set(iv);
      sealed.set(new Uint8Array(body), IV_BYTES);
      return sealed.buffer;
    },
    open: (sealed) =>
      crypto.subtle.decrypt(
        { name: "AES-GCM", iv: new Uint8Array(sealed, 0, IV_BYTES) },
        key,
        new Uint8Array(sealed, IV_BYTES),
      ),
  };
}

const isBuffer = (value: unknown): value is ArrayBuffer =>
  Object.prototype.toString.call(value) === "[object ArrayBuffer]";

/** Objet, contenus de fichiers compris, en une suite d'octets : longueur, JSON, fichiers. */
export function encode(value: unknown): Uint8Array<ArrayBuffer> {
  const files: ArrayBuffer[] = [];
  const text = JSON.stringify(value, (_, item: unknown) =>
    isBuffer(item) ? { $file: files.push(item) - 1, size: item.byteLength } : item,
  );
  const head = new TextEncoder().encode(text);
  const size = files.reduce((sum, file) => sum + file.byteLength, 4 + head.length);
  const out = new Uint8Array(size);
  new DataView(out.buffer).setUint32(0, head.length);
  out.set(head, 4);
  let at = 4 + head.length;
  for (const file of files) {
    out.set(new Uint8Array(file), at);
    at += file.byteLength;
  }
  return out;
}

export function decode(data: ArrayBuffer): unknown {
  const length = new DataView(data).getUint32(0);
  const text = new TextDecoder().decode(new Uint8Array(data, 4, length));
  // Les fichiers se suivent dans l'ordre de leurs numéros, comme à l'écriture.
  const starts = new Map<number, number>();
  let at = 4 + length;
  return JSON.parse(text, (_, item: unknown) => {
    if (item === null || typeof item !== "object" || !("$file" in item)) return item;
    const { $file, size } = item as { $file: number; size: number };
    if (!starts.has($file)) {
      starts.set($file, at);
      at += size;
    }
    return data.slice(starts.get($file)!, starts.get($file)! + size);
  });
}

/** Ligne prête à être écrite : les champs indiqués sont chiffrés, les autres servent aux index. */
export async function sealRow<T extends object>(row: T, fields: (keyof T)[]): Promise<T> {
  if (!vault) return row;
  const secret = Object.fromEntries(fields.map((field) => [field, row[field]]));
  const clear = Object.fromEntries(
    Object.entries(row).filter(([key]) => !fields.includes(key as keyof T)),
  );
  return { ...clear, sealed: await vault.seal(encode(secret)) } as unknown as T;
}

/** Ligne relue ; une ligne écrite sans coffre est rendue telle quelle. */
export async function openRow<T extends object>(row: T): Promise<T> {
  const { sealed, ...clear } = row as T & { sealed?: ArrayBuffer };
  if (!sealed) return row;
  if (!vault) throw new Error("Coffre fermé");
  return { ...clear, ...(decode(await vault.open(sealed)) as object) } as unknown as T;
}
