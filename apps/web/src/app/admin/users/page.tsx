"use client";

import Link from "next/link";
import { useState } from "react";

import { Badge, dateTime, Pager, shortDate, TableWrap, td, th } from "@/components/admin/admin-ui";
import { NativeSelect } from "@/components/forms/field";
import { ErrorState, PageSkeleton } from "@/components/states";
import { Input } from "@/components/ui/input";
import { useAdminUsers } from "@/lib/api/admin";
import { useDebouncedValue } from "@/lib/api/nutrition";
import { errorMessage, type Schemas } from "@/lib/api/client";

export default function AdminUsersPage() {
  const [q, setQ] = useState("");
  const [role, setRole] = useState<Schemas["UserRole"] | "">("");
  const [status, setStatus] = useState<Schemas["AccountStatus"] | "">("");
  const [offset, setOffset] = useState(0);
  const search = useDebouncedValue(q);
  const users = useAdminUsers({ q: search, role: role || undefined, status: status || undefined, offset });

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid min-w-60 flex-1 gap-1">
          <label htmlFor="user-q" className="text-sm font-semibold">
            Search
          </label>
          <Input
            id="user-q"
            type="search"
            placeholder="Email or name"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
          />
        </div>
        <div className="grid gap-1">
          <label htmlFor="user-role" className="text-sm font-semibold">
            Role
          </label>
          <NativeSelect
            id="user-role"
            value={role}
            onChange={(e) => setRole(e.target.value as Schemas["UserRole"])}
          >
            <option value="">Any</option>
            <option value="user">User</option>
            <option value="admin">Admin</option>
            <option value="super_admin">Super admin</option>
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <label htmlFor="user-status" className="text-sm font-semibold">
            Status
          </label>
          <NativeSelect
            id="user-status"
            value={status}
            onChange={(e) => setStatus(e.target.value as Schemas["AccountStatus"])}
          >
            <option value="">Any</option>
            <option value="active">Active</option>
            <option value="suspended">Suspended</option>
          </NativeSelect>
        </div>
      </div>

      {users.isPending ? (
        <PageSkeleton label="Loading users" />
      ) : users.error ? (
        <ErrorState message={errorMessage(users.error)} onRetry={() => users.refetch()} />
      ) : (
        <>
          <TableWrap caption="Accounts">
            <thead>
              <tr>
                <th className={th} scope="col">
                  Person
                </th>
                <th className={th} scope="col">
                  Plan
                </th>
                <th className={th} scope="col">
                  Status
                </th>
                <th className={th} scope="col">
                  Joined
                </th>
                <th className={th} scope="col">
                  Last login
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {users.data.items.map((u) => (
                <tr key={u.id}>
                  <td className={td}>
                    <Link
                      href={`/admin/users/${u.id}`}
                      className="font-semibold text-primary hover:underline"
                    >
                      {u.email}
                    </Link>
                    <span className="block text-muted-foreground">
                      {u.name ?? "No name"}
                      {u.role !== "user" && ` (${u.role.replace("_", " ")})`}
                    </span>
                  </td>
                  <td className={td}>{u.is_premium ? <Badge tone="good">Premium</Badge> : "Free"}</td>
                  <td className={td}>
                    {u.status === "active" ? (
                      u.email_verified ? (
                        "Active"
                      ) : (
                        <Badge tone="warn">Unverified</Badge>
                      )
                    ) : (
                      <Badge tone="bad">{u.status}</Badge>
                    )}
                  </td>
                  <td className={td}>{shortDate.format(new Date(u.created_at))}</td>
                  <td className={td}>
                    {u.last_login_at ? dateTime.format(new Date(u.last_login_at)) : "Never"}
                  </td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
          <Pager total={users.data.total} offset={offset} limit={25} onChange={setOffset} />
        </>
      )}
    </div>
  );
}
