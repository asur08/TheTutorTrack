/**
 * AddStudentForm — pure validation + classification helpers.
 *
 * Extracted from the component so tests don't have to render React.
 * The server runs the equivalent logic (Python `phonenumbers`); both
 * MUST agree because the server is the billing source of truth.
 */
import {
  isValidPhoneNumber,
  parsePhoneNumberFromString,
  type E164Number,
} from 'libphonenumber-js';

export type BillingTier = 'domestic' | 'international';

export type PhoneValidationError = 'EMPTY' | 'NO_COUNTRY_CODE' | 'INVALID';

const ERROR_COPY: Record<PhoneValidationError, string> = {
  EMPTY: 'Parent WhatsApp number is required.',
  NO_COUNTRY_CODE: 'A valid country code is required (e.g., +91).',
  INVALID: 'A valid country code is required (e.g., +91).',
};

export function getPhoneErrorMessage(code: PhoneValidationError): string {
  return ERROR_COPY[code];
}

/**
 * Strict gate. Returns null when the phone is acceptable, otherwise a
 * PhoneValidationError code that the component maps to UI copy.
 *
 * Rules (in order):
 *   1. empty / whitespace             -> EMPTY
 *   2. no leading "+"                  -> NO_COUNTRY_CODE
 *   3. not a valid number per libphonenumber -> INVALID
 *   4. parse succeeds but country undefined  -> NO_COUNTRY_CODE
 */
export function validatePhone(
  raw: string | undefined | null,
): PhoneValidationError | null {
  if (raw == null) return 'EMPTY';
  const trimmed = raw.trim();
  if (trimmed === '') return 'EMPTY';
  if (!trimmed.startsWith('+')) return 'NO_COUNTRY_CODE';
  if (!isValidPhoneNumber(trimmed)) return 'INVALID';
  const parsed = parsePhoneNumberFromString(trimmed);
  if (!parsed?.country) return 'NO_COUNTRY_CODE';
  return null;
}

export interface ClassifiedPhone {
  tier: BillingTier;
  e164: E164Number;
  country: string;
}

/**
 * Classifies a phone number. Returns null when the input is not safely
 * classifiable. Callers MUST treat null as "block submit" — never as a
 * default tier.
 */
export function classifyTier(
  raw: string | undefined | null,
): ClassifiedPhone | null {
  if (!raw || !raw.startsWith('+')) return null;
  const num = parsePhoneNumberFromString(raw);
  if (!num || !num.isValid() || !num.country) return null;
  return {
    tier: num.country === 'IN' ? 'domestic' : 'international',
    e164: num.number as E164Number,
    country: num.country,
  };
}
