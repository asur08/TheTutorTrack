"use client"

import * as React from "react"
import { useParams } from "next/navigation"
import { 
  Users, 
  BookOpen, 
  CheckCircle2, 
  Circle, 
  Loader2,
  ArrowLeft,
  Search,
  Trash2
} from "lucide-react"
import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/dashboard/app-sidebar"
import { TopNavbar } from "@/components/dashboard/top-navbar"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { toast } from "sonner"

interface Topic {
  id: number
  name: string
  status: string
  planned_hours: number
  taught_hours: number
}

interface Student {
  id: number
  name: string
  status: string
  parent_id: number | null
}

interface BatchWorkspaceData {
  batch: {
    id: number
    name: string
    subject: string
  }
  syllabus: Topic[]
  roster: Student[]
}

export default function BatchWorkspacePage() {
  const { batch_id } = useParams()
  console.log("RENDER BatchWorkspacePage, batch_id:", batch_id);
  const [loading, setLoading] = React.useState(true)
  const [data, setData] = React.useState<BatchWorkspaceData | null>(null)
  const [searchQuery, setSearchQuery] = React.useState("")

  const fetchWorkspace = React.useCallback(async () => {
    console.log("FETCHWORKSPACE EXECUTION START, batch_id:", batch_id);
    try {
      setLoading(true)
      // Headers as per constitution: check for impersonationToken
      const headers: HeadersInit = {
        'Content-Type': 'application/json',
      }
      
      const impersonationToken = typeof window !== 'undefined' ? localStorage.getItem('impersonationToken') : null
      if (impersonationToken) {
        headers['Authorization'] = `Bearer ${impersonationToken}`
      }

      console.log("FETCHING FROM:", `/api/classes/${batch_id}/workspace`);
      const response = await fetch(`/api/classes/${batch_id}/workspace`, { headers })
      
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.message || 'Failed to fetch workspace')
      }

      const result = await response.json()
      console.log("FETCHWORKSPACE SUCCESS, data:", result);
      setData(result)
    } catch (error) {
      console.error('Error fetching workspace:', error)
      toast.error(error instanceof Error ? error.message : 'An error occurred while fetching data')
    } finally {
      console.log("FETCHWORKSPACE FINALLY SETTING LOADING TO FALSE");
      setLoading(false)
    }
  }, [batch_id])

  React.useEffect(() => {
    console.log("USEEFFECT TRIGGERED, calling fetchWorkspace");
    fetchWorkspace()
  }, [fetchWorkspace])

  const toggleTopic = async (topicId: number) => {
    try {
      const headers: HeadersInit = {
        'Content-Type': 'application/json',
      }
      
      const impersonationToken = typeof window !== 'undefined' ? localStorage.getItem('impersonationToken') : null
      if (impersonationToken) {
        headers['Authorization'] = `Bearer ${impersonationToken}`
      }

      const response = await fetch(`/api/classes/${batch_id}/syllabus/toggle`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ chapter_id: topicId })
      })

      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.message || 'Failed to toggle status')
      }

      const result = await response.json()
      
      // Update local state
      if (data) {
        setData({
          ...data,
          syllabus: data.syllabus.map(t => 
            t.id === topicId ? { ...t, status: result.new_status } : t
          )
        })
      }
      
      toast.success('Syllabus updated successfully')
    } catch (error) {
      console.error('Error toggling topic:', error)
      toast.error('Failed to update syllabus status')
    }
  }

  const deleteStudent = async (studentId: number) => {
    if (!confirm("Are you sure you want to remove this student?")) {
      return
    }

    try {
      const headers: HeadersInit = {
        'Content-Type': 'application/json',
      }
      
      const impersonationToken = typeof window !== 'undefined' ? localStorage.getItem('impersonationToken') : null
      if (impersonationToken) {
        headers['Authorization'] = `Bearer ${impersonationToken}`
      }

      const response = await fetch(`/teacher/student/delete/${studentId}`, {
        method: 'POST',
        headers,
      })

      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.message || 'Failed to delete student')
      }

      const result = await response.json()
      
      if (data) {
        setData({
          ...data,
          roster: data.roster.filter(s => s.id !== studentId)
        })
      }
      
      toast.success(result.message || 'Student removed successfully')
    } catch (error) {
      console.error('Error deleting student:', error)
      toast.error(error instanceof Error ? error.message : 'Failed to delete student')
    }
  }

  if (loading) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-background">
        <Loader2 className="size-8 animate-spin text-primary" />
      </div>
    )
  }

  if (!data) {
    return (
      <div className="flex h-screen w-full flex-col items-center justify-center bg-background gap-4">
        <p className="text-muted-foreground">Workspace not found.</p>
        <Button onClick={() => window.history.back()}>Go Back</Button>
      </div>
    )
  }

  const filteredRoster = data.roster.filter(s => 
    s.name.toLowerCase().includes(searchQuery.toLowerCase())
  )

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <TopNavbar />
        <main className="flex-1 overflow-auto">
          <div className="container mx-auto p-4 md:p-6 space-y-6">
            
            {/* Header */}
            <div className="flex items-center gap-4">
              <Button variant="ghost" size="icon" onClick={() => window.history.back()}>
                <ArrowLeft className="size-5" />
              </Button>
              <div className="flex flex-col gap-1">
                <h1 className="text-2xl font-bold tracking-tight">
                  {data.batch.name} Workspace
                </h1>
                <p className="text-muted-foreground">
                  {data.batch.subject} • {data.roster.length} Students enrolled
                </p>
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              
              {/* Section A: Student Roster */}
              <Card className="flex flex-col">
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between">
                    <div className="space-y-1">
                      <CardTitle className="text-lg font-semibold flex items-center gap-2">
                        <Users className="size-5 text-primary" />
                        Student Roster
                      </CardTitle>
                      <CardDescription>Management and enrollment list</CardDescription>
                    </div>
                    <Badge variant="secondary" className="bg-primary/10 text-primary">
                      {data.roster.length} Total
                    </Badge>
                  </div>
                  <div className="relative mt-4">
                    <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
                    <Input 
                      placeholder="Search students..." 
                      className="pl-9 bg-secondary/30 border-transparent focus:bg-background"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                    />
                  </div>
                </CardHeader>
                <CardContent className="flex-1">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Student Name</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead className="text-right">Actions</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {filteredRoster.map((student) => (
                        <TableRow key={student.id}>
                          <TableCell className="font-medium">{student.name}</TableCell>
                          <TableCell>
                            <Badge variant="outline" className={
                              student.status === 'active' 
                                ? "bg-success/10 text-success border-success/20" 
                                : "bg-warning/10 text-warning border-warning/20"
                            }>
                              {student.status}
                            </Badge>
                          </TableCell>
                          <TableCell className="text-right">
                            <div className="flex justify-end items-center gap-2">
                              <Button variant="ghost" size="sm">View Records</Button>
                              <Button 
                                variant="ghost" 
                                size="icon"
                                className="text-destructive hover:text-destructive hover:bg-destructive/10 h-8 w-8"
                                onClick={() => deleteStudent(student.id)}
                              >
                                <Trash2 className="size-4" />
                              </Button>
                            </div>
                          </TableCell>
                        </TableRow>
                      ))}
                      {filteredRoster.length === 0 && (
                        <TableRow>
                          <TableCell colSpan={3} className="h-24 text-center text-muted-foreground">
                            No students found.
                          </TableCell>
                        </TableRow>
                      )}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>

              {/* Section B: Syllabus GPS */}
              <Card className="flex flex-col border-primary/20 bg-primary/5">
                <CardHeader className="pb-3 border-b border-primary/10">
                  <div className="space-y-1">
                    <CardTitle className="text-lg font-semibold flex items-center gap-2">
                      <BookOpen className="size-5 text-primary" />
                      Syllabus GPS
                    </CardTitle>
                    <CardDescription>Track NCERT chapter completion</CardDescription>
                  </div>
                </CardHeader>
                <CardContent className="p-0 flex-1">
                  <div className="divide-y divide-primary/10">
                    {data.syllabus.map((topic) => (
                      <div 
                        key={topic.id} 
                        className="flex items-center justify-between p-4 transition-colors hover:bg-primary/10 cursor-pointer"
                        onClick={() => toggleTopic(topic.id)}
                      >
                        <div className="flex items-center gap-3">
                          {topic.status === 'completed' ? (
                            <div className="bg-primary rounded-full p-0.5">
                              <CheckCircle2 className="size-5 text-white" />
                            </div>
                          ) : (
                            <Circle className="size-5 text-muted-foreground" />
                          )}
                          <span className={topic.status === 'completed' ? "text-primary font-medium" : "text-foreground"}>
                            {topic.name}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-muted-foreground">
                            {topic.taught_hours}h / {topic.planned_hours}h
                          </span>
                        </div>
                      </div>
                    ))}
                    {data.syllabus.length === 0 && (
                      <div className="p-8 text-center text-muted-foreground">
                        No syllabus topics imported for this batch.
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>

            </div>
          </div>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
