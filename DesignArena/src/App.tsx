import React from 'react';
import { motion } from 'framer-motion';
import { 
  BookOpen, 
  Users, 
  GraduationCap, 
  BarChart3, 
  BrainCircuit, 
  CheckCircle2,
  ArrowRight,
  Mail,
} from 'lucide-react';

const Branding = () => (
  <div className="relative w-full px-8 sm:px-16 pt-16 pb-12 flex justify-end z-10">
    <a href="/" className="transition-all duration-300 hover:opacity-80">
      <span className="text-3xl font-extrabold tracking-tight text-indigo-600">
        TutorTrack<span className="text-slate-900">AI</span>
      </span>
    </a>
  </div>
);

const Navbar = () => (
  <header className="fixed top-0 left-0 right-0 z-50 px-8 sm:px-16 py-8 flex justify-between items-center pointer-events-none">
    {/* Placeholder Section to balance the navbar */}
    <div className="flex-shrink-0 w-[200px]"></div>

    {/* Navigation Pill - Center, shrunk to just the links */}
    <nav className="hidden lg:flex items-center bg-white/95 backdrop-blur-md border border-slate-200/60 shadow-[0_15px_35px_-12px_rgba(0,0,0,0.1)] rounded-full p-1.5 pointer-events-auto">
      <div className="flex items-center gap-1 bg-slate-50/80 px-2 rounded-full border border-slate-100/50">
        {[
          { label: 'Features', href: '#features' },
          { label: 'Who it\'s for', href: '#roles' },
          { label: 'Pricing', href: '#pricing' },
          { label: 'Testimonials', href: '#testimonials' },
          { label: 'Contact', href: '#contact' }
        ].map((link) => (
          <a 
            key={link.label}
            href={link.href} 
            className="text-[14px] font-bold text-slate-600 hover:text-indigo-600 hover:bg-white px-5 py-2.5 rounded-full transition-all tracking-tight"
          >
            {link.label}
          </a>
        ))}
      </div>
    </nav>

    {/* Sign In Button - Top Right, Violet Box */}
    <div className="flex-shrink-0 pointer-events-auto">
      <button className="bg-gradient-to-r from-indigo-600 to-violet-600 text-white px-10 py-4 rounded-2xl text-[16px] font-extrabold hover:from-indigo-700 hover:to-violet-700 shadow-xl shadow-indigo-200 transition-all active:scale-95">
        Sign in
      </button>
    </div>
  </header>
);

const Hero = () => (
  <section className="pt-64 pb-20 overflow-hidden">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="grid lg:grid-cols-2 gap-12 items-center">
        <motion.div 
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-50 border border-indigo-100 text-indigo-700 text-xs font-bold uppercase tracking-wider mb-6">
            <BrainCircuit className="w-4 h-4" />
            AI-Powered Tutoring Platform
          </div>
          <h1 className="text-5xl lg:text-6xl font-extrabold text-slate-900 leading-tight mb-6">
            Real-Time Progress Tracking for <span className="bg-clip-text text-transparent bg-gradient-to-r from-indigo-600 to-violet-600">Kochi’s Best Tutors</span>
          </h1>
          <p className="text-lg text-slate-600 mb-8 max-w-xl leading-relaxed">
            Empowering students through AI-driven Quest Maps. Bridge the gap between tuition and technology with the most advanced management platform.
          </p>
          <div className="flex flex-col sm:flex-row gap-4">
            <button className="bg-gradient-to-r from-indigo-600 to-violet-600 text-white px-8 py-4 rounded-xl font-semibold hover:from-indigo-700 hover:to-violet-700 transition-all shadow-xl shadow-indigo-200 flex items-center justify-center gap-2">
              Start Your Journey <ArrowRight className="w-5 h-5" />
            </button>
            <button className="bg-white text-slate-700 border border-slate-200 px-8 py-4 rounded-xl font-semibold hover:bg-slate-50 transition-all flex items-center justify-center gap-2">
              View Demo
            </button>
          </div>
        </motion.div>
        <motion.div 
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.8, delay: 0.2 }}
          className="relative"
        >
          <div className="relative z-10 rounded-2xl overflow-hidden shadow-2xl border border-slate-200">
            <img src="/images/hero-education.jpg" alt="Education in Kochi" className="w-full h-auto" />
          </div>
          <div className="absolute -top-6 -right-6 bg-white p-4 rounded-xl shadow-lg border border-slate-100 z-20 animate-bounce-slow">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-green-100 rounded-full flex items-center justify-center">
                <CheckCircle2 className="text-green-600 w-6 h-6" />
              </div>
              <div>
                <p className="text-xs text-slate-500 font-medium">Daily Attendance</p>
                <p className="text-sm font-bold text-slate-900">98% Logged</p>
              </div>
            </div>
          </div>
          <div className="absolute -bottom-6 -left-6 bg-white p-4 rounded-xl shadow-lg border border-slate-100 z-20">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-indigo-100 rounded-full flex items-center justify-center">
                <BarChart3 className="text-indigo-600 w-6 h-6" />
              </div>
              <div>
                <p className="text-xs text-slate-500 font-medium">AI Insight</p>
                <p className="text-sm font-bold text-slate-900">Math Skills +15%</p>
              </div>
            </div>
          </div>
          {/* Decorative blobs */}
          <div className="absolute -z-10 top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[120%] h-[120%] bg-indigo-50 rounded-full blur-3xl opacity-50" />
        </motion.div>
      </div>
    </div>
  </section>
);

interface RoleCardProps {
  icon: React.ElementType;
  title: string;
  description: string;
  buttonText: string;
  colorClass: string;
}

const RoleCard = ({ icon: Icon, title, description, buttonText, colorClass }: RoleCardProps) => (
  <motion.div 
    whileHover={{ y: -5 }}
    className="bg-white p-8 rounded-2xl border border-slate-100 shadow-sm hover:shadow-xl transition-all group"
  >
    <div className={`w-14 h-14 rounded-xl ${colorClass} flex items-center justify-center mb-6 group-hover:scale-110 transition-transform`}>
      <Icon className="w-7 h-7" />
    </div>
    <h3 className="text-2xl font-bold text-slate-900 mb-4">{title}</h3>
    <p className="text-slate-600 mb-8 leading-relaxed">
      {description}
    </p>
    <button className="flex items-center gap-2 font-semibold text-violet-600 hover:gap-3 transition-all">
      {buttonText} <ArrowRight className="w-5 h-5" />
    </button>
  </motion.div>
);

const Roles = () => (
  <section id="roles" className="py-24 bg-slate-50">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="text-center max-w-3xl mx-auto mb-16">
        <h2 className="text-3xl font-bold text-slate-900 mb-4">Tailored for the Whole Ecosystem</h2>
        <p className="text-slate-600">Whether you're teaching, learning, or supporting, TutorTrack provides the tools you need to succeed.</p>
      </div>
      <div className="grid md:grid-cols-3 gap-8">
        <RoleCard 
          icon={GraduationCap}
          title="I'm a Tutor"
          description="Manage classes, track attendance, grade exams, and get AI-drafted parent updates automatically."
          buttonText="Start teaching"
          colorClass="bg-blue-100 text-blue-600"
        />
        <RoleCard 
          icon={Users}
          title="I'm a Parent"
          description="Monitor your child's progress, fee payments, and receive real-time performance updates on your phone."
          buttonText="View progress"
          colorClass="bg-purple-100 text-purple-600"
        />
        <RoleCard 
          icon={BookOpen}
          title="I'm a Student"
          description="Create your account to track progress, take quizzes, and earn rewards on your personalized learning quest."
          buttonText="Create account"
          colorClass="bg-orange-100 text-orange-600"
        />
      </div>
    </div>
  </section>
);

const QuestMapSection = () => (
  <section className="py-24 overflow-hidden bg-white">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="grid lg:grid-cols-2 gap-16 items-center">
        <div className="order-2 lg:order-1 relative">
          <div className="absolute inset-0 bg-indigo-50 rounded-3xl -rotate-3 scale-105"></div>
          <img 
            src="/images/quest-map-minimal.png" 
            alt="AI Quest Map" 
            className="relative rounded-3xl shadow-xl border border-slate-100 w-full z-10"
          />
        </div>
        <div className="order-1 lg:order-2">
          <div className="w-12 h-1 bg-violet-600 mb-6"></div>
          <h2 className="text-4xl font-bold text-slate-900 mb-6 tracking-tight">Gamify Learning with <span className="bg-clip-text text-transparent bg-gradient-to-r from-indigo-600 to-violet-600">Quest Maps</span></h2>
          <p className="text-lg text-slate-600 mb-8 leading-relaxed">
            Our proprietary AI creates dynamic learning paths for every student. It's not just a syllabus; it's a journey where every milestone achieved unlocks new potential.
          </p>
          <ul className="space-y-4">
            {[
              "Personalized learning trajectories",
              "Real-time difficulty adjustment",
              "Visual milestone tracking",
              "Reward-based motivation system"
            ].map((item, i) => (
              <li key={i} className="flex items-center gap-3 text-slate-700 font-medium">
                <div className="w-6 h-6 rounded-full bg-green-100 flex items-center justify-center flex-shrink-0">
                  <CheckCircle2 className="w-4 h-4 text-green-600" />
                </div>
                {item}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  </section>
);

const PricingSection = () => (
  <section id="pricing" className="py-24 bg-white">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="text-center max-w-3xl mx-auto mb-16">
        <h2 className="text-3xl font-bold text-slate-900 mb-4">Simple, Transparent Pricing</h2>
        <p className="text-slate-600">Everything you need to manage your tutoring business at a price that makes sense.</p>
      </div>
      <div className="max-w-md mx-auto">
        <div className="bg-white rounded-3xl border-2 border-violet-600 p-8 shadow-xl relative overflow-hidden">
          <div className="absolute top-0 right-0 bg-violet-600 text-white px-4 py-1 rounded-bl-xl text-xs font-bold uppercase">
            Most Popular
          </div>
          <h3 className="text-2xl font-bold text-slate-900 mb-2">Pro Plan</h3>
          <div className="flex items-baseline gap-1 mb-6">
            <span className="text-4xl font-extrabold text-slate-900">Rs. 50</span>
            <span className="text-slate-500 font-medium">/student/month</span>
          </div>
          <ul className="space-y-4 mb-8">
            {[
              "Unlimited Classes & Batches",
              "AI-Driven Quest Maps",
              "Automated Parent Updates",
              "Attendance & Exam Tracking",
              "Student Performance Analytics",
              "Real-time Progress Dashboard"
            ].map((feature, i) => (
              <li key={i} className="flex items-center gap-3 text-slate-700">
                <CheckCircle2 className="w-5 h-5 text-indigo-600 flex-shrink-0" />
                <span>{feature}</span>
              </li>
            ))}
          </ul>
          <button className="w-full bg-indigo-600 text-white py-4 rounded-xl font-bold hover:bg-indigo-700 transition-all shadow-lg shadow-indigo-200">
            Start Your 90-Day Trial
          </button>
        </div>
      </div>
    </div>
  </section>
);

const TestimonialsSection = () => (
  <section id="testimonials" className="py-24 bg-slate-50">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="text-center max-w-3xl mx-auto mb-16">
        <h2 className="text-3xl font-bold text-slate-900 mb-4">Trusted by Educators</h2>
        <p className="text-slate-600">Hear from the tutors and parents who are already transforming their educational experience.</p>
      </div>
      <div className="grid md:grid-cols-3 gap-8">
        {[
          {
            quote: "The Quest Maps have completely changed how my students engage with difficult topics. They actually look forward to 'leveling up'.",
            author: "Priya Nair",
            role: "Senior Math Tutor, Kochi"
          },
          {
            quote: "As a parent, being able to see real-time updates on my son's progress has given me so much peace of mind. Highly recommended.",
            author: "Rajesh Kumar",
            role: "Parent"
          },
          {
            quote: "Managing 5 different batches used to be a nightmare. TutorTrack's automated attendance and grading saved me hours every week.",
            author: "Anjali Menon",
            role: "Science Educator"
          }
        ].map((t, i) => (
          <motion.div 
            key={i}
            whileHover={{ y: -5 }}
            className="bg-white p-8 rounded-2xl border border-slate-100 shadow-sm"
          >
            <div className="flex gap-1 mb-4">
              {[1,2,3,4,5].map(star => (
                <svg key={star} className="w-5 h-5 text-yellow-400 fill-current" viewBox="0 0 20 20">
                  <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                </svg>
              ))}
            </div>
            <p className="text-slate-700 italic mb-6">"{t.quote}"</p>
            <div>
              <p className="font-bold text-slate-900">{t.author}</p>
              <p className="text-sm text-slate-500">{t.role}</p>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  </section>
);

const Contact = () => (
  <section id="contact" className="py-24 bg-white">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="bg-indigo-900 rounded-[3rem] p-8 md:p-16 text-white overflow-hidden relative">
        <div className="relative z-10 grid lg:grid-cols-2 gap-12">
          <div>
            <h2 className="text-4xl font-bold mb-6">Get in Touch with the Founders</h2>
            <p className="text-indigo-200 mb-8 text-lg">
              Founded in Kochi to bridge the gap between tuition and technology. Have questions about Quest Maps or AI Insights? We're here to help.
            </p>
            <div className="space-y-6">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 bg-indigo-800 rounded-xl flex items-center justify-center">
                  <Mail className="w-6 h-6 text-indigo-300" />
                </div>
                <div>
                  <p className="text-sm text-indigo-300 font-medium">Direct Contact</p>
                  <p className="font-bold">support@thetutortrack.com</p>
                </div>
              </div>
            </div>
          </div>
          <div className="bg-white rounded-2xl p-8 text-slate-900">
            <h3 className="text-xl font-bold mb-6">Send us a message</h3>
            <form className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <label className="text-sm font-semibold text-slate-700">Name</label>
                  <input type="text" className="w-full px-4 py-3 rounded-lg border border-slate-200 focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none transition-all" placeholder="John Doe" />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-semibold text-slate-700">Email</label>
                  <input type="email" className="w-full px-4 py-3 rounded-lg border border-slate-200 focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none transition-all" placeholder="john@example.com" />
                </div>
              </div>
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-700">I am a</label>
                <select className="w-full px-4 py-3 rounded-lg border border-slate-200 focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none transition-all">
                  <option>Teacher</option>
                  <option>Parent</option>
                  <option>Student</option>
                </select>
              </div>
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-700">Message</label>
                <textarea className="w-full px-4 py-3 rounded-lg border border-slate-200 focus:ring-2 focus:ring-indigo-500 focus:border-transparent outline-none transition-all h-32" placeholder="How can we help you?"></textarea>
              </div>
              <button className="w-full bg-indigo-600 text-white py-4 rounded-xl font-bold hover:bg-indigo-700 transition-all shadow-lg shadow-indigo-200">
                Send Message
              </button>
            </form>
          </div>
        </div>
        {/* Abstract background elements */}
        <div className="absolute top-0 right-0 w-64 h-64 bg-indigo-500/20 rounded-full blur-3xl -mr-32 -mt-32" />
        <div className="absolute bottom-0 left-0 w-64 h-64 bg-indigo-500/20 rounded-full blur-3xl -ml-32 -mb-32" />
      </div>
    </div>
  </section>
);

const Footer = () => (
  <footer className="bg-slate-50 border-t border-slate-200 pt-20 pb-10">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-12 mb-16">
        <div className="col-span-2 lg:col-span-2">
          <div className="flex items-center mb-6">
            <span className="text-2xl font-extrabold tracking-tight text-indigo-600">
              TutorTrack<span className="text-slate-900">AI</span>
            </span>
          </div>
          <p className="text-slate-600 mb-8 max-w-sm">
            The most advanced AI-powered platform for tutors, parents, and students in Kochi. Redefining the future of education.
          </p>
        </div>
        <div>
          <h4 className="font-bold text-slate-900 mb-6">Platform</h4>
          <ul className="space-y-4 text-slate-600">
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Tutor Portal</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Parent Portal</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Student Corner</a></li>
          </ul>
        </div>
        <div>
          <h4 className="font-bold text-slate-900 mb-6">Support</h4>
          <ul className="space-y-4 text-slate-600">
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Contact Us</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Email Support</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Kochi Network</a></li>
          </ul>
        </div>
        <div>
          <h4 className="font-bold text-slate-900 mb-6">Legal</h4>
          <ul className="space-y-4 text-slate-600">
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Privacy Policy</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Terms of Service</a></li>
          </ul>
        </div>
      </div>
      <div className="pt-8 border-t border-slate-200 flex flex-col md:flex-row justify-between items-center gap-4 text-sm text-slate-500">
        <p>© 2026 The Tutor Track · Made with love, from God's own country.</p>
      </div>
    </div>
  </footer>
);

const TrialSection = () => (
  <section id="trial" className="py-24 bg-indigo-50">
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="bg-white rounded-[2.5rem] p-8 md:p-16 shadow-xl shadow-indigo-100 border border-indigo-100 text-center relative overflow-hidden">
        <div className="absolute top-0 right-0 p-8">
          <div className="bg-indigo-600 text-white text-xs font-bold px-4 py-1 rounded-full uppercase tracking-widest rotate-12">
            Limited Time
          </div>
        </div>
        <div className="relative z-10">
          <h2 className="text-4xl md:text-5xl font-extrabold text-slate-900 mb-6">
            Try it Risk-Free for <span className="text-indigo-600">90 Days</span>
          </h2>
          <p className="text-xl text-slate-600 mb-10 max-w-2xl mx-auto leading-relaxed">
            We're so confident TutorTrack will transform your teaching business that we're offering a full 90-day free trial. No credit card required to start.
          </p>
          <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
            <button className="bg-gradient-to-r from-indigo-600 to-violet-600 text-white px-10 py-5 rounded-2xl font-bold text-lg hover:from-indigo-700 hover:to-violet-700 transition-all shadow-xl shadow-indigo-200">
              Claim Your 90-Day Free Trial
            </button>
            <p className="text-sm text-slate-500 font-medium">
              *Full access to all AI features included
            </p>
          </div>
          <div className="mt-12 grid grid-cols-2 md:grid-cols-4 gap-8 border-t border-slate-100 pt-12">
            {[
              { label: "No Credit Card", icon: CheckCircle2 },
              { label: "Full AI Access", icon: CheckCircle2 },
              { label: "Kochi Support", icon: CheckCircle2 },
              { label: "Cancel Anytime", icon: CheckCircle2 }
            ].map((item, i) => (
              <div key={i} className="flex flex-col items-center gap-2">
                <item.icon className="w-6 h-6 text-green-500" />
                <span className="text-sm font-semibold text-slate-700">{item.label}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  </section>
);

const App = () => {
  return (
    <div className="min-h-screen bg-white font-sans text-slate-900 selection:bg-indigo-100 selection:text-indigo-900">
      <Branding />
      <Navbar />
      <main>
        <Hero />
        <Roles />
        <QuestMapSection />
        <PricingSection />
        <TestimonialsSection />
        <TrialSection />
        <Contact />
      </main>
      <Footer />
    </div>
  );
};

export default App;
