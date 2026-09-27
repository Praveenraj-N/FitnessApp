"use client";

import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";

export interface WeightChartPoint {
  /** Days since the first point, so gaps between weigh-ins keep their real spacing. */
  x: number;
  label: string;
  weight: number;
  trend: number;
}

interface WeightChartProps {
  data: WeightChartPoint[];
  unit: string;
  target: number | null;
  /** Tick positions (x values) and their labels. */
  ticks: { x: number; label: string }[];
  /** The x value of the range's last day, so the axis always spans the whole range. */
  span: number;
}

function ChartTooltip({ active, payload, unit }: TooltipContentProps<number, string> & { unit: string }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload as WeightChartPoint;
  return (
    <div className="rounded-lg border bg-popover px-3 py-2 text-sm shadow-md">
      <p className="font-semibold">{p.label}</p>
      <p>
        Weighed: <span className="numeric">{p.weight}</span> {unit}
      </p>
      <p className="text-muted-foreground">
        Trend: <span className="numeric">{p.trend}</span> {unit}
      </p>
    </div>
  );
}

/**
 * Daily weigh-ins as neutral dots (noise) and the 7-day trend as the one coloured line (signal).
 * One axis; the optional target weight is a dashed reference line.
 */
export default function WeightChart({ data, unit, target, ticks, span }: WeightChartProps) {
  const values = data.flatMap((d) => [d.weight, d.trend]);
  // A distant target would flatten the trend into a line; the page shows it as a number instead.
  const nearby = Math.max(3, (Math.max(...values) - Math.min(...values)) * 0.5);
  const showTarget =
    target !== null && target >= Math.min(...values) - nearby && target <= Math.max(...values) + nearby;
  if (showTarget) values.push(target!);
  const pad = Math.max(0.5, (Math.max(...values) - Math.min(...values)) * 0.15);
  const domain: [number, number] = [
    Math.floor((Math.min(...values) - pad) * 2) / 2,
    Math.ceil((Math.max(...values) + pad) * 2) / 2,
  ];
  return (
    <ResponsiveContainer width="100%" height={260}>
      <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis
          type="number"
          dataKey="x"
          domain={[0, Math.max(span, 1)]}
          ticks={ticks.map((t) => t.x)}
          tickFormatter={(x: number) => ticks.find((t) => t.x === x)?.label ?? ""}
          tickLine={false}
          axisLine={{ stroke: "var(--chart-grid)" }}
          tick={{ fill: "var(--ink-soft)", fontSize: 12 }}
        />
        <YAxis
          domain={domain}
          tickLine={false}
          axisLine={false}
          width={48}
          tick={{ fill: "var(--ink-soft)", fontSize: 12 }}
          tickFormatter={(v: number) => v.toLocaleString("en-IN", { maximumFractionDigits: 1 })}
        />
        {showTarget && (
          <ReferenceLine
            y={target!}
            stroke="var(--chart-target)"
            strokeDasharray="4 3"
            strokeWidth={2}
            label={{
              value: `Target ${target} ${unit}`,
              position: "insideTopRight",
              fill: "var(--ink-soft)",
              fontSize: 12,
            }}
          />
        )}
        <Tooltip
          cursor={{ stroke: "var(--chart-grid)", strokeWidth: 2 }}
          content={(props) => (
            <ChartTooltip {...(props as TooltipContentProps<number, string>)} unit={unit} />
          )}
        />
        <Scatter
          dataKey="weight"
          fill="var(--chart-target)"
          fillOpacity={0.6}
          stroke="var(--card)"
          strokeWidth={2}
          shape="circle"
          isAnimationActive={false}
          legendType="none"
        />
        <Line
          dataKey="trend"
          type="monotone"
          stroke="var(--chart-protein)"
          strokeWidth={2}
          dot={false}
          activeDot={{ r: 5, fill: "var(--chart-protein)", stroke: "var(--card)", strokeWidth: 2 }}
          isAnimationActive={false}
        />
      </ComposedChart>
    </ResponsiveContainer>
  );
}
