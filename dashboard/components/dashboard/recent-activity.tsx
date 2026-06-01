"use client"

import React from "react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Activity, Clock, UserPlus, CreditCard, CheckCircle2 } from "lucide-react"

interface ActivityItem {
  id: string
  type: 'student' | 'fee' | 'attendance' | 'batch'
  title: string
  description: string
  timestamp: string
}

interface RecentActivityProps {
  activities?: ActivityItem[]
}

export function RecentActivity({ activities = [] }: RecentActivityProps) {
  const isEmpty = activities.length === 0

  return (
    <Card className="col-span-1 lg:col-span-1 border-indigo-50/50 shadow-sm overflow-hidden flex flex-col">
      <CardHeader className="pb-3 border-b border-slate-50 bg-slate-50/30">
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Activity className="size-5 text-indigo-600" />
            Recent Activity
          </CardTitle>
          {!isEmpty && (
            <span className="text-xs font-bold text-indigo-600 hover:underline cursor-pointer">View All</span>
          )}
        </div>
      </CardHeader>
      <CardContent className="flex-1 p-0">
        {isEmpty ? (
          <div className="flex flex-col items-center justify-center py-12 px-6 text-center h-full min-h-[300px]">
            <div className="size-16 rounded-2xl bg-slate-50 border-2 border-dashed border-slate-200 flex items-center justify-center mb-4">
              <Clock className="size-8 text-slate-300" />
            </div>
            <h3 className="text-slate-900 font-bold mb-1">No activity yet</h3>
            <p className="text-sm text-muted-foreground max-w-[200px]">
              Your recent student updates and fee logs will appear here.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-50">
            {activities.map((activity) => (
              <div key={activity.id} className="p-4 hover:bg-slate-50/50 transition-colors group">
                <div className="flex gap-3">
                  <div className={`size-10 rounded-xl flex items-center justify-center flex-shrink-0 ${getActivityStyles(activity.type)}`}>
                    {getActivityIcon(activity.type)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-bold text-slate-900 truncate group-hover:text-indigo-600 transition-colors">
                      {activity.title}
                    </p>
                    <p className="text-xs text-muted-foreground truncate font-medium">
                      {activity.description}
                    </p>
                    <p className="text-[10px] text-slate-400 mt-1 font-bold uppercase tracking-wider">
                      {activity.timestamp}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function getActivityIcon(type: ActivityItem['type']) {
  switch (type) {
    case 'student': return <UserPlus className="size-5" />
    case 'fee': return <CreditCard className="size-5" />
    case 'attendance': return <CheckCircle2 className="size-5" />
    default: return <Activity className="size-5" />
  }
}

function getActivityStyles(type: ActivityItem['type']) {
  switch (type) {
    case 'student': return 'bg-indigo-50 text-indigo-600'
    case 'fee': return 'bg-emerald-50 text-emerald-600'
    case 'attendance': return 'bg-amber-50 text-amber-600'
    default: return 'bg-slate-50 text-slate-600'
  }
}
