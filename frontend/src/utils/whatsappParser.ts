import { parsePhoneNumberFromString } from 'libphonenumber-js';

export interface ParsedStudent {
  name: string;
  phone: string;
  countryCode?: string;
  isLocalAssumption?: boolean;
}

/**
 * Parses raw text from a WhatsApp Group Info page to extract names and international phone numbers.
 * 
 * @param rawText The raw text pasted from WhatsApp.
 * @returns An array of parsed students.
 */
export function parseWhatsAppList(rawText: string): ParsedStudent[] {
  const lines = rawText.split(/\r?\n/).map(line => line.trim()).filter(line => line.length > 0);
  const students: ParsedStudent[] = [];
  
  // Noise words to filter out from names
  const NOISE_WORDS = [
    'admin', 'group creator', 'status', 'you', 'group admin', 
    'hey there! i am using whatsapp', 'available', 'busy'
  ];

  const isNoise = (text: string) => {
    const lower = text.toLowerCase();
    return NOISE_WORDS.some(noise => lower.includes(noise));
  };

  /**
   * GLOBAL OATH UPGRADE: 
   * 1. Detect numbers starting with + and country code
   * 2. Detect 10-digit numbers without prefix (assume +91)
   */
  const INT_PHONE_REGEX = /\+\d[0-9\s\-()]{7,18}\b/g;
  const LOCAL_PHONE_REGEX = /(?<!\d)[6-9]\d{9}(?!\d)/g; // Specifically for 10-digit Indian numbers

  // We'll process line by line but search for matches
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    
    // Find all potential numbers in the line
    const intMatches = line.match(INT_PHONE_REGEX) || [];
    const localMatches = line.match(LOCAL_PHONE_REGEX) || [];
    
    const allMatches = [
      ...intMatches.map(m => ({ raw: m, type: 'international' as const })),
      ...localMatches.map(m => ({ raw: m, type: 'local' as const }))
    ];

    for (const match of allMatches) {
      let rawPhone = match.raw.replace(/[\s-()]/g, ''); // Strip common separators
      let isLocalAssumption = false;
      let countryCode: string | undefined;

      if (match.type === 'local') {
        rawPhone = '+91' + rawPhone;
        isLocalAssumption = true;
        countryCode = 'IN';
      }

      // Format the phone number properly using libphonenumber-js
      const parsed = parsePhoneNumberFromString(rawPhone);
      const formattedPhone = parsed ? parsed.format('E.164') : rawPhone;
      
      if (parsed) {
        countryCode = parsed.country;
      }

      let name = 'Unknown Student';

      // Look for name: 
      // 1. Previous line (if it's not a phone number itself and not noise)
      const prevLine = lines[i - 1];
      if (prevLine && !prevLine.match(INT_PHONE_REGEX) && !prevLine.match(LOCAL_PHONE_REGEX) && !isNoise(prevLine) && prevLine.length < 50) {
        name = prevLine;
      }
      // 2. Next line starting with ~ (WhatsApp Display Name)
      else {
        const nextLine = lines[i + 1];
        if (nextLine && nextLine.startsWith('~')) {
          const potentialName = nextLine.substring(1).trim();
          if (potentialName && !isNoise(potentialName)) {
            name = potentialName;
          }
        }
      }

      if (isNoise(name)) {
        name = 'Unknown Student';
      }

      // GLOBAL OATH: Clean up ~ prefix if it leaked through
      if (name.startsWith('~')) {
        name = name.substring(1).trim();
      }

      students.push({ 
        name, 
        phone: formattedPhone, 
        countryCode,
        isLocalAssumption
      });
    }
  }

  // Deduplicate by phone number - keep the FIRST occurrence
  const seenPhones = new Set<string>();
  const uniqueStudents = students.filter(student => {
    if (seenPhones.has(student.phone)) {
      return false;
    }
    seenPhones.add(student.phone);
    return true;
  });

  return uniqueStudents;
}
