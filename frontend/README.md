# TutorTrack — frontend workspace

React + Vite scaffold. Currently hosts the `AddStudentForm` component
together with its validation tests and Storybook stories.

The Flask app at the repo root is still the source of truth for
production. This workspace exists so future SPA migration has a
working foothold and so component-level tests can run independently
of pytest.

## Stack

- **React 18 + TypeScript**
- **Vite** dev server / build
- **Tailwind CSS** for styling
- **Vitest + Testing Library** for unit + component tests
- **Storybook 8** for visual + interaction tests
- **libphonenumber-js + react-phone-number-input** for the phone input

## Install

```bash
cd frontend
npm install
```

## Common scripts

```bash
npm run dev               # Vite dev server, http://localhost:5173
npm run test              # Vitest single run
npm run test:watch        # Vitest watch
npm run test:coverage     # 80% line coverage gate
npm run storybook         # Storybook on :6006
npm run build-storybook   # Static Storybook for hosting
npm run build             # tsc + Vite production build
npm run lint              # tsc --noEmit
```

## Layout

```
frontend/
├── src/
│   ├── components/AddStudentForm/
│   │   ├── AddStudentForm.tsx          # component
│   │   ├── validation.ts               # pure logic (testable in isolation)
│   │   ├── validation.test.ts          # unit tests
│   │   ├── AddStudentForm.test.tsx     # component / gateway tests
│   │   └── AddStudentForm.stories.tsx  # Storybook stories
│   ├── test/setup.ts                   # Vitest setup
│   ├── index.css                       # Tailwind + react-phone-number-input
│   └── main.tsx                        # demo mount
└── .storybook/                         # Storybook 8 config
```

## Critical security note

`billing_tier` is **client UX only**. The server (Flask, see
`app.py::classify_billing_tier`) re-runs phone classification on every
insert and ignores any tier the client posts. Without that, a teacher
with DevTools can mint `domestic` for any number.

## Wiring to the Flask backend

`AddStudentForm` POSTs to `/api/students`. During Vite dev:

```ts
// vite.config.ts — add a proxy for live API:
server: {
  port: 5173,
  proxy: {
    '/api': 'http://localhost:5000',
  },
},
```

The backend handler (Python) lives in `app.py::api_add_student`.
