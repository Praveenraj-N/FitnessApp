"use client";

import { useState } from "react";

import { Badge, dateTime, money, Pager, shortDate, TableWrap, td, th } from "@/components/admin/admin-ui";
import { ErrorState, PageSkeleton } from "@/components/states";
import { useAdminPaymentEvents, useAdminPayments, useAdminSubscriptions } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/client";
import { cn } from "@/lib/utils";

const TABS = ["Payments", "Subscriptions", "Webhook events"] as const;

export default function AdminPaymentsPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("Payments");
  return (
    <div className="grid gap-4">
      <div
        className="inline-flex justify-self-start rounded-lg border bg-surface p-1"
        role="tablist"
        aria-label="Billing records"
      >
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className={cn(
              "rounded-md px-3 py-1.5 text-sm",
              tab === t ? "bg-primary font-semibold text-primary-foreground" : "text-muted-foreground",
            )}
          >
            {t}
          </button>
        ))}
      </div>
      <div role="tabpanel" aria-label={tab}>
        {tab === "Payments" ? <Payments /> : tab === "Subscriptions" ? <Subscriptions /> : <Events />}
      </div>
    </div>
  );
}

function Payments() {
  const [offset, setOffset] = useState(0);
  const data = useAdminPayments({ offset });
  if (data.isPending) return <PageSkeleton label="Loading payments" />;
  if (data.error) return <ErrorState message={errorMessage(data.error)} onRetry={() => data.refetch()} />;
  return (
    <>
      <TableWrap caption="Payments">
        <thead>
          <tr>
            {["Date", "Person", "Amount", "Status", "Reference"].map((h) => (
              <th key={h} className={th} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {data.data.items.map((p) => (
            <tr key={p.id}>
              <td className={td}>{dateTime.format(new Date(p.paid_at ?? p.created_at))}</td>
              <td className={td}>{p.user_email ?? "Deleted account"}</td>
              <td className={`${td} numeric`}>{money(p.amount_minor, p.currency)}</td>
              <td className={td}>
                <Badge tone={p.status === "captured" ? "good" : p.status === "failed" ? "bad" : "neutral"}>
                  {p.status}
                </Badge>
                {p.failure_reason && <span className="block text-muted-foreground">{p.failure_reason}</span>}
              </td>
              <td className={`${td} font-mono text-xs`}>
                {p.provider}: {p.provider_payment_id}
              </td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      <Pager total={data.data.total} offset={offset} limit={25} onChange={setOffset} />
    </>
  );
}

function Subscriptions() {
  const [offset, setOffset] = useState(0);
  const data = useAdminSubscriptions({ offset });
  if (data.isPending) return <PageSkeleton label="Loading subscriptions" />;
  if (data.error) return <ErrorState message={errorMessage(data.error)} onRetry={() => data.refetch()} />;
  return (
    <>
      <TableWrap caption="Subscriptions">
        <thead>
          <tr>
            {["Started", "Person", "Plan", "Status", "Period ends", "Reference"].map((h) => (
              <th key={h} className={th} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {data.data.items.map((s) => (
            <tr key={s.id}>
              <td className={td}>{shortDate.format(new Date(s.created_at))}</td>
              <td className={td}>{s.user_email ?? "Deleted account"}</td>
              <td className={td}>{s.plan}</td>
              <td className={td}>
                <Badge tone={s.status === "active" ? "good" : s.status === "halted" ? "bad" : "neutral"}>
                  {s.status}
                </Badge>
                {s.cancel_at_period_end && (
                  <span className="block text-muted-foreground">Cancels at period end</span>
                )}
              </td>
              <td className={td}>
                {s.current_period_end ? shortDate.format(new Date(s.current_period_end)) : "–"}
              </td>
              <td className={`${td} font-mono text-xs`}>{s.provider_subscription_id}</td>
            </tr>
          ))}
        </tbody>
      </TableWrap>
      <Pager total={data.data.total} offset={offset} limit={25} onChange={setOffset} />
    </>
  );
}

function Events() {
  const [offset, setOffset] = useState(0);
  const [failedOnly, setFailedOnly] = useState(false);
  const data = useAdminPaymentEvents({ failed_only: failedOnly || undefined, offset });
  return (
    <div className="grid gap-3">
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={failedOnly}
          onChange={(e) => {
            setFailedOnly(e.target.checked);
            setOffset(0);
          }}
          className="size-4 accent-[var(--leaf)]"
        />
        Only events that failed or weren&apos;t applied
      </label>
      {data.isPending ? (
        <PageSkeleton label="Loading webhook events" />
      ) : data.error ? (
        <ErrorState message={errorMessage(data.error)} onRetry={() => data.refetch()} />
      ) : (
        <>
          <TableWrap caption="Webhook events">
            <thead>
              <tr>
                {["Received", "Event", "Applied", "Event ID"].map((h) => (
                  <th key={h} className={th} scope="col">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.data.items.map((e) => (
                <tr key={e.id}>
                  <td className={td}>{dateTime.format(new Date(e.received_at))}</td>
                  <td className={td}>{e.event_type}</td>
                  <td className={td}>
                    {e.processing_error ? (
                      <Badge tone="bad">Error</Badge>
                    ) : e.processed_at ? (
                      <Badge tone="good">Applied</Badge>
                    ) : (
                      <Badge tone="warn">Pending</Badge>
                    )}
                    {e.processing_error && (
                      <span className="block text-muted-foreground">{e.processing_error}</span>
                    )}
                  </td>
                  <td className={`${td} font-mono text-xs`}>{e.provider_event_id}</td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
          <Pager total={data.data.total} offset={offset} limit={25} onChange={setOffset} />
        </>
      )}
    </div>
  );
}
