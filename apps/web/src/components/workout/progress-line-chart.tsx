"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";

export interface ProgressPoint {
  label: string;
  value: number;
}

function ChartTooltip({ active, payload, unit }: TooltipContentProps<number, string> & { unit: string }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload as ProgressPoint;
  return (
    <div className="rounded-lg border bg-popover px-3 py-2 text-sm shadow-md">
      <p className="font-semibold">{p.label}</p>
      <p className="numeric">
        {p.value} {unit}
      </p>
    </div>
  );
}

/** A single-series trend (e.g. estimated 1RM per session). One axis, 2px line, 8px markers. */
export default function ProgressLineChart({ data, unit }: { data: ProgressPoint[]; unit: string }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis
          dataKey="label"
          tickLine={false}
          axisLine={{ stroke: "var(--chart-grid)" }}
          tick={{ fill: "var(--ink-soft)", fontSize: 12 }}
          minTickGap={16}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          width={48}
          tick={{ fill: "var(--ink-soft)", fontSize: 12 }}
          domain={["auto", "auto"]}
        />
        <Tooltip
          cursor={{ stroke: "var(--chart-grid)", strokeWidth: 2 }}
          content={(props) => (
            <ChartTooltip {...(props as TooltipContentProps<number, string>)} unit={unit} />
          )}
        />
        <Line
          dataKey="value"
          stroke="var(--chart-protein)"
          strokeWidth={2}
          dot={{ r: 4, fill: "var(--chart-protein)", stroke: "var(--card)", strokeWidth: 2 }}
          activeDot={{ r: 6 }}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
