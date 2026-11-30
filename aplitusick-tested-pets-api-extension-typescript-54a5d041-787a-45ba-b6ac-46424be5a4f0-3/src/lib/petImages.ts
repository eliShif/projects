// Runtime validation for the payload returned by /api/pets.
//
// The route handler in src/app/api/pets/route.ts types its output statically
// (PetImage) but performs no runtime schema validation of what it receives from
// third-party services or of what it emits. This module adds that missing
// layer as a small, dependency-free, strictly typed utility.

export const PET_KINDS = ["dog", "cat", "funny"] as const;
export type PetKind = (typeof PET_KINDS)[number];

export interface PetImage {
  id: string;
  url: string;
  kind: PetKind;
  caption?: string;
}

export type RejectionReason =
  | "not-an-object"
  | "bad-id"
  | "bad-url"
  | "non-static-extension"
  | "bad-kind"
  | "bad-caption"
  | "duplicate-id";

export interface Rejection {
  index: number;
  reason: RejectionReason;
}

export interface ValidationReport {
  images: PetImage[];
  rejected: Rejection[];
  /** Count of rejections per reason; only reasons that occurred are present. */
  reasonCounts: Partial<Record<RejectionReason, number>>;
}

// Same static-image rule used by the route (gif is intentionally excluded).
const STATIC_IMAGE_EXT = /\.(jpe?g|png|webp)(\?.*)?$/i;

export function isPetKind(value: unknown): value is PetKind {
  return typeof value === "string" && (PET_KINDS as readonly string[]).includes(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isHttpUrl(value: string): boolean {
  try {
    const u = new URL(value);
    return u.protocol === "http:" || u.protocol === "https:";
  } catch {
    return false;
  }
}

/** Classify a single candidate; returns the cleaned image or a rejection reason. */
export function checkPetImage(candidate: unknown): { ok: true; image: PetImage } | { ok: false; reason: RejectionReason } {
  if (!isRecord(candidate)) return { ok: false, reason: "not-an-object" };
  const { id, url, kind, caption } = candidate;
  if (typeof id !== "string" || id.trim() === "") return { ok: false, reason: "bad-id" };
  if (typeof url !== "string" || !isHttpUrl(url)) return { ok: false, reason: "bad-url" };
  if (!STATIC_IMAGE_EXT.test(url)) return { ok: false, reason: "non-static-extension" };
  if (!isPetKind(kind)) return { ok: false, reason: "bad-kind" };
  if (caption !== undefined && typeof caption !== "string") return { ok: false, reason: "bad-caption" };
  const image: PetImage = { id, url, kind };
  if (caption !== undefined) image.caption = caption;
  return { ok: true, image };
}

/**
 * Validate a list of candidates (typically `body.images` from /api/pets).
 * Invalid entries are dropped and reported; the first occurrence of an id wins.
 */
export function validatePetImages(input: unknown): ValidationReport {
  const report: ValidationReport = { images: [], rejected: [], reasonCounts: {} };
  const reject = (index: number, reason: RejectionReason) => {
    report.rejected.push({ index, reason });
    report.reasonCounts[reason] = (report.reasonCounts[reason] ?? 0) + 1;
  };

  if (!Array.isArray(input)) {
    reject(-1, "not-an-object");
    return report;
  }

  const seen = new Set<string>();
  input.forEach((candidate, index) => {
    const checked = checkPetImage(candidate);
    if (!checked.ok) return reject(index, checked.reason);
    if (seen.has(checked.image.id)) return reject(index, "duplicate-id");
    seen.add(checked.image.id);
    report.images.push(checked.image);
  });
  return report;
}

/** Validate a full /api/pets response body of the shape `{ images: unknown[] }`. */
export function parsePetsResponse(body: unknown): ValidationReport {
  if (!isRecord(body) || !("images" in body)) {
    return { images: [], rejected: [{ index: -1, reason: "not-an-object" }], reasonCounts: { "not-an-object": 1 } };
  }
  return validatePetImages(body.images);
}
