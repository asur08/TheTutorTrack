/**
 * Restrained entrance motion for TutorTrack landing page.
 * Single easing curve: cubic-bezier(0.22, 1, 0.36, 1) -> power3.out
 * Respects prefers-reduced-motion.
 */
(function () {
  'use strict';

  var nodes = document.querySelectorAll('.js-reveal');
  if (!nodes.length) return;

  if (typeof window.gsap === 'undefined' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    nodes.forEach(function (el) { el.style.opacity = '1'; });
    return;
  }

  var gsap = window.gsap;
  if (window.ScrollTrigger) gsap.registerPlugin(window.ScrollTrigger);

  // Hero elements: single subtle fade + 8px rise with 50ms stagger
  var heroItems = document.querySelectorAll('#hero .js-reveal');
  if (heroItems.length) {
    gsap.fromTo(heroItems,
      { opacity: 0, y: 8 },
      {
        opacity: 1,
        y: 0,
        duration: 0.42,
        stagger: 0.05,
        ease: 'power3.out',
        clearProps: 'transform'
      }
    );
  }

  // Below-the-fold sections: single clean reveal on scroll
  if (window.ScrollTrigger) {
    nodes.forEach(function (el) {
      if (el.closest('#hero')) return;
      gsap.fromTo(el,
        { opacity: 0, y: 8 },
        {
          opacity: 1,
          y: 0,
          duration: 0.38,
          ease: 'power3.out',
          clearProps: 'transform',
          scrollTrigger: {
            trigger: el,
            start: 'top 90%',
            once: true
          }
        }
      );
    });
  } else {
    nodes.forEach(function (el) { el.style.opacity = '1'; });
  }
})();
