"use client"

import { Users, CalendarCheck, BookOpen, Wallet, TrendingUp, TrendingDown } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

const metrics = [
  {
    title: "Students",
    value: "142",
    change: "+5%",
    changeLabel: "vs last month",
    trend: "up" as const,
    icon: Users,
  },
  {
    title: "Attendance Today",
    value: "94%",
    change: "+2%",
    changeLabel: "this week",
    trend: "up" as const,
    icon: CalendarCheck,
  },
  {
    title: "Active Batches",
    value: "12",
    change: "On track",
    changeLabel: "for finals",
    trend: "up" as const,
    icon: BookOpen,
  },
  {
    title: "Pending Fees",
    value: "₹4,200",
    change: "-2%",
    changeLabel: "needs attention",
    trend: "down" as const,
    icon: Wallet,
  },
]

interface MetricCardsProps {
  isEmpty?: boolean
  data?: {
    students: number
    batches: number
    attendance: number
    fees: number
  }
}

export function MetricCards({ isEmpty = false, data }: MetricCardsProps) {
  const displayMetrics = [
    {
      title: "Total Students",
      value: isEmpty ? "0" : (data?.students?.toString() || "0"),
      change: isEmpty ? "No data" : "+5%",
      changeLabel: isEmpty ? "yet" : "vs last month",
      trend: "up" as const,
      icon: Users,
      color: "bg-indigo-500",
    },
    {
      title: "Active Batches",
      value: isEmpty ? "0" : (data?.batches?.toString() || "0"),
      change: isEmpty ? "Ready to start" : "On track",
      changeLabel: "",
      trend: "up" as const,
      icon: CalendarCheck,
      color: "bg-purple-500",
    },
    {
      title: "Daily Attendance",
      value: isEmpty ? "0%" : `${data?.attendance || 0}%`,
      change: isEmpty ? "Not started" : "+2%",
      changeLabel: "",
      trend: "up" as const,
      icon: BookOpen,
      color: "bg-violet-500",
    },
    {
      title: "Pending Fees",
      value: isEmpty ? "₹0" : `₹${data?.fees?.toLocaleString() || 0}`,
      change: isEmpty ? "No dues" : "-2%",
      changeLabel: "needs attention",
      trend: "down" as const,
      icon: Wallet,
      color: "bg-fuchsia-500",
    },
  ]

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {displayMetrics.map((metric) => (
        <Card key={metric.title} className="relative overflow-hidden group hover:shadow-xl transition-all duration-300 border-indigo-50/50">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-bold text-muted-foreground uppercase tracking-widest">
              {metric.title}
            </CardTitle>
            <div className={`flex size-10 items-center justify-center rounded-xl ${metric.color} bg-opacity-10 text-opacity-100 group-hover:scale-110 transition-transform duration-300`}>
              <metric.icon className={`size-5 ${metric.color.replace('bg-', 'text-')}`} />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-black tracking-tight text-slate-900">{metric.value}</div>
            <div className="flex items-center gap-1.5 mt-2">
              {!isEmpty && (
                <>
                  {metric.trend === "up" ? (
                    <TrendingUp className="size-3.5 text-emerald-500" />
                  ) : (
                    <TrendingDown className="size-3.5 text-rose-500" />
                  )}
                </>
              )}
              <span className={`text-xs font-bold ${
                isEmpty ? "text-muted-foreground" : (metric.trend === "up" ? "text-emerald-600" : "text-rose-600")
              }`}>
                {metric.change}
              </span>
              <span className="text-xs text-muted-foreground font-medium">{metric.changeLabel}</span>
            </div>
          </CardContent>
          {/* subtle amethyst gradient bottom border */}
          <div className="absolute bottom-0 left-0 h-1 w-full bg-gradient-to-r from-transparent via-indigo-500/20 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
        </Card>
      ))}
    </div>
  )
}

