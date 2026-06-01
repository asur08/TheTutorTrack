import { useMemo, useState, type FormEvent } from 'react';
import PhoneInput from 'react-phone-number-input';
import {
  classifyTier,
  getPhoneErrorMessage,
  validatePhone,
  type BillingTier,
  type PhoneValidationError,
} from './validation';

// Local translation helper to resolve internationalization warnings
const t = (key: string): string => key;

interface AddStudentPayload {
  name: string;
  age: number;
  batch_id: number;
  classId: number;
  class_id: number;
  roll_number?: string;
  parent_phone?: string;
  parent_whatsapp: string;
  billing_tier: BillingTier; // server WILL re-validate
}

export interface AddStudentFormProps {
  batchId: number;
  onCreated?: (studentId: number) => void;
  /** Override the default fetch (mainly for Storybook play functions). */
  submit?: (payload: AddStudentPayload) => Promise<{ id: number }>;
}

async function defaultSubmit(
  payload: AddStudentPayload,
): Promise<{ id: number }> {
  const res = await fetch('/api/students', {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return (await res.json()) as { id: number };
}

export default function AddStudentForm({
  batchId,
  onCreated,
  submit = defaultSubmit,
}: AddStudentFormProps) {
  const [name, setName] = useState('');
  const [age, setAge] = useState('');
  const [rollNumber, setRollNumber] = useState('');
  const [phone, setPhone] = useState<string | undefined>();
  const [phoneError, setPhoneError] = useState<PhoneValidationError | null>(
    null,
  );
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  /**
   * Live tier classification while typing. Drives the inline tooltip
   * only — submission re-runs strict logic so a stale render can't
   * leak through.
   */
  const liveTier = useMemo<BillingTier | null>(() => {
    return classifyTier(phone)?.tier ?? null;
  }, [phone]);

  const showIntlTooltip = liveTier === 'international' && !phoneError;

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitError(null);

    // ACT 2 — gatekeeper. Network never fires until this passes.
    const phoneErr = validatePhone(phone);
    if (phoneErr) {
      setPhoneError(phoneErr);
      return;
    }

    const classified = classifyTier(phone);
    if (!classified) {
      // Defense-in-depth: validatePhone said OK but classify said no.
      setPhoneError('INVALID');
      return;
    }

    setPhoneError(null);

    if (!name.trim()) {
      setSubmitError('Student name is required.');
      return;
    }
    const ageNum = Number(age);
    if (!Number.isFinite(ageNum) || ageNum < 3 || ageNum > 25) {
      setSubmitError('Age must be between 3 and 25.');
      return;
    }

    const payload: AddStudentPayload = {
      name: name.trim(),
      age: ageNum,
      batch_id: batchId,
      classId: batchId,
      class_id: batchId,
      roll_number: rollNumber.trim() || undefined,
      parent_phone: classified.e164,
      parent_whatsapp: classified.e164,
      billing_tier: classified.tier,
    };

    setSubmitting(true);
    try {
      const data = await submit(payload);
      onCreated?.(data.id);
      setName('');
      setAge('');
      setRollNumber('');
      setPhone(undefined);
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : 'Failed to add student.',
      );
    } finally {
      setSubmitting(false);
    }
  }

  const labelCls = 'block text-sm font-bold text-slate-700 mb-1.5';
  const inputCls =
    'w-full rounded-xl border border-slate-200 bg-white px-3 py-3 text-sm transition focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500';

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="space-y-5 max-w-md"
      data-testid="add-student-form"
    >
      <div>
        <label htmlFor="student-name" className={labelCls}>
          {t('Student name')}
        </label>
        <input
          id="student-name"
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          className={inputCls}
        />
      </div>

      <div>
        <label htmlFor="student-age" className={labelCls}>
          {t('Age')}
        </label>
        <input
          id="student-age"
          type="number"
          inputMode="numeric"
          min={3}
          max={25}
          required
          value={age}
          onChange={(e) => setAge(e.target.value)}
          className={inputCls}
        />
      </div>

      <div>
        <label htmlFor="student-roll" className={labelCls}>
          {t('Roll number (optional)')}
        </label>
        <input
          id="student-roll"
          value={rollNumber}
          onChange={(e) => setRollNumber(e.target.value)}
          className={inputCls}
          placeholder={t('e.g. Roll 05')}
        />
      </div>

      <div>
        <label htmlFor="parent-whatsapp" className={labelCls}>
          {t('Parent WhatsApp number')}
          <span className="ml-1 text-xs font-medium text-slate-500">
            {t('(include country code, e.g., +91)')}
          </span>
        </label>

        <div
          className={[
            'rounded-xl border bg-white px-3 py-2.5 transition',
            'focus-within:ring-2',
            phoneError
              ? 'border-red-300 bg-red-50 focus-within:ring-red-500 focus-within:border-red-500'
              : 'border-slate-200 focus-within:ring-indigo-500 focus-within:border-indigo-500',
          ].join(' ')}
        >
          <PhoneInput
            id="parent-whatsapp"
            international
            withCountryCallingCode
            countryCallingCodeEditable={false}
            defaultCountry="IN"
            placeholder={t('Enter parent WhatsApp number')}
            value={phone}
            onChange={(v) => {
              setPhone(v);
              if (phoneError) setPhoneError(null);
            }}
            onBlur={() => setPhoneError(validatePhone(phone))}
            aria-invalid={phoneError ? 'true' : 'false'}
            aria-describedby={
              phoneError
                ? 'phone-error'
                : showIntlTooltip
                  ? 'intl-rate-tooltip'
                  : undefined
            }
            className="text-sm"
          />
        </div>

        {phoneError && (
          <p
            id="phone-error"
            role="alert"
            className="mt-2 flex items-start gap-1.5 text-xs font-semibold text-red-700"
          >
            <svg
              className="mt-0.5 h-4 w-4 flex-none"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 9v2m0 4h.01M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"
              />
            </svg>
            {getPhoneErrorMessage(phoneError)}
          </p>
        )}

        <p
          id="intl-rate-tooltip"
          role="status"
          aria-live="polite"
          data-visible={showIntlTooltip ? 'true' : 'false'}
          className={[
            'mt-2 overflow-hidden rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-relaxed text-amber-900',
            'transition-all duration-200',
            showIntlTooltip
              ? 'opacity-100 translate-y-0 max-h-24'
              : 'opacity-0 -translate-y-1 max-h-0 py-0 border-0 pointer-events-none',
          ].join(' ')}
        >
          <span className="font-bold">{t('International number detected.')}</span>{' '}
          {t('Billed at the Global Delivery Rate (₹249) to cover cross-border SMS routing.')}
        </p>
      </div>

      {submitError && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
        >
          {submitError}
        </div>
      )}

      <button
        type="submit"
        disabled={submitting}
        className="w-full rounded-xl bg-indigo-600 px-5 py-3 text-sm font-bold text-white shadow-md transition hover:bg-indigo-700 active:scale-[.98] disabled:cursor-not-allowed disabled:opacity-60"
      >
        {submitting ? t('Adding student…') : t('Add student')}
      </button>
    </form>
  );
}
