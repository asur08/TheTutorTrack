import { describe, it, expect } from 'vitest';
import { parseWhatsAppList } from './whatsappParser';

describe('whatsappParser Global Upgrade', () => {
  it('should parse international numbers with + prefix', () => {
    const text = `
      John International
      +1 415 555 2671
      ~Jane UAE
      +971 50 123 4567
    `;
    const result = parseWhatsAppList(text);
    expect(result).toHaveLength(2);
    expect(result[0]).toEqual(expect.objectContaining({ name: 'John International', phone: '+14155552671', countryCode: 'US' }));
    expect(result[1]).toEqual(expect.objectContaining({ name: 'Jane UAE', phone: '+971501234567', countryCode: 'AE' }));
  });

  it('should handle 10-digit local numbers and flag them', () => {
    const text = `
      Local Student
      9876543210
    `;
    const result = parseWhatsAppList(text);
    expect(result).toHaveLength(1);
    expect(result[0]).toEqual(expect.objectContaining({ 
      name: 'Local Student', 
      phone: '+919876543210', 
      countryCode: 'IN',
      isLocalAssumption: true 
    }));
  });

  it('should strip parentheses and hyphens from international numbers', () => {
    const text = `
      US Format
      +1 (415) 555-0123
    `;
    const result = parseWhatsAppList(text);
    expect(result).toHaveLength(1);
    expect(result[0].phone).toBe('+14155550123');
  });

  it('should handle multiple numbers in one line', () => {
    const text = `Contact: +91 9876543210 and +1 415 555 2671`;
    const result = parseWhatsAppList(text);
    expect(result).toHaveLength(2);
    expect(result[0].phone).toBe('+919876543210');
    expect(result[1].phone).toBe('+14155552671');
  });
});
