import { StrictMode, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import AddStudentForm from './components/AddStudentForm/AddStudentForm';
import FastOnboard from './components/FastOnboard/FastOnboard';

function App() {
  const [view, setView] = useState<'standard' | 'fast'>('fast');

  return (
    <main className="mx-auto max-w-4xl px-6 py-12">
      <div className="flex items-center justify-between mb-12">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-slate-900">
            Teacher Onboarding
          </h1>
          <p className="text-slate-500 mt-1">Manage your student roster with ease.</p>
        </div>
        
        <div className="flex bg-slate-100 p-1 rounded-2xl">
          <button 
            onClick={() => setView('standard')}
            className={`px-4 py-2 text-sm font-bold rounded-xl transition-all ${view === 'standard' ? 'bg-white text-indigo-600 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
          >
            Standard
          </button>
          <button 
            onClick={() => setView('fast')}
            className={`px-4 py-2 text-sm font-bold rounded-xl transition-all ${view === 'fast' ? 'bg-white text-indigo-600 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
          >
            Fast-Onboard
          </button>
        </div>
      </div>

      <div className="animate-in fade-in slide-in-from-top-4 duration-500">
        {view === 'standard' ? (
          <div className="bg-white p-8 rounded-3xl border border-slate-100 shadow-sm max-w-md">
            <h2 className="text-xl font-bold mb-6">Add Single Student</h2>
            <AddStudentForm
              batchId={1}
              onCreated={(id) => console.log('created', id)}
            />
          </div>
        ) : (
          <FastOnboard />
        )}
      </div>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
