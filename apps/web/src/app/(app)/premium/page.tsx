"use client";

import { Check, Crown, Loader2, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ApiError, errorMessage, type Schemas } from "@/lib/api/client";
import {
  formatMoney,
  payWithMock,
  payWithRazorpay,
  type Plan,
  startCheckout,
  useBilling,
  useInvalidateBilling,
  usePlans,
  verifyCheckout,
} from "@/lib/api/premium";
import { cn } from "@/lib/utils";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });

export default function PremiumPage() {
  const plans = usePlans();
  const billing = useBilling();
  const invalidate = useInvalidateBilling();
  const [busyPlan, setBusyPlan] = useState<string | null>(null);
  const [testCheckout, setTestCheckout] = useState<{ checkout: Schemas["CheckoutOut"]; plan: Plan } | null>(
    null,
  );
  const wasActivating = useRef(false);

  // Celebrate once the webhook turns "activating" into Premium.
  useEffect(() => {
    if (billing.data?.activating) wasActivating.current = true;
    if (wasActivating.current && billing.data?.is_premium) {
      wasActivating.current = false;
      toast.success("Welcome to Premium");
      void invalidate();
    }
  }, [billing.data, invalidate]);

  async function finish(result: Parameters<typeof verifyCheckout>[0]) {
    await verifyCheckout(result);
    await invalidate();
  }

  async function upgrade(plan: Plan) {
    setBusyPlan(plan.code);
    try {
      const checkout = await startCheckout(plan.code);
      if (checkout.provider === "mock") {
        setTestCheckout({ checkout, plan });
        return;
      }
      await finish(await payWithRazorpay(checkout));
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "CHECKOUT_CLOSED")) toast.error(errorMessage(e));
    } finally {
      setBusyPlan(null);
    }
  }

  async function payTest() {
    if (!testCheckout) return;
    setBusyPlan(testCheckout.plan.code);
    try {
      await finish(await payWithMock(testCheckout.checkout.subscription_id));
      setTestCheckout(null);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusyPlan(null);
    }
  }

  if (plans.isPending || billing.isPending) return <PageSkeleton label="Loading plans" />;
  if (plans.error) return <ErrorState message={errorMessage(plans.error)} onRetry={() => plans.refetch()} />;
  if (billing.error)
    return <ErrorState message={errorMessage(billing.error)} onRetry={() => billing.refetch()} />;

  const status = billing.data;
  const sub = status.subscription;

  return (
    <div className="grid gap-8">
      <PageHeader
        title="FitTrack Premium"
        description="Logging food and training stays free. Premium adds the features that cost real money to run."
      />

      {plans.data.is_test_mode && (
        <p className="-mt-4 rounded-lg border border-brinjal/40 bg-brinjal/5 px-3 py-2 text-sm">
          Test mode: checkout is simulated and no money is charged.
        </p>
      )}

      {status.is_premium && sub ? (
        <section className="grid gap-3 rounded-2xl bg-leaf p-6 text-white dark:bg-card dark:text-foreground">
          <p className="flex items-center gap-2 text-lg font-semibold">
            <Crown className="size-5 text-turmeric" aria-hidden /> You have Premium
          </p>
          <p>
            {sub.plan.name}.{" "}
            {sub.current_period_end &&
              (sub.cancel_at_period_end
                ? `Ends on ${date.format(new Date(sub.current_period_end))}.`
                : `Renews on ${date.format(new Date(sub.current_period_end))}.`)}
          </p>
          <Link
            href="/settings/billing"
            className={cn(buttonVariants({ variant: "outline" }), "justify-self-start text-foreground")}
          >
            Manage billing
          </Link>
        </section>
      ) : status.activating ? (
        <section className="flex items-center gap-3 rounded-2xl border bg-card p-6" role="status">
          <Loader2 className="size-5 animate-spin motion-reduce:animate-none" aria-hidden />
          <p>
            <span className="font-semibold">Confirming your payment…</span> Premium switches on as soon as the
            payment provider confirms it, usually within a minute.
          </p>
        </section>
      ) : null}

      <div className="grid gap-4 md:grid-cols-3">
        <section
          aria-labelledby="free-heading"
          className="grid content-start gap-4 rounded-2xl border bg-card p-6"
        >
          <h2 id="free-heading" className="text-3xl">
            Free
          </h2>
          <p className="numeric text-4xl">₹0</p>
          <ul className="grid gap-2">
            {plans.data.free_features.map((f) => (
              <li key={f} className="flex gap-2.5">
                <Check className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
                {f}
              </li>
            ))}
          </ul>
        </section>
        {plans.data.plans.map((plan) => {
          const yearly = plan.interval === "year";
          return (
            <section
              key={plan.code}
              aria-labelledby={`plan-${plan.code}`}
              className={cn(
                "grid content-start gap-4 rounded-2xl p-6",
                yearly ? "bg-leaf text-white dark:bg-leaf-soft dark:text-foreground" : "border bg-card",
              )}
            >
              <h2 id={`plan-${plan.code}`} className="text-3xl">
                {plan.name}
              </h2>
              <div>
                <p className="numeric text-4xl">
                  {formatMoney(plan.price_minor, plan.currency)}
                  <span className="ml-1 font-sans text-base font-normal opacity-85">
                    {yearly ? "a year" : "a month"}
                  </span>
                </p>
                {yearly && (
                  <p className="text-sm opacity-90">
                    {formatMoney(plan.monthly_equivalent_minor, plan.currency)} a month, billed yearly
                  </p>
                )}
              </div>
              <ul className="grid gap-2">
                {plan.features.map((f) => (
                  <li key={f.code} className="flex gap-2.5">
                    <Check className="mt-0.5 size-5 shrink-0" aria-hidden />
                    {f.label}
                  </li>
                ))}
              </ul>
              {!status.is_premium && (
                <Button
                  size="lg"
                  onClick={() => upgrade(plan)}
                  disabled={busyPlan !== null || status.activating}
                  className={cn(
                    yearly && "bg-white text-leaf hover:bg-white/90 dark:bg-leaf dark:text-white",
                  )}
                >
                  {busyPlan === plan.code && <Loader2 className="animate-spin" aria-hidden />}
                  Get {plan.name}
                </Button>
              )}
            </section>
          );
        })}
      </div>

      <div className="grid max-w-2xl gap-2 text-sm text-muted-foreground">
        <p className="flex gap-2">
          <ShieldCheck className="size-4 shrink-0 text-primary" aria-hidden />
          Payments are handled by Razorpay. FitTrack never sees your card or UPI details.
        </p>
        <p>Cancel any time in Settings; Premium stays until the end of the period you paid for.</p>
      </div>

      <Dialog open={testCheckout !== null} onOpenChange={(open) => !open && setTestCheckout(null)}>
        <DialogContent showCloseButton={false}>
          <DialogHeader>
            <DialogTitle className="text-xl font-semibold">Test payment</DialogTitle>
            <DialogDescription className="text-base">
              This stands in for Razorpay Checkout in test mode. No money moves; the app then receives a
              signed test webhook, exactly like a real payment.
            </DialogDescription>
          </DialogHeader>
          {testCheckout && (
            <p className="numeric text-3xl">
              {formatMoney(testCheckout.plan.price_minor, testCheckout.plan.currency)}{" "}
              <span className="font-sans text-base font-normal text-muted-foreground">
                {testCheckout.plan.name}
              </span>
            </p>
          )}
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>Cancel</DialogClose>
            <Button onClick={payTest} disabled={busyPlan !== null}>
              {busyPlan !== null && <Loader2 className="animate-spin" aria-hidden />}
              Pay (test)
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
