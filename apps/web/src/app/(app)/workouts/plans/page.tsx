"use client";

import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { api, errorMessage, type Schemas, unwrap } from "@/lib/api/client";
import { useInvalidateWorkouts, usePlans, useTemplates, WEEKDAYS } from "@/lib/api/workouts";
import { cn } from "@/lib/utils";

function WeekStrip({ plan }: { plan: Schemas["PlanOut"] }) {
  return (
    <ol className="grid grid-cols-7 gap-1" aria-label="Weekly schedule">
      {plan.days.map((d) => {
        const training = !d.is_rest_day && d.exercises.length > 0;
        return (
          <li
            key={d.weekday}
            className={cn(
              "grid gap-0.5 rounded-md px-1 py-1.5 text-center text-xs",
              training ? "bg-accent text-accent-foreground" : "bg-muted text-muted-foreground",
            )}
          >
            <span className="font-semibold">{WEEKDAYS[d.weekday].slice(0, 3)}</span>
            <span className="truncate" title={training ? d.name : "Rest"}>
              {training ? d.name : "Rest"}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export default function PlansPage() {
  const router = useRouter();
  const plans = usePlans();
  const templates = useTemplates();
  const invalidate = useInvalidateWorkouts();

  const create = useMutation({
    mutationFn: (body: Schemas["PlanCreate"]) => unwrap(api.POST("/api/v1/workouts/plans", { body })),
    onSuccess: async (plan) => {
      await invalidate();
      toast.success(`${plan.name} is now your active plan`);
      router.push(`/workouts/plans/${plan.id}`);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
  const activate = useMutation({
    mutationFn: (id: string) =>
      unwrap(api.POST("/api/v1/workouts/plans/{plan_id}/activate", { params: { path: { plan_id: id } } })),
    onSuccess: async (plan) => {
      await invalidate();
      toast.success(`${plan.name} is now your active plan`);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  if (plans.isPending || templates.isPending) return <PageSkeleton label="Loading plans" />;
  if (plans.error) return <ErrorState message={errorMessage(plans.error)} onRetry={() => plans.refetch()} />;

  return (
    <>
      <PageHeader
        title="Workout plans"
        description="Your weekly split. The active plan decides what shows up in Today's workout."
      />
      <div className="grid gap-8">
        {plans.data.length > 0 && (
          <section aria-labelledby="mine-heading" className="grid gap-3">
            <h2 id="mine-heading" className="text-2xl">
              Your plans
            </h2>
            <ul className="grid gap-3 md:grid-cols-2">
              {plans.data.map((p) => (
                <li
                  key={p.id}
                  className={cn("grid gap-3 rounded-xl border bg-card p-4", p.is_active && "border-primary")}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-xl">{p.name}</h3>
                      <p className="text-sm text-muted-foreground">{p.training_days} training days a week</p>
                    </div>
                    {p.is_active && (
                      <span className="inline-flex items-center gap-1 text-sm font-semibold text-primary">
                        <CheckCircle2 className="size-4" aria-hidden /> Active
                      </span>
                    )}
                  </div>
                  <WeekStrip plan={p} />
                  <div className="flex gap-2">
                    <Link
                      href={`/workouts/plans/${p.id}`}
                      className={buttonVariants({ variant: "outline", size: "sm" })}
                    >
                      Edit
                    </Link>
                    {!p.is_active && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => activate.mutate(p.id)}
                        disabled={activate.isPending}
                      >
                        Make active
                      </Button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section aria-labelledby="templates-heading" className="grid gap-3">
          <h2 id="templates-heading" className="text-2xl">
            {plans.data.length ? "Start from a template" : "Choose a starting plan"}
          </h2>
          <p className="-mt-2 text-muted-foreground">You get your own copy to change however you like.</p>
          <ul className="grid gap-3 md:grid-cols-2">
            {templates.data?.map((t) => (
              <li key={t.id} className="grid content-start gap-3 rounded-xl border bg-card p-4">
                <h3 className="text-xl">{t.name}</h3>
                <p className="text-sm text-muted-foreground">{t.description}</p>
                <WeekStrip plan={t} />
                <Button
                  className="justify-self-start"
                  onClick={() => create.mutate({ template_id: t.id, activate: true })}
                  disabled={create.isPending}
                >
                  Use this plan
                </Button>
              </li>
            ))}
          </ul>
          <Button
            variant="outline"
            className="justify-self-start"
            onClick={() => create.mutate({ name: "My plan", activate: plans.data.length === 0 })}
            disabled={create.isPending}
          >
            <Plus aria-hidden /> Build my own from scratch
          </Button>
        </section>
      </div>
    </>
  );
}
