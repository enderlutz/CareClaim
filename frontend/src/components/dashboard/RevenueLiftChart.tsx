"use client";

import type { RevenueLiftData } from "@/types";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";

interface RevenueLiftChartProps {
  data: RevenueLiftData | null;
  loading: boolean;
}

const formatK = (val: number) => `$${(val / 1000).toFixed(0)}K`;

interface TooltipPayloadItem {
  name: string;
  value: number;
  color: string;
}

const CustomTooltip = ({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  label?: string;
}) => {
  if (active && payload && payload.length) {
    return (
      <div className="rounded-lg bg-white p-3 shadow-lg border border-gray-100 text-xs">
        <p className="font-semibold text-gray-900 mb-2">{label}</p>
        {payload.map((entry) => (
          <div key={entry.name} className="flex items-center gap-2 py-0.5">
            <div className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
            <span className="text-gray-600">{entry.name}:</span>
            <span className="font-semibold text-gray-900">{formatK(entry.value)}</span>
          </div>
        ))}
        {payload[0] && payload[1] && (
          <div className="mt-2 pt-2 border-t border-gray-100">
            <span className="text-medical-600 font-semibold">
              AI Lift: {formatK(payload[0].value - payload[1].value)}
            </span>
          </div>
        )}
      </div>
    );
  }
  return null;
};

export function RevenueLiftChart({ data, loading }: RevenueLiftChartProps) {
  if (loading) {
    return (
      <div className="h-64 rounded-lg bg-gray-50 animate-pulse flex items-center justify-center">
        <p className="text-sm text-gray-400">Loading chart...</p>
      </div>
    );
  }

  if (!data || data.monthly_data.length === 0) {
    return (
      <div className="h-64 rounded-lg bg-gray-50 flex items-center justify-center">
        <p className="text-sm text-gray-400">No revenue data available</p>
      </div>
    );
  }

  const chartData = data.monthly_data.map((row) => ({
    month: row.month,
    "AI Billed": row.total_billed,
    "Manual Estimate": row.estimated_manual_billing,
    "AI Revenue Lift": row.ai_revenue_lift,
    claims: row.claim_count,
  }));

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart
        data={chartData}
        margin={{ top: 4, right: 8, left: 8, bottom: 4 }}
        barGap={2}
        barCategoryGap="30%"
      >
        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
        <XAxis
          dataKey="month"
          tick={{ fontSize: 11, fill: "#94a3b8" }}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          tickFormatter={formatK}
          tick={{ fontSize: 11, fill: "#94a3b8" }}
          axisLine={false}
          tickLine={false}
          width={48}
        />
        <Tooltip content={<CustomTooltip />} />
        <Legend
          wrapperStyle={{ fontSize: 11, paddingTop: 12 }}
          formatter={(value) => <span style={{ color: "#64748b" }}>{value}</span>}
        />
        <Bar
          dataKey="Manual Estimate"
          fill="#e2e8f0"
          radius={[3, 3, 0, 0]}
          name="Without AI"
        />
        <Bar
          dataKey="AI Billed"
          fill="#1d6fdb"
          radius={[3, 3, 0, 0]}
          name="With AI"
        />
      </BarChart>
    </ResponsiveContainer>
  );
}
