"use client"

import { Pie, PieChart, Cell, Label } from "recharts"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"

const chartData = [
  { status: "Completed", chapters: 42, fill: "var(--chart-1)" },
  { status: "Ongoing", chapters: 18, fill: "var(--chart-2)" },
  { status: "Not Started", chapters: 12, fill: "var(--chart-3)" },
]

const chartConfig = {
  chapters: {
    label: "Chapters",
  },
  Completed: {
    label: "Completed",
    color: "var(--chart-1)",
  },
  Ongoing: {
    label: "Ongoing",
    color: "var(--chart-2)",
  },
  "Not Started": {
    label: "Not Started",
    color: "var(--chart-3)",
  },
} satisfies ChartConfig

const totalChapters = chartData.reduce((acc, item) => acc + item.chapters, 0)

export function SyllabusChart() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">Syllabus Breakdown</CardTitle>
        <CardDescription>NCERT chapters progress overview</CardDescription>
      </CardHeader>
      <CardContent>
        <ChartContainer config={chartConfig} className="mx-auto h-[280px] w-full">
          <PieChart>
            <ChartTooltip content={<ChartTooltipContent hideLabel />} />
            <Pie
              data={chartData}
              dataKey="chapters"
              nameKey="status"
              innerRadius={70}
              outerRadius={100}
              strokeWidth={2}
              stroke="var(--background)"
            >
              {chartData.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={entry.fill} />
              ))}
              <Label
                content={({ viewBox }) => {
                  if (viewBox && "cx" in viewBox && "cy" in viewBox) {
                    return (
                      <text
                        x={viewBox.cx}
                        y={viewBox.cy}
                        textAnchor="middle"
                        dominantBaseline="middle"
                      >
                        <tspan
                          x={viewBox.cx}
                          y={viewBox.cy}
                          className="fill-foreground text-2xl font-bold"
                        >
                          {totalChapters}
                        </tspan>
                        <tspan
                          x={viewBox.cx}
                          y={(viewBox.cy || 0) + 20}
                          className="fill-muted-foreground text-xs"
                        >
                          Total Chapters
                        </tspan>
                      </text>
                    )
                  }
                }}
              />
            </Pie>
          </PieChart>
        </ChartContainer>
        
        {/* Legend */}
        <div className="flex flex-wrap justify-center gap-4 mt-4">
          {chartData.map((item) => (
            <div key={item.status} className="flex items-center gap-2">
              <div
                className="size-3 rounded-full"
                style={{ backgroundColor: item.fill }}
              />
              <span className="text-xs text-muted-foreground">
                {item.status} ({item.chapters})
              </span>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  )
}
