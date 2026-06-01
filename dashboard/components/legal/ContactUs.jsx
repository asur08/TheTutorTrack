import React from 'react';

export default function ContactUs() {
  return (
    <div className="max-w-4xl mx-auto px-6 py-12 md:py-16 text-zinc-200">
      <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight mb-2 text-white text-center">
        Contact Us
      </h1>
      <p className="text-base text-zinc-400 mb-12 text-center">
        Have questions? We're here to help you transform your tutoring experience.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-12">
        <div className="space-y-6">
          <div className="bg-white/5 border border-white/10 p-6 rounded-2xl">
            <h3 className="text-lg font-bold text-white mb-2">Direct Support</h3>
            <p className="text-sm text-zinc-400 mb-4">
              Our team typically responds within 24 hours.
            </p>
            <a href="mailto:support@thetutortrack.com" className="text-indigo-400 font-bold hover:underline text-lg">
              support@thetutortrack.com
            </a>
          </div>

          <div className="bg-white/5 border border-white/10 p-6 rounded-2xl">
            <h3 className="text-lg font-bold text-white mb-2">Kochi HQ</h3>
            <p className="text-sm text-zinc-400">
              Built locally in Kochi, Kerala. Bridging the gap between tuition and technology for a better academic future.
            </p>
          </div>
        </div>

        <div className="bg-white/5 border border-white/10 p-8 rounded-2xl">
          <h3 className="text-xl font-bold text-white mb-6">Send us a message</h3>
          <form className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-1">Name</label>
              <input type="text" className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-600 outline-none" placeholder="Your name" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-1">Email</label>
              <input type="email" className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-600 outline-none" placeholder="Your email" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-zinc-400 uppercase tracking-wider mb-1">Message</label>
              <textarea rows="4" className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-600 outline-none" placeholder="How can we help?"></textarea>
            </div>
            <button type="submit" className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-3 rounded-xl transition-all">
              Send Message
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
