import React from 'react';

export default function PrivacyPolicy() {
  return (
    <div className="max-w-4xl mx-auto px-6 py-12 md:py-16 text-zinc-200">
      <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight mb-2 text-white">
        Privacy Policy
      </h1>
      <p className="text-sm text-zinc-400 mb-8">
        Last updated: May 4, 2026
      </p>

      <div className="border-t border-zinc-800 pt-6 space-y-8 leading-relaxed">
        <section>
          <h2 className="text-xl font-bold mb-3 text-white">1. Introduction</h2>
          <p className="mb-2">
            Welcome to <strong>TutorTrack</strong>. We are committed to protecting your personal information and your right to privacy. This Privacy Policy explains how we collect, use, and safeguard your data when you use our platform.
          </p>
          <p>
            TheTutorTrack is owned, operated, and maintained by <strong>Common Man Ventures</strong>, headquartered in Kochi, Kerala, India. All customer data collected through this application is managed by Common Man Ventures as the data controller. For more information, please refer to the parent company <a href="https://commonmanventures.com/privacy-policy.html" target="_blank" rel="noopener noreferrer" class="text-indigo-400 hover:underline font-bold">Common Man Ventures Privacy Policy</a>.
          </p>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">2. Information We Collect</h2>
          <p>
            We collect personal information that you provide to us, including:
          </p>
          <ul className="list-disc ml-6 mt-2 space-y-2">
            <li><strong>Account Data:</strong> Name, email address, and password hashes.</li>
            <li><strong>Academic Data:</strong> Attendance records, exam scores, and syllabus progress.</li>
            <li><strong>Communication Data:</strong> Messages sent via our support ticket system.</li>
          </ul>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">3. How We Use Your Information</h2>
          <p>
            Your data is used to:
          </p>
          <ul className="list-disc ml-6 mt-2 space-y-2">
            <li>Provide real-time progress tracking and AI insights.</li>
            <li>Facilitate communication between tutors, students, and parents.</li>
            <li>Process payments and manage subscriptions.</li>
            <li>Improve platform performance and security.</li>
          </ul>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">4. Data Sharing</h2>
          <p>
            We do not sell your personal data. We share information only with:
          </p>
          <ul className="list-disc ml-6 mt-2 space-y-2">
            <li><strong>Service Providers:</strong> Such as Google Gemini for AI analysis and Supabase for database management.</li>
            <li><strong>Educational Stakeholders:</strong> Tutors have access to their students' progress; parents have access to their children's data.</li>
          </ul>
        </section>

        <section>
          <h2 className="text-xl font-bold mb-3 text-white">5. Contact Us</h2>
          <p>
            If you have any questions about this Privacy Policy, please contact us at:
            <br />
            <a href="mailto:support@thetutortrack.com" className="text-indigo-400 hover:underline">
              support@thetutortrack.com
            </a>
          </p>
        </section>
      </div>
    </div>
  );
}
