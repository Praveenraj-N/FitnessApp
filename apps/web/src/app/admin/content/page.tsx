"use client";

import { Megaphone } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge, shortDate } from "@/components/admin/admin-ui";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Field, FormAlert, SubmitButton } from "@/components/forms/field";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAdminAnnouncements, useAnnouncementMutations } from "@/lib/api/admin";
import { errorMessage, type Schemas } from "@/lib/api/client";

type Item = Schemas["AnnouncementOut"];
const EMPTY = {
  title: "",
  body: "",
  link_href: "",
  link_label: "",
  starts_on: "",
  ends_on: "",
  is_published: false,
};

export default function AdminContentPage() {
  const items = useAdminAnnouncements();
  const { save, remove } = useAnnouncementMutations();
  const [editing, setEditing] = useState<Item | "new" | null>(null);
  const [deleting, setDeleting] = useState<Item | null>(null);

  if (items.isPending) return <PageSkeleton label="Loading announcements" />;
  if (items.error) return <ErrorState message={errorMessage(items.error)} onRetry={() => items.refetch()} />;

  async function togglePublished(item: Item) {
    try {
      await save.mutateAsync({
        id: item.id,
        body: {
          title: item.title,
          body: item.body,
          link_href: item.link_href,
          link_label: item.link_label,
          starts_on: item.starts_on,
          ends_on: item.ends_on,
          is_published: !item.is_published,
        },
      });
      toast.success(item.is_published ? "Unpublished" : "Published");
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-prose text-sm text-muted-foreground">
          Short notices on everyone&apos;s dashboard, such as new foods or a holiday. At most three show at
          once.
        </p>
        <Button onClick={() => setEditing("new")}>New announcement</Button>
      </div>

      {editing && (
        <AnnouncementForm
          key={editing === "new" ? "new" : editing.id}
          item={editing === "new" ? null : editing}
          onDone={() => setEditing(null)}
        />
      )}

      {items.data.length === 0 ? (
        <EmptyState
          icon={Megaphone}
          title="No announcements"
          description="Nothing is showing on dashboards."
        />
      ) : (
        <ul className="grid gap-3">
          {items.data.map((a) => (
            <li key={a.id} className="grid gap-2 rounded-xl border bg-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-semibold">
                  {a.title}{" "}
                  {a.is_published ? <Badge tone="good">Published</Badge> : <Badge tone="warn">Draft</Badge>}
                </p>
                <span className="flex gap-1">
                  <Button variant="ghost" size="sm" onClick={() => togglePublished(a)}>
                    {a.is_published ? "Unpublish" : "Publish"}
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => setEditing(a)}>
                    Edit
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="text-destructive"
                    onClick={() => setDeleting(a)}
                  >
                    Delete
                  </Button>
                </span>
              </div>
              <p className="text-sm">{a.body}</p>
              <p className="text-sm text-muted-foreground">
                {a.starts_on ? `From ${shortDate.format(new Date(a.starts_on))}` : "From now"}
                {a.ends_on ? ` until ${shortDate.format(new Date(a.ends_on))}` : ", no end date"}
                {a.link_href && `. Link: ${a.link_label} (${a.link_href})`}
              </p>
            </li>
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this announcement?"
        description="It disappears from dashboards straight away. The audit log keeps a record."
        confirmLabel="Delete announcement"
        pending={remove.isPending}
        onConfirm={async () => {
          if (!deleting) return;
          try {
            await remove.mutateAsync(deleting.id);
            toast.success("Announcement deleted");
          } catch (e) {
            toast.error(errorMessage(e));
          } finally {
            setDeleting(null);
          }
        }}
      />
    </div>
  );
}

function AnnouncementForm({ item, onDone }: { item: Item | null; onDone: () => void }) {
  const { save } = useAnnouncementMutations();
  const [v, setV] = useState(
    item
      ? {
          title: item.title,
          body: item.body,
          link_href: item.link_href ?? "",
          link_label: item.link_label ?? "",
          starts_on: item.starts_on ?? "",
          ends_on: item.ends_on ?? "",
          is_published: item.is_published,
        }
      : EMPTY,
  );
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setV((old) => ({ ...old, [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await save.mutateAsync({
        id: item?.id,
        body: {
          title: v.title.trim(),
          body: v.body.trim(),
          link_href: v.link_href.trim() || null,
          link_label: v.link_label.trim() || null,
          starts_on: v.starts_on || null,
          ends_on: v.ends_on || null,
          is_published: v.is_published,
        },
      });
      toast.success(item ? "Announcement saved" : "Announcement created");
      onDone();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      className="grid gap-3 rounded-xl border bg-card p-5"
      aria-label="Announcement"
    >
      <Field label="Title" htmlFor="an-title">
        <Input id="an-title" value={v.title} onChange={set("title")} maxLength={100} />
      </Field>
      <Field label="Message" htmlFor="an-body">
        <Input id="an-body" value={v.body} onChange={set("body")} maxLength={500} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          label="Link (optional)"
          htmlFor="an-href"
          hint="An app path like /nutrition/add, or an https:// link"
        >
          <Input id="an-href" value={v.link_href} onChange={set("link_href")} />
        </Field>
        <Field label="Link text" htmlFor="an-label">
          <Input id="an-label" value={v.link_label} onChange={set("link_label")} maxLength={40} />
        </Field>
        <Field label="Show from" htmlFor="an-start">
          <Input id="an-start" type="date" value={v.starts_on} onChange={set("starts_on")} />
        </Field>
        <Field label="Show until" htmlFor="an-end">
          <Input id="an-end" type="date" value={v.ends_on} onChange={set("ends_on")} />
        </Field>
      </div>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={v.is_published}
          onChange={set("is_published")}
          className="size-4 accent-[var(--leaf)]"
        />
        Publish
      </label>
      <FormAlert message={error} />
      <div className="flex gap-2">
        <SubmitButton pending={save.isPending} pendingLabel="Saving…">
          {item ? "Save" : "Create"}
        </SubmitButton>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
