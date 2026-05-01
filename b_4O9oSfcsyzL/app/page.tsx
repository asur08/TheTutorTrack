"use client"

import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { TopNavbar } from "@/components/dashboard/top-navbar"
import { MetricCards } from "@/components/dashboard/metric-cards"
import { PerformanceChart } from "@/components/dashboard/performance-chart"
import { HoursChart } from "@/components/dashboard/hours-chart"
import { SyllabusChart } from "@/components/dashboard/syllabus-chart"
import { BatchesTable } from "@/components/dashboard/batches-table"

export default function DashboardPage() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <TopNavbar />
        <main className="flex-1 overflow-auto">
          <div className="container mx-auto p-4 md:p-6 space-y-6">
            {/* Page header */}
            <div className="flex flex-col gap-1">
              <h1 className="text-2xl font-bold tracking-tight text-balance">
                Welcome back, Ms. Anjali
              </h1>
              <p className="text-muted-foreground">
                Here&apos;s an overview of your teaching progress and student performance.
              </p>
            </div>

            {/* Metric cards */}
            <MetricCards />

            {/* Charts section */}
            <div className="grid gap-4 lg:grid-cols-3">
              <PerformanceChart />
              <SyllabusChart />
            </div>

            {/* Hours chart */}
            <HoursChart />

            {/* Batches table */}
            <BatchesTable />
          </div>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
