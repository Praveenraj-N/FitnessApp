"use client";

import { Camera, ImageUp, Info, Loader2, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { NativeSelect } from "@/components/forms/field";
import { PageHeader } from "@/components/layout/page-header";
import { PremiumGate } from "@/components/premium/premium-gate";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { PrivateImage } from "@/components/progress/private-image";
import { ScanReview } from "@/components/scan/scan-review";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/api/client";
import { isAnalysing, type Scan, useAIStatus, useScan, useScanEdits, useStartScan } from "@/lib/api/ai";
import { useMe } from "@/lib/api/queries";
import { mealLabel, MEALS, type MealType } from "@/lib/meals";
import { checkPhotoFile } from "@/lib/progress";
import { useDiaryContext } from "@/lib/use-diary-context";
import { cn } from "@/lib/utils";

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export default function ScanPage() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading food scan" />}>
      <ScanFlow />
    </Suspense>
  );
}

function ScanFlow() {
  const params = useSearchParams();
  const router = useRouter();
  const scanId = params.get("id");
  const scan = useScan(scanId);
  const status = useAIStatus();
  const [preview, setPreview] = useState<string | null>(null);

  const quota = status.data?.quotas.find((q) => q.feature === "food_scan");
  const demo = status.data?.vision_provider === "mock";

  return (
    <div className="mx-auto grid max-w-2xl gap-6">
      <PageHeader
        title="Scan your plate"
        description="Take a photo of your meal. You check every food and portion before anything is saved."
      />
      {demo && (
        <p className="-mt-3 flex gap-2 rounded-lg border border-brinjal/40 bg-brinjal/5 px-3 py-2 text-sm">
          <Info className="mt-0.5 size-4 shrink-0 text-brinjal" aria-hidden />
          Demo mode: detections are simulated, but nutrition still comes from the real food database.
        </p>
      )}

      {!scanId ? (
        <PremiumGate
          feature="ai_food_scan"
          title="Scan your plate with Premium"
          description="Photograph a meal and FitTrack finds the foods and portions for you to check. Nutrition still comes from the food database, and nothing is saved until you confirm."
        >
          <Capture
            remaining={quota?.remaining}
            limit={quota?.daily_limit}
            needsVerification={status.data?.requires_verified_email ?? false}
            onStarted={(id, url) => {
              setPreview(url);
              router.replace(`/nutrition/scan?id=${id}`);
            }}
          />
        </PremiumGate>
      ) : scan.isPending ? (
        <PageSkeleton label="Loading scan" />
      ) : scan.error ? (
        <ErrorState message={errorMessage(scan.error)} onRetry={() => scan.refetch()} />
      ) : isAnalysing(scan.data) ? (
        <Analysing preview={preview} />
      ) : scan.data.status === "failed" ? (
        <Failed scan={scan.data} onRetry={() => router.replace("/nutrition/scan")} />
      ) : scan.data.status === "confirmed" ? (
        <Done scan={scan.data} />
      ) : (
        <Review scan={scan.data} preview={preview} />
      )}
    </div>
  );
}

function Capture({
  remaining,
  limit,
  needsVerification,
  onStarted,
}: {
  remaining?: number;
  limit?: number;
  needsVerification: boolean;
  onStarted: (id: string, previewUrl: string) => void;
}) {
  const start = useStartScan();
  const camera = useRef<HTMLInputElement>(null);
  const gallery = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);

  async function choose(file: File | undefined) {
    if (!file) return;
    const problem = checkPhotoFile(file);
    if (problem) return setError(problem);
    setError(null);
    try {
      const scan = await start.mutateAsync(file);
      onStarted(scan.id, URL.createObjectURL(file));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  if (needsVerification) {
    return (
      <p className="rounded-xl border bg-card p-5">
        Verify your email address to use food scanning. Check your inbox for the link, or resend it from the
        banner at the top of the page.
      </p>
    );
  }

  const outOfScans = remaining === 0;
  return (
    <section aria-labelledby="capture-heading" className="grid gap-5">
      <h2 id="capture-heading" className="sr-only">
        Take or choose a photo
      </h2>
      {/* The thali: the plate you're about to photograph. */}
      <div className="mx-auto grid aspect-square w-full max-w-xs place-items-center rounded-full border-[10px] border-steel bg-surface p-8 text-center shadow-[inset_0_0_0_2px_var(--border)]">
        {start.isPending ? (
          <p className="flex flex-col items-center gap-2 text-muted-foreground" role="status">
            <Loader2 className="size-8 animate-spin" aria-hidden /> Uploading…
          </p>
        ) : (
          <div className="grid gap-3">
            <Button
              size="lg"
              className="h-14 px-6 text-lg"
              onClick={() => camera.current?.click()}
              disabled={outOfScans}
            >
              <Camera className="size-6" aria-hidden /> Take a photo
            </Button>
            <Button variant="outline" onClick={() => gallery.current?.click()} disabled={outOfScans}>
              <ImageUp aria-hidden /> Choose from gallery
            </Button>
          </div>
        )}
      </div>
      <input
        ref={camera}
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        aria-label="Take a photo of your meal"
        onChange={(e) => choose(e.target.files?.[0])}
      />
      <input
        ref={gallery}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
        className="sr-only"
        tabIndex={-1}
        aria-label="Choose a meal photo"
        onChange={(e) => choose(e.target.files?.[0])}
      />
      {error && (
        <p role="alert" className="text-center text-sm font-medium text-destructive">
          {error}
        </p>
      )}
      {limit !== undefined && remaining !== undefined && (
        <p className="text-center text-sm text-muted-foreground">
          {outOfScans
            ? `You've used today's ${limit} scans. They reset at midnight; you can still log food by search.`
            : `${remaining} of ${limit} scans left today.`}
        </p>
      )}
      <ul className="mx-auto grid max-w-md gap-1 text-sm text-muted-foreground">
        <li>Shoot from above with the whole plate in the frame.</li>
        <li>Good light helps: near a window, or with the flash off.</li>
        <li>Separate bowls (katoris) are easier to recognise than a mixed plate.</li>
      </ul>
    </section>
  );
}

function Analysing({ preview }: { preview: string | null }) {
  return (
    <section className="grid justify-items-center gap-4" aria-live="polite">
      <div className="relative size-64 overflow-hidden rounded-full border-[10px] border-steel bg-muted">
        {preview && (
          // eslint-disable-next-line @next/next/no-img-element -- local object URL preview
          <img src={preview} alt="Your meal photo" className="size-full object-cover" />
        )}
        <span
          className="absolute inset-0 animate-pulse bg-surface/40 motion-reduce:animate-none"
          aria-hidden
        />
      </div>
      <p className="flex items-center gap-2 text-lg font-semibold" role="status">
        <Loader2 className="size-5 animate-spin motion-reduce:animate-none" aria-hidden /> Analysing your
        meal…
      </p>
      <p className="text-sm text-muted-foreground">This usually takes a few seconds.</p>
    </section>
  );
}

function Failed({ scan, onRetry }: { scan: Scan; onRetry: () => void }) {
  return (
    <section className="grid gap-3 rounded-xl border bg-card p-5" role="alert">
      <p className="text-lg font-semibold">
        {scan.error_code === "NOT_FOOD" ? "No food found" : "This scan didn't work"}
      </p>
      <p className="text-muted-foreground">{scan.error_message}</p>
      <div className="flex flex-wrap gap-2">
        <Button onClick={onRetry}>
          <RotateCcw aria-hidden /> Try another photo
        </Button>
        <Link href="/nutrition/add" className={buttonVariants({ variant: "outline" })}>
          Search foods instead
        </Link>
      </div>
    </section>
  );
}

function Done({ scan }: { scan: Scan }) {
  return (
    <section className="grid gap-3 rounded-xl border bg-card p-5">
      <p className="text-lg font-semibold">Saved to your diary</p>
      <p className="text-muted-foreground">
        {scan.items.length} foods, about {nf.format(scan.totals.calories)} kcal.
      </p>
      <div className="flex flex-wrap gap-2">
        <Link href="/nutrition" className={buttonVariants()}>
          Open diary
        </Link>
        <Link href="/nutrition/scan" className={buttonVariants({ variant: "outline" })}>
          Scan another meal
        </Link>
      </div>
    </section>
  );
}

function Review({ scan, preview }: { scan: Scan; preview: string | null }) {
  const router = useRouter();
  const me = useMe();
  const { today, meal: defaultMeal } = useDiaryContext();
  const edits = useScanEdits(scan.id);
  const [meal, setMeal] = useState<MealType>(defaultMeal);
  const [day, setDay] = useState<string | null>(null);
  const [discarding, setDiscarding] = useState(false);
  const date = day ?? today ?? "";
  const imageSrc = useMemo(() => preview ?? scan.image_url, [preview, scan.image_url]);

  useEffect(() => () => void (preview && URL.revokeObjectURL(preview)), [preview]);

  async function save() {
    try {
      const saved = await edits.confirm.mutateAsync({ meal_type: meal, log_date: date });
      toast.success(`Saved ${saved.items.length} foods to ${mealLabel(meal).toLowerCase()}`);
      router.push(`/nutrition?date=${date}`);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  async function discard() {
    try {
      await edits.discard.mutateAsync();
      toast.success("Scan discarded and photo deleted");
      router.replace("/nutrition/scan");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setDiscarding(false);
    }
  }

  const unresolved = scan.unresolved_count;
  return (
    <div className="grid gap-6">
      <div className="flex items-center gap-4">
        {imageSrc &&
          (preview ? (
            // eslint-disable-next-line @next/next/no-img-element -- local object URL preview
            <img
              src={preview}
              alt="Your meal photo"
              className="size-24 shrink-0 rounded-full border-4 border-steel object-cover"
            />
          ) : (
            <PrivateImage
              src={imageSrc}
              alt="Your meal photo"
              className="size-24 shrink-0 rounded-full border-4 border-steel object-cover"
            />
          ))}
        <p className="flex gap-2 text-sm">
          <Info className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
          {scan.disclaimer}
        </p>
      </div>

      <ScanReview scan={scan} />

      <section
        aria-labelledby="save-heading"
        className="grid gap-4 rounded-2xl bg-leaf p-5 text-white dark:bg-card dark:text-foreground"
      >
        <h2 id="save-heading" className="sr-only">
          Save to diary
        </h2>
        <dl className="grid grid-cols-4 gap-2 text-center">
          {(
            [
              ["kcal", scan.totals.calories],
              ["protein", scan.totals.protein_g],
              ["carbs", scan.totals.carbs_g],
              ["fat", scan.totals.fat_g],
            ] as const
          ).map(([label, value]) => (
            <div key={label}>
              <dd className="numeric text-2xl">{nf.format(value)}</dd>
              <dt className="text-sm opacity-90">{label === "kcal" ? "kcal" : `g ${label}`}</dt>
            </div>
          ))}
        </dl>
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1">
            <label htmlFor="scan-meal" className="text-sm font-semibold">
              Meal
            </label>
            <NativeSelect
              id="scan-meal"
              value={meal}
              onChange={(e) => setMeal(e.target.value as MealType)}
              className="text-foreground"
            >
              {MEALS.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </NativeSelect>
          </div>
          <div className="grid gap-1">
            <label htmlFor="scan-date" className="text-sm font-semibold">
              Date
            </label>
            <Input
              id="scan-date"
              type="date"
              value={date}
              max={today ?? undefined}
              onChange={(e) => setDay(e.target.value || null)}
              className="text-foreground"
            />
          </div>
        </div>
        {unresolved > 0 && (
          <p className="text-sm font-semibold" role="status">
            Choose a food for {unresolved} unmatched {unresolved === 1 ? "item" : "items"}, or remove{" "}
            {unresolved === 1 ? "it" : "them"}, to save.
          </p>
        )}
        <Button
          size="lg"
          onClick={save}
          disabled={unresolved > 0 || scan.items.length === 0 || edits.confirm.isPending || !date || !me.data}
          className={cn("bg-white text-leaf hover:bg-white/90 dark:bg-primary dark:text-primary-foreground")}
        >
          {edits.confirm.isPending && <Loader2 className="animate-spin" aria-hidden />}
          Save to {mealLabel(meal).toLowerCase()}
        </Button>
      </section>

      <Button variant="ghost" className="justify-self-center" onClick={() => setDiscarding(true)}>
        Discard scan
      </Button>
      <ConfirmDialog
        open={discarding}
        onOpenChange={setDiscarding}
        title="Discard this scan?"
        description="Nothing is added to your diary, and the photo is deleted straight away."
        confirmLabel="Discard scan"
        pending={edits.discard.isPending}
        onConfirm={discard}
      />
    </div>
  );
}
