"use client"

import React from "react"
import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { TopNavbar } from "@/components/dashboard/top-navbar"
import { MetricCards } from "@/components/dashboard/metric-cards"
import { PerformanceChart } from "@/components/dashboard/performance-chart"
import { HoursChart } from "@/components/dashboard/hours-chart"
import { SyllabusChart } from "@/components/dashboard/syllabus-chart"
import { BatchesTable } from "@/components/dashboard/batches-table"
import { EmptyDashboard } from "@/components/dashboard/empty-dashboard"
import { RecentActivity } from "@/components/dashboard/recent-activity"
import { ErrorBoundary } from "@/components/dashboard/error-boundary"
import { supabase } from "@/lib/supabase"

export default function DashboardPage() {
  const [isLoaded, setIsLoaded] = React.useState(false)
  const [data, setData] = React.useState({
    studentCount: 0,
    batchCount: 0,
    attendanceRate: 0,
    pendingFees: 0,
    recentActivity: []
  })
  const [batches, setBatches] = React.useState([])

  React.useEffect(() => {
    async function fetchDashboardData() {
      try {
        const { data: { session } } = await supabase.auth.getSession()
        
        // Note: For now we'll simulate the user ID if not found, 
        // but in a real app session.user.id would be used.
        const userId = session?.user?.id || 'default-teacher'

        // 1. Fetch Batches
        const { data: batchData } = await supabase
          .from('dashboard_batches')
          .select('*')
        
        // 2. Fetch Students count
        const { count: studentCount } = await supabase
          .from('student_roster')
          .select('*', { count: 'exact', head: true })

        // 3. Fetch Fees
        const { data: feeData } = await supabase
          .from('fee_ledger')
          .select('amount')
        const totalPending = feeData?.reduce((acc, curr) => acc + curr.amount, 0) || 0

        setBatches(batchData || [])
        setData({
          studentCount: studentCount || 0,
          batchCount: batchData?.length || 0,
          attendanceRate: 0, // Logic for this would involve attendance table
          pendingFees: totalPending,
          recentActivity: []
        })
      } catch (error) {
        console.error("Error fetching dashboard data:", error)
      } finally {
        setIsLoaded(true)
      }
    }

    fetchDashboardData()
  }, [])

  if (!isLoaded) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <div className="h-12 w-12 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
          <p className="text-muted-foreground animate-pulse font-medium">Booting Command Center...</p>
        </div>
      </div>
    )
  }

  const classList = batches || []
  const isEmpty = classList.length === 0

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-h-screen flex flex-col">
        <TopNavbar />
        <main className="flex-1 overflow-auto bg-background/50 forced-visible" style={{ minHeight: 'calc(100vh - 64px)', display: 'block !important' }}>
          <ErrorBoundary>
            <div className="container mx-auto p-4 md:p-6 space-y-6">
              {/* Page header */}
              <div className="flex flex-col gap-1">
                <h1 className="text-3xl font-black tracking-tight text-slate-900 leading-none">
                  Welcome back, Anand
                </h1>
                <p className="text-muted-foreground font-medium">
                  Here&apos;s an overview of your teaching progress and student performance.
                </p>
              </div>

              {/* Metric cards */}
              <MetricCards 
                isEmpty={isEmpty} 
                data={{
                  students: data.studentCount,
                  batches: data.batchCount,
                  attendance: data.attendanceRate,
                  fees: data.pendingFees
                }}
              />

              {/* Main Content Area */}
              {isEmpty ? (
                <div className="space-y-12 animate-in fade-in duration-300">
                  {/* Empty State Onboarding */}
                  <EmptyDashboard name="Anand" />

                  <RecentActivity />

                  {/* Ghost Preview Section */}
                  <div className="relative">
                    <div className="absolute inset-0 z-10 flex items-center justify-center backdrop-blur-[2px] bg-white/10 rounded-3xl">
                      <div className="bg-white/90 backdrop-blur-xl border border-indigo-100 px-6 py-3 rounded-full shadow-2xl flex items-center gap-3">
                        <div className="size-2 rounded-full bg-indigo-600 animate-ping" />
                        <span className="text-indigo-600 font-bold tracking-tight">Ghost Preview: Analytics will appear here</span>
                      </div>
                    </div>
                    <div className="grid gap-6 lg:grid-cols-3 opacity-30 grayscale blur-[4px] pointer-events-none select-none">
                      <PerformanceChart />
                      <SyllabusChart />
                      <div className="lg:col-span-3">
                        <HoursChart />
                      </div>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="space-y-6 animate-in fade-in duration-300">
                  <div className="grid gap-6 lg:grid-cols-3">
                    <PerformanceChart />
                    <SyllabusChart />
                    <RecentActivity />
                  </div>
                  <HoursChart />
                  <BatchesTable batches={classList} />
                </div>
              )}
            </div>
          </ErrorBoundary>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
