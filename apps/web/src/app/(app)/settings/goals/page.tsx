"use client";

import { toast } from "sonner";

import { TargetsReview } from "@/components/profile/targets-review";
import { EmptyState } from "@/components/states";
import { useGoals } from "@/lib/api/queries";

const dateFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });

export default function GoalSettingsPage() {
  const goals = useGoals();
  const current = goals.data?.[0];

  return (
    <div className="grid gap-10">
      {current && (
        <section aria-labelledby="current-heading" className="grid gap-2">
          <h2 id="current-heading" className="text-2xl">
            Current targets
          </h2>
          <p className="text-muted-foreground">
            <span className="numeric text-xl text-foreground">
              {current.target_calories.toLocaleString("en-IN")}
            </span>{" "}
            kcal, {Math.round(Number(current.protein_g))} g protein, {Math.round(Number(current.carbs_g))} g
            carbs, {Math.round(Number(current.fat_g))} g fat. Set{" "}
            {current.source === "manual" ? "by you" : "from your profile"} on{" "}
            {dateFormat.format(new Date(`${current.effective_from}T00:00:00`))}.
          </p>
        </section>
      )}

      <section aria-labelledby="update-heading" className="grid gap-4">
        <h2 id="update-heading" className="text-2xl">
          {current ? "Update targets" : "Set your targets"}
        </h2>
        <TargetsReview
          saveLabel="Use suggested targets"
          onSaved={(result) => {
            result.warnings.forEach((w) => toast.warning(w));
            toast.success("Targets updated from today.");
            goals.refetch();
          }}
        />
      </section>

      <section aria-labelledby="history-heading" className="grid gap-3">
        <h2 id="history-heading" className="text-2xl">
          History
        </h2>
        {goals.data && goals.data.length > 0 ? (
          <ul className="divide-y rounded-xl border bg-card">
            {goals.data.map((g) => (
              <li key={g.id} className="flex flex-wrap justify-between gap-2 px-4 py-3">
                <span>{dateFormat.format(new Date(`${g.effective_from}T00:00:00`))}</span>
                <span className="text-muted-foreground">
                  <span className="numeric text-foreground">{g.target_calories.toLocaleString("en-IN")}</span>{" "}
                  kcal ({g.source === "manual" ? "custom" : "suggested"})
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            title="No targets yet"
            description="Targets you set appear here, so you can see how they've changed."
          />
        )}
      </section>
    </div>
  );
}
