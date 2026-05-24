import { useState, useEffect } from 'react';

interface AttendanceLog {
  title: string;
  date: string;
  status: string;
}

interface FeeRecord {
  id: number;
  month_year: string;
  amount_due: number;
  status: string;
  due_date: string;
}

interface QuestTopic {
  name: string;
  is_completed: boolean;
}

interface TestRoadmapItem {
  exam_name: string;
  date: string;
  score_pct: number | null;
  marks_obtained: number;
  total_marks: number;
}

interface PortalData {
  student_name: string;
  batch_name: string;
  attendance_rate: number;
  total_sessions: number;
  present_count: number;
  attendance_logs: AttendanceLog[];
  pending_balance_ledger: FeeRecord[];
  syllabus_pct: number;
  quest_map: QuestTopic[];
  test_roadmap: TestRoadmapItem[];
}

interface ParentPortalPageProps {
  accessToken: string;
}

export default function ParentPortalPage({ accessToken }: ParentPortalPageProps) {
  const [data, setData] = useState<PortalData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchPortalData = async () => {
      setLoading(true);
      try {
        const response = await fetch(`/api/portal/parent/${encodeURIComponent(accessToken)}`);
        if (!response.ok) {
          if (response.status === 404) {
            throw new Error('Secure portal link is invalid or has expired.');
          }
          throw new Error('A network error occurred while accessing the portal.');
        }
        const json = await response.json();
        setData(json);
      } catch (err: any) {
        setError(err.message || 'Failed to load parent portal dashboard.');
      } finally {
        setLoading(false);
      }
    };
    
    if (accessToken) {
      fetchPortalData();
    }
  }, [accessToken]);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] p-6 text-center">
        <div className="w-12 h-12 rounded-full border-4 border-slate-100 border-t-indigo-600 animate-spin mb-4"></div>
        <p className="text-slate-500 font-medium text-sm">Accessing secure parent portal...</p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="max-w-md mx-auto my-12 bg-white p-8 rounded-3xl shadow-xl border border-slate-100 text-center">
        <div className="w-16 h-16 bg-rose-50 text-rose-600 rounded-2xl flex items-center justify-center mx-auto mb-6">
          <span className="material-symbols-outlined text-[32px]">warning</span>
        </div>
        <h2 className="text-xl font-bold text-slate-900 mb-2">Portal Access Error</h2>
        <p className="text-slate-600 mb-6 text-sm">{error || 'Invalid secure token.'}</p>
        <button 
          onClick={() => window.location.reload()}
          className="w-full py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl transition-all shadow-md text-sm"
        >
          Retry Connection
        </button>
      </div>
    );
  }

  const pendingFeesCount = data.pending_balance_ledger.filter(f => f.status !== 'confirmed').length;

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      
      <!-- Welcome Header -->
      <div className="p-6 md:p-8 bg-slate-900 rounded-3xl text-white shadow-xl relative overflow-hidden flex flex-col md:flex-row items-center justify-between gap-6">
        <div class="absolute inset-0 opacity-[0.03] bg-[radial-gradient(#ffffff_1px,transparent_1px)] [background-size:16px_16px]"></div>
        
        <div className="flex items-center gap-4 flex-wrap justify-center md:justify-start relative z-10">
          <div className="h-16 w-16 rounded-2xl bg-indigo-500/20 border border-indigo-500/30 flex items-center justify-center text-white text-3xl font-extrabold shadow-inner shrink-0">
            {data.student_name[0]?.toUpperCase()}
          </div>
          <div className="text-center md:text-left">
            <h1 className="text-2xl font-extrabold tracking-tight mb-1">{data.student_name}</h1>
            <p className="text-xs text-indigo-200/60 font-semibold uppercase tracking-wider">
              {data.batch_name}
            </p>
          </div>
        </div>

        <div className="text-center md:text-right bg-white/5 border border-white/10 p-3 rounded-2xl relative z-10 shrink-0">
          <p className="text-[9px] font-bold text-slate-400 uppercase tracking-widest mb-0.5">Verified</p>
          <p className="text-xs font-black text-emerald-400 flex items-center gap-1">
            <span className="material-symbols-outlined text-[14px]">verified</span> Passwordless Link
          </p>
        </div>
      </div>

      <!-- KPIs Dashboard Grid -->
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        
        <!-- Attendance -->
        <div className="bg-white border border-slate-100 p-6 rounded-3xl shadow-sm flex items-center gap-4">
          <div className="h-12 w-12 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
            <span class="material-symbols-outlined text-[26px]">calendar_today</span>
          </div>
          <div className="flex-grow">
            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Attendance Rate</p>
            <p className="text-xl font-extrabold text-slate-900 mt-0.5">{data.attendance_rate}%</p>
            <div className="w-full bg-slate-100 h-1.5 rounded-full mt-2 overflow-hidden">
              <div className="bg-indigo-600 h-full rounded-full" style={{ width: `${data.attendance_rate}%` }}></div>
            </div>
          </div>
        </div>

        <!-- Syllabus Completed -->
        <div className="bg-white border border-slate-100 p-6 rounded-3xl shadow-sm flex items-center gap-4">
          <div className="h-12 w-12 rounded-2xl bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
            <span class="material-symbols-outlined text-[26px]">route</span>
          </div>
          <div className="flex-grow">
            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Syllabus Covered</p>
            <p className="text-xl font-extrabold text-slate-900 mt-0.5">{data.syllabus_pct}%</p>
            <div className="w-full bg-slate-100 h-1.5 rounded-full mt-2 overflow-hidden">
              <div className="bg-emerald-500 h-full rounded-full" style={{ width: `${data.syllabus_pct}%` }}></div>
            </div>
          </div>
        </div>

        <!-- Fees -->
        <div className="bg-white border border-slate-100 p-6 rounded-3xl shadow-sm flex items-center gap-4">
          <div className={`h-12 w-12 rounded-2xl flex items-center justify-center shrink-0 ${pendingFeesCount > 0 ? 'bg-amber-50 text-amber-600' : 'bg-green-50 text-green-600'}`}>
            <span class="material-symbols-outlined text-[26px]">payments</span>
          </div>
          <div className="flex-grow">
            <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Fees Status</p>
            {pendingFeesCount > 0 ? (
              <>
                <p className="text-xl font-extrabold text-amber-700 mt-0.5">{pendingFeesCount} Pending</p>
                <p className="text-[10px] text-amber-500 font-bold mt-1">Actions required</p>
              </>
            ) : (
              <>
                <p className="text-xl font-extrabold text-green-700 mt-0.5">All Settled</p>
                <p className="text-[10px] text-green-500 font-bold mt-1">Sufficient funds</p>
              </>
            )}
          </div>
        </div>

      </div>

      <!-- Main Columns -->
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">

        <!-- Column 1 -->
        <div className="space-y-6">
          
          <!-- Exam roadmap -->
          <div className="bg-white border border-slate-100 p-6 rounded-3xl shadow-sm">
            <div className="flex items-center gap-2 mb-6">
              <span className="material-symbols-outlined text-indigo-600 text-[20px]">insights</span>
              <h2 className="text-base font-bold text-slate-900">Learning Roadmap & Exams</h2>
            </div>
            
            {data.test_roadmap.length > 0 ? (
              <div className="relative pl-6 border-l border-slate-100 space-y-6">
                {data.test_roadmap.map((exam, idx) => (
                  <div key={idx} className="relative">
                    <div className="absolute -left-[31px] top-1.5 h-3.5 w-3.5 rounded-full border-2 border-white bg-indigo-600 shadow-sm"></div>
                    <div className="flex items-start justify-between gap-4">
                      <div>
                        <h4 className="text-sm font-bold text-slate-800">{exam.exam_name}</h4>
                        <p className="text-[10px] text-slate-400 font-semibold mt-0.5">{exam.date}</p>
                      </div>
                      {exam.score_pct !== null ? (
                        <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${exam.score_pct >= 80 ? 'bg-green-50 text-green-700' : exam.score_pct >= 50 ? 'bg-amber-50 text-amber-700' : 'bg-red-50 text-red-700'}`}>
                          {exam.marks_obtained}/{exam.total_marks} ({exam.score_pct}%)
                        </span>
                      ) : (
                        <span className="text-xs font-medium text-slate-400 italic">No score</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-400 font-medium text-center py-6">No exam reports generated yet.</p>
            )}
          </div>

          <!-- Attendance Logs -->
          <div className="bg-white border border-slate-100 p-6 rounded-3xl shadow-sm">
            <div className="flex items-center gap-2 mb-6">
              <span className="material-symbols-outlined text-indigo-600 text-[20px]">fact_check</span>
              <h2 class="text-base font-bold text-slate-900">Recent Attendance Logs</h2>
            </div>
            {data.attendance_logs.length > 0 ? (
              <div className="divide-y divide-slate-50">
                {data.attendance_logs.map((log, idx) => (
                  <div key={idx} className="flex items-center justify-between py-3">
                    <div>
                      <h4 className="text-sm font-bold text-slate-800">{log.title}</h4>
                      <p className="text-[10px] text-slate-400 font-semibold mt-0.5">{log.date}</p>
                    </div>
                    <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider ${log.status === 'Present' ? 'bg-emerald-50 text-emerald-700' : log.status === 'Absent' ? 'bg-rose-50 text-rose-700' : 'bg-slate-50 text-slate-500'}`}>
                      {log.status}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-400 font-medium text-center py-6">No attendance records found.</p>
            )}
          </div>

        </div>

        <!-- Column 2 -->
        <div className="space-y-6">

          <!-- Fees ledger -->
          <div className="bg-white border border-slate-100 p-6 rounded-3xl shadow-sm">
            <div className="flex items-center gap-2 mb-6">
              <span className="material-symbols-outlined text-indigo-600 text-[20px]">account_balance_wallet</span>
              <h2 className="text-base font-bold text-slate-900">Dues & Fee Ledger Book</h2>
            </div>
            {data.pending_balance_ledger.length > 0 ? (
              <div className="space-y-3">
                {data.pending_balance_ledger.map((fee, idx) => (
                  <div key={idx} className="p-4 rounded-2xl border border-slate-50 bg-slate-50/50 flex items-center justify-between">
                    <div>
                      <h4 className="text-sm font-bold text-slate-800">{fee.month_year} Fees</h4>
                      <p className="text-[10px] text-slate-400 font-semibold mt-0.5">Due: {fee.due_date}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-bold text-slate-900">₹{fee.amount_due}</p>
                      <span className={`inline-block mt-1 px-2.5 py-0.5 rounded-full text-[9px] font-black uppercase tracking-wider ${fee.status === 'confirmed' ? 'bg-green-50 text-green-700' : fee.status === 'claimed_paid' ? 'bg-indigo-50 text-indigo-700' : 'bg-amber-50 text-amber-700'}`}>
                        {fee.status}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-400 font-medium text-center py-6">No fee ledger details entered.</p>
            )}
          </div>

          <!-- Syllabus Topic Map -->
          <div className="bg-white border border-slate-100 p-6 rounded-3xl shadow-sm">
            <div className="flex items-center gap-2 mb-6">
              <span className="material-symbols-outlined text-indigo-600 text-[20px]">map</span>
              <h2 className="text-base font-bold text-slate-900">Syllabus Topic Quest Map</h2>
            </div>
            {data.quest_map.length > 0 ? (
              <div className="space-y-2.5 max-h-[300px] overflow-y-auto pr-1">
                {data.quest_map.map((topic, idx) => (
                  <div key={idx} className={`flex items-center gap-3 p-3 rounded-xl border ${topic.is_completed ? 'bg-emerald-50/30 border-emerald-100' : 'bg-slate-50/30 border-slate-100'}`}>
                    <span className={`material-symbols-outlined text-[20px] ${topic.is_completed ? 'text-emerald-500' : 'text-slate-300'}`}>
                      {topic.is_completed ? 'check_circle' : 'radio_button_unchecked'}
                    </span>
                    <span className={`text-xs font-semibold ${topic.is_completed ? 'text-slate-800' : 'text-slate-500'}`}>
                      {topic.name}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-400 font-medium text-center py-6">No topics mapped for this course.</p>
            )}
          </div>

        </div>

      </div>

    </div>
  );
}
