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

interface MetricCardsProps {
  isEmpty?: boolean
}

export function MetricCards({ isEmpty = false }: MetricCardsProps) {
  const displayMetrics = isEmpty ? [
    {
      title: "Total Students",
      value: "0",
      change: "No data",
      changeLabel: "yet",
      trend: "up" as const,
      icon: Users,
    },
    {
      title: "Active Batches",
      value: "0",
      change: "Ready to start",
      changeLabel: "",
      trend: "up" as const,
      icon: CalendarCheck,
    },
    {
      title: "Attendance Today",
      value: "--",
      change: "Not started",
      changeLabel: "",
      trend: "up" as const,
      icon: BookOpen,
    },
    {
      title: "Pending Fees",
      value: "₹0",
      change: "No dues",
      changeLabel: "yet",
      trend: "up" as const,
      icon: FileText,
    },
  ] : metrics

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {displayMetrics.map((metric) => (
        <Card key={metric.title} className="relative overflow-hidden group hover:shadow-lg transition-all duration-300 border-slate-100">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-bold text-muted-foreground uppercase tracking-wider">
              {metric.title}
            </CardTitle>
            <div className="flex size-10 items-center justify-center rounded-xl bg-primary/10 group-hover:scale-110 transition-transform duration-300">
              <metric.icon className="size-5 text-primary" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-black tracking-tight text-slate-900">{metric.value}</div>
            <div className="flex items-center gap-1.5 mt-2">
              {!isEmpty && (
                <>
                  {metric.trend === "up" ? (
                    <TrendingUp className="size-3.5 text-success" />
                  ) : (
                    <TrendingDown className="size-3.5 text-destructive" />
                  )}
                </>
              )}
              <span className={`text-xs font-bold ${
                isEmpty ? "text-muted-foreground" : (metric.trend === "up" ? "text-success" : "text-destructive")
              }`}>
                {metric.change}
              </span>
              <span className="text-xs text-muted-foreground font-medium">{metric.changeLabel}</span>
            </div>
          </CardContent>
          {/* Subtle decorative element */}
          <div className="absolute -right-4 -top-4 size-24 rounded-full bg-primary/5 group-hover:bg-primary/10 transition-colors" />
        </Card>
      ))}
    </div>
  )
}

