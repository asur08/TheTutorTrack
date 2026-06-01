import { describe, it, expect } from 'vitest';
import {
  classifyTier,
  getPhoneErrorMessage,
  validatePhone,
} from './validation';

describe('validatePhone', () => {
  it('rejects empty / null / whitespace', () => {
    expect(validatePhone(undefined)).toBe('EMPTY');
    expect(validatePhone(null)).toBe('EMPTY');
    expect(validatePhone('')).toBe('EMPTY');
    expect(validatePhone('   ')).toBe('EMPTY');
  });

  it('rejects numbers with no leading "+"', () => {
    expect(validatePhone('919876543210')).toBe('NO_COUNTRY_CODE');
    expect(validatePhone('9876543210')).toBe('NO_COUNTRY_CODE');
    expect(validatePhone('00919876543210')).toBe('NO_COUNTRY_CODE');
  });

  it('rejects numbers that do not parse to a valid country', () => {
    expect(validatePhone('+1')).toBe('INVALID');
    expect(validatePhone('+abcd')).toBe('INVALID');
    expect(validatePhone('+999999999999999999')).toBe('INVALID');
  });

  it('accepts valid Indian numbers (with and without spaces)', () => {
    expect(validatePhone('+919876543210')).toBeNull();
    expect(validatePhone('+91 98765 43210')).toBeNull();
  });

  it('accepts valid foreign numbers across regions', () => {
    expect(validatePhone('+971501234567')).toBeNull(); // UAE
    expect(validatePhone('+14155552671')).toBeNull(); // US
    expect(validatePhone('+442071234567')).toBeNull(); // GB
    expect(validatePhone('+6591234567')).toBeNull(); // SG
  });
});

describe('classifyTier', () => {
  it('returns null for unparseable / unsafe input', () => {
    expect(classifyTier('')).toBeNull();
    expect(classifyTier(undefined)).toBeNull();
    expect(classifyTier(null)).toBeNull();
    expect(classifyTier('919876543210')).toBeNull(); // no leading +
    expect(classifyTier('+1')).toBeNull(); // invalid
    expect(classifyTier('+abc')).toBeNull();
  });

  it('marks +91 as domestic', () => {
    const r = classifyTier('+919876543210');
    expect(r).not.toBeNull();
    expect(r!.tier).toBe('domestic');
    expect(r!.country).toBe('IN');
    expect(r!.e164).toBe('+919876543210');
  });

  it('marks any other country as international', () => {
    expect(classifyTier('+971501234567')!.tier).toBe('international');
    expect(classifyTier('+14155552671')!.tier).toBe('international');
    expect(classifyTier('+442071234567')!.tier).toBe('international');
    expect(classifyTier('+6591234567')!.tier).toBe('international');
  });

  it('normalises spacing/formatting to E.164', () => {
    const r = classifyTier('+91 98765 43210');
    expect(r!.e164).toBe('+919876543210');
  });

  // Regression guard: a naive `startsWith('+91')` would misclassify
  // inputs that share a "9" prefix (e.g. PT +351 reversed). We rely on
  // libphonenumber's country resolution, not string prefix.
  it('does not misclassify via naive prefix matching', () => {
    expect(classifyTier('+919876543210')!.country).toBe('IN');
    expect(classifyTier('+918888888888')!.country).toBe('IN');
    // a +44 number must NOT be flagged as IN even if "9" appears later
    expect(classifyTier('+442079999999')!.country).toBe('GB');
  });
});

describe('getPhoneErrorMessage', () => {
  it('produces user-facing copy for each error code', () => {
    expect(getPhoneErrorMessage('EMPTY')).toMatch(/required/i);
    expect(getPhoneErrorMessage('NO_COUNTRY_CODE')).toMatch(/country code/i);
    expect(getPhoneErrorMessage('INVALID')).toMatch(/country code/i);
  });
});
