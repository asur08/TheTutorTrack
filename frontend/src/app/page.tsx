"use client";

import { useEffect, useState } from "react";
import { 
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, ResponsiveContainer,
  BarChart, Bar, Legend
} from "recharts";
import { Users, Calendar, BookOpen, TrendingUp } from "lucide-react";

export default function Dashboard() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Note: To see actual data from Flask, you need to be logged in 
    // to the Flask app so the cookie is sent.
    fetch('/api/teacher/dashboard_stats')
      .then(res => res.json())
      .then(data => {
        setData(data);
        setLoading(false);
      })
      .catch(err => {
        console.error("Failed to fetch dashboard stats", err);
        setLoading(false);
      });
  }, []);

  if (loading) {
    return <div className="min-h-screen flex items-center justify-center">Loading...</div>;
  }

  // If there's an error or unauthorized
  if (data?.error) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-8 text-center">
        <h2 className="text-2xl font-bold text-red-600 mb-4">Access Error</h2>
        <p className="text-gray-600 mb-8">{data.error}</p>
        <p className="text-sm text-gray-500">
          Ensure you are logged in to the Flask application at http://127.0.0.1:5000 as a teacher.
        </p>
      </div>
    );
  }

  const { kpi_data, chart_data, weekly_progress, active_batches } = data || {
    kpi_data: {}, chart_data: [], weekly_progress: [], active_batches: []
  };

  return (
    <div className="min-h-screen bg-background p-8 font-sans">
      <div className="max-w-7xl mx-auto space-y-8">
        
        <header className="mb-8">
          <h1 className="text-3xl font-bold text-foreground">Academic Command Center</h1>
          <p className="text-gray-500 mt-2">Monitor your batches, syllabus progress, and student performance.</p>
        </header>

        {/* KPI Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          <div className="bg-card rounded-xl shadow-sm border border-gray-100 p-6 flex items-center">
            <div className="bg-teal-50 p-4 rounded-lg mr-4">
              <Users className="w-6 h-6 text-teal-600" />
            </div>
            <div>
              <p className="text-sm font-medium text-gray-500">Total Students</p>
              <h3 className="text-2xl font-bold text-foreground">{kpi_data?.total_students || 0}</h3>
            </div>
          </div>
          
          <div className="bg-card rounded-xl shadow-sm border border-gray-100 p-6 flex items-center">
            <div className="bg-teal-50 p-4 rounded-lg mr-4">
              <Calendar className="w-6 h-6 text-teal-600" />
            </div>
            <div>
              <p className="text-sm font-medium text-gray-500">Avg Attendance</p>
              <h3 className="text-2xl font-bold text-foreground">{kpi_data?.avg_attendance || 0}%</h3>
            </div>
          </div>

          <div className="bg-card rounded-xl shadow-sm border border-gray-100 p-6 flex items-center">
            <div className="bg-teal-50 p-4 rounded-lg mr-4">
              <BookOpen className="w-6 h-6 text-teal-600" />
            </div>
            <div>
              <p className="text-sm font-medium text-gray-500">Syllabus Progress</p>
              <h3 className="text-2xl font-bold text-foreground">{kpi_data?.syllabus_progress || 0}%</h3>
            </div>
          </div>

          <div className="bg-card rounded-xl shadow-sm border border-gray-100 p-6 flex items-center">
            <div className="bg-teal-50 p-4 rounded-lg mr-4">
              <TrendingUp className="w-6 h-6 text-teal-600" />
            </div>
            <div>
              <p className="text-sm font-medium text-gray-500">Avg Test Score</p>
              <h3 className="text-2xl font-bold text-foreground">{kpi_data?.avg_test_score || 0}%</h3>
            </div>
          </div>
        </div>

        {/* Charts Section */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          
          {/* Line Chart */}
          <div className="bg-card rounded-xl shadow-sm border border-gray-100 p-6">
            <h3 className="text-lg font-bold text-foreground mb-6">Class Performance Trend</h3>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chart_data} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E5E7EB" />
                  <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: '#6B7280' }} dy={10} />
                  <YAxis axisLine={false} tickLine={false} tick={{ fill: '#6B7280' }} dx={-10} domain={[0, 100]} />
                  <RechartsTooltip 
                    contentStyle={{ borderRadius: '8px', border: 'none', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
                  />
                  <Line type="monotone" dataKey="score" stroke="#0d9488" strokeWidth={3} dot={{ r: 4, fill: '#0d9488' }} activeDot={{ r: 6 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Bar Chart */}
          <div className="bg-card rounded-xl shadow-sm border border-gray-100 p-6">
            <h3 className="text-lg font-bold text-foreground mb-6">Weekly Progress (Hours)</h3>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={weekly_progress} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E5E7EB" />
                  <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: '#6B7280', fontSize: 12 }} dy={10} />
                  <YAxis axisLine={false} tickLine={false} tick={{ fill: '#6B7280' }} dx={-10} />
                  <RechartsTooltip 
                    contentStyle={{ borderRadius: '8px', border: 'none', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
                    cursor={{ fill: '#F3F4F6' }}
                  />
                  <Legend wrapperStyle={{ paddingTop: '20px' }} />
                  <Bar dataKey="planned" name="Planned Hours" fill="#E5E7EB" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="taught" name="Taught Hours" fill="#14b8a6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

        </div>

        {/* Data Table */}
        <div className="bg-card rounded-xl shadow-sm border border-gray-100 p-6">
          <h3 className="text-lg font-bold text-foreground mb-6">Active Batches</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-gray-100">
                  <th className="py-3 px-4 text-sm font-semibold text-gray-500 uppercase tracking-wider">Batch Name</th>
                  <th className="py-3 px-4 text-sm font-semibold text-gray-500 uppercase tracking-wider">Subject</th>
                  <th className="py-3 px-4 text-sm font-semibold text-gray-500 uppercase tracking-wider">Students</th>
                  <th className="py-3 px-4 text-sm font-semibold text-gray-500 uppercase tracking-wider">Progress</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {active_batches?.map((batch: any, index: number) => (
                  <tr key={index} className="hover:bg-gray-50 transition-colors">
                    <td className="py-4 px-4 text-sm font-medium text-foreground">{batch.name}</td>
                    <td className="py-4 px-4 text-sm text-gray-600">{batch.subject}</td>
                    <td className="py-4 px-4 text-sm text-gray-600">{batch.student_count}</td>
                    <td className="py-4 px-4 text-sm">
                      <div className="flex items-center">
                        <div className="w-full bg-gray-200 rounded-full h-2.5 mr-3 max-w-[120px]">
                          <div className="bg-teal-500 h-2.5 rounded-full" style={{ width: `${batch.progress_percentage}%` }}></div>
                        </div>
                        <span className="text-gray-600">{batch.progress_percentage}%</span>
                      </div>
                    </td>
                  </tr>
                ))}
                {(!active_batches || active_batches.length === 0) && (
                  <tr>
                    <td colSpan={4} className="py-8 text-center text-gray-500">No active batches found.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

      </div>
    </div>
  );
}
