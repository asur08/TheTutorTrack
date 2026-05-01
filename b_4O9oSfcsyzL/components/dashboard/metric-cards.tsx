"use client"

import { Users, CalendarCheck, BookOpen, FileText, TrendingUp, TrendingDown } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

const metrics = [
  {
    title: "Total Students",
    value: "142",
    change: "+5%",
    changeLabel: "vs last month",
    trend: "up" as const,
    icon: Users,
  },
  {
    title: "Average Attendance",
    value: "94%",
    change: "+2%",
    changeLabel: "this week",
    trend: "up" as const,
    icon: CalendarCheck,
  },
  {
    title: "Syllabus Progress",
    value: "68%",
    change: "On track",
    changeLabel: "for finals",
    trend: "up" as const,
    icon: BookOpen,
  },
  {
    title: "Average Test Score",
    value: "82/100",
    change: "-2%",
    changeLabel: "needs attention",
    trend: "down" as const,
    icon: FileText,
  },
]

export function MetricCards() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {metrics.map((metric) => (
        <Card key={metric.title} className="relative overflow-hidden">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              {metric.title}
            </CardTitle>
            <div className="flex size-9 items-center justify-center rounded-lg bg-primary/10">
              <metric.icon className="size-4 text-primary" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tracking-tight">{metric.value}</div>
            <div className="flex items-center gap-1.5 mt-1">
              {metric.trend === "up" ? (
                <TrendingUp className="size-3.5 text-success" />
              ) : (
                <TrendingDown className="size-3.5 text-destructive" />
              )}
              <span className={`text-xs font-medium ${
                metric.trend === "up" ? "text-success" : "text-destructive"
              }`}>
                {metric.change}
              </span>
              <span className="text-xs text-muted-foreground">{metric.changeLabel}</span>
            </div>
          </CardContent>
          {/* Subtle decorative element */}
          <div className="absolute -right-4 -top-4 size-24 rounded-full bg-primary/5" />
        </Card>
      ))}
    </div>
  )
}
