"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { dateTime, Pager, TableWrap, td, th } from "@/components/admin/admin-ui";
import { NativeSelect } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Input } from "@/components/ui/input";
import { useAuditLogs } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/client";
import { useDebouncedValue } from "@/lib/api/nutrition";

const GROUPS = [
  { value: "", label: "Everything" },
  { value: "admin.", label: "Admin changes" },
  { value: "auth.", label: "Sign-ins and security" },
  { value: "billing.", label: "Billing" },
  { value: "account.", label: "Account" },
];

export default function AuditLogPage() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading audit log" />}>
      <AuditLog />
    </Suspense>
  );
}

function AuditLog() {
  const params = useSearchParams();
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [target, setTarget] = useState(params.get("target") ?? "");
  const [offset, setOffset] = useState(0);
  const actorSearch = useDebouncedValue(actor);
  const targetSearch = useDebouncedValue(target);
  const logs = useAuditLogs({ action, actor: actorSearch, target_id: targetSearch, offset });

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-1">
          <label htmlFor="audit-action" className="text-sm font-semibold">
            Show
          </label>
          <NativeSelect
            id="audit-action"
            value={action}
            onChange={(e) => {
              setAction(e.target.value);
              setOffset(0);
            }}
          >
            {GROUPS.map((g) => (
              <option key={g.value} value={g.value}>
                {g.label}
              </option>
            ))}
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <label htmlFor="audit-actor" className="text-sm font-semibold">
            Done by (email)
          </label>
          <Input id="audit-actor" value={actor} onChange={(e) => setActor(e.target.value)} />
        </div>
        <div className="grid gap-1">
          <label htmlFor="audit-target" className="text-sm font-semibold">
            Target ID
          </label>
          <Input
            id="audit-target"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className="w-80"
          />
        </div>
      </div>
      {logs.isPending ? (
        <PageSkeleton label="Loading audit log" />
      ) : logs.error ? (
        <ErrorState message={errorMessage(logs.error)} onRetry={() => logs.refetch()} />
      ) : (
        <>
          <TableWrap caption="Audit log, newest first">
            <thead>
              <tr>
                {["When", "Action", "By", "Target", "Details"].map((h) => (
                  <th key={h} className={th} scope="col">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {logs.data.items.map((a) => (
                <tr key={a.id}>
                  <td className={`${td} whitespace-nowrap`}>{dateTime.format(new Date(a.created_at))}</td>
                  <td className={`${td} font-mono text-xs`}>{a.action}</td>
                  <td className={td}>{a.actor_email ?? "System"}</td>
                  <td className={`${td} font-mono text-xs`}>
                    {a.target_type ? `${a.target_type} ${a.target_id ?? ""}` : "–"}
                  </td>
                  <td className={td}>
                    {Object.keys(a.metadata).length > 0 && (
                      <details>
                        <summary className="cursor-pointer text-primary">View</summary>
                        <pre className="mt-1 max-w-md overflow-x-auto rounded bg-muted p-2 text-xs whitespace-pre-wrap">
                          {JSON.stringify(a.metadata, null, 2)}
                        </pre>
                      </details>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
          <Pager total={logs.data.total} offset={offset} limit={50} onChange={setOffset} />
        </>
      )}
    </div>
  );
}
