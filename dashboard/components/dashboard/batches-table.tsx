"use client"

import { ChevronRight } from "lucide-react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { CircularProgress } from "@/components/dashboard/circular-progress"

export interface BatchData {
  id?: number
  name?: string
  batch_name?: string
  subject?: string
  lastTopic?: string
  progress?: number
  status?: "Completed" | "Ongoing" | "Delayed"
}

interface BatchesTableProps {
  batches?: BatchData[]
}

const SEED_BATCHES = [
  {
    name: "Class 10-A",
    subject: "Mathematics",
    lastTopic: "Quadratic Equations",
    progress: 78,
    status: "Ongoing" as const,
  },
  {
    name: "Class 10-B",
    subject: "Physics",
    lastTopic: "Light - Reflection & Refraction",
    progress: 85,
    status: "Completed" as const,
  },
  {
    name: "Class 12-Science",
    subject: "Chemistry",
    lastTopic: "Electrochemistry",
    progress: 92,
    status: "Completed" as const,
  },
  {
    name: "Class 9-C",
    subject: "Mathematics",
    lastTopic: "Triangles",
    progress: 45,
    status: "Delayed" as const,
  },
  {
    name: "Class 11-Science",
    subject: "Physics",
    lastTopic: "Laws of Motion",
    progress: 68,
    status: "Ongoing" as const,
  },
]

const statusStyles = {
  Completed: "bg-success/10 text-success border-success/20 hover:bg-success/20",
  Ongoing: "bg-info/10 text-info border-info/20 hover:bg-info/20",
  Delayed: "bg-warning/10 text-warning-foreground border-warning/20 hover:bg-warning/20",
}

export function BatchesTable({ batches = SEED_BATCHES }: BatchesTableProps) {
  const classList = batches || []

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="text-base font-semibold">Active Batches</CardTitle>
            <CardDescription>Recent activity across all your batches</CardDescription>
          </div>
          <Button variant="ghost" size="sm" className="text-primary">
            View All
            <ChevronRight className="ml-1 size-4" />
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Batch Name</TableHead>
              <TableHead>Subject</TableHead>
              <TableHead className="hidden md:table-cell">Last Topic Covered</TableHead>
              <TableHead className="text-center">Progress</TableHead>
              <TableHead className="text-center">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {classList.map((batch) => {
              const name = batch?.batch_name || batch?.name || "Unnamed Batch"
              const subject = batch?.subject || "No Subject"
              const lastTopic = batch?.lastTopic || "No topics covered yet"
              const progress = batch?.progress || 0
              const status = batch?.status || "Ongoing"

              return (
                <TableRow
                  key={name}
                  className="cursor-pointer transition-colors hover:bg-muted/50"
                  onClick={() => batch?.id && (window.location.href = `/classes/${batch.id}`)}
                >
                  <TableCell className="font-medium">{name}</TableCell>
                  <TableCell>{subject}</TableCell>
                  <TableCell className="hidden md:table-cell text-muted-foreground">
                    {lastTopic}
                  </TableCell>
                  <TableCell>
                    <div className="flex justify-center">
                      <CircularProgress value={progress} size={40} strokeWidth={3} />
                    </div>
                  </TableCell>
                  <TableCell className="text-center">
                    <Badge
                      variant="outline"
                      className={statusStyles[status] || statusStyles.Ongoing}
                    >
                      {status}
                    </Badge>
                  </TableCell>
                </TableRow>
              )
            })}
            {classList.length === 0 && (
              <TableRow>
                <TableCell colSpan={5} className="h-24 text-center text-muted-foreground">
                  No classes found yet. Get started by clicking '+ Create New Class'.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}

