import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import AddStudentForm from './components/AddStudentForm/AddStudentForm';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <main className="mx-auto max-w-3xl px-6 py-12">
      <h1 className="mb-8 text-2xl font-extrabold tracking-tight">
        Add student (demo)
      </h1>
      <AddStudentForm
        batchId={1}
        onCreated={(id) => console.log('created', id)}
      />
    </main>
  </StrictMode>,
);
