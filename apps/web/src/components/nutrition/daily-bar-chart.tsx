"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";

export interface DailyPoint {
  date: string;
  label: string;
  value: number;
  target: number | null;
}

interface DailyBarChartProps {
  data: DailyPoint[];
  unit: string;
  /** CSS colour for the bars (a validated chart token). */
  color: string;
  name: string;
}

const nf = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

function ChartTooltip({
  active,
  payload,
  unit,
  name,
}: TooltipContentProps<number, string> & { unit: string; name: string }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload as DailyPoint;
  return (
    <div className="rounded-lg border bg-popover px-3 py-2 text-sm shadow-md">
      <p className="font-semibold">{point.label}</p>
      <p>
        {name}: <span className="numeric">{nf.format(point.value)}</span> {unit}
      </p>
      {point.target !== null && (
        <p className="text-muted-foreground">
          Target: {nf.format(point.target)} {unit}
        </p>
      )}
    </div>
  );
}

function TargetTick(props: { cx?: number; cy?: number; payload?: DailyPoint; index?: number }) {
  const { cx, cy, payload, index } = props;
  if (cx === undefined || cy === undefined || payload?.target == null) return <g key={index} />;
  return (
    <line
      key={index}
      x1={cx - 14}
      x2={cx + 14}
      y1={cy}
      y2={cy}
      stroke="var(--chart-target)"
      strokeWidth={2}
      strokeDasharray="4 3"
    />
  );
}

/** One bar per day with that day's target as a dashed tick. One y-axis. */
export default function DailyBarChart({ data, unit, color, name }: DailyBarChartProps) {
  const dense = data.length > 14;
  return (
    <ResponsiveContainer width="100%" height={220}>
      <ComposedChart
        data={data}
        margin={{ top: 8, right: 4, bottom: 0, left: -12 }}
        barCategoryGap={dense ? 1 : "20%"}
      >
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis
          dataKey="label"
          tickLine={false}
          axisLine={{ stroke: "var(--chart-grid)" }}
          tick={{ fill: "var(--ink-soft)", fontSize: 12 }}
          interval={dense ? "preserveStartEnd" : 0}
          minTickGap={12}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          width={48}
          tick={{ fill: "var(--ink-soft)", fontSize: 12 }}
          tickFormatter={(v: number) => nf.format(v)}
        />
        <Tooltip
          cursor={{ fill: "var(--muted)", opacity: 0.6 }}
          content={(props) => (
            <ChartTooltip {...(props as TooltipContentProps<number, string>)} unit={unit} name={name} />
          )}
        />
        <Bar dataKey="value" fill={color} radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
        {/* The target as a dashed tick over each day's bar: works for one day or a changing target. */}
        <Line
          dataKey="target"
          stroke="none"
          dot={TargetTick}
          activeDot={false}
          isAnimationActive={false}
          legendType="none"
        />
      </ComposedChart>
    </ResponsiveContainer>
  );
}
