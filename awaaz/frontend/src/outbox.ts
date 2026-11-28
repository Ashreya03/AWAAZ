import { openDB, type DBSchema } from "idb";
import type { Locale } from "./api";

export type DraftPayload = {
  idempotency_key: string;
  title: string;
  description: string;
  transcript: string;
  language: Locale;
  category_slug: string;
  subcategory_slug: string;
  priority: string;
  safety_flags: string[];
  affected_count: number | null;
  location_text: string;
  jurisdiction_id: string | null;
  locality: string;
  ward: string;
  village: string;
  panchayat: string;
  municipality: string;
  district: string;
  state_name: string;
  postal_code: string;
  latitude: number | null;
  longitude: number | null;
};

export type PendingImage = { name: string; type: string; blob: Blob };
export type OutboxItem = {
  id: string;
  owner: string;
  payload: DraftPayload;
  images: PendingImage[];
  complaintId?: string;
  reference?: string;
  queuedAt: number;
};

interface AwaazDB extends DBSchema {
  outbox: { key: string; value: OutboxItem; indexes: { owner: string } };
}

const database = openDB<AwaazDB>("awaaz-private-drafts-v1", 1, {
  upgrade(db) {
    const store = db.createObjectStore("outbox", { keyPath: "id" });
    store.createIndex("owner", "owner");
  },
});

export async function saveDraft(item: OutboxItem): Promise<void> {
  await (await database).put("outbox", item);
}

export async function getDrafts(owner: string): Promise<OutboxItem[]> {
  return (await database).getAllFromIndex("outbox", "owner", owner);
}

export async function deleteDraft(id: string): Promise<void> {
  await (await database).delete("outbox", id);
}

export async function clearOwnerDrafts(owner: string): Promise<void> {
  const db = await database;
  const tx = db.transaction("outbox", "readwrite");
  const keys = await tx.store.index("owner").getAllKeys(owner);
  await Promise.all(keys.map((key) => tx.store.delete(key)));
  await tx.done;
}

export function asFile(image: PendingImage): File {
  return new File([image.blob], image.name, { type: image.type });
}
