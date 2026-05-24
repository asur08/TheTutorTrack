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
  Trash2,
  ClipboardList,
  CalendarCheck,
  Plus,
  X,
  AlertTriangle,
  UserCheck,
  Clock,
  UserX,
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
import { ErrorBoundary } from "@/components/dashboard/error-boundary"

// ─── Types ────────────────────────────────────────────────────────────────────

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

interface HomeworkItem {
  id: number
  title: string
  description: string
  due_date: string
  assigned_to: string
}

type AttendanceStatus = "present" | "absent" | "late" | null

interface AttendanceRecord {
  [studentId: number]: AttendanceStatus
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

type ActiveTab = "syllabus" | "roster" | "homework" | "attendance"

// ─── Confirmation Modal ────────────────────────────────────────────────────────

interface ConfirmModalProps {
  isOpen: boolean
  studentName: string
  onConfirm: () => void
  onCancel: () => void
}

function ConfirmDeleteModal({ isOpen, studentName, onConfirm, onCancel }: ConfirmModalProps) {
  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm animate-in fade-in duration-200"
        onClick={onCancel}
      />
      {/* Modal */}
      <div className="relative bg-card border border-border rounded-xl shadow-2xl w-full max-w-md mx-4 p-6 animate-in zoom-in-95 duration-200">
        <button
          onClick={onCancel}
          className="absolute top-4 right-4 text-muted-foreground hover:text-foreground transition-colors"
        >
          <X className="size-4" />
        </button>

        <div className="flex flex-col items-center gap-4 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-destructive/10">
            <AlertTriangle className="size-7 text-destructive" />
          </div>
          <div className="space-y-1">
            <h2 className="text-lg font-semibold text-foreground">Remove Student</h2>
            <p className="text-sm text-muted-foreground">
              Are you sure you want to remove{" "}
              <span className="font-semibold text-foreground">{studentName}</span> from this class?
              This action cannot be undone.
            </p>
          </div>
        </div>

        <div className="flex gap-3 mt-6">
          <Button variant="outline" className="flex-1" onClick={onCancel}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            className="flex-1"
            onClick={onConfirm}
          >
            <Trash2 className="size-4 mr-2" />
            Yes, Remove
          </Button>
        </div>
      </div>
    </div>
  )
}

// ─── Tab Bar ──────────────────────────────────────────────────────────────────

interface TabBarProps {
  activeTab: ActiveTab
  onChange: (tab: ActiveTab) => void
}

const TABS: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
  { id: "syllabus", label: "Syllabus Tracker", icon: <BookOpen className="size-4" /> },
  { id: "roster", label: "Student Roster", icon: <Users className="size-4" /> },
  { id: "homework", label: "Homework", icon: <ClipboardList className="size-4" /> },
  { id: "attendance", label: "Attendance", icon: <CalendarCheck className="size-4" /> },
]

function TabBar({ activeTab, onChange }: TabBarProps) {
  return (
    <div className="flex items-center gap-1 bg-secondary/60 rounded-xl p-1 w-full overflow-x-auto">
      {TABS.map((tab) => (
        <button
          key={tab.id}
          onClick={() => onChange(tab.id)}
          className={[
            "flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-all duration-200 flex-1 justify-center",
            activeTab === tab.id
              ? "bg-card text-primary shadow-sm border border-border"
              : "text-muted-foreground hover:text-foreground hover:bg-secondary",
          ].join(" ")}
        >
          {tab.icon}
          <span className="hidden sm:inline">{tab.label}</span>
          <span className="sm:hidden">{tab.label.split(" ")[0]}</span>
        </button>
      ))}
    </div>
  )
}

// ─── Syllabus Panel ───────────────────────────────────────────────────────────

interface SyllabusPanelProps {
  syllabus: Topic[]
  onToggle: (id: number) => void
}

function SyllabusPanel({ syllabus = [], onToggle }: SyllabusPanelProps) {
  const syllabusList = syllabus || []
  const completed = syllabusList.filter((t) => t?.status === "completed").length
  const pct = syllabusList.length > 0 ? Math.round((completed / syllabusList.length) * 100) : 0

  return (
    <Card className="flex flex-col border-primary/20 bg-primary/5">
      <CardHeader className="pb-3 border-b border-primary/10">
        <div className="flex items-center justify-between">
          <div className="space-y-1">
            <CardTitle className="text-lg font-semibold flex items-center gap-2">
              <BookOpen className="size-5 text-primary" />
              Syllabus GPS
            </CardTitle>
            <CardDescription>Track NCERT chapter completion</CardDescription>
          </div>
          <div className="flex flex-col items-end gap-1">
            <span className="text-2xl font-bold text-primary">{pct}%</span>
            <span className="text-xs text-muted-foreground">
              {completed}/{syllabus.length} done
            </span>
          </div>
        </div>
        {/* Progress bar */}
        <div className="mt-3 h-2 w-full bg-primary/10 rounded-full overflow-hidden">
          <div
            className="h-full bg-primary rounded-full transition-all duration-500"
            style={{ width: `${pct}%` }}
          />
        </div>
      </CardHeader>
      <CardContent className="p-0 flex-1">
        <div className="divide-y divide-primary/10">
          {syllabus.map((topic) => (
            <div
              key={topic.id}
              className="flex items-center justify-between p-4 transition-colors hover:bg-primary/10 cursor-pointer"
              onClick={() => onToggle(topic.id)}
            >
              <div className="flex items-center gap-3">
                {topic.status === "completed" ? (
                  <div className="bg-primary rounded-full p-0.5">
                    <CheckCircle2 className="size-5 text-white" />
                  </div>
                ) : (
                  <Circle className="size-5 text-muted-foreground" />
                )}
                <span
                  className={
                    topic.status === "completed"
                      ? "text-primary font-medium line-through opacity-70"
                      : "text-foreground"
                  }
                >
                  {topic.name}
                </span>
              </div>
              <span className="text-xs text-muted-foreground">
                {topic.taught_hours}h / {topic.planned_hours}h
              </span>
            </div>
          ))}
          {syllabus.length === 0 && (
            <div className="p-8 text-center text-muted-foreground">
              No syllabus topics imported for this batch.
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

// ─── Roster Panel ─────────────────────────────────────────────────────────────

interface RosterPanelProps {
  roster: Student[]
  searchQuery: string
  onSearchChange: (q: string) => void
  onDeleteClick: (student: Student) => void
}

function RosterPanel({ roster = [], searchQuery, onSearchChange, onDeleteClick }: RosterPanelProps) {
  const rosterList = roster || []
  const filtered = rosterList.filter((s) =>
    s?.name?.toLowerCase().includes(searchQuery.toLowerCase())
  )

  return (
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
            {roster.length} Total
          </Badge>
        </div>
        <div className="relative mt-4">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 size-4 text-muted-foreground" />
          <Input
            placeholder="Search students..."
            className="pl-9 bg-secondary/30 border-transparent focus:bg-background"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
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
            {filtered.map((student) => (
              <TableRow key={student.id}>
                <TableCell className="font-medium">{student.name}</TableCell>
                <TableCell>
                  <Badge
                    variant="outline"
                    className={
                      student.status === "active"
                        ? "bg-success/10 text-success border-success/20"
                        : "bg-warning/10 text-warning border-warning/20"
                    }
                  >
                    {student.status}
                  </Badge>
                </TableCell>
                <TableCell className="text-right">
                  <div className="flex justify-end items-center gap-2">
                    <Button variant="ghost" size="sm">
                      View Records
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="text-destructive hover:text-destructive hover:bg-destructive/10 h-8 w-8"
                      onClick={() => onDeleteClick(student)}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))}
            {filtered.length === 0 && (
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
  )
}

// ─── Homework Panel ───────────────────────────────────────────────────────────

const MOCK_HOMEWORK: HomeworkItem[] = [
  {
    id: 1,
    title: "Chapter 3 – Exercise Problems",
    description: "Complete all unsolved problems from the NCERT exercise 3.2 and 3.3.",
    due_date: "2026-05-28",
    assigned_to: "All Students",
  },
  {
    id: 2,
    title: "Revision: Laws of Motion",
    description: "Revise the derivations for Newton's second and third laws. Write summary notes.",
    due_date: "2026-05-30",
    assigned_to: "All Students",
  },
  {
    id: 3,
    title: "Practice Test – Algebra",
    description: "Solve the provided mock test paper under timed conditions (45 min).",
    due_date: "2026-06-02",
    assigned_to: "All Students",
  },
]

function HomeworkPanel() {
  const [homework, setHomework] = React.useState<HomeworkItem[]>(MOCK_HOMEWORK)
  const [showForm, setShowForm] = React.useState(false)
  const [newTitle, setNewTitle] = React.useState("")
  const [newDesc, setNewDesc] = React.useState("")
  const [newDue, setNewDue] = React.useState("")

  const handleAssign = () => {
    if (!newTitle.trim() || !newDue) {
      toast.error("Please fill in the title and due date.")
      return
    }
    const item: HomeworkItem = {
      id: Date.now(),
      title: newTitle.trim(),
      description: newDesc.trim(),
      due_date: newDue,
      assigned_to: "All Students",
    }
    setHomework((prev) => [item, ...prev])
    setNewTitle("")
    setNewDesc("")
    setNewDue("")
    setShowForm(false)
    toast.success("Homework assigned successfully!")
  }

  const isOverdue = (due: string) => new Date(due) < new Date()

  return (
    <div className="space-y-4">
      {/* Header row */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <ClipboardList className="size-5 text-primary" />
            Homework Assignments
          </h2>
          <p className="text-sm text-muted-foreground mt-0.5">
            {homework.length} task{homework.length !== 1 ? "s" : ""} assigned
          </p>
        </div>
        <Button
          onClick={() => setShowForm((v) => !v)}
          className="gap-2"
          size="sm"
        >
          <Plus className="size-4" />
          Assign New Homework
        </Button>
      </div>

      {/* New homework form */}
      {showForm && (
        <Card className="border-primary/30 bg-primary/5 animate-in slide-in-from-top-2 duration-200">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">New Assignment</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <Input
              placeholder="Assignment title *"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
            />
            <textarea
              placeholder="Description (optional)"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              rows={3}
              className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground resize-none focus:outline-none focus:ring-2 focus:ring-ring"
            />
            <div className="flex gap-3">
              <Input
                type="date"
                value={newDue}
                onChange={(e) => setNewDue(e.target.value)}
                className="flex-1"
              />
              <Button onClick={handleAssign}>Assign</Button>
              <Button variant="ghost" onClick={() => setShowForm(false)}>
                Cancel
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Homework list */}
      <div className="space-y-3">
        {homework.map((hw) => {
          const overdue = isOverdue(hw.due_date)
          return (
            <Card
              key={hw.id}
              className={`transition-all hover:shadow-md ${overdue ? "border-destructive/30" : "border-border"}`}
            >
              <CardContent className="pt-4">
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 space-y-1">
                    <p className="font-semibold text-sm leading-snug">{hw.title}</p>
                    {hw.description && (
                      <p className="text-xs text-muted-foreground">{hw.description}</p>
                    )}
                    <div className="flex items-center gap-3 pt-1">
                      <Badge variant="outline" className="text-xs bg-secondary/50">
                        {hw.assigned_to}
                      </Badge>
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1 shrink-0">
                    <Badge
                      variant="outline"
                      className={
                        overdue
                          ? "bg-destructive/10 text-destructive border-destructive/20 text-xs"
                          : "bg-primary/10 text-primary border-primary/20 text-xs"
                      }
                    >
                      {overdue ? "Overdue" : "Due"}: {new Date(hw.due_date).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}
                    </Badge>
                  </div>
                </div>
              </CardContent>
            </Card>
          )
        })}

        {homework.length === 0 && (
          <div className="flex flex-col items-center justify-center py-16 text-center text-muted-foreground gap-3">
            <ClipboardList className="size-10 opacity-30" />
            <p className="text-sm">No homework assigned yet.</p>
          </div>
        )}
      </div>
    </div>
  )
}

// ─── Attendance Panel ─────────────────────────────────────────────────────────

interface AttendancePanelProps {
  roster: Student[]
}

function AttendancePanel({ roster = [] }: AttendancePanelProps) {
  const rosterList = roster || []
  const today = new Date().toISOString().split("T")[0]
  const [selectedDate, setSelectedDate] = React.useState(today)
  const [attendance, setAttendance] = React.useState<AttendanceRecord>({})
  const [saving, setSaving] = React.useState(false)

  const setStatus = (studentId: number, status: AttendanceStatus) => {
    setAttendance((prev) => ({
      ...prev,
      [studentId]: prev[studentId] === status ? null : status,
    }))
  }

  const handleSave = async () => {
    setSaving(true)
    await new Promise((r) => setTimeout(r, 800)) // simulated save
    setSaving(false)
    toast.success(`Attendance for ${new Date(selectedDate).toLocaleDateString("en-IN", { day: "numeric", month: "long" })} saved!`)
  }

  const presentCount = Object.values(attendance).filter((v) => v === "present").length
  const absentCount = Object.values(attendance).filter((v) => v === "absent").length
  const lateCount = Object.values(attendance).filter((v) => v === "late").length

  type StatusConfig = { label: string; icon: React.ReactNode; activeClass: string; hoverClass: string }

  const STATUS_CONFIG: Record<NonNullable<AttendanceStatus>, StatusConfig> = {
    present: {
      label: "P",
      icon: <UserCheck className="size-3.5" />,
      activeClass: "bg-success text-white border-success",
      hoverClass: "hover:bg-success/10 hover:text-success hover:border-success/40",
    },
    late: {
      label: "L",
      icon: <Clock className="size-3.5" />,
      activeClass: "bg-warning text-warning-foreground border-warning",
      hoverClass: "hover:bg-warning/10 hover:text-warning hover:border-warning/40",
    },
    absent: {
      label: "A",
      icon: <UserX className="size-3.5" />,
      activeClass: "bg-destructive text-white border-destructive",
      hoverClass: "hover:bg-destructive/10 hover:text-destructive hover:border-destructive/40",
    },
  }

  return (
    <div className="space-y-5">
      {/* Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-4 justify-between">
        <div>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <CalendarCheck className="size-5 text-primary" />
            Attendance Tracker
          </h2>
          <p className="text-sm text-muted-foreground mt-0.5">
            Mark daily check-ins for all students
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Input
            type="date"
            value={selectedDate}
            onChange={(e) => {
              setSelectedDate(e.target.value)
              setAttendance({})
            }}
            className="w-40"
          />
          <Button onClick={handleSave} disabled={saving} size="sm" className="gap-2">
            {saving ? <Loader2 className="size-4 animate-spin" /> : null}
            Save
          </Button>
        </div>
      </div>

      {/* Summary chips */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-success/10 text-success text-sm font-medium">
          <UserCheck className="size-3.5" />
          {presentCount} Present
        </div>
        <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-warning/10 text-warning text-sm font-medium">
          <Clock className="size-3.5" />
          {lateCount} Late
        </div>
        <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-destructive/10 text-destructive text-sm font-medium">
          <UserX className="size-3.5" />
          {absentCount} Absent
        </div>
        <div className="ml-auto text-xs text-muted-foreground">
          {roster.length - presentCount - absentCount - lateCount} unmarked
        </div>
      </div>

      {/* Attendance grid */}
      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-12">#</TableHead>
                <TableHead>Student Name</TableHead>
                <TableHead className="text-center">
                  <span className="flex items-center justify-center gap-1 text-success">
                    <UserCheck className="size-3.5" /> Present
                  </span>
                </TableHead>
                <TableHead className="text-center">
                  <span className="flex items-center justify-center gap-1 text-warning">
                    <Clock className="size-3.5" /> Late
                  </span>
                </TableHead>
                <TableHead className="text-center">
                  <span className="flex items-center justify-center gap-1 text-destructive">
                    <UserX className="size-3.5" /> Absent
                  </span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rosterList.map((student, idx) => {
                const current = attendance[student?.id] ?? null
                return (
                  <TableRow key={student.id} className="group">
                    <TableCell className="text-muted-foreground text-sm">{idx + 1}</TableCell>
                    <TableCell className="font-medium">{student.name}</TableCell>
                    {(["present", "late", "absent"] as NonNullable<AttendanceStatus>[]).map((status) => {
                      const cfg = STATUS_CONFIG[status]
                      const isActive = current === status
                      return (
                        <TableCell key={status} className="text-center">
                          <button
                            onClick={() => setStatus(student.id, status)}
                            className={[
                              "inline-flex items-center justify-center w-8 h-8 rounded-full border-2 transition-all duration-150 text-xs font-bold",
                              isActive
                                ? cfg.activeClass
                                : `border-border text-muted-foreground ${cfg.hoverClass}`,
                            ].join(" ")}
                            title={status.charAt(0).toUpperCase() + status.slice(1)}
                          >
                            {cfg.icon}
                          </button>
                        </TableCell>
                      )
                    })}
                  </TableRow>
                )
              })}
              {roster.length === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="h-24 text-center text-muted-foreground">
                    No students enrolled in this class.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  )
}

// ─── Main Page ────────────────────────────────────────────────────────────────

export default function BatchWorkspacePage() {
  const { batch_id } = useParams()
  const [loading, setLoading] = React.useState(true)
  const [data, setData] = React.useState<BatchWorkspaceData | null>(null)
  const [activeTab, setActiveTab] = React.useState<ActiveTab>("syllabus")
  const [searchQuery, setSearchQuery] = React.useState("")

  // Delete confirmation modal state
  const [pendingDelete, setPendingDelete] = React.useState<Student | null>(null)

  const fetchWorkspace = React.useCallback(async () => {
    try {
      setLoading(true)
      const headers: HeadersInit = { "Content-Type": "application/json" }
      const impersonationToken =
        typeof window !== "undefined" ? localStorage.getItem("impersonationToken") : null
      if (impersonationToken) headers["Authorization"] = `Bearer ${impersonationToken}`

      const response = await fetch(`/api/classes/${batch_id}/workspace`, { headers })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.message || "Failed to fetch workspace")
      }
      const result = await response.json()
      setData(result)
    } catch (error) {
      console.error("Error fetching workspace:", error)
      toast.error(error instanceof Error ? error.message : "An error occurred while fetching data")
    } finally {
      setLoading(false)
    }
  }, [batch_id])

  React.useEffect(() => {
    fetchWorkspace()
  }, [fetchWorkspace])

  const toggleTopic = async (topicId: number) => {
    try {
      const headers: HeadersInit = { "Content-Type": "application/json" }
      const impersonationToken =
        typeof window !== "undefined" ? localStorage.getItem("impersonationToken") : null
      if (impersonationToken) headers["Authorization"] = `Bearer ${impersonationToken}`

      const response = await fetch(`/api/classes/${batch_id}/syllabus/toggle`, {
        method: "POST",
        headers,
        body: JSON.stringify({ chapter_id: topicId }),
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.message || "Failed to toggle status")
      }
      const result = await response.json()
      if (data) {
        setData({
          ...data,
          syllabus: data.syllabus.map((t) =>
            t.id === topicId ? { ...t, status: result.new_status } : t
          ),
        })
      }
      toast.success("Syllabus updated successfully")
    } catch (error) {
      console.error("Error toggling topic:", error)
      toast.error("Failed to update syllabus status")
    }
  }

  // Confirmation-gated delete
  const handleDeleteClick = (student: Student) => {
    setPendingDelete(student)
  }

  const confirmDelete = async () => {
    if (!pendingDelete) return
    const studentId = pendingDelete.id
    setPendingDelete(null)

    try {
      const headers: HeadersInit = { "Content-Type": "application/json" }
      const impersonationToken =
        typeof window !== "undefined" ? localStorage.getItem("impersonationToken") : null
      if (impersonationToken) headers["Authorization"] = `Bearer ${impersonationToken}`

      const response = await fetch(`/teacher/student/delete/${studentId}`, {
        method: "POST",
        headers,
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.message || "Failed to delete student")
      }
      const result = await response.json()
      if (data) {
        setData({
          ...data,
          roster: data.roster.filter((s) => s.id !== studentId),
        })
      }
      toast.success(result.message || "Student removed successfully")
    } catch (error) {
      console.error("Error deleting student:", error)
      toast.error(error instanceof Error ? error.message : "Failed to delete student")
    }
  }

  // ── Enroll student with duplicate-ID guard ──────────────────────────────────
  const enrollStudent = (newStudent: Student) => {
    if (!data) return
    const alreadyEnrolled = data.roster.some((s) => s.id === newStudent.id)
    if (alreadyEnrolled) {
      toast.error(`Student "${newStudent.name}" is already enrolled in this class.`)
      return
    }
    setData({ ...data, roster: [...data.roster, newStudent] })
    toast.success(`${newStudent.name} enrolled successfully.`)
  }

  // ── Loading / error states ──────────────────────────────────────────────────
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

  return (
    <>
      {/* Delete confirmation modal */}
      <ConfirmDeleteModal
        isOpen={!!pendingDelete}
        studentName={pendingDelete?.name ?? ""}
        onConfirm={confirmDelete}
        onCancel={() => setPendingDelete(null)}
      />

      <SidebarProvider>
        <AppSidebar />
        <SidebarInset>
          <TopNavbar />
          <main className="flex-1 overflow-auto">
            <ErrorBoundary>
              <div className="container mx-auto p-4 md:p-6 space-y-5">

                {/* ── Page header ── */}
                <div className="flex items-center gap-4">
                  <Button variant="ghost" size="icon" onClick={() => window.history.back()}>
                    <ArrowLeft className="size-5" />
                  </Button>
                  <div className="flex flex-col gap-1">
                    <h1 className="text-2xl font-bold tracking-tight">
                      {data?.batch?.name || "Batch"} Workspace
                    </h1>
                    <p className="text-muted-foreground text-sm">
                      {data?.batch?.subject || "No Subject"} &bull; {(data?.roster || []).length} Students enrolled
                    </p>
                  </div>
                </div>

                {/* ── Segmented Tab Bar ── */}
                <TabBar activeTab={activeTab} onChange={setActiveTab} />

                {/* ── Tab Panels ── */}
                <div className="min-h-[400px]">
                  {activeTab === "syllabus" && (
                    <SyllabusPanel syllabus={data?.syllabus || []} onToggle={toggleTopic} />
                  )}

                  {activeTab === "roster" && (
                    <RosterPanel
                      roster={data?.roster || []}
                      searchQuery={searchQuery}
                      onSearchChange={setSearchQuery}
                      onDeleteClick={handleDeleteClick}
                    />
                  )}

                  {activeTab === "homework" && <HomeworkPanel />}

                  {activeTab === "attendance" && <AttendancePanel roster={data?.roster || []} />}
                </div>

              </div>
            </ErrorBoundary>
          </main>
        </SidebarInset>
      </SidebarProvider>
    </>
  )
}
