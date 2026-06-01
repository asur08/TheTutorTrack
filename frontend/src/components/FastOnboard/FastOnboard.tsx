import { useState } from 'react';
import { parseWhatsAppList, type ParsedStudent } from '../../utils/whatsappParser';
import { bulkOnboardStudents } from '../../services/studentService';

export default function FastOnboard() {
  const [rawText, setRawText] = useState('');
  const [parsedStudents, setParsedStudents] = useState<ParsedStudent[]>([]);
  const [step, setStep] = useState<'paste' | 'preview' | 'success'>('paste');
  const [isImporting, setIsImporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleParse = () => {
    if (!rawText.trim()) return;
    const result = parseWhatsAppList(rawText);
    if (result.length === 0) {
      setError('No students or phone numbers found. Please check your pasted text.');
      return;
    }
    setParsedStudents(result);
    setStep('preview');
    setError(null);
  };

  const handleUpdateName = (index: number, newName: string) => {
    const updated = [...parsedStudents];
    updated[index].name = newName;
    setParsedStudents(updated);
  };

  const handleImport = async () => {
    setIsImporting(true);
    setError(null);
    const result = await bulkOnboardStudents(parsedStudents);
    setIsImporting(false);

    if (result.success) {
      setStep('success');
    } else {
      setError(result.error || 'Failed to import students.');
    }
  };

  const containerCls = "w-full max-w-4xl mx-auto p-8 rounded-3xl bg-white shadow-[0_20px_50px_rgba(8,112,184,0.07)] border border-slate-100 transition-all duration-500 animate-in fade-in slide-in-from-bottom-4";
  const btnPrimary = "px-6 py-3 rounded-2xl bg-indigo-600 text-white font-bold text-sm shadow-lg shadow-indigo-200 hover:bg-indigo-700 hover:-translate-y-0.5 active:scale-95 transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed";
  const btnSecondary = "px-6 py-3 rounded-2xl bg-slate-50 text-slate-600 font-bold text-sm hover:bg-slate-100 transition-all active:scale-95";

  if (step === 'success') {
    return (
      <div className={containerCls}>
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <div className="w-20 h-20 bg-emerald-100 text-emerald-600 rounded-full flex items-center justify-center mb-6 animate-bounce">
            <svg className="w-10 h-10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
            </svg>
          </div>
          <h2 className="text-3xl font-extrabold text-slate-900 mb-2">Import Successful!</h2>
          <p className="text-slate-500 max-w-md mx-auto mb-8">
            We've successfully added {parsedStudents.length} students to your default Batch 1.
          </p>
          <button onClick={() => { setStep('paste'); setRawText(''); }} className={btnPrimary}>
            Onboard More Students
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className={containerCls}>
      {step === 'paste' ? (
        <div className="space-y-6">
          <div className="flex items-center gap-4 mb-2">
            <div className="p-3 bg-indigo-50 rounded-2xl text-indigo-600">
              <svg className="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
                <path d="M12.011 3.81c-4.692 0-8.502 3.801-8.502 8.481 0 1.62.463 3.131 1.259 4.415L3.5 21l4.428-1.23a8.435 8.435 0 004.083 1.051c4.692 0 8.502-3.801 8.502-8.481 0-4.68-3.81-8.53-8.502-8.53zM12 20.312a7.032 7.032 0 01-3.666-1.025l-.262-.153-2.716.755.765-2.65-.18-.287a7.032 7.032 0 01-1.082-3.743c0-3.896 3.174-7.07 7.141-7.07 3.967 0 7.141 3.174 7.141 7.07 0 3.896-3.174 7.07-7.141 7.07zm3.921-5.35c-.218-.109-1.284-.634-1.482-.705-.198-.071-.343-.109-.487.109-.144.218-.557.705-.683.848-.126.143-.252.16-.47.051-.218-.109-.92-.339-1.752-1.081-.647-.577-1.084-1.29-1.21-1.508-.126-.218-.013-.336.096-.445.099-.099.218-.252.327-.378.109-.126.145-.218.218-.363.072-.144.036-.272-.018-.381-.054-.109-.487-1.173-.667-1.605-.175-.42-.35-.363-.487-.37-.126-.006-.27-.008-.414-.008s-.378.054-.576.272c-.198.218-.757.74-.757 1.803s.775 2.088.883 2.234c.109.145 1.526 2.33 3.696 3.268.516.222.918.355 1.233.456.518.165.989.141 1.362.086.416-.061 1.284-.524 1.464-1.026.18-.501.18-.931.126-1.026-.054-.095-.198-.145-.415-.255z" />
              </svg>
            </div>
            <div>
              <h2 className="text-2xl font-extrabold text-slate-900 tracking-tight">WhatsApp Fast-Onboard</h2>
              <p className="text-slate-500 text-sm">Paste participant info from WhatsApp to bulk-add students instantly.</p>
            </div>
          </div>

          <div className="relative group">
            <textarea
              className="w-full h-80 p-6 rounded-3xl border-2 border-slate-100 bg-slate-50/50 focus:bg-white focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10 outline-none transition-all duration-300 font-mono text-sm leading-relaxed"
              placeholder="Paste your WhatsApp participant list here...&#10;&#10;Example:&#10;John Doe&#10;+91 98765 43210&#10;~Jane Smith&#10;+91 91234 56789"
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
            />
            <div className="absolute bottom-4 right-4 text-xs font-medium text-slate-400 bg-white/80 px-2 py-1 rounded-lg backdrop-blur">
              {rawText.length} characters
            </div>
          </div>

          {error && (
            <div className="p-4 rounded-2xl bg-red-50 border border-red-100 text-red-600 text-sm font-medium flex items-center gap-3 animate-shake">
              <svg className="w-5 h-5 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
              </svg>
              {error}
            </div>
          )}

          <div className="flex justify-end">
            <button
              onClick={handleParse}
              disabled={!rawText.trim()}
              className={btnPrimary}
            >
              Parse & Preview List
            </button>
          </div>
        </div>
      ) : (
        <div className="space-y-8 animate-in fade-in zoom-in-95 duration-300">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-2xl font-extrabold text-slate-900 tracking-tight">Preview Students ({parsedStudents.length})</h2>
              <p className="text-slate-500 text-sm">Verify names and phone numbers before importing.</p>
            </div>
            <button onClick={() => setStep('paste')} className={btnSecondary}>
              Back to Paste
            </button>
          </div>

          <div className="overflow-hidden rounded-3xl border border-slate-100 bg-slate-50/30">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50">
                  <th className="px-6 py-4 text-xs font-bold text-slate-400 uppercase tracking-wider">#</th>
                  <th className="px-6 py-4 text-xs font-bold text-slate-400 uppercase tracking-wider">Student Name</th>
                  <th className="px-6 py-4 text-xs font-bold text-slate-400 uppercase tracking-wider">Parent Phone (WhatsApp)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {parsedStudents.map((student, idx) => (
                  <tr key={idx} className="group hover:bg-slate-50/50 transition-colors">
                    <td className="px-6 py-4 text-sm font-medium text-slate-400">{idx + 1}</td>
                    <td className="px-6 py-4">
                      <input
                        type="text"
                        value={student.name}
                        onChange={(e) => handleUpdateName(idx, e.target.value)}
                        className="w-full bg-transparent border-b border-transparent group-hover:border-slate-200 focus:border-indigo-500 outline-none px-1 py-1 text-sm font-semibold text-slate-700 transition-all"
                      />
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-50 text-indigo-700 text-xs font-bold whitespace-nowrap">
                          {student.countryCode && (
                            <span className="opacity-80" title={student.countryCode}>
                              {student.countryCode.toUpperCase().replace(/./g, char => 
                                String.fromCodePoint(char.charCodeAt(0) + 127397)
                              )}
                            </span>
                          )}
                          {student.phone}
                        </span>
                        
                        {student.isLocalAssumption && (
                          <div className="group/tip relative flex items-center text-amber-500" title="Assumed +91 (India)">
                            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                              <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd" />
                            </svg>
                            <span className="absolute left-full ml-2 hidden group-hover/tip:block bg-slate-800 text-white text-[10px] px-2 py-1 rounded whitespace-nowrap z-10">
                              Assumed +91
                            </span>
                          </div>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {error && (
            <div className="p-4 rounded-2xl bg-red-50 border border-red-100 text-red-600 text-sm font-medium flex items-center gap-3">
              <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
              </svg>
              {error}
            </div>
          )}

          <div className="flex justify-between items-center p-6 bg-slate-50 rounded-3xl">
            <div className="flex items-center gap-3 text-slate-500 text-sm">
              <div className="w-2 h-2 rounded-full bg-indigo-500 animate-pulse"></div>
              Students will be added to <span className="font-bold text-slate-700">Batch 1</span>
            </div>
            <button
              onClick={handleImport}
              disabled={isImporting}
              className={btnPrimary}
            >
              {isImporting ? 'Importing...' : `Confirm & Import ${parsedStudents.length} Students`}
            </button>
          </div>
        </div>
      )}

      <style>{`
        @keyframes shake {
          0%, 100% { transform: translateX(0); }
          25% { transform: translateX(-4px); }
          75% { transform: translateX(4px); }
        }
        .animate-shake {
          animation: shake 0.4s ease-in-out;
        }
      `}</style>
    </div>
  );
}
