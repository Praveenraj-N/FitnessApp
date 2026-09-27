"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, type Schemas, unwrap } from "./client";
import { queryKeys } from "./queries";

export const progressKeys = {
  all: ["progress"] as const,
  weight: (days: number) => ["progress", "weight", days] as const,
  measurements: ["progress", "measurements"] as const,
  summary: ["progress", "summary"] as const,
  photos: ["progress", "photos"] as const,
  training: (weeks: number) => ["progress", "training", weeks] as const,
};

export function useWeightSeries(days: number) {
  return useQuery({
    queryKey: progressKeys.weight(days),
    queryFn: () => unwrap(api.GET("/api/v1/progress/weight", { params: { query: { days } } })),
    placeholderData: keepPreviousData,
  });
}

export function useMeasurements() {
  return useQuery({
    queryKey: progressKeys.measurements,
    queryFn: () => unwrap(api.GET("/api/v1/progress/measurements")),
  });
}

export function useProgressSummary() {
  return useQuery({
    queryKey: progressKeys.summary,
    queryFn: () => unwrap(api.GET("/api/v1/progress/summary")),
  });
}

export function usePhotos() {
  return useQuery({
    queryKey: progressKeys.photos,
    queryFn: () => unwrap(api.GET("/api/v1/progress/photos")),
  });
}

export function useTrainingAnalytics(weeks: number) {
  return useQuery({
    queryKey: progressKeys.training(weeks),
    queryFn: () => unwrap(api.GET("/api/v1/workouts/analytics", { params: { query: { weeks } } })),
    placeholderData: keepPreviousData,
  });
}

/** A weigh-in changes the profile weight too, so BMI and targets on other screens refresh. */
function useInvalidateProgress() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: progressKeys.all }),
      queryClient.invalidateQueries({ queryKey: queryKeys.me }),
    ]);
}

export function useSaveMeasurement() {
  const invalidate = useInvalidateProgress();
  return useMutation({
    mutationFn: ({ day, body }: { day: string; body: Schemas["MeasurementIn"] }) =>
      unwrap(api.PUT("/api/v1/progress/measurements/{day}", { params: { path: { day } }, body })),
    onSuccess: invalidate,
  });
}

/**
 * Removes one value from a day. If it was the only value that day, the whole entry goes; the
 * server refuses to keep an empty entry.
 */
export function useClearMeasurement() {
  const invalidate = useInvalidateProgress();
  return useMutation({
    mutationFn: async ({
      entry,
      field,
    }: {
      entry: Schemas["MeasurementOut"];
      field?: keyof Schemas["MeasurementIn"];
    }) => {
      const day = entry.measured_on;
      const others = Object.entries(entry).some(
        ([k, v]) => k !== "measured_on" && k !== "notes" && k !== field && v !== null,
      );
      if (field && others) {
        await unwrap(
          api.PUT("/api/v1/progress/measurements/{day}", {
            params: { path: { day } },
            body: { [field]: null },
          }),
        );
      } else {
        await unwrap(api.DELETE("/api/v1/progress/measurements/{day}", { params: { path: { day } } }));
      }
    },
    onSuccess: invalidate,
  });
}

export function useUploadPhoto() {
  const invalidate = useInvalidateProgress();
  return useMutation({
    mutationFn: ({ file, pose, takenOn }: { file: File; pose: Schemas["PhotoPose"]; takenOn: string }) => {
      const form = new FormData();
      form.append("file", file);
      form.append("pose", pose);
      form.append("taken_on", takenOn);
      return unwrap(
        api.POST("/api/v1/progress/photos", {
          body: form as unknown as Schemas["Body_upload_photo_api_v1_progress_photos_post"],
          // Let the browser set the multipart boundary.
          bodySerializer: (body) => body as unknown as FormData,
        }),
      );
    },
    onSuccess: invalidate,
  });
}

export function useDeletePhoto() {
  const invalidate = useInvalidateProgress();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/progress/photos/{photo_id}", { params: { path: { photo_id: id } } })),
    onSuccess: invalidate,
  });
}

/** Downloads the export ZIP through the API client so an expired session refreshes first. */
export async function downloadExport(): Promise<void> {
  // openapi-fetch reads the body itself: `data` is the ZIP, `error` the parsed error envelope.
  const { data, error, response } = await api.GET("/api/v1/users/me/export", { parseAs: "blob" });
  if (!response.ok || !(data instanceof Blob)) {
    const message = (error as { error?: { message?: string } } | undefined)?.error?.message;
    throw new ApiError(
      response.status,
      "EXPORT_FAILED",
      message ?? "The export couldn't be created. Please try again.",
    );
  }
  const blob = data;
  const name =
    /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1] ??
    "fittrack-export.zip";
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
