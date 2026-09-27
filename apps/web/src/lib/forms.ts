import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError, errorMessage } from "@/lib/api/client";

/**
 * Puts API field errors on the matching inputs and returns a message for the rest (show it as
 * a form-level alert), or null when every problem was attached to a field.
 *
 * `fields` maps API field names to form field names; unmapped API fields fall back to the alert.
 */
export function applyApiErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: Partial<Record<string, Path<T>>>,
): string | null {
  if (!(error instanceof ApiError)) return errorMessage(error);
  const leftovers: string[] = [];
  for (const detail of error.details) {
    const field = fields[detail.field];
    if (field) setError(field, { type: "server", message: detail.issue });
    else leftovers.push(detail.issue);
  }
  if (error.details.length === 0) return error.message;
  return leftovers.length ? `${error.message} ${leftovers.join(" ")}` : null;
}
