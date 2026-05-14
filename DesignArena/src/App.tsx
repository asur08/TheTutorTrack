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

import heroImg from './assets/hero-education.jpg';
import dashboardPreview from './assets/dashboard-preview.png';
import logoImg from './assets/logo_v8.png';
import questMapImg from './assets/quest-map-minimal.png';

const Branding = () => (
  <div className="relative w-full px-8 sm:px-16 pt-12 pb-8 flex justify-end z-10">
    <a href="/" className="transition-all duration-500 hover:scale-105 active:scale-95 group">
      <img src={logoImg} alt="TutorTrack Logo" className="h-24 md:h-36 w-auto object-contain" />
    </a>
  </div>
);

const Navbar = () => (
  <header className="fixed top-0 left-0 right-0 z-50 px-8 sm:px-16 py-8 pointer-events-none">
    <div className="max-w-7xl mx-auto grid grid-cols-3 items-center">
      {/* Left side empty for balance */}
      <div className="hidden lg:block" />

      {/* Navigation Pill - Perfect Center */}
      <nav className="flex justify-center pointer-events-auto">
        <div className="flex items-center gap-1 bg-white/80 backdrop-blur-xl border border-slate-200/50 shadow-[0_20px_50px_-12px_rgba(79,70,229,0.15)] rounded-full p-1.5">
          <div className="flex items-center gap-1 px-2">
            {[
              { label: 'Features', href: '#features' },
              { label: 'Roles', href: '#roles' },
              { label: 'Pricing', href: '#pricing' },
              { label: 'Contact', href: '#contact' }
            ].map((link) => (
              <a 
                key={link.label}
                href={link.href} 
                className="text-[13px] font-bold text-slate-500 hover:text-indigo-600 hover:bg-indigo-50/50 px-5 py-2.5 rounded-full transition-all tracking-tight"
              >
                {link.label}
              </a>
            ))}
          </div>
        </div>
      </nav>

      {/* Sign In Button - Right Aligned */}
      <div className="flex justify-end pointer-events-auto">
        <motion.button 
          whileHover={{ scale: 1.05 }}
          whileTap={{ scale: 0.95 }}
          className="bg-indigo-600 text-white px-8 py-3.5 rounded-2xl text-[15px] font-bold hover:bg-indigo-700 shadow-lg shadow-indigo-200/50 transition-all"
        >
          Sign in
        </motion.button>
      </div>
    </div>
  </header>
);

const Hero = () => (
  <section className="pt-64 pb-20 overflow-hidden relative">
    {/* Background AI Glow */}
    <div className="absolute top-1/4 -right-20 w-[500px] h-[500px] bg-indigo-200/30 rounded-full blur-[120px] -z-10" />
    <div className="absolute bottom-1/4 -left-20 w-[400px] h-[400px] bg-violet-200/20 rounded-full blur-[100px] -z-10" />

    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="grid lg:grid-cols-2 gap-12 items-center">
        <ScrollReveal>
          <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-indigo-50 border border-indigo-100 text-indigo-700 text-[13px] font-bold uppercase tracking-widest mb-8">
            <BrainCircuit className="w-4 h-4 animate-pulse" />
            AI-Powered Tutoring Platform
          </div>
          <h1 className="text-6xl lg:text-7xl font-black text-slate-900 leading-[1.05] mb-8 tracking-tighter">
            Real-Time Tracking for <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-600 to-violet-600">Kochi’s Elite</span>
          </h1>
          <p className="text-xl text-slate-600 mb-10 max-w-xl leading-relaxed font-medium">
            Empowering students through AI-driven Quest Maps. Bridge the gap between tuition and technology with Kochi's most advanced platform.
          </p>
          <div className="flex flex-col sm:flex-row gap-5">
            <motion.button 
              whileHover={{ scale: 1.05, y: -2 }}
              whileTap={{ scale: 0.98 }}
              className="bg-indigo-600 text-white px-10 py-5 rounded-2xl font-bold text-lg hover:bg-indigo-700 transition-all shadow-2xl shadow-indigo-200 flex items-center justify-center gap-3 group"
            >
              Start Your Journey 
              <ArrowRight className="w-6 h-6 group-hover:translate-x-1 transition-transform" />
            </motion.button>
            <motion.button 
              whileHover={{ scale: 1.05, backgroundColor: '#f8fafc' }}
              whileTap={{ scale: 0.98 }}
              className="bg-white text-slate-700 border-2 border-slate-100 px-10 py-5 rounded-2xl font-bold text-lg transition-all flex items-center justify-center gap-2"
            >
              View Demo
            </motion.button>
          </div>
        </ScrollReveal>

        <motion.div 
          initial={{ opacity: 0, scale: 0.95, x: 20 }}
          whileInView={{ opacity: 1, scale: 1, x: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, ease: "easeOut" }}
          className="relative"
        >
          <div className="relative z-10 rounded-[2.5rem] overflow-hidden shadow-[0_50px_100px_-20px_rgba(79,70,229,0.2)] border border-slate-200/60 p-2 bg-white/50 backdrop-blur-sm">
            <img src={dashboardPreview} alt="Teacher Dashboard" className="w-full h-auto rounded-[2rem]" />
          </div>
          
          <motion.div 
            animate={{ y: [0, -10, 0] }}
            transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
            className="absolute -top-10 -right-10 bg-white/90 backdrop-blur-md p-6 rounded-3xl shadow-2xl border border-slate-100 z-20"
          >
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-indigo-100 rounded-2xl flex items-center justify-center">
                <CheckCircle2 className="text-indigo-600 w-7 h-7" />
              </div>
              <div>
                <p className="text-xs text-slate-500 font-bold uppercase tracking-wider">Attendance</p>
                <p className="text-lg font-black text-slate-900">98% Logged</p>
              </div>
            </div>
          </motion.div>

          <motion.div 
            animate={{ y: [0, 10, 0] }}
            transition={{ duration: 5, repeat: Infinity, ease: "easeInOut", delay: 1 }}
            className="absolute -bottom-10 -left-10 bg-white/90 backdrop-blur-md p-6 rounded-3xl shadow-2xl border border-slate-100 z-20"
          >
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-indigo-100 rounded-2xl flex items-center justify-center">
                <BarChart3 className="text-indigo-600 w-7 h-7" />
              </div>
              <div>
                <p className="text-xs text-slate-500 font-bold uppercase tracking-wider">AI Insight</p>
                <p className="text-lg font-black text-slate-900">Skills +15%</p>
              </div>
            </div>
          </motion.div>
        </motion.div>
      </div>
    </div>
  </section>
);

const ScrollReveal = ({ children, delay = 0 }: { children: React.ReactNode; delay?: number }) => (
  <motion.div
    initial={{ opacity: 0, y: 20 }}
    whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true, amount: 0.2 }}
    transition={{ duration: 0.6, delay }}
  >
    {children}
  </motion.div>
);

interface RoleCardProps {
  icon: React.ElementType;
  title: string;
  description: string;
  buttonText: string;
  colorClass: string;
}

const RoleCard = ({ icon: Icon, title, description, buttonText, colorClass, className = "" }: RoleCardProps & { className?: string }) => (
  <motion.div 
    whileHover={{ y: -8, transition: { duration: 0.2 } }}
    className={`bg-white p-8 rounded-[2rem] border border-slate-100 shadow-sm hover:shadow-2xl hover:shadow-indigo-50 transition-all group flex flex-col h-full ${className}`}
  >
    <div className={`w-14 h-14 rounded-2xl ${colorClass} flex items-center justify-center mb-6 group-hover:scale-110 group-hover:rotate-3 transition-all duration-300`}>
      <Icon className="w-7 h-7" />
    </div>
    <h3 className="text-2xl font-bold text-slate-900 mb-4 tracking-tight group-hover:text-indigo-600 transition-colors">{title}</h3>
    <p className="text-slate-600 mb-8 leading-relaxed flex-grow">
      {description}
    </p>
    <button className="flex items-center gap-2 font-bold text-indigo-600 hover:gap-3 transition-all group/btn w-fit">
      {buttonText} 
      <motion.div
        animate={{ x: [0, 5, 0] }}
        transition={{ duration: 1.5, repeat: Infinity, ease: "easeInOut" }}
      >
        <ArrowRight className="w-5 h-5" />
      </motion.div>
    </button>
  </motion.div>
);

const Roles = () => (
  <section id="roles" className="py-32 bg-slate-50/50">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <ScrollReveal>
        <div className="text-center max-w-3xl mx-auto mb-20">
          <h2 className="text-4xl font-black text-slate-900 mb-6 tracking-tight">Tailored for the Whole <span className="text-indigo-600">Ecosystem</span></h2>
          <p className="text-lg text-slate-600">Whether you're teaching, learning, or supporting, TutorTrack provides the tools you need to succeed.</p>
        </div>
      </ScrollReveal>

      <div className="grid grid-cols-1 md:grid-cols-12 gap-6 auto-rows-[minmax(350px,auto)]">
        {/* Tutor Card - Large Focus */}
        <div className="md:col-span-8 h-full">
          <ScrollReveal delay={0.1}>
            <RoleCard 
              icon={GraduationCap}
              title="I'm a Tutor"
              description="The ultimate command center for modern educators. Manage classes, track attendance with biometric precision, grade exams, and let AI draft your parent updates. Focus on teaching, we'll handle the paperwork."
              buttonText="Explore Tutor Dashboard"
              colorClass="bg-indigo-100 text-indigo-600"
              className="relative overflow-hidden"
            />
          </ScrollReveal>
        </div>

        {/* Parent Card */}
        <div className="md:col-span-4 h-full">
          <ScrollReveal delay={0.2}>
            <RoleCard 
              icon={Users}
              title="I'm a Parent"
              description="Stay connected to your child's journey. Monitor progress, fee payments, and receive real-time performance insights."
              buttonText="Track Progress"
              colorClass="bg-violet-100 text-violet-600"
            />
          </ScrollReveal>
        </div>

        {/* Student Card */}
        <div className="md:col-span-12 h-full">
          <ScrollReveal delay={0.3}>
            <div className="bg-indigo-600 p-10 rounded-[2.5rem] text-white flex flex-col md:flex-row items-center gap-10 shadow-2xl shadow-indigo-200">
              <div className="flex-1">
                <div className="w-16 h-16 bg-white/10 backdrop-blur-md rounded-2xl flex items-center justify-center mb-6">
                  <BookOpen className="w-8 h-8 text-white" />
                </div>
                <h3 className="text-3xl font-bold mb-4">I'm a Student</h3>
                <p className="text-indigo-100 mb-8 text-lg leading-relaxed max-w-2xl">
                  Turn your learning into a legend. Create your account to embark on personalized AI Quest Maps, take interactive quizzes, and earn rewards as you master new skills.
                </p>
                <button className="bg-white text-indigo-600 px-8 py-4 rounded-xl font-bold hover:bg-indigo-50 transition-all flex items-center gap-2 shadow-lg">
                  Join the Quest <ArrowRight className="w-5 h-5" />
                </button>
              </div>
              <div className="flex-shrink-0 w-full md:w-1/3 aspect-video bg-indigo-500/30 rounded-2xl border border-white/10 backdrop-blur-sm flex items-center justify-center relative overflow-hidden group">
                <BrainCircuit className="w-20 h-20 text-white/20 absolute -right-4 -bottom-4 rotate-12 group-hover:scale-125 transition-transform duration-700" />
                <span className="text-white font-bold text-xl relative z-10 text-center px-6">Your AI Learning Path Awaits</span>
              </div>
            </div>
          </ScrollReveal>
        </div>
      </div>
    </div>
  </section>
);

const QuestMapSection = () => (
  <section id="features" className="py-32 overflow-hidden bg-white relative">
    {/* Decorative AI Glow */}
    <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-indigo-50 rounded-full blur-[120px] -z-10 opacity-60" />

    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="grid lg:grid-cols-2 gap-20 items-center">
        <ScrollReveal>
          <div className="relative group">
            <div className="absolute inset-0 bg-indigo-600/5 rounded-[3rem] rotate-3 scale-105 group-hover:rotate-0 transition-transform duration-700"></div>
            <img 
              src={questMapImg} 
              alt="AI Quest Map" 
              className="relative rounded-[2.5rem] shadow-2xl border border-slate-100 w-full z-10 hover:scale-[1.02] transition-transform duration-500"
            />
            {/* Overlay Indicator */}
            <div className="absolute -bottom-6 left-1/2 -translate-x-1/2 bg-white px-8 py-4 rounded-2xl shadow-xl border border-slate-100 z-20">
               <div className="flex items-center gap-3">
                 <div className="w-2 h-2 rounded-full bg-indigo-600 animate-ping"></div>
                 <span className="text-sm font-bold text-slate-800 tracking-tight">AI Generating Path...</span>
               </div>
            </div>
          </div>
        </ScrollReveal>

        <ScrollReveal delay={0.2}>
          <div className="lg:pl-10">
            <div className="w-16 h-1.5 bg-indigo-600 rounded-full mb-8"></div>
            <h2 className="text-5xl font-black text-slate-900 mb-8 tracking-tighter leading-[1.1]">
              Gamify Learning with <span className="text-indigo-600">Quest Maps</span>
            </h2>
            <p className="text-xl text-slate-600 mb-10 leading-relaxed font-medium">
              Our proprietary AI creates dynamic learning paths for every student. It's not just a syllabus; it's a personalized journey where achievements unlock new potential.
            </p>
            <div className="grid sm:grid-cols-2 gap-6">
              {[
                { title: "Personal Trajectories", desc: "AI-tailored learning paths" },
                { title: "Difficulty Sync", desc: "Adapts to student pace" },
                { title: "Visual Milestones", desc: "Clear progress tracking" },
                { title: "Reward System", desc: "Points for every win" }
              ].map((item, i) => (
                <div key={i} className="flex gap-4">
                  <div className="w-10 h-10 rounded-xl bg-indigo-50 flex items-center justify-center flex-shrink-0">
                    <CheckCircle2 className="w-6 h-6 text-indigo-600" />
                  </div>
                  <div>
                    <h4 className="font-bold text-slate-900 text-base">{item.title}</h4>
                    <p className="text-sm text-slate-500">{item.desc}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </ScrollReveal>
      </div>
    </div>
  </section>
);

const PricingSection = () => (
  <section id="pricing" className="py-32 bg-white relative">
    <div className="absolute top-0 right-0 w-[400px] h-[400px] bg-indigo-50/50 rounded-full blur-[100px] -z-10" />
    
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <ScrollReveal>
        <div className="text-center max-w-3xl mx-auto mb-20">
          <h2 className="text-4xl font-black text-slate-900 mb-6 tracking-tight">Simple, <span className="text-indigo-600">Transparent</span> Pricing</h2>
          <p className="text-lg text-slate-600">Everything you need to manage your tutoring business at a price that makes sense.</p>
        </div>
      </ScrollReveal>
      
      <div className="max-w-md mx-auto">
        <ScrollReveal delay={0.1}>
          <div className="bg-white rounded-[2.5rem] border-2 border-indigo-600 p-10 shadow-2xl shadow-indigo-100 relative overflow-hidden group">
            <div className="absolute top-0 right-0 bg-indigo-600 text-white px-6 py-2 rounded-bl-2xl text-[11px] font-black uppercase tracking-widest">
              Most Popular
            </div>
            <h3 className="text-2xl font-black text-slate-900 mb-2">Pro Plan</h3>
            <div className="flex items-baseline gap-1 mb-8">
              <span className="text-5xl font-black text-slate-900 tracking-tighter">Rs. 50</span>
              <span className="text-slate-500 font-bold">/student/month</span>
            </div>
            <ul className="space-y-5 mb-10">
              {[
                "Unlimited Classes & Batches",
                "AI-Driven Quest Maps",
                "Automated Parent Updates",
                "Attendance & Exam Tracking",
                "Student Performance Analytics",
                "Real-time Progress Dashboard"
              ].map((feature, i) => (
                <li key={i} className="flex items-center gap-4 text-slate-700 font-medium">
                  <div className="w-6 h-6 rounded-full bg-indigo-50 flex items-center justify-center flex-shrink-0">
                    <CheckCircle2 className="w-4 h-4 text-indigo-600" />
                  </div>
                  <span>{feature}</span>
                </li>
              ))}
            </ul>
            <motion.button 
              whileHover={{ scale: 1.02 }}
              whileTap={{ scale: 0.98 }}
              className="w-full bg-indigo-600 text-white py-5 rounded-2xl font-black text-lg hover:bg-indigo-700 transition-all shadow-xl shadow-indigo-200"
            >
              Start Your 90-Day Trial
            </motion.button>
          </div>
        </ScrollReveal>
      </div>
    </div>
  </section>
);

const TestimonialsSection = () => (
  <section id="testimonials" className="py-32 bg-slate-50/50 relative overflow-hidden">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <ScrollReveal>
        <div className="text-center max-w-3xl mx-auto mb-20">
          <h2 className="text-4xl font-black text-slate-900 mb-6 tracking-tight">Trusted by <span className="text-indigo-600">Educators</span></h2>
          <p className="text-lg text-slate-600">Hear from the tutors and parents who are already transforming their educational experience.</p>
        </div>
      </ScrollReveal>
      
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
          <ScrollReveal key={i} delay={i * 0.1}>
            <div className="bg-white p-10 rounded-[2.5rem] border border-slate-100 shadow-sm hover:shadow-xl transition-all h-full flex flex-col">
              <div className="flex gap-1 mb-6">
                {[1,2,3,4,5].map(star => (
                  <svg key={star} className="w-5 h-5 text-amber-400 fill-current" viewBox="0 0 20 20">
                    <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                  </svg>
                ))}
              </div>
              <p className="text-slate-700 italic mb-8 text-lg leading-relaxed flex-grow">"{t.quote}"</p>
              <div className="flex items-center gap-4 border-t border-slate-50 pt-6">
                <div className="w-12 h-12 bg-indigo-100 rounded-full flex items-center justify-center font-black text-indigo-600">
                  {t.author.charAt(0)}
                </div>
                <div>
                  <p className="font-bold text-slate-900">{t.author}</p>
                  <p className="text-sm text-slate-500 font-medium">{t.role}</p>
                </div>
              </div>
            </div>
          </ScrollReveal>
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
  <footer className="bg-white border-t border-slate-100 pt-32 pb-16">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-12 mb-24">
        <div className="col-span-2 lg:col-span-2">
          <div className="flex items-center mb-8">
            <img src={logoImg} alt="TutorTrack Logo" className="h-44 md:h-64 w-auto object-contain" />
          </div>
          <p className="text-slate-500 mb-10 max-w-sm text-lg font-medium leading-relaxed">
            The most advanced AI-powered platform for tutors, parents, and students in Kochi. Redefining the future of education.
          </p>
          <div className="flex gap-4">
             {/* Social placeholders */}
             {[1,2,3].map(i => <div key={i} className="w-10 h-10 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-center text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-all cursor-pointer">
               <Users className="w-5 h-5" />
             </div>)}
          </div>
        </div>
        <div>
          <h4 className="font-black text-slate-900 mb-8 uppercase tracking-widest text-xs">Platform</h4>
          <ul className="space-y-4 text-slate-500 font-bold">
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Tutor Portal</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Parent Portal</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Student Corner</a></li>
          </ul>
        </div>
        <div>
          <h4 className="font-black text-slate-900 mb-8 uppercase tracking-widest text-xs">Support</h4>
          <ul className="space-y-4 text-slate-500 font-bold">
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Contact Us</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Email Support</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Kochi Network</a></li>
          </ul>
        </div>
        <div>
          <h4 className="font-black text-slate-900 mb-8 uppercase tracking-widest text-xs">Legal</h4>
          <ul className="space-y-4 text-slate-500 font-bold">
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Privacy Policy</a></li>
            <li><a href="#" className="hover:text-indigo-600 transition-colors">Terms of Service</a></li>
          </ul>
        </div>
      </div>
      <div className="pt-12 border-t border-slate-100 flex flex-col md:flex-row justify-between items-center gap-6 text-sm font-bold text-slate-400">
        <p>© 2026 The Tutor Track · Made with ❤️ in Kochi, God's Own Country.</p>
        <div className="flex gap-8">
           <a href="#" className="hover:text-indigo-600 transition-colors">Status</a>
           <a href="#" className="hover:text-indigo-600 transition-colors">Security</a>
        </div>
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
                <item.icon className="w-6 h-6 text-indigo-600" />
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
      <div className="h-[100px]" />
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
