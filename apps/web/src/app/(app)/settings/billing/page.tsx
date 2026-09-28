"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { errorMessage } from "@/lib/api/client";
import { downloadFile, formatMoney, useBilling, useCancelSubscription, usePayments } from "@/lib/api/premium";
import { cn } from "@/lib/utils";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });
const STATUS: Record<string, string> = {
  captured: "Paid",
  authorized: "Authorised",
  created: "Started",
  failed: "Failed",
  refunded: "Refunded",
};

export default function BillingSettingsPage() {
  const billing = useBilling();
  const payments = usePayments();
  const cancel = useCancelSubscription();
  const [confirming, setConfirming] = useState(false);

  if (billing.isPending) return <PageSkeleton label="Loading billing" />;
  if (billing.error)
    return <ErrorState message={errorMessage(billing.error)} onRetry={() => billing.refetch()} />;

  const { subscription: sub, is_premium: premium } = billing.data;
  const end = sub?.current_period_end ? date.format(new Date(sub.current_period_end)) : null;

  async function confirmCancel() {
    try {
      await cancel.mutateAsync();
      toast.success(end ? `Premium will end on ${end}` : "Premium cancelled");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setConfirming(false);
    }
  }

  return (
    <div className="grid gap-8">
      <section aria-labelledby="plan-heading" className="grid gap-3">
        <h2 id="plan-heading" className="text-2xl">
          Your plan
        </h2>
        {premium && sub ? (
          <div className="grid gap-2 rounded-xl border bg-card p-5">
            <p className="text-lg font-semibold">{sub.plan.name}</p>
            <p className="text-muted-foreground">
              {formatMoney(sub.plan.price_minor, sub.plan.currency)}{" "}
              {sub.plan.interval === "year" ? "a year" : "a month"}.{" "}
              {end && (sub.cancel_at_period_end ? `Cancelled: Premium ends on ${end}.` : `Renews on ${end}.`)}
            </p>
            {!sub.cancel_at_period_end && (
              <Button
                variant="outline"
                className="justify-self-start border-destructive/50 text-destructive hover:bg-destructive/5"
                onClick={() => setConfirming(true)}
              >
                Cancel Premium
              </Button>
            )}
          </div>
        ) : billing.data.activating ? (
          <p className="rounded-xl border bg-card p-5" role="status">
            Confirming your payment. Premium switches on as soon as it&apos;s confirmed.
          </p>
        ) : (
          <div className="grid gap-3 rounded-xl border bg-card p-5">
            <p>You&apos;re on the free plan.</p>
            <Link href="/premium" className={cn(buttonVariants(), "justify-self-start")}>
              See Premium plans
            </Link>
          </div>
        )}
      </section>

      <section aria-labelledby="payments-heading" className="grid gap-3">
        <h2 id="payments-heading" className="text-2xl">
          Payments
        </h2>
        {payments.isPending ? null : !payments.data?.length ? (
          <p className="text-muted-foreground">No payments yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <caption className="sr-only">Payment history</caption>
              <thead className="text-left text-muted-foreground">
                <tr>
                  <th scope="col" className="py-1 pr-4 font-semibold">
                    Date
                  </th>
                  <th scope="col" className="py-1 pr-4 text-right font-semibold">
                    Amount
                  </th>
                  <th scope="col" className="py-1 pr-4 font-semibold">
                    Status
                  </th>
                  <th scope="col" className="py-1">
                    <span className="sr-only">Receipt</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {payments.data.map((p) => (
                  <tr key={p.id}>
                    <td className="py-2 pr-4">{date.format(new Date(p.paid_at ?? p.created_at))}</td>
                    <td className="py-2 pr-4 text-right numeric">
                      {formatMoney(p.amount_minor, p.currency)}
                    </td>
                    <td className="py-2 pr-4">
                      {STATUS[p.status] ?? p.status}
                      {p.failure_reason && (
                        <span className="block text-muted-foreground">{p.failure_reason}</span>
                      )}
                    </td>
                    <td className="py-2 text-right">
                      {p.receipt_id && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() =>
                            downloadFile(
                              `/api/v1/billing/receipts/${p.receipt_id}`,
                              `${p.receipt_number ?? "receipt"}.pdf`,
                            ).catch((e) => toast.error(errorMessage(e)))
                          }
                        >
                          <Download aria-hidden /> Receipt
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="text-sm text-muted-foreground">
          Receipts confirm payments to FitTrack AI. They aren&apos;t GST tax invoices.
        </p>
      </section>

      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title="Cancel Premium?"
        description={`You won't be charged again. Premium stays on until ${end ?? "the end of this period"}, then your account moves to the free plan. Your logs stay as they are.`}
        confirmLabel="Cancel Premium"
        pending={cancel.isPending}
        onConfirm={confirmCancel}
      />
    </div>
  );
}
