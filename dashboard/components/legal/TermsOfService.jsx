import React from 'react';

export default function TermsOfService() {
  return (
    <div className="max-w-4xl mx-auto px-6 py-12 md:py-16 text-zinc-200">
      <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight mb-2 text-white">
        Terms of Service
      </h1>
      <p className="text-sm text-zinc-400 mb-8">
        Last updated: May 4, 2026
      </p>

      <div className="border-t border-zinc-800 pt-6 space-y-8 leading-relaxed">
        <section>
          <h2 className="text-xl font-bold mb-3 text-white">1. Agreement to Terms</h2>
          <p>
            By accessing or using <strong>thetutortrack.com</strong>, you agree to be bound by these Terms of Service. Our platform is designed to assist independent tutors in managing their academic operations.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">2. Dormant Mode & Extension Policy</h2>
          <p className="bg-white/5 border border-white/10 p-4 rounded-xl">
            <strong className="text-teal-400">Important:</strong> To maintain system integrity and resource availability, accounts must remain active.
            <br /><br />
            An account will automatically enter <strong>Dormant Mode</strong> if it remains inactive or has an overdue balance for a minimum period of <strong>15 days</strong>. While in Dormant Mode, access to dashboards and AI insights will be restricted.
            <br /><br />
            To reactivate a dormant account, a <strong>₹150 Extension Pack</strong> must be purchased. This fee covers the administrative overhead of restoring archived data and extending system access.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">3. User Responsibilities</h2>
          <p>
            Users are responsible for the accuracy of the data they input (attendance, grades, etc.) and for maintaining the confidentiality of their account credentials.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">4. AI-Generated Content</h2>
          <p>
            TutorTrack uses Google Gemini AI to assist in syllabus tracking and parent communication. While we strive for accuracy, users should review AI-generated drafts before final submission or distribution.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">5. Governing Law</h2>
          <p>
            These terms are governed by the laws of India. Any disputes shall be subject to the exclusive jurisdiction of the courts in Kochi, Kerala.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">6. Contact Information</h2>
          <p>
            For support or legal inquiries, please email:
            <br />
            <a href="mailto:support@thetutortrack.com" className="text-teal-400 hover:underline">
              support@thetutortrack.com
            </a>
          </p>
        </section>
      </div>
    </div>
  );
}
