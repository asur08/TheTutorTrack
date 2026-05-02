"use client"

import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"

const chartData = [
  { batch: "10-A", taught: 8, planned: 10 },
  { batch: "10-B", taught: 9, planned: 10 },
  { batch: "12-Sci", taught: 12, planned: 12 },
  { batch: "9-C", taught: 6, planned: 8 },
  { batch: "11-Sci", taught: 10, planned: 10 },
]

const chartConfig = {
  taught: {
    label: "Hours Taught",
    color: "var(--chart-1)",
  },
  planned: {
    label: "Planned",
    color: "var(--chart-2)",
  },
} satisfies ChartConfig

export function HoursChart() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">Weekly Progress</CardTitle>
        <CardDescription>Hours taught vs planned per batch</CardDescription>
      </CardHeader>
      <CardContent>
        <ChartContainer config={chartConfig} className="h-[280px] w-full">
          <BarChart
            data={chartData}
            margin={{ left: 12, right: 12, top: 12, bottom: 12 }}
          >
            <CartesianGrid vertical={false} strokeDasharray="3 3" className="stroke-muted" />
            <XAxis
              dataKey="batch"
              tickLine={false}
              axisLine={false}
              tickMargin={8}
              className="text-xs fill-muted-foreground"
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              tickMargin={8}
              className="text-xs fill-muted-foreground"
            />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Bar
              dataKey="taught"
              fill="var(--color-taught)"
              radius={[4, 4, 0, 0]}
              barSize={20}
            />
            <Bar
              dataKey="planned"
              fill="var(--color-planned)"
              radius={[4, 4, 0, 0]}
              barSize={20}
              opacity={0.3}
            />
          </BarChart>
        </ChartContainer>
      </CardContent>
    </Card>
  )
}
