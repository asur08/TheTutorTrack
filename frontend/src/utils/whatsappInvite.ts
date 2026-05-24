/**
 * Formats and generates the WhatsApp deep-link invite URL for parent portal access.
 * 
 * @param teacherName The name of the class instructor.
 * @param childName The name of the student.
 * @param accessToken The unique cryptographic parent access token.
 * @param parentPhone The parent's phone number.
 * @returns The fully constructed wa.me deep-link URL.
 */
export function generateWhatsAppInviteUrl(
  teacherName: string,
  childName: string,
  accessToken: string,
  parentPhone: string
): string {
  const cleanPhone = parentPhone.replace(/\D/g, ''); // strip non-numeric
  
  const message = 
`📊 *Quick Update from ${teacherName}’s Classes*

Dear Parent,

We have partnered with *TutorTrack AI* to eliminate manual paperwork and give you instant, live insights into *${childName}*'s academic journey.

Tap the unique, secure link below to see your child's attendance and our newly updated visual learning roadmap:

🔗 https://thetutortrack.com/portal/p/${accessToken}

*(Note: This is a secure link generated exclusively for your family. No sign-up required.)*`;

  return `https://wa.me/${cleanPhone}?text=${encodeURIComponent(message)}`;
}
