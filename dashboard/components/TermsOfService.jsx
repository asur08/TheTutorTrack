import React from "react";

export default function TermsOfService() {
  return (
    <div className="max-w-4xl mx-auto px-4 py-12 md:py-16 text-zinc-800 dark:text-zinc-200">
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight mb-2 text-zinc-900 dark:text-white">
            Terms of Service
          </h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Last updated: May 5, 2026
          </p>
        </div>

        <div className="border-t border-zinc-200 dark:border-zinc-800 pt-6 space-y-6">
          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              1. Agreement to Terms
            </h2>
            <p className="leading-relaxed mb-2">
              By accessing or using <strong className="text-zinc-900 dark:text-white">thetutortrack.com</strong> and its intelligent management platform, you agree to comply with and be bound by these Terms of Service. If you do not agree to these terms, please discontinue using the service immediately.
            </p>
            <p className="leading-relaxed">
              TheTutorTrack is owned, operated, and maintained by <strong>Common Man Ventures</strong>, headquartered in Kochi, Kerala, India. All customer data collected through this application is managed by Common Man Ventures as the data controller. For privacy policy information, please refer to the parent company <a href="https://commonmanventures.com/privacy-policy.html" target="_blank" rel="noopener noreferrer" class="text-indigo-600 dark:text-indigo-400 hover:underline font-bold">Common Man Ventures Privacy Policy</a>.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              2. Student Data Collection & Access
            </h2>
            <p className="leading-relaxed">
              Users (teachers, students, parents) acknowledge and accept that TutorTrack AI maintains precise logs of student enrollment, daily attendance, and exam grades. These metrics are stored and utilized exclusively to empower learning improvements and platform utility.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              3. AI Insights Powered by Google Gemini
            </h2>
            <p className="leading-relaxed">
              The TutorTrack AI platform relies on the <strong>Google Gemini AI</strong> system to automate syllabus analysis, draft emails, and compute personalized student metrics. All user profiles and performance data sent to this service are protected under modern security standards.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              4. Dormant Mode & Extension Fee
            </h2>
            <p className="leading-relaxed">
              Users are required to utilize the system actively to prevent account dormant status. An account will enter <strong>Dormant Mode</strong> if it has been inactive or unpaid for a minimum of <strong>15 days</strong>. To restore account functionality and lift Dormant Mode status, the user must purchase the <strong>₹150 Extension Pack</strong>.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              5. Governing Law and Jurisdiction
            </h2>
            <p className="leading-relaxed">
              These Terms of Service shall be governed by the laws of India. Any claim, legal proceeding, or dispute arising out of or in connection with our services will be subject to the exclusive jurisdiction of the courts located in <strong>Kochi, Kerala</strong>.
            </p>
          </section>


        </div>
      </div>
    </div>
  );
}
