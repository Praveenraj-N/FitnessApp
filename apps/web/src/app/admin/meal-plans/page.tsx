"use client";

import Link from "next/link";
import { toast } from "sonner";

import { Badge, TableWrap, td, th } from "@/components/admin/admin-ui";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useAdminMealPlans, useUpdateMealPlan } from "@/lib/api/admin";
import { errorMessage, type Schemas } from "@/lib/api/client";

export default function AdminMealPlansPage() {
  const plans = useAdminMealPlans();
  const update = useUpdateMealPlan();

  async function change(
    plan: Schemas["AdminMealPlanRow"],
    body: Schemas["AdminMealPlanUpdate"],
    message: string,
  ) {
    try {
      await update.mutateAsync({ slug: plan.slug, body });
      toast.success(message);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  if (plans.isPending) return <PageSkeleton label="Loading meal plans" />;
  if (plans.error) return <ErrorState message={errorMessage(plans.error)} onRetry={() => plans.refetch()} />;

  return (
    <div className="grid gap-4">
      <p className="max-w-prose text-sm text-muted-foreground">
        Plans are built in <code>apps/api/seeds/meal_plans.yaml</code> from foods in the database, so their
        nutrition is always calculated. Here you can publish, unpublish and choose which are Premium.
      </p>
      <TableWrap caption="Meal plans">
        <thead>
          <tr>
            <th className={th} scope="col">
              Plan
            </th>
            <th className={`${th} text-right`} scope="col">
              kcal / day
            </th>
            <th className={`${th} text-right`} scope="col">
              Following
            </th>
            <th className={th} scope="col">
              State
            </th>
            <th className={th} scope="col">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {plans.data.map((p) => (
            <tr key={p.slug}>
              <td className={td}>
                <Link href={`/meal-plans/${p.slug}`} className="font-semibold text-primary hover:underline">
                  {p.name}
                </Link>
                <span className="block text-muted-foreground">{p.diet_type.replace("_", "-")}</span>
              </td>
              <td className={`${td} text-right numeric`}>{p.target_calories}</td>
              <td className={`${td} text-right numeric`}>{p.followers}</td>
              <td className={`${td} space-x-1`}>
                {p.is_published ? (
                  <Badge tone="good">Published</Badge>
                ) : (
                  <Badge tone="warn">Unpublished</Badge>
                )}
                {p.is_premium ? <Badge>Premium</Badge> : <Badge tone="good">Free</Badge>}
              </td>
              <td className={`${td} space-x-1 whitespace-nowrap`}>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    change(
                      p,
                      { is_published: !p.is_published },
                      p.is_published ? `${p.name} unpublished` : `${p.name} published`,
                    )
                  }
                >
                  {p.is_published ? "Unpublish" : "Publish"}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    change(
                      p,
                      { is_premium: !p.is_premium },
                      `${p.name} is now ${p.is_premium ? "free" : "Premium"}`,
                    )
                  }
                >
                  {p.is_premium ? "Make free" : "Make Premium"}
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
    </div>
  );
}
