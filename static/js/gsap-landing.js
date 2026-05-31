/**
 * GSAP-powered landing page animations for TutorTrack AI
 * Loaded only on landing page. Respects prefers-reduced-motion.
 *
 * Dependencies (loaded via CDN in template):
 *   - gsap (core)
 *   - ScrollTrigger plugin
 */

(function () {
  'use strict';

  // Bail if GSAP missing or user prefers reduced motion
  if (typeof window.gsap === 'undefined') return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.querySelectorAll('.js-reveal-left, .js-reveal-right, .js-reveal-up')
      .forEach(function (el) { el.style.opacity = '1'; });
    return;
  }

  var gsap = window.gsap;
  if (window.ScrollTrigger) gsap.registerPlugin(window.ScrollTrigger);

  var isMobile = window.matchMedia('(max-width: 768px)').matches;

  // ============================================================
  // Helper: split text nodes into per-word spans (DOM-safe, no innerHTML)
  // ============================================================
  function splitWords(rootEl) {
    var words = [];
    var walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, null, false);
    var textNodes = [];
    var node;
    while ((node = walker.nextNode())) {
      if (node.nodeValue && node.nodeValue.trim()) textNodes.push(node);
    }
    textNodes.forEach(function (textNode) {
      var parent = textNode.parentNode;
      var text = textNode.nodeValue;
      var frag = document.createDocumentFragment();
      // Split on whitespace, preserve spaces
      var parts = text.split(/(\s+)/);
      parts.forEach(function (part) {
        if (/^\s+$/.test(part)) {
          frag.appendChild(document.createTextNode(part));
        } else if (part.length > 0) {
          var span = document.createElement('span');
          span.className = 'reveal-word';
          span.style.display = 'inline-block';
          span.style.willChange = 'transform, opacity';
          span.textContent = part;
          frag.appendChild(span);
          words.push(span);
        }
      });
      parent.replaceChild(frag, textNode);
    });
    return words;
  }

  // ============================================================
  // 1. HERO SECTION — Cinematic entry timeline
  // ============================================================
  function initHero() {
    var heading = document.querySelector('#hero h1');
    var subtitle = document.querySelector('#hero p.text-xl');
    var ctas = document.querySelector('#hero .flex.flex-wrap.gap-4');
    var stats = document.querySelector('#hero .flex.items-center');
    var laptop = document.querySelector('#hero .preserve-3d');
    var floatingBadge = document.querySelector('#hero .absolute.-bottom-4.-left-6');
    var pill = document.querySelector('#hero .inline-flex.items-center.gap-2.px-4');

    if (!heading) return;

    var words = splitWords(heading);
    var tl = gsap.timeline({ defaults: { ease: 'power3.out' } });

    if (pill) {
      gsap.set(pill, { opacity: 0, y: -10 });
      tl.to(pill, { opacity: 1, y: 0, duration: 0.5 }, 0);
    }

    if (words.length) {
      gsap.set(words, { y: 60, opacity: 0 });
      tl.to(words, { y: 0, opacity: 1, duration: 0.8, stagger: 0.04 }, 0.15);
    }

    if (subtitle) {
      gsap.set(subtitle, { opacity: 0, y: 20 });
      tl.to(subtitle, { opacity: 1, y: 0, duration: 0.6 }, '-=0.4');
    }

    if (ctas) {
      gsap.set(ctas.children, { opacity: 0, y: 20 });
      tl.to(ctas.children, { opacity: 1, y: 0, duration: 0.5, stagger: 0.1 }, '-=0.3');
    }

    if (stats) {
      gsap.set(stats, { opacity: 0, y: 15 });
      tl.to(stats, { opacity: 1, y: 0, duration: 0.5 }, '-=0.2');
      animateCounters(stats);
    }

    if (laptop) {
      gsap.set(laptop, {
        opacity: 0,
        x: isMobile ? 0 : 80,
        y: isMobile ? 40 : 0,
        rotationY: isMobile ? 0 : -8,
      });
      tl.to(laptop, {
        opacity: 1, x: 0, y: 0, rotationY: 0,
        duration: 1.1,
        ease: 'power4.out',
      }, 0.4);
    }

    if (floatingBadge) {
      gsap.set(floatingBadge, { opacity: 0, scale: 0.8 });
      tl.to(floatingBadge, {
        opacity: 1, scale: 1,
        duration: 0.6,
        ease: 'back.out(1.7)',
      }, '-=0.4');
      gsap.to(floatingBadge, {
        y: -8,
        duration: 2.5,
        ease: 'sine.inOut',
        repeat: -1,
        yoyo: true,
      });
    }

    // Subtle 3D parallax on laptop tied to mouse (desktop only)
    if (laptop && !isMobile) {
      var rotXTo = gsap.quickTo(laptop, 'rotationX', { duration: 0.6, ease: 'power2.out' });
      var rotYTo = gsap.quickTo(laptop, 'rotationY', { duration: 0.6, ease: 'power2.out' });
      window.addEventListener('mousemove', function (e) {
        var dx = (e.clientX - window.innerWidth / 2) / window.innerWidth;
        var dy = (e.clientY - window.innerHeight / 2) / window.innerHeight;
        rotYTo(dx * 8);
        rotXTo(-dy * 6);
      }, { passive: true });
    }
  }

  // ============================================================
  // 2. STAT COUNTERS — number tick-up
  // ============================================================
  function animateCounters(scope) {
    var nums = scope.querySelectorAll('p.text-xl, p.text-2xl');
    nums.forEach(function (el) {
      var raw = el.textContent.trim();
      var match = raw.match(/^([\d.]+)(.*)$/);
      if (!match) return;
      var target = parseFloat(match[1]);
      var suffix = match[2] || '';
      if (isNaN(target)) return;
      var isFloat = raw.indexOf('.') !== -1;
      var obj = { val: 0 };
      gsap.to(obj, {
        val: target,
        duration: 1.6,
        ease: 'power2.out',
        delay: 0.4,
        onUpdate: function () {
          el.textContent = (isFloat ? obj.val.toFixed(1) : Math.round(obj.val)) + suffix;
        },
      });
    });
  }

  // ============================================================
  // 3. SCROLL REVEALS — js-reveal-left/right/up classes
  // ============================================================
  function initScrollReveals() {
    if (!window.ScrollTrigger) {
      document.querySelectorAll('.js-reveal-left, .js-reveal-right, .js-reveal-up')
        .forEach(function (el) { el.style.opacity = '1'; });
      return;
    }

    var revealMap = [
      { selector: '.js-reveal-left', from: { x: -60, opacity: 0 } },
      { selector: '.js-reveal-right', from: { x: 60, opacity: 0 } },
      { selector: '.js-reveal-up', from: { y: 60, opacity: 0 } },
    ];

    revealMap.forEach(function (cfg) {
      gsap.utils.toArray(cfg.selector).forEach(function (el) {
        if (el.closest('#hero')) {
          el.style.opacity = '1';
          return;
        }
        gsap.fromTo(el, cfg.from, {
          x: 0, y: 0, opacity: 1,
          duration: 0.9,
          ease: 'power3.out',
          scrollTrigger: {
            trigger: el,
            start: 'top 85%',
            toggleActions: 'play none none none',
          },
        });
      });
    });
  }

  // ============================================================
  // 4. ROLE CARDS — staggered entrance + magnetic tilt + Ken Burns
  // ============================================================
  function initRoleCards() {
    var cards = document.querySelectorAll('#roles .role-card');
    if (!cards.length) return;

    if (window.ScrollTrigger) {
      gsap.fromTo(cards,
        { y: 80, opacity: 0, scale: 0.95 },
        {
          y: 0, opacity: 1, scale: 1,
          duration: 0.8,
          stagger: 0.12,
          ease: 'power3.out',
          scrollTrigger: { trigger: '#roles', start: 'top 70%' },
        }
      );

      cards.forEach(function (card) {
        var img = card.querySelector('.role-card-image-wrapper img');
        if (!img) return;
        gsap.fromTo(img,
          { scale: 1.15 },
          {
            scale: 1,
            ease: 'none',
            scrollTrigger: {
              trigger: card,
              start: 'top bottom',
              end: 'bottom top',
              scrub: 1,
            },
          }
        );
      });
    }

    if (!isMobile) {
      cards.forEach(function (card) {
        card.style.transformStyle = 'preserve-3d';
        var rotX = gsap.quickTo(card, 'rotationX', { duration: 0.5, ease: 'power2.out' });
        var rotY = gsap.quickTo(card, 'rotationY', { duration: 0.5, ease: 'power2.out' });
        card.addEventListener('mousemove', function (e) {
          var rect = card.getBoundingClientRect();
          var x = (e.clientX - rect.left) / rect.width - 0.5;
          var y = (e.clientY - rect.top) / rect.height - 0.5;
          rotY(x * 8);
          rotX(-y * 8);
        });
        card.addEventListener('mouseleave', function () {
          rotX(0);
          rotY(0);
        });
      });
    }
  }

  // ============================================================
  // 5. BENTO FEATURE CARDS — staggered reveal + icon pop
  // ============================================================
  function initBentoCards() {
    if (!window.ScrollTrigger) return;
    var groups = document.querySelectorAll('#features .grid.grid-cols-1.md\\:grid-cols-12');
    groups.forEach(function (group) {
      var cards = group.children;
      gsap.fromTo(cards,
        { y: 50, opacity: 0 },
        {
          y: 0, opacity: 1,
          duration: 0.8,
          stagger: 0.1,
          ease: 'power3.out',
          scrollTrigger: { trigger: group, start: 'top 80%' },
        }
      );

      Array.prototype.forEach.call(cards, function (card) {
        var icon = card.querySelector('.rounded-2xl i, .rounded-xl i');
        if (!icon) return;
        gsap.fromTo(icon,
          { scale: 0, rotation: -180 },
          {
            scale: 1, rotation: 0,
            duration: 0.7,
            ease: 'back.out(1.7)',
            scrollTrigger: { trigger: card, start: 'top 85%' },
          }
        );
      });
    });
  }

  // ============================================================
  // 6. PRICING CARDS — flip-in reveal + pulsing Pro glow
  // ============================================================
  function initPricing() {
    if (!window.ScrollTrigger) return;
    var cards = document.querySelectorAll('#pricing .grid.lg\\:grid-cols-3 > div');
    if (!cards.length) return;

    cards.forEach(function (card, i) {
      gsap.fromTo(card,
        { y: 60, opacity: 0, rotationX: isMobile ? 0 : -15 },
        {
          y: 0, opacity: 1, rotationX: 0,
          duration: 0.9,
          delay: i * 0.12,
          ease: 'power3.out',
          scrollTrigger: { trigger: '#pricing', start: 'top 65%' },
        }
      );
    });

    var proCard = cards[1];
    if (proCard && !isMobile) {
      gsap.to(proCard, {
        boxShadow: '0 30px 60px -15px rgba(234, 88, 12, 0.35)',
        duration: 2.5,
        ease: 'sine.inOut',
        repeat: -1,
        yoyo: true,
      });
    }
  }

  // ============================================================
  // 7. TESTIMONIALS — parallax depth + star fill stagger
  // ============================================================
  function initTestimonials() {
    if (!window.ScrollTrigger) return;
    if (!isMobile) {
      var featured = document.querySelector('#testimonials .lg\\:col-span-3');
      var sideCards = document.querySelectorAll('#testimonials .lg\\:col-span-2 > div');

      if (featured) {
        gsap.fromTo(featured,
          { y: 60 },
          {
            y: -30,
            ease: 'none',
            scrollTrigger: {
              trigger: '#testimonials',
              start: 'top bottom',
              end: 'bottom top',
              scrub: 1,
            },
          }
        );
      }

      sideCards.forEach(function (card) {
        gsap.fromTo(card,
          { y: 40 },
          {
            y: -60,
            ease: 'none',
            scrollTrigger: {
              trigger: '#testimonials',
              start: 'top bottom',
              end: 'bottom top',
              scrub: 1.5,
            },
          }
        );
      });
    }

    var starGroups = document.querySelectorAll('#testimonials .flex.gap-1');
    starGroups.forEach(function (group) {
      gsap.fromTo(group.children,
        { scale: 0, opacity: 0 },
        {
          scale: 1, opacity: 1,
          duration: 0.4,
          stagger: 0.08,
          ease: 'back.out(2)',
          scrollTrigger: { trigger: group, start: 'top 90%' },
        }
      );
    });
  }

  // ============================================================
  // 8. TRIAL / CTA SECTION — ambient glow drift + magnetic button
  // ============================================================
  function initTrialSection() {
    var trial = document.getElementById('trial');
    if (!trial) return;

    var blobs = trial.querySelectorAll('[class*="blur-["]');
    blobs.forEach(function (blob, i) {
      gsap.to(blob, {
        x: (i % 2 ? 60 : -60),
        y: (i % 2 ? -40 : 40),
        duration: 8 + i * 2,
        ease: 'sine.inOut',
        repeat: -1,
        yoyo: true,
      });
    });

    if (!isMobile) {
      var btn = trial.querySelector('a.bg-accent');
      if (btn) {
        var btnX = gsap.quickTo(btn, 'x', { duration: 0.4, ease: 'power2.out' });
        var btnY = gsap.quickTo(btn, 'y', { duration: 0.4, ease: 'power2.out' });
        btn.addEventListener('mousemove', function (e) {
          var r = btn.getBoundingClientRect();
          var x = e.clientX - (r.left + r.width / 2);
          var y = e.clientY - (r.top + r.height / 2);
          btnX(x * 0.3);
          btnY(y * 0.3);
        });
        btn.addEventListener('mouseleave', function () {
          btnX(0);
          btnY(0);
        });
      }
    }
  }

  // ============================================================
  // Boot when DOM ready
  // ============================================================
  function boot() {
    initHero();
    initScrollReveals();
    initRoleCards();
    initBentoCards();
    initPricing();
    initTestimonials();
    initTrialSection();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
