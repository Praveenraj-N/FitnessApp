"use client";

import { Download, ImagePlus, Images, Lock, Trash2, Upload } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { ChoiceCards, Field, FormAlert, NativeSelect, SubmitButton } from "@/components/forms/field";
import { PageHeader } from "@/components/layout/page-header";
import { PrivateImage } from "@/components/progress/private-image";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { useDeletePhoto, useMeasurements, usePhotos, useUploadPhoto } from "@/lib/api/progress";
import { ACCEPTED_IMAGE_TYPES, checkPhotoFile, formatMeasurement } from "@/lib/progress";
import type { UnitSystem } from "@/lib/units";
import { useProgressContext } from "@/lib/use-progress-context";
import { cn } from "@/lib/utils";

type Photo = Schemas["PhotoOut"];
type Pose = Schemas["PhotoPose"];

const POSES: { value: Pose; label: string }[] = [
  { value: "front", label: "Front" },
  { value: "side", label: "Side" },
  { value: "back", label: "Back" },
];
const poseLabel = (pose: Pose) => POSES.find((p) => p.value === pose)!.label;
const longDay = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});
const fmtDay = (iso: string) => longDay.format(new Date(`${iso}T00:00:00Z`));

export default function PhotosPage() {
  const { units, today } = useProgressContext();
  const photos = usePhotos();

  return (
    <>
      <PageHeader
        title="Progress photos"
        description="Photos show changes the scale and tape miss. Same pose, same light, every few weeks."
      />
      <p className="mb-6 flex max-w-prose gap-2 text-sm text-muted-foreground">
        <Lock className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <span>
          Only you can see these. Photos are stored privately, never shared, and location and camera details
          are removed when you upload.
        </span>
      </p>
      <div className="grid gap-6 lg:grid-cols-[20rem_1fr]">
        {today && <UploadForm today={today} />}
        <div className="grid content-start gap-6">
          {photos.isPending ? (
            <PageSkeleton label="Loading photos" />
          ) : photos.error ? (
            <ErrorState message={errorMessage(photos.error)} onRetry={() => photos.refetch()} />
          ) : photos.data.length === 0 ? (
            <section className="rounded-xl border bg-card p-5">
              <EmptyState
                icon={Images}
                title="No photos yet"
                description="Take a front, side and back photo today. In a month, compare them side by side."
              />
            </section>
          ) : (
            <>
              <Compare photos={photos.data} units={units} />
              <Gallery photos={photos.data} />
            </>
          )}
        </div>
      </div>
    </>
  );
}

function UploadForm({ today }: { today: string }) {
  const upload = useUploadPhoto();
  const [file, setFile] = useState<File | null>(null);
  const [pose, setPose] = useState<Pose>("front");
  const [day, setDay] = useState(today);
  const [fileError, setFileError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);
  const [inputKey, setInputKey] = useState(0);

  // HEIC can't be previewed in most browsers; the server converts it.
  const preview = useMemo(
    () => (file && /^image\/(jpeg|png|webp)$/.test(file.type) ? URL.createObjectURL(file) : null),
    [file],
  );
  useEffect(() => () => (preview ? URL.revokeObjectURL(preview) : undefined), [preview]);

  function choose(next: File | null) {
    setFormError(null);
    if (!next) return setFile(null);
    const problem = checkPhotoFile(next);
    setFileError(problem ?? undefined);
    setFile(problem ? null : next);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!file) return setFileError("Choose a photo to upload.");
    setFormError(null);
    try {
      await upload.mutateAsync({ file, pose, takenOn: day });
      toast.success(`${poseLabel(pose)} photo saved`);
      setFile(null);
      setInputKey((k) => k + 1);
    } catch (e) {
      setFormError(errorMessage(e));
    }
  }

  return (
    <section aria-labelledby="upload-heading" className="self-start rounded-xl border bg-card p-5">
      <h2 id="upload-heading" className="mb-3 text-2xl">
        Add a photo
      </h2>
      <form onSubmit={submit} noValidate className="grid gap-4">
        <Field
          label="Photo"
          htmlFor="photo-file"
          error={fileError}
          hint="JPEG, PNG, WebP or HEIC, up to 10 MB."
        >
          <label
            htmlFor="photo-file"
            className={cn(
              "flex min-h-40 cursor-pointer flex-col items-center justify-center gap-2 overflow-hidden rounded-lg border-2 border-dashed bg-surface p-3 text-center text-sm has-focus-visible:ring-3 has-focus-visible:ring-ring/50",
              fileError ? "border-destructive" : "border-border hover:border-primary",
            )}
          >
            {preview ? (
              // eslint-disable-next-line @next/next/no-img-element -- local object URL preview
              <img
                src={preview}
                alt="Selected photo preview"
                className="max-h-56 rounded-md object-contain"
              />
            ) : (
              <ImagePlus className="size-8 text-muted-foreground" aria-hidden />
            )}
            <span className={file ? "font-semibold" : "text-muted-foreground"}>
              {file ? file.name : "Choose or take a photo"}
            </span>
          </label>
          <input
            key={inputKey}
            id="photo-file"
            type="file"
            accept={ACCEPTED_IMAGE_TYPES.join(",")}
            className="sr-only"
            aria-invalid={fileError ? true : undefined}
            aria-describedby={fileError ? "photo-file-error" : "photo-file-hint"}
            onChange={(e) => choose(e.target.files?.[0] ?? null)}
          />
        </Field>
        <ChoiceCards
          legend="Pose"
          name="pose"
          options={POSES}
          value={pose}
          onChange={(v) => setPose(v as Pose)}
          columns={3}
        />
        <Field label="Date taken" htmlFor="photo-date">
          <Input
            id="photo-date"
            type="date"
            value={day}
            max={today}
            onChange={(e) => setDay(e.target.value || today)}
          />
        </Field>
        <FormAlert message={formError} />
        <SubmitButton pending={upload.isPending} pendingLabel="Uploading…">
          <Upload aria-hidden /> Upload photo
        </SubmitButton>
      </form>
    </section>
  );
}

function Gallery({ photos }: { photos: Photo[] }) {
  const remove = useDeletePhoto();
  const [viewing, setViewing] = useState<Photo | null>(null);
  const [deleting, setDeleting] = useState<Photo | null>(null);
  const byDay = useMemo(() => {
    const groups = new Map<string, Photo[]>();
    for (const p of photos) groups.set(p.taken_on, [...(groups.get(p.taken_on) ?? []), p]);
    return [...groups.entries()];
  }, [photos]);

  async function confirmDelete(photo: Photo) {
    try {
      await remove.mutateAsync(photo.id);
      toast.success("Photo deleted");
      if (viewing?.id === photo.id) setViewing(null);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setDeleting(null);
    }
  }

  return (
    <section aria-labelledby="gallery-heading">
      <h2 id="gallery-heading" className="mb-3 text-2xl">
        All photos
      </h2>
      <div className="grid gap-5">
        {byDay.map(([day, group]) => (
          <div key={day}>
            <h3 className="mb-2 font-semibold">{fmtDay(day)}</h3>
            <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4 xl:grid-cols-5">
              {group.map((p) => (
                <li key={p.id} className="overflow-hidden rounded-lg border bg-card">
                  <button
                    type="button"
                    onClick={() => setViewing(p)}
                    className="block w-full focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                    aria-label={`View ${poseLabel(p.pose).toLowerCase()} photo from ${fmtDay(p.taken_on)}`}
                  >
                    <PrivateImage
                      src={p.thumbnail_url}
                      alt=""
                      loading="lazy"
                      className="aspect-[3/4] w-full bg-muted object-cover"
                    />
                  </button>
                  <p className="px-2 py-1 text-sm">{poseLabel(p.pose)}</p>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <Dialog open={viewing !== null} onOpenChange={(open) => !open && setViewing(null)}>
        <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-xl">
          {viewing && (
            <>
              <DialogTitle className="text-xl font-semibold">
                {poseLabel(viewing.pose)}, {fmtDay(viewing.taken_on)}
              </DialogTitle>
              <PrivateImage
                src={viewing.image_url}
                alt={`${poseLabel(viewing.pose)} progress photo from ${fmtDay(viewing.taken_on)}`}
                className="max-h-[65dvh] w-full rounded-lg bg-muted object-contain"
              />
              <div className="flex flex-wrap gap-2">
                <a href={viewing.download_url} download className={buttonVariants({ variant: "outline" })}>
                  <Download aria-hidden /> Download
                </a>
                <Button
                  variant="outline"
                  className="border-destructive/50 text-destructive hover:bg-destructive/5"
                  onClick={() => setDeleting(viewing)}
                >
                  <Trash2 aria-hidden /> Delete
                </Button>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this photo?"
        description="The photo is removed from FitTrack for good. Download it first if you want to keep a copy."
        confirmLabel="Delete photo"
        pending={remove.isPending}
        onConfirm={() => deleting && confirmDelete(deleting)}
      />
    </section>
  );
}

function Compare({ photos, units }: { photos: Photo[]; units: UnitSystem }) {
  const measurements = useMeasurements();
  const poses = POSES.filter((p) => photos.filter((ph) => ph.pose === p.value).length >= 2);
  const [pose, setPose] = useState<Pose | null>(poses[0]?.value ?? null);
  const active = poses.find((p) => p.value === pose)?.value ?? poses[0]?.value ?? null;
  // Newest first from the API; default to the earliest vs the latest photo of that pose.
  const options = photos.filter((p) => p.pose === active);
  const [beforeId, setBeforeId] = useState<string | null>(null);
  const [afterId, setAfterId] = useState<string | null>(null);
  const before = options.find((p) => p.id === beforeId) ?? options.at(-1);
  const after = options.find((p) => p.id === afterId) ?? options[0];

  if (!active || !before || !after) {
    return (
      <p className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
        Upload the same pose on two different days to compare them side by side.
      </p>
    );
  }

  const weightOn = (day: string) => {
    const kg = measurements.data?.find((m) => m.measured_on === day)?.weight_kg;
    return kg ? formatMeasurement("weight_kg", kg, units) : null;
  };

  const side = (photo: Photo, label: string, value: string, onChange: (id: string) => void) => (
    <figure className="grid content-start gap-2">
      <Field label={label} htmlFor={`compare-${label}`}>
        <NativeSelect id={`compare-${label}`} value={value} onChange={(e) => onChange(e.target.value)}>
          {options.map((p) => (
            <option key={p.id} value={p.id}>
              {fmtDay(p.taken_on)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <PrivateImage
        src={photo.image_url}
        alt={`${poseLabel(photo.pose)} photo from ${fmtDay(photo.taken_on)}`}
        className="aspect-[3/4] w-full rounded-lg bg-muted object-cover"
      />
      <figcaption className="text-sm text-muted-foreground">
        {fmtDay(photo.taken_on)}
        {weightOn(photo.taken_on) ? `, weighed ${weightOn(photo.taken_on)}` : ""}
      </figcaption>
    </figure>
  );

  return (
    <section aria-labelledby="compare-heading" className="rounded-xl border bg-card p-4 md:p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id="compare-heading" className="text-2xl">
          Compare
        </h2>
        {poses.length > 1 && (
          <div className="inline-flex rounded-lg border bg-surface p-1" role="group" aria-label="Pose">
            {poses.map((p) => (
              <button
                key={p.value}
                type="button"
                aria-pressed={active === p.value}
                onClick={() => {
                  setPose(p.value);
                  setBeforeId(null);
                  setAfterId(null);
                }}
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm",
                  active === p.value
                    ? "bg-primary font-semibold text-primary-foreground"
                    : "text-muted-foreground",
                )}
              >
                {p.label}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="grid grid-cols-2 gap-3">
        {side(before, "Before", before.id, setBeforeId)}
        {side(after, "After", after.id, setAfterId)}
      </div>
    </section>
  );
}
