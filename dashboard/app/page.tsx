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
  console.log("Teacher Dashboard Rendered");
  const [isLoaded, setIsLoaded] = React.useState(false);

  React.useEffect(() => {
    setIsLoaded(true);
  }, []);

  if (!isLoaded) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <div className="h-12 w-12 border-4 border-primary border-t-transparent rounded-full animate-spin" />
          <p className="text-muted-foreground animate-pulse font-medium">Booting Command Center...</p>
        </div>
      </div>
    );
  }

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-h-screen flex flex-col">
        <TopNavbar />
        <main className="flex-1 overflow-auto bg-background/50 forced-visible" style={{ minHeight: 'calc(100vh - 64px)', display: 'block !important' }}>
          <div className="container mx-auto p-4 md:p-6 space-y-6">
            {/* DIAGNOSTIC MARKER */}
            <div className="hidden">DIAGNOSTIC: Dashboard Main Visible</div>
            
            {/* MOBILE VISIBILITY TEST */}
            <div className="md:hidden block bg-red-500 text-white p-2 text-center font-bold">
              MOBILE CONTENT AREA ACTIVE
            </div>
            
            {/* Page header */}
            <div className="flex flex-col gap-1 border-2 border-dashed border-red-500 md:border-none p-2 md:p-0">
              <h1 className="text-2xl font-bold tracking-tight text-balance">
                Welcome back, Ms. Anjali
              </h1>
              <p className="text-muted-foreground">
                Here&apos;s an overview of your teaching progress and student performance.
              </p>
            </div>

            {/* Metric cards */}
            <MetricCards />

            {/* Charts section - TEMPORARILY DISABLED FOR MOBILE REPAIR */}
            {/* 
            <div className="grid gap-4 lg:grid-cols-3">
              <PerformanceChart />
              <SyllabusChart />
            </div>
            */}

            {/* Hours chart - TEMPORARILY DISABLED FOR MOBILE REPAIR */}
            {/* <HoursChart /> */}

            {/* Batches table - TEMPORARILY DISABLED FOR MOBILE REPAIR */}
            {/* <BatchesTable /> */}
          </div>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
