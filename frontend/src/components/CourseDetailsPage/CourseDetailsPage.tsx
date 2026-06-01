import { useState, useId } from 'react';
import { generateWhatsAppInviteUrl } from '../../utils/whatsappInvite';

// ─── Types ────────────────────────────────────────────────────────────────────

type AttendanceStatus = 'Present' | 'Absent' | 'Late';

interface Student {
  id: string;
  name: string;
  rollNumber: string;
  parentPhone?: string;
  avgScore?: number;
  accessToken?: string;
}

interface HomeworkItem {
  id: string;
  title: string;
  description: string;
  dueDate: string;
  assignedAt: string;
}

interface AttendanceRecord {
  studentId: string;
  status: AttendanceStatus;
}

type TabId = 'syllabus' | 'roster' | 'homework' | 'attendance';

// ─── Tab config ───────────────────────────────────────────────────────────────

const TABS: { id: TabId; label: string; icon: string }[] = [
  {
    id: 'syllabus',
    label: 'Syllabus Tracker',
    icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
      d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2
         2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4"/>`,
  },
  {
    id: 'roster',
    label: 'Student Roster',
    icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
      d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7
         20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0
         0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z"/>`,
  },
  {
    id: 'homework',
    label: 'Homework',
    icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
      d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477
         5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0
         3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5
         1.253"/>`,
  },
  {
    id: 'attendance',
    label: 'Attendance',
    icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
      d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>`,
  },
];

// ─── Seed data ────────────────────────────────────────────────────────────────

const SEED_TOPICS_PENDING = [
  'Sets & Functions',
  'Trigonometric Ratios',
  'Limits & Derivatives',
  'Statistics & Probability',
];
const SEED_TOPICS_COVERED = [
  'Number System',
  'Algebra Basics',
  'Coordinate Geometry',
];

const SEED_STUDENTS: Student[] = [
  { id: 'STU-001', name: 'Aarav Sharma', rollNumber: 'Roll 01', parentPhone: '9123456789', avgScore: 87.5, accessToken: '674e2b02-5c21-4d1a-bebc-4d8cc38d8d71' },
  { id: 'STU-002', name: 'Diya Patel',   rollNumber: 'Roll 02', parentPhone: '9876543210', avgScore: 72.0, accessToken: 'bc7b2b01-e221-419b-ab0a-115f8df0ea3d' },
  { id: 'STU-003', name: 'Rohan Mehta',  rollNumber: 'Roll 03', parentPhone: '9345678901', avgScore: 91.3, accessToken: 'ad7f3b89-a225-4c00-bf5d-2c3f8ee7cbcf' },
  { id: 'STU-004', name: 'Priya Nair',   rollNumber: 'Roll 04', parentPhone: '9456789012', avgScore: 55.8, accessToken: 'ea1a6a57-cd24-4f05-b072-be9f7fa0ec74' },
];

const SEED_HOMEWORK: HomeworkItem[] = [
  {
    id: 'HW-001',
    title: 'Trigonometry Problem Set',
    description: 'Solve exercises 5.1 to 5.10 from NCERT Chapter 5.',
    dueDate: '2026-05-30',
    assignedAt: '2026-05-24',
  },
  {
    id: 'HW-002',
    title: 'Statistics Mini-Project',
    description: 'Collect real-world data and compute mean, median, and mode.',
    dueDate: '2026-06-05',
    assignedAt: '2026-05-22',
  },
];

// ─── Helpers ──────────────────────────────────────────────────────────────────

function initials(name: string) {
  return name
    .split(' ')
    .map((w) => w[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();
}

function avatarColor(id: string) {
  const palette = [
    'from-violet-500 to-purple-600',
    'from-blue-500 to-cyan-600',
    'from-emerald-500 to-teal-600',
    'from-amber-500 to-orange-600',
    'from-rose-500 to-pink-600',
    'from-indigo-500 to-blue-600',
  ];
  const n = id.charCodeAt(id.length - 1) % palette.length;
  return palette[n];
}

function scoreColor(score?: number) {
  if (!score) return 'bg-slate-100 text-slate-500';
  if (score >= 80) return 'bg-emerald-50 text-emerald-700';
  if (score >= 60) return 'bg-amber-50 text-amber-700';
  return 'bg-red-50 text-red-700';
}

// ─── Sub-components ───────────────────────────────────────────────────────────

/** Segmented tab button */
function TabButton({
  tab,
  active,
  onClick,
}: {
  tab: (typeof TABS)[number];
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      id={`tab-btn-${tab.id}`}
      role="tab"
      aria-selected={active}
      aria-controls={`tabpanel-${tab.id}`}
      onClick={onClick}
      className={`
        relative flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold
        transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500
        ${active
          ? 'bg-white text-indigo-700 shadow-sm border border-slate-200/80'
          : 'text-slate-500 hover:text-slate-800 hover:bg-white/60'
        }
      `}
    >
      <svg
        className="w-4 h-4 flex-shrink-0"
        fill="none"
        stroke="currentColor"
        viewBox="0 0 24 24"
        dangerouslySetInnerHTML={{ __html: tab.icon }}
      />
      {tab.label}
    </button>
  );
}

/** Delete confirmation modal */
function DeleteConfirmModal({
  student,
  onConfirm,
  onCancel,
}: {
  student: Student;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="delete-modal-title"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-slate-900/60 backdrop-blur-sm"
        onClick={onCancel}
      />

      {/* Panel */}
      <div className="relative bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        {/* Red strip header */}
        <div className="bg-red-50 border-b border-red-100 px-6 pt-6 pb-5 flex items-start gap-4">
          <div className="w-11 h-11 rounded-full bg-red-100 flex items-center justify-center flex-shrink-0">
            {/* Trash icon */}
            <svg className="w-5 h-5 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5
                   4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
          </div>
          <div>
            <h2 id="delete-modal-title" className="text-base font-bold text-slate-900">
              Remove Student?
            </h2>
            <p className="text-sm text-slate-500 mt-0.5 leading-relaxed">
              Are you sure you want to remove{' '}
              <span className="font-semibold text-slate-700">{student.name}</span>{' '}
              from this class? This action cannot be undone.
            </p>
          </div>
        </div>

        {/* Actions */}
        <div className="px-6 py-4 flex justify-end gap-3 bg-white">
          <button
            id="delete-modal-cancel"
            onClick={onCancel}
            className="px-4 py-2.5 rounded-xl text-sm font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors"
          >
            Cancel
          </button>
          <button
            id="delete-modal-confirm"
            onClick={onConfirm}
            className="px-4 py-2.5 rounded-xl text-sm font-bold text-white bg-red-600 hover:bg-red-700 active:scale-95 transition-all shadow-md shadow-red-100"
          >
            Yes, Remove Student
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Tab Panels ───────────────────────────────────────────────────────────────

/** ── Syllabus Tracker ── */
function SyllabusPanel() {
  const [pendingTopics, setPendingTopics] = useState(SEED_TOPICS_PENDING);
  const [coveredTopics, setCoveredTopics] = useState(SEED_TOPICS_COVERED);
  const [newTopic, setNewTopic] = useState('');

  const addTopic = () => {
    const t = newTopic.trim();
    if (!t || pendingTopics.includes(t) || coveredTopics.includes(t)) return;
    setPendingTopics((prev) => [...prev, t]);
    setNewTopic('');
  };

  const markDone = (topic: string) => {
    setPendingTopics((prev) => prev.filter((t) => t !== topic));
    setCoveredTopics((prev) => [...prev, topic]);
  };

  const markPending = (topic: string) => {
    setCoveredTopics((prev) => prev.filter((t) => t !== topic));
    setPendingTopics((prev) => [...prev, topic]);
  };

  const removeTopic = (topic: string) => {
    setPendingTopics((prev) => prev.filter((t) => t !== topic));
    setCoveredTopics((prev) => prev.filter((t) => t !== topic));
  };

  const total = pendingTopics.length + coveredTopics.length;
  const pct = total ? Math.round((coveredTopics.length / total) * 100) : 0;

  return (
    <div className="space-y-6">
      {/* Progress bar */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5">
        <div className="flex items-center justify-between mb-3">
          <span className="text-sm font-semibold text-slate-700">
            {coveredTopics.length}/{total} topics covered
          </span>
          <span className="text-sm font-bold text-indigo-600">{pct}%</span>
        </div>
        <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-indigo-500 to-violet-500 rounded-full transition-all duration-500"
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      {/* Add topic */}
      <div className="flex gap-2">
        <input
          type="text"
          id="new-topic-input"
          placeholder="Add custom topic…"
          value={newTopic}
          onChange={(e) => setNewTopic(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && addTopic()}
          className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-all"
        />
        <button
          id="add-topic-btn"
          onClick={addTopic}
          disabled={!newTopic.trim()}
          className="px-4 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed transition-all"
        >
          Add
        </button>
      </div>

      {/* Two-column topic grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Pending */}
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-100 bg-slate-50/50 flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-amber-400" />
            <h3 className="text-xs font-bold text-slate-500 uppercase tracking-wider">
              Pending ({pendingTopics.length})
            </h3>
          </div>
          <ul className="divide-y divide-slate-50">
            {pendingTopics.length === 0 && (
              <li className="px-5 py-4 text-sm text-slate-400 italic">All done! 🎉</li>
            )}
            {pendingTopics.map((topic) => (
              <li key={topic} className="flex items-center justify-between px-5 py-3 group hover:bg-slate-50/60 transition-colors">
                <span className="text-sm text-slate-700 flex items-center gap-2">
                  <svg className="w-4 h-4 text-slate-300 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <rect x="3" y="3" width="18" height="18" rx="4" strokeWidth="2" />
                  </svg>
                  {topic}
                </span>
                <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                  <button
                    title="Mark completed"
                    onClick={() => markDone(topic)}
                    className="p-1.5 rounded-lg text-emerald-600 hover:bg-emerald-50 transition-colors"
                  >
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                    </svg>
                  </button>
                  <button
                    title="Remove topic"
                    onClick={() => removeTopic(topic)}
                    className="p-1.5 rounded-lg text-red-500 hover:bg-red-50 transition-colors"
                  >
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                    </svg>
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>

        {/* Completed */}
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-100 bg-emerald-50/50 flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            <h3 className="text-xs font-bold text-slate-500 uppercase tracking-wider">
              Completed ({coveredTopics.length})
            </h3>
          </div>
          <ul className="divide-y divide-slate-50">
            {coveredTopics.length === 0 && (
              <li className="px-5 py-4 text-sm text-slate-400 italic">Nothing covered yet.</li>
            )}
            {coveredTopics.map((topic) => (
              <li key={topic} className="flex items-center justify-between px-5 py-3 group hover:bg-slate-50/60 transition-colors">
                <span className="text-sm text-slate-400 line-through flex items-center gap-2">
                  <svg className="w-4 h-4 text-emerald-500 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                  </svg>
                  {topic}
                </span>
                <button
                  title="Mark pending"
                  onClick={() => markPending(topic)}
                  className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100 opacity-0 group-hover:opacity-100 transition-all"
                >
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6" />
                  </svg>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

/** ── Student Roster ── */
function RosterPanel() {
  const uid = useId();
  const [students, setStudents] = useState<Student[]>(SEED_STUDENTS);
  const [pendingDelete, setPendingDelete] = useState<Student | null>(null);
  const [showEnrollForm, setShowEnrollForm] = useState(false);
  const [dupError, setDupError] = useState<string | null>(null);

  // Form state
  const [newName, setNewName] = useState('');
  const [newRoll, setNewRoll] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newId, setNewId] = useState('');

  const handleEnroll = () => {
    const name = newName.trim();
    const roll = newRoll.trim();
    const studentId = newId.trim().toUpperCase() || `STU-${String(students.length + 1).padStart(3, '0')}`;

    if (!name) { setDupError('Student name is required.'); return; }

    // Duplicate guard – check by ID and by roll number
    if (students.some((s) => s.id === studentId)) {
      setDupError(`Student ID "${studentId}" already exists in the roster.`);
      return;
    }
    if (roll && students.some((s) => s.rollNumber === roll)) {
      setDupError(`Roll number "${roll}" is already assigned to another student.`);
      return;
    }

    const student: Student = {
      id: studentId,
      name,
      rollNumber: roll || `Roll ${String(students.length + 1).padStart(2, '0')}`,
      parentPhone: newPhone.trim() || undefined,
      accessToken: typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : 'mock-token-' + Math.random().toString(36).substring(2, 15),
    };

    setStudents((prev) => [...prev, student]);
    setNewName('');
    setNewRoll('');
    setNewPhone('');
    setNewId('');
    setDupError(null);
    setShowEnrollForm(false);
  };

  const confirmDelete = () => {
    if (!pendingDelete) return;
    setStudents((prev) => prev.filter((s) => s.id !== pendingDelete.id));
    setPendingDelete(null);
  };

  return (
    <div className="space-y-5">
      {/* Header row */}
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-500">
          <span className="font-bold text-slate-900">{students.length}</span> students enrolled
        </p>
        <button
          id="roster-enroll-btn"
          onClick={() => { setShowEnrollForm((p) => !p); setDupError(null); }}
          className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 active:scale-95 transition-all shadow-md shadow-indigo-100"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          {showEnrollForm ? 'Cancel' : 'Enroll Student'}
        </button>
      </div>

      {/* Enroll form */}
      {showEnrollForm && (
        <div className="bg-indigo-50/60 border border-indigo-100 rounded-2xl p-5 space-y-4 animate-in fade-in slide-in-from-top-2 duration-200">
          <h3 className="text-sm font-bold text-slate-800">New Student Details</h3>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-name`} className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
                Student Name *
              </label>
              <input
                id={`${uid}-name`}
                type="text"
                placeholder="e.g. Arjun Kumar"
                value={newName}
                onChange={(e) => { setNewName(e.target.value); setDupError(null); }}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 transition-all"
              />
            </div>
            <div>
              <label htmlFor={`${uid}-id`} className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
                Student ID (optional)
              </label>
              <input
                id={`${uid}-id`}
                type="text"
                placeholder="e.g. STU-009"
                value={newId}
                onChange={(e) => { setNewId(e.target.value); setDupError(null); }}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500 transition-all"
              />
            </div>
            <div>
              <label htmlFor={`${uid}-roll`} className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
                Roll Number (optional)
              </label>
              <input
                id={`${uid}-roll`}
                type="text"
                placeholder="e.g. Roll 05"
                value={newRoll}
                onChange={(e) => { setNewRoll(e.target.value); setDupError(null); }}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 transition-all"
              />
            </div>
            <div>
              <label htmlFor={`${uid}-phone`} className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
                Parent Phone (optional)
              </label>
              <input
                id={`${uid}-phone`}
                type="tel"
                placeholder="e.g. 9876543210"
                value={newPhone}
                onChange={(e) => setNewPhone(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 transition-all"
              />
            </div>
          </div>

          {dupError && (
            <div className="flex items-start gap-2 px-4 py-3 rounded-xl bg-red-50 border border-red-100 text-red-700 text-sm animate-in fade-in duration-150">
              <svg className="w-4 h-4 flex-shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
              </svg>
              {dupError}
            </div>
          )}

          <div className="flex justify-end">
            <button
              id="roster-enroll-submit"
              onClick={handleEnroll}
              disabled={!newName.trim()}
              className="px-5 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-bold hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed active:scale-95 transition-all shadow-md shadow-indigo-100"
            >
              Enroll Student
            </button>
          </div>
        </div>
      )}

      {/* Roster table */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-slate-50/70 border-b border-slate-100">
              <th className="px-5 py-3.5 text-xs font-bold text-slate-400 uppercase tracking-wider">Student</th>
              <th className="px-5 py-3.5 text-xs font-bold text-slate-400 uppercase tracking-wider">ID / Roll</th>
              <th className="px-5 py-3.5 text-xs font-bold text-slate-400 uppercase tracking-wider">Avg. Score</th>
              <th className="px-5 py-3.5 text-xs font-bold text-slate-400 uppercase tracking-wider text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {students.length === 0 && (
              <tr>
                <td colSpan={4} className="px-5 py-10 text-center text-slate-400 text-sm italic">
                  No students enrolled yet. Click "Enroll Student" to get started.
                </td>
              </tr>
            )}
            {students.map((student) => (
              <tr key={student.id} className="group hover:bg-slate-50/50 transition-colors">
                <td className="px-5 py-4">
                  <div className="flex items-center gap-3">
                    <div
                      className={`w-9 h-9 rounded-full bg-gradient-to-br ${avatarColor(student.id)} flex items-center justify-center text-white text-xs font-bold flex-shrink-0 shadow-sm`}
                    >
                      {initials(student.name)}
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-slate-800">{student.name}</p>
                      {student.parentPhone && (
                        <p className="text-xs text-slate-400 mt-0.5">📱 {student.parentPhone}</p>
                      )}
                    </div>
                  </div>
                </td>
                <td className="px-5 py-4">
                  <span className="text-xs font-mono text-indigo-600 bg-indigo-50 px-2 py-1 rounded-lg">
                    {student.id}
                  </span>
                  <span className="text-xs text-slate-400 ml-2">{student.rollNumber}</span>
                </td>
                <td className="px-5 py-4">
                  <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${scoreColor(student.avgScore)}`}>
                    {student.avgScore != null ? `${student.avgScore}%` : '—'}
                  </span>
                </td>
                <td className="px-5 py-4 text-right">
                  {student.parentPhone && student.accessToken && (
                    <button
                      id={`whatsapp-invite-${student.id}`}
                      onClick={() => {
                        const url = generateWhatsAppInviteUrl(
                          'Sreejith P.',
                          student.name,
                          student.accessToken || '',
                          student.parentPhone || ''
                        );
                        window.open(url, '_blank');
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-white bg-[#25D366] hover:bg-[#20ba5a] active:scale-95 transition-all shadow-sm shadow-green-100 mr-2"
                      title="Send WhatsApp Access Link"
                    >
                      <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" fill="currentColor" viewBox="0 0 16 16">
                        <path d="M13.601 2.326A7.85 7.85 0 0 0 7.994 0C3.627 0 .068 3.558.064 7.926c0 1.399.366 2.76 1.057 3.965L0 16l4.204-1.102a7.9 7.9 0 0 0 3.79.949h.004c4.368 0 7.926-3.558 7.93-7.93a7.9 7.9 0 0 0-2.327-5.601zM7.995 14.566a6.5 6.5 0 0 1-3.23-.854l-.232-.138-2.404.63.64-2.34-.15-.24a6.5 6.5 0 0 1-1.002-3.502c.002-3.582 2.923-6.503 6.507-6.503a6.5 6.5 0 0 1 4.59 1.916 6.5 6.5 0 0 1 1.918 4.593c-.004 3.582-2.926 6.505-6.51 6.505m3.456-4.701c-.19-.094-1.125-.556-1.3-.62-.174-.063-.3-.094-.427.094-.127.188-.49.62-.6.73-.11.114-.218.126-.407.031-.19-.095-.8-.295-1.52-.938-.56-.5-1.002-1.118-1.11-1.3-.11-.18-.01-.277.08-.367.08-.08.19-.219.284-.33.095-.11.127-.188.19-.313.063-.125.032-.234-.015-.328-.047-.094-.427-1.03-.583-1.41-.153-.37-.308-.32-.427-.326-.11-.006-.24-.006-.37-.006-.13 0-.34.049-.517.242-.178.194-.678.662-.678 1.615s.698 1.87 1.796 2.015c1.098.145 2.164.838 2.576 1.074.412.236.634.341.868.326.234-.015.753-.308.86-.607.106-.299.106-.556.074-.607-.03-.053-.114-.094-.304-.19"/>
                      </svg>
                      Send WhatsApp Access Link
                    </button>
                  )}
                  <button
                    id={`delete-student-${student.id}`}
                    title={`Remove ${student.name}`}
                    onClick={() => setPendingDelete(student)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-red-500 bg-red-50 hover:bg-red-100 hover:text-red-700 active:scale-95 transition-all opacity-0 group-hover:opacity-100"
                  >
                    {/* Trash icon */}
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                        d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5
                           4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                    </svg>
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Delete confirmation modal */}
      {pendingDelete && (
        <DeleteConfirmModal
          student={pendingDelete}
          onConfirm={confirmDelete}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </div>
  );
}

/** ── Homework ── */
function HomeworkPanel() {
  const uid = useId();
  const [homeworkList, setHomeworkList] = useState<HomeworkItem[]>(SEED_HOMEWORK);
  const [showForm, setShowForm] = useState(false);

  const [title, setTitle] = useState('');
  const [desc, setDesc] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const today = new Date().toISOString().split('T')[0];

  const handleAssign = () => {
    if (!title.trim()) { setFormError('Homework title is required.'); return; }
    if (!dueDate) { setFormError('Due date is required.'); return; }

    const hw: HomeworkItem = {
      id: `HW-${String(homeworkList.length + 1).padStart(3, '0')}`,
      title: title.trim(),
      description: desc.trim(),
      dueDate,
      assignedAt: today,
    };
    setHomeworkList((prev) => [hw, ...prev]);
    setTitle('');
    setDesc('');
    setDueDate('');
    setFormError(null);
    setShowForm(false);
  };

  const isOverdue = (date: string) => date < today;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-500">
          <span className="font-bold text-slate-900">{homeworkList.length}</span> assignments
        </p>
        <button
          id="homework-assign-btn"
          onClick={() => { setShowForm((p) => !p); setFormError(null); }}
          className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-violet-600 text-white text-sm font-semibold hover:bg-violet-700 active:scale-95 transition-all shadow-md shadow-violet-100"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          {showForm ? 'Cancel' : 'Assign New Homework'}
        </button>
      </div>

      {/* Assign form */}
      {showForm && (
        <div className="bg-violet-50/60 border border-violet-100 rounded-2xl p-5 space-y-4 animate-in fade-in slide-in-from-top-2 duration-200">
          <h3 className="text-sm font-bold text-slate-800">New Assignment</h3>
          <div className="space-y-3">
            <div>
              <label htmlFor={`${uid}-hw-title`} className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
                Title *
              </label>
              <input
                id={`${uid}-hw-title`}
                type="text"
                placeholder="e.g. Chapter 6 Exercises"
                value={title}
                onChange={(e) => { setTitle(e.target.value); setFormError(null); }}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-violet-500 transition-all"
              />
            </div>
            <div>
              <label htmlFor={`${uid}-hw-desc`} className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
                Description (optional)
              </label>
              <textarea
                id={`${uid}-hw-desc`}
                rows={2}
                placeholder="Instructions or reference links…"
                value={desc}
                onChange={(e) => setDesc(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-violet-500 transition-all resize-none"
              />
            </div>
            <div>
              <label htmlFor={`${uid}-hw-due`} className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
                Due Date *
              </label>
              <input
                id={`${uid}-hw-due`}
                type="date"
                min={today}
                value={dueDate}
                onChange={(e) => { setDueDate(e.target.value); setFormError(null); }}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-violet-500 transition-all"
              />
            </div>
          </div>

          {formError && (
            <div className="flex items-start gap-2 px-4 py-3 rounded-xl bg-red-50 border border-red-100 text-red-700 text-sm">
              <svg className="w-4 h-4 flex-shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
              </svg>
              {formError}
            </div>
          )}

          <div className="flex justify-end">
            <button
              id="homework-assign-submit"
              onClick={handleAssign}
              disabled={!title.trim() || !dueDate}
              className="px-5 py-2.5 rounded-xl bg-violet-600 text-white text-sm font-bold hover:bg-violet-700 disabled:opacity-40 disabled:cursor-not-allowed active:scale-95 transition-all shadow-md shadow-violet-100"
            >
              Assign Homework
            </button>
          </div>
        </div>
      )}

      {/* Homework list */}
      {homeworkList.length === 0 ? (
        <div className="text-center py-16 text-slate-400 text-sm">
          <div className="text-4xl mb-3">📚</div>
          No homework assigned yet.
        </div>
      ) : (
        <div className="space-y-3">
          {homeworkList.map((hw) => {
            const overdue = isOverdue(hw.dueDate);
            return (
              <div
                key={hw.id}
                className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 flex items-start gap-4 hover:shadow-md transition-shadow"
              >
                <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${overdue ? 'bg-red-50 text-red-500' : 'bg-violet-50 text-violet-600'}`}>
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                      d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-start justify-between gap-2">
                    <h4 className="text-sm font-bold text-slate-800">{hw.title}</h4>
                    <span
                      className={`flex-shrink-0 text-xs font-bold px-2.5 py-1 rounded-full ${
                        overdue
                          ? 'bg-red-50 text-red-600'
                          : 'bg-emerald-50 text-emerald-700'
                      }`}
                    >
                      {overdue ? '⚠ Overdue' : `Due ${hw.dueDate}`}
                    </span>
                  </div>
                  {hw.description && (
                    <p className="text-xs text-slate-500 mt-1 leading-relaxed">{hw.description}</p>
                  )}
                  <p className="text-xs text-slate-300 mt-2">Assigned {hw.assignedAt} · {hw.id}</p>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** ── Attendance ── */
function AttendancePanel() {
  const today = new Date().toISOString().split('T')[0];
  const [sessionDate, setSessionDate] = useState(today);
  const [records, setRecords] = useState<AttendanceRecord[]>(
    SEED_STUDENTS.map((s) => ({ studentId: s.id, status: 'Present' as AttendanceStatus }))
  );
  const [students] = useState<Student[]>(SEED_STUDENTS);
  const [saved, setSaved] = useState(false);

  const setStatus = (studentId: string, status: AttendanceStatus) => {
    setSaved(false);
    setRecords((prev) =>
      prev.map((r) => (r.studentId === studentId ? { ...r, status } : r))
    );
  };

  const handleSave = () => {
    // In a real app this would POST to backend
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  const summary = {
    present: records.filter((r) => r.status === 'Present').length,
    absent: records.filter((r) => r.status === 'Absent').length,
    late: records.filter((r) => r.status === 'Late').length,
  };

  const statusConfig: Record<AttendanceStatus, { color: string; ring: string; dot: string }> = {
    Present: { color: 'bg-emerald-50 text-emerald-700 border border-emerald-200', ring: 'ring-emerald-400', dot: 'bg-emerald-500' },
    Absent:  { color: 'bg-red-50 text-red-700 border border-red-200',             ring: 'ring-red-400',     dot: 'bg-red-500'     },
    Late:    { color: 'bg-amber-50 text-amber-700 border border-amber-200',        ring: 'ring-amber-400',   dot: 'bg-amber-500'   },
  };

  return (
    <div className="space-y-5">
      {/* Session date picker */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex-1 min-w-[200px]">
            <label htmlFor="attendance-date" className="block text-xs font-bold text-slate-500 uppercase tracking-wider mb-1.5">
              Session Date
            </label>
            <input
              id="attendance-date"
              type="date"
              value={sessionDate}
              onChange={(e) => { setSessionDate(e.target.value); setSaved(false); }}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 transition-all"
            />
          </div>

          {/* Summary chips */}
          <div className="flex gap-2 flex-wrap">
            {(['Present', 'Absent', 'Late'] as AttendanceStatus[]).map((s) => (
              <div key={s} className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold ${statusConfig[s].color}`}>
                <span className={`w-1.5 h-1.5 rounded-full ${statusConfig[s].dot}`} />
                {summary[s.toLowerCase() as keyof typeof summary]} {s}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Attendance grid */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 bg-slate-50/50">
          <h3 className="text-xs font-bold text-slate-500 uppercase tracking-wider">
            Daily Check-in — {sessionDate}
          </h3>
        </div>

        <div className="divide-y divide-slate-50">
          {students.map((student) => {
            const record = records.find((r) => r.studentId === student.id)!;
            return (
              <div key={student.id} className="flex items-center justify-between px-5 py-4 hover:bg-slate-50/40 transition-colors">
                {/* Student info */}
                <div className="flex items-center gap-3 min-w-0">
                  <div
                    className={`w-9 h-9 rounded-full bg-gradient-to-br ${avatarColor(student.id)} flex items-center justify-center text-white text-xs font-bold flex-shrink-0 shadow-sm`}
                  >
                    {initials(student.name)}
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-800 truncate">{student.name}</p>
                    <p className="text-xs text-slate-400">{student.rollNumber}</p>
                  </div>
                </div>

                {/* Radio buttons */}
                <div
                  role="radiogroup"
                  aria-label={`Attendance for ${student.name}`}
                  className="flex gap-2"
                >
                  {(['Present', 'Absent', 'Late'] as AttendanceStatus[]).map((status) => {
                    const isSelected = record.status === status;
                    const cfg = statusConfig[status];
                    return (
                      <label
                        key={status}
                        className={`
                          flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold cursor-pointer
                          transition-all duration-150 select-none
                          ${isSelected
                            ? `${cfg.color} ring-2 ${cfg.ring} ring-offset-1`
                            : 'bg-slate-50 text-slate-400 border border-slate-100 hover:border-slate-200 hover:text-slate-600'
                          }
                        `}
                      >
                        <input
                          type="radio"
                          name={`attendance-${student.id}`}
                          value={status}
                          checked={isSelected}
                          onChange={() => setStatus(student.id, status)}
                          className="sr-only"
                        />
                        {/* Dot indicator */}
                        <span className={`w-1.5 h-1.5 rounded-full ${isSelected ? cfg.dot : 'bg-slate-300'}`} />
                        {status}
                      </label>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Save button */}
      <div className="flex justify-end">
        <button
          id="attendance-save-btn"
          onClick={handleSave}
          className={`
            flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-bold transition-all active:scale-95 shadow-md
            ${saved
              ? 'bg-emerald-600 text-white shadow-emerald-100'
              : 'bg-indigo-600 text-white hover:bg-indigo-700 shadow-indigo-100'
            }
          `}
        >
          {saved ? (
            <>
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
              </svg>
              Attendance Saved!
            </>
          ) : (
            <>
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7H5a2 2 0 00-2 2v9a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-3m-1 4l-3 3m0 0l-3-3m3 3V4" />
              </svg>
              Save Attendance
            </>
          )}
        </button>
      </div>
    </div>
  );
}

// ─── Main Component ────────────────────────────────────────────────────────────

export default function CourseDetailsPage() {
  const [activeTab, setActiveTab] = useState<TabId>('syllabus');

  return (
    <div className="w-full max-w-5xl mx-auto space-y-6">
      {/* Page header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-bold text-indigo-600 bg-indigo-50 px-2.5 py-1 rounded-full uppercase tracking-wider">
              Grade 11 · Mathematics
            </span>
            <span className="text-xs text-slate-400 font-medium">2025–26</span>
          </div>
          <h1 className="text-2xl font-extrabold text-slate-900 tracking-tight">
            Class 11 — Mathematics
          </h1>
          <p className="text-slate-500 mt-1 text-sm">
            Manage syllabus, roster, homework, and attendance all in one place.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm font-bold text-slate-700">Avg:</span>
          <span className="px-3 py-1.5 rounded-full bg-indigo-50 text-indigo-700 text-sm font-bold">
            76.7%
          </span>
        </div>
      </div>

      {/* ── Tab Bar ── */}
      <div
        role="tablist"
        aria-label="Course sections"
        className="flex gap-1 p-1.5 bg-slate-100/80 rounded-2xl border border-slate-200/60 w-fit backdrop-blur-sm"
      >
        {TABS.map((tab) => (
          <TabButton
            key={tab.id}
            tab={tab}
            active={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
          />
        ))}
      </div>

      {/* ── Tab Panels ── */}
      <div>
        {activeTab === 'syllabus' && (
          <div
            id="tabpanel-syllabus"
            role="tabpanel"
            aria-labelledby="tab-btn-syllabus"
            className="animate-in fade-in slide-in-from-bottom-2 duration-300"
          >
            <SyllabusPanel />
          </div>
        )}
        {activeTab === 'roster' && (
          <div
            id="tabpanel-roster"
            role="tabpanel"
            aria-labelledby="tab-btn-roster"
            className="animate-in fade-in slide-in-from-bottom-2 duration-300"
          >
            <RosterPanel />
          </div>
        )}
        {activeTab === 'homework' && (
          <div
            id="tabpanel-homework"
            role="tabpanel"
            aria-labelledby="tab-btn-homework"
            className="animate-in fade-in slide-in-from-bottom-2 duration-300"
          >
            <HomeworkPanel />
          </div>
        )}
        {activeTab === 'attendance' && (
          <div
            id="tabpanel-attendance"
            role="tabpanel"
            aria-labelledby="tab-btn-attendance"
            className="animate-in fade-in slide-in-from-bottom-2 duration-300"
          >
            <AttendancePanel />
          </div>
        )}
      </div>
    </div>
  );
}
