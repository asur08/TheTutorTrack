import React from "react";

export default function PrivacyPolicy() {
  return (
    <div className="max-w-4xl mx-auto px-4 py-12 md:py-16 text-zinc-800 dark:text-zinc-200">
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight mb-2 text-zinc-900 dark:text-white">
            Privacy Policy
          </h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Last updated: May 4, 2026
          </p>
        </div>

        <div className="border-t border-zinc-200 dark:border-zinc-800 pt-6 space-y-6">
          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              1. Introduction
            </h2>
            <p className="leading-relaxed mb-2">
              Welcome to TutorTrack AI. We are committed to protecting your privacy and the privacy of your students. This Privacy Policy governs our data practices and outlines how we collect, use, and protect the information gathered through our platform at <strong className="text-zinc-900 dark:text-white">thetutortrack.com</strong>.
            </p>
            <p className="leading-relaxed">
              TheTutorTrack is owned, operated, and maintained by <strong>Common Man Ventures</strong>, headquartered in Kochi, Kerala, India. All customer data collected through this application is managed by Common Man Ventures as the data controller. For more information, please refer to the parent company <a href="https://commonmanventures.com/privacy-policy.html" target="_blank" rel="noopener noreferrer" class="text-indigo-600 dark:text-indigo-400 hover:underline font-bold">Common Man Ventures Privacy Policy</a>.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              2. Information We Collect
            </h2>
            <div className="space-y-3 leading-relaxed">
              <p>
                To provide our intelligent tutoring services, we collect both personal and educational data, including but not limited to:
              </p>
              <ul className="list-disc pl-6 space-y-1">
                <li><strong>Account Information:</strong> Name, email address, password, and profile metadata.</li>
                <li><strong>Student Records:</strong> Comprehensive logs of student attendance, enrollment, and exam grades.</li>
                <li><strong>AI Session Data:</strong> Inputs, interactions, and analytics related to student performance insights.</li>
              </ul>
            </div>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              3. Use of Google Gemini AI
            </h2>
            <p className="leading-relaxed">
              We utilize the <strong>Google Gemini AI</strong> API to process, analyze, and generate actionable learning insights and educational reports. Student attendance, grades, and profile metadata are processed securely via Google Gemini. No data submitted to the AI endpoint is used to train third-party machine learning models.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              4. Dormant Mode & Data Retention
            </h2>
            <p className="leading-relaxed">
              To conserve system resources and manage server capacity, TutorTrack AI institutes a <strong className="text-zinc-900 dark:text-white">Dormant Mode Policy</strong>. If an account has remained inactive or unpaid for a minimum of <strong>15 days</strong>, the account transitions into Dormant Mode. During this period, direct data access may be temporarily limited. Users can reactivate the account and reinstate standard features by purchasing the <strong>₹150 Extension Pack</strong>.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              5. Data Security & Storage
            </h2>
            <p className="leading-relaxed">
              We employ industry-standard encryption, database access controls, and secure communication channels to ensure all student educational and personal data is preserved and shielded from unauthorized access.
            </p>
          </section>

          <section>
            <h2 className="text-xl font-bold mb-3 text-zinc-900 dark:text-white">
              6. Jurisdiction
            </h2>
            <p className="leading-relaxed">
              This Privacy Policy and all matters relating to your data are governed by the laws of India. Any legal disputes or claims shall be resolved within the exclusive jurisdiction of the courts of <strong>Kochi, Kerala</strong>.
            </p>
          </section>

          <section className="text-center pt-6">
            <p className="text-xl font-semibold text-zinc-900 dark:text-white italic tracking-wide">
              Made with love, from God&apos;s own country.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
