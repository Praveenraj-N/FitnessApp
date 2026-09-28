"use client";

import { Download, FileText, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { NativeSelect } from "@/components/forms/field";
import { PageHeader } from "@/components/layout/page-header";
import { PremiumGate } from "@/components/premium/premium-gate";
import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { errorMessage, type Schemas } from "@/lib/api/client";
import { downloadFile, useCreateReport, useReports } from "@/lib/api/premium";

const day = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const fmt = (iso: string) => day.format(new Date(`${iso}T00:00:00Z`));

export default function ReportsPage() {
  return (
    <>
      <PageHeader
        title="Reports"
        description="A weekly or monthly summary of your food, training and body, as a PDF to keep or a CSV for spreadsheets."
      />
      <PremiumGate
        feature="reports"
        title="Weekly and monthly reports"
        description="Premium turns your logs into a tidy PDF or CSV: calories and protein by day, workouts and volume, records, and weight change."
      >
        <Reports />
      </PremiumGate>
    </>
  );
}

function Reports() {
  const reports = useReports();
  const create = useCreateReport();
  const [type, setType] = useState<Schemas["ReportType"]>("weekly");
  const [format, setFormat] = useState<Schemas["ReportFormat"]>("pdf");

  async function generate(event: React.FormEvent) {
    event.preventDefault();
    try {
      await create.mutateAsync({ type, format });
      toast.success("Report started. It'll be ready in a moment.");
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <div className="grid gap-6">
      <form onSubmit={generate} className="flex flex-wrap items-end gap-3 rounded-xl border bg-card p-5">
        <div className="grid gap-1">
          <label htmlFor="report-type" className="text-sm font-semibold">
            Period
          </label>
          <NativeSelect
            id="report-type"
            value={type}
            onChange={(e) => setType(e.target.value as Schemas["ReportType"])}
          >
            <option value="weekly">Last full week</option>
            <option value="monthly">Last full month</option>
          </NativeSelect>
        </div>
        <div className="grid gap-1">
          <label htmlFor="report-format" className="text-sm font-semibold">
            Format
          </label>
          <NativeSelect
            id="report-format"
            value={format}
            onChange={(e) => setFormat(e.target.value as Schemas["ReportFormat"])}
          >
            <option value="pdf">PDF</option>
            <option value="csv">CSV (spreadsheet)</option>
          </NativeSelect>
        </div>
        <Button type="submit" disabled={create.isPending}>
          {create.isPending && <Loader2 className="animate-spin" aria-hidden />}
          Create report
        </Button>
      </form>

      <section aria-labelledby="reports-heading">
        <h2 id="reports-heading" className="mb-3 text-2xl">
          Your reports
        </h2>
        {!reports.data?.length ? (
          <EmptyState icon={FileText} title="No reports yet" description="Create your first one above." />
        ) : (
          <ul className="grid gap-2" aria-live="polite">
            {reports.data.map((r) => (
              <li
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4"
              >
                <span>
                  <span className="font-semibold">
                    {r.type === "weekly" ? "Week" : "Month"} of {fmt(r.period_start)}
                  </span>{" "}
                  <span className="text-sm text-muted-foreground">
                    {fmt(r.period_start)} to {fmt(r.period_end)}, {r.format.toUpperCase()}
                  </span>
                </span>
                {r.status === "completed" ? (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      downloadFile(`/api/v1/reports/${r.id}/download`, `fittrack-report.${r.format}`).catch(
                        (e) => toast.error(errorMessage(e)),
                      )
                    }
                  >
                    <Download aria-hidden /> Download
                  </Button>
                ) : r.status === "failed" ? (
                  <span className="text-sm text-destructive">{r.error ?? "Failed"}</span>
                ) : (
                  <span className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
                    <Loader2 className="size-4 animate-spin motion-reduce:animate-none" aria-hidden />{" "}
                    Preparing…
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
