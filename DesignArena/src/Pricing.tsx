import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { 
  CheckCircle2, 
  Star, 
  ShieldCheck, 
  Lock, 
  ArrowRight,
  Mail,
  Zap,
  GraduationCap,
  Users,
  Camera,
  MessageSquare,
  Map,
  BarChart,
  Wallet
} from 'lucide-react';

declare global {
  interface Window {
    Razorpay: any;
  }
}

interface RazorpayResponse {
  razorpay_payment_id: string;
  razorpay_subscription_id: string;
  razorpay_signature: string;
}

const Pricing = () => {
  const [isLoading, setIsLoading] = useState(false);

  // Load Razorpay script
  useEffect(() => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    document.body.appendChild(script);
    return () => {
      document.body.removeChild(script);
    };
  }, []);

  const handleSubscription = async (planType: string) => {
    setIsLoading(true);
    try {
      const response = await fetch('/payment/api/create-subscription', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ plan_type: planType }),
      });

      if (response.status === 401) {
        // Redirect to signup if not logged in
        window.location.href = `/signup?plan=${planType}`;
        return;
      }

      const data = await response.json();
      if (data.error) {
        alert(data.error);
        return;
      }

      const options = {
        key: data.key_id,
        subscription_id: data.subscription_id,
        name: 'TutorTrack AI',
        description: `${planType.charAt(0).toUpperCase() + planType.slice(1)} Plan - 60 Day Trial`,
        image: 'https://thetutortrack.com/static/img/logo_v8.png', // Fallback to absolute URL
        handler: function (response: RazorpayResponse) {
          // Success! Redirect to verification or dashboard
          window.location.href = `/payment/verify_subscription?subscription_id=${response.razorpay_subscription_id}&signature=${response.razorpay_signature}`;
        },
        prefill: {
          email: data.email,
          contact: data.contact,
        },
        theme: {
          color: '#7C3AED',
        },
      };

      const rzp = new window.Razorpay(options);
      rzp.open();
    } catch (error) {
      console.error('Subscription Error:', error);
      alert('Failed to initiate subscription. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  interface Feature {
    text: string;
    locked: boolean;
  }

  interface Plan {
    name: string;
    price: string;
    description: string;
    features: Feature[];
    cta: string;
    note?: string;
    type: string;
    handler: () => void;
    popular?: boolean;
  }

  const plans: Plan[] = [
    {
      name: 'Starter',
      price: '0',
      description: 'Try the platform with a small batch. No time limit.',
      features: [
        { text: 'Up to 10 Students', locked: false },
        { text: '1 Class / Batch', locked: false },
        { text: 'Attendance Tracking', locked: false },
        { text: 'Basic Progress Notes', locked: false },
        { text: '10 AI Credits / mo', locked: false },
        { text: 'AI Reports', locked: true },
        { text: 'Parent Portal', locked: true },
        { text: 'WhatsApp Updates', locked: true },
      ],
      cta: 'Get Started Free',
      note: 'No credit card required',
      type: 'starter',
      handler: () => window.location.href = '/signup?plan=starter'
    },
    {
      name: 'Pro Lite',
      price: '599',
      description: 'For solo tutors managing up to 50 students via email.',
      features: [
        { text: 'Up to 50 Students', locked: false },
        { text: '3 Classes / Batches', locked: false },
        { text: 'AI Monthly Reports (Email)', locked: false },
        { text: 'Parent Portal (read-only)', locked: false },
        { text: 'Basic Fee Tracking', locked: false },
        { text: '150 AI Credits / mo', locked: false },
        { text: 'NCERT Syllabus Maps', locked: false },
        { text: 'CSV Data Export', locked: false },
        { text: 'WhatsApp Automated Delivery', locked: true },
      ],
      cta: 'Start 30-Day Free Trial',
      type: 'pro_lite',
      handler: () => handleSubscription('pro_lite')
    },
    {
      name: 'Pro WhatsApp',
      price: '999',
      description: 'Automate attendance & report cards directly on WhatsApp.',
      features: [
        { text: 'Up to 100 Students', locked: false },
        { text: '5 Classes / Batches', locked: false },
        { text: '500 WhatsApp Alerts / mo', locked: false },
        { text: 'WhatsApp PDF Report Cards', locked: false },
        { text: 'WhatsApp Attendance Alerts', locked: false },
        { text: 'Interactive Parent Portal', locked: false },
        { text: 'AI Quizzes + Vision Grading', locked: false },
        { text: '300 AI Credits / mo', locked: false },
        { text: 'Full Fee Ledger + Receipts', locked: false },
        { text: 'Priority 24hr Support', locked: false },
      ],
      cta: 'Start 30-Day Free Trial',
      popular: true,
      type: 'pro_whatsapp',
      handler: () => handleSubscription('pro_whatsapp')
    },
    {
      name: 'Coaching Center',
      price: '1,999',
      description: 'For coaching academies with multiple tutors.',
      features: [
        { text: 'Up to 300 Students', locked: false },
        { text: 'Up to 8 Tutors', locked: false },
        { text: 'Unlimited Classes', locked: false },
        { text: '1,500 WhatsApp Alerts / mo', locked: false },
        { text: 'WhatsApp Bulk Broadcasts', locked: false },
        { text: 'Full Fee Ledger & Reconciliation', locked: false },
        { text: 'Branded Reports (your logo)', locked: false },
        { text: '1,000 AI Credits / mo', locked: false },
        { text: 'Multi-Tutor Analytics', locked: false },
        { text: 'Dedicated Onboarding', locked: false },
      ],
      cta: 'Start 30-Day Free Trial',
      type: 'center',
      handler: () => handleSubscription('center')
    }
  ];

  return (
    <section id="pricing" className="py-32 bg-white relative">
      <div className="absolute top-0 right-0 w-[400px] h-[400px] bg-indigo-50/50 rounded-full blur-[100px] -z-10" />
      
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center max-w-3xl mx-auto mb-20">
          <h2 className="text-4xl font-black text-slate-900 mb-6 tracking-tight">Simple, <span className="text-indigo-600">Transparent</span> Pricing</h2>
          <p className="text-lg text-slate-600">Stop paying per student. Choose a predictable flat-fee plan that fits your size. Every paid plan includes a 30-day risk-free trial.</p>
        </div>
        
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-8 mb-24 items-stretch">
          {plans.map((plan, idx) => (
            <motion.div 
              key={idx}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: idx * 0.1 }}
              className={`flex flex-col p-8 rounded-[2rem] border transition-all duration-300 relative ${
                plan.popular 
                ? 'bg-[#1E1B4B] border-[#312E81] text-white shadow-2xl lg:-translate-y-4' 
                : 'bg-white border-slate-200 text-slate-900 shadow-sm hover:shadow-xl'
              }`}
            >
              {plan.popular && (
                <>
                  <div className="absolute top-0 inset-x-0 h-1.5 rounded-t-[2rem] bg-gradient-to-r from-indigo-600 to-violet-600" />
                  <div className="flex justify-center mb-4 mt-1">
                    <span className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-[10px] font-black uppercase tracking-widest bg-indigo-600 text-white shadow-[0_0_20px_rgba(124,58,237,0.5)]">
                      <Star className="w-3 h-3" />
                      Most Popular
                    </span>
                  </div>
                </>
              )}
              
              <div className="mb-6">
                <h3 className={`text-xl font-bold mb-2 ${plan.popular ? 'text-white' : 'text-slate-900'}`}>{plan.name}</h3>
                <p className={`text-sm font-medium h-10 ${plan.popular ? 'text-indigo-200' : 'text-slate-500'}`}>{plan.description}</p>
              </div>
              
              <div className="mb-8">
                <span className={`text-4xl font-black ${plan.popular ? 'text-white' : 'text-slate-900'}`}>
                  {plan.price !== 'Custom' && '₹'}{plan.price}
                </span>
                {plan.price !== 'Custom' ? (
                  <span className={`font-medium ${plan.popular ? 'text-indigo-200' : 'text-slate-500'}`}>/mo</span>
                ) : (
                  <span className={`block text-sm font-medium mt-1 ${plan.popular ? 'text-indigo-200' : 'text-slate-500'}`}>Pricing on request</span>
                )}
              </div>

              <div className="flex-1 space-y-3 mb-8">
                {plan.features.map((feature, fIdx) => (
                  <div key={fIdx} className={`flex items-center gap-3 ${feature.locked ? 'opacity-40' : ''}`}>
                    {feature.locked ? (
                      <Lock className={`w-5 h-5 flex-shrink-0 ${plan.popular ? 'text-indigo-300' : 'text-slate-400'}`} />
                    ) : (
                      <CheckCircle2 className={`w-5 h-5 flex-shrink-0 ${plan.popular ? 'text-indigo-400' : 'text-emerald-500'}`} />
                    )}
                    <span className={`text-sm font-medium ${feature.locked ? 'line-through' : ''}`}>
                      {feature.text}
                    </span>
                  </div>
                ))}
                {plan.type !== 'starter' && plan.type !== 'enterprise' && (
                  <div className={`mt-4 pt-4 flex items-center gap-2 text-xs font-semibold border-t ${plan.popular ? 'border-indigo-800 text-indigo-300' : 'border-slate-100 text-slate-500'}`}>
                    <ShieldCheck className="w-4 h-4" />
                    30-day risk-free trial included
                  </div>
                )}
              </div>

              <button 
                onClick={plan.handler}
                disabled={isLoading}
                className={`w-full py-4 rounded-xl font-black transition-all active:scale-95 flex items-center justify-center gap-2 ${
                  plan.type === 'free' 
                    ? 'bg-slate-100 text-slate-900 hover:bg-slate-200' 
                    : plan.type === 'enterprise'
                    ? 'bg-slate-900 text-white hover:bg-slate-800'
                    : 'bg-indigo-600 text-white hover:bg-indigo-700 shadow-lg shadow-indigo-200'
                } ${isLoading ? 'opacity-50 cursor-not-allowed' : ''}`}
              >
                {plan.cta}
                {plan.type === 'free' && <ArrowRight className="w-4 h-4" />}
              </button>
              
              {plan.note && (
                <p className="text-center text-xs mt-3 font-medium text-slate-500">
                  {plan.note}
                </p>
              )}
            </motion.div>
          ))}
        </div>

        {/* Enterprise & WhatsApp Add-on Banner */}
        <div className="mb-24 bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 rounded-3xl p-8 sm:p-12 text-white flex flex-col md:flex-row items-center justify-between gap-8 border border-slate-800 shadow-xl">
          <div className="space-y-3 text-center md:text-left max-w-xl">
            <div className="flex items-center justify-center md:justify-start gap-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                Enterprise & Coaching Chains
              </span>
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                Top-up Packs: ₹199 / 500 msgs
              </span>
            </div>
            <h3 className="text-2xl font-bold">Need unlimited scale, multi-branch control, or custom limits?</h3>
            <p className="text-slate-400 text-sm leading-relaxed">
              Enterprise plans start at ₹4,999/mo with unlimited tutors, dedicated account manager, SSO, and custom API access. Need extra WhatsApp capacity? Top-up 500 alerts anytime for ₹199 without upgrading your plan.
            </p>
          </div>
          <div className="flex flex-col sm:flex-row gap-4 w-full md:w-auto">
            <a
              href="mailto:enterprise@thetutortrack.com?subject=Enterprise Plan Inquiry"
              className="px-6 py-3.5 rounded-xl bg-white text-slate-900 font-bold hover:bg-slate-100 transition-all text-center text-sm shadow-md"
            >
              Contact Enterprise Sales
            </a>
          </div>
        </div>

        {/* Feature Grid */}
        <div className="mb-32">
          <div className="text-center mb-16">
            <h2 className="text-3xl font-bold tracking-tight text-slate-900 mb-4">Everything you need to grow</h2>
            <p className="text-lg max-w-2xl mx-auto text-slate-600">All plans include these core tools to automate your academy and save you hours every week.</p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
            {[
              { title: 'Full student portal', icon: GraduationCap, desc: 'Engage students with gamified learning.' },
              { title: 'Parent portal tracking', icon: Users, desc: 'Real-time updates for peace of mind.' },
              { title: 'AI-generated quizzes', icon: Zap, desc: 'Instantly test retention.' },
              { title: 'Vision-powered grading', icon: Camera, desc: 'Grade papers with a snap.' },
              { title: 'Automated fee ledgers', icon: Wallet, desc: 'Never miss a payment again.' },
              { title: 'AI-drafted updates', icon: MessageSquare, desc: 'Professional parent comms.' },
              { title: 'Syllabus Quest Maps', icon: Map, desc: 'Visualize learning journeys.' },
              { title: 'Class analytics', icon: BarChart, desc: 'Identify weak points instantly.' }
            ].map((feature, i) => (
              <div key={i} className="flex flex-col gap-3 p-8 bg-white rounded-3xl border border-slate-100 hover:border-indigo-200 hover:shadow-lg hover:shadow-indigo-50 transition-all group">
                <div className="w-12 h-12 rounded-xl flex items-center justify-center bg-slate-50 text-slate-400 mb-2 group-hover:bg-indigo-50 group-hover:text-indigo-600 transition-all">
                  <feature.icon className="w-6 h-6" />
                </div>
                <h3 className="font-bold text-slate-900">{feature.title}</h3>
                <p className="text-sm text-slate-500 leading-relaxed">{feature.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
};

export default Pricing;
