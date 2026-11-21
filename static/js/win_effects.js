/**
 * TutorTrack AI - Win Micro-Interactions & Tactile Feedback Engine
 * Inspired by Build With Omar: "Make doing a task feel like a win"
 * Features:
 *  - Canvas Confetti (Japanese Colour Dictionary Palette)
 *  - Web Audio API Sound Synthesizer (Zero asset dependencies, zero network latency)
 *  - Numeric Odometer Roll Animation
 *  - Japanese Hanko Wax Stamp (済 / COMPLETED)
 *  - Domino Cascading Checkmark Wave
 */

(function (window) {
  'use strict';

  // --- 1. Synthesized Audio (Web Audio API) ---
  let audioCtx = null;

  function getAudioContext() {
    if (!audioCtx && (window.AudioContext || window.webkitAudioContext)) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      audioCtx = new AudioCtx();
    }
    if (audioCtx && audioCtx.state === 'suspended') {
      audioCtx.resume();
    }
    return audioCtx;
  }

  function playWinSound(type = 'win') {
    try {
      const ctx = getAudioContext();
      if (!ctx) return;

      const now = ctx.currentTime;

      if (type === 'win' || type === 'success') {
        // Melodic 3-note ascending victory chime (E5, G#5, B5)
        const notes = [659.25, 830.61, 987.77];
        notes.forEach((freq, idx) => {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = 'sine';
          osc.frequency.setValueAtTime(freq, now + idx * 0.08);

          gain.gain.setValueAtTime(0.001, now + idx * 0.08);
          gain.gain.exponentialRampToValueAtTime(0.12, now + idx * 0.08 + 0.02);
          gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.08 + 0.45);

          osc.connect(gain);
          gain.connect(ctx.destination);

          osc.start(now + idx * 0.08);
          osc.stop(now + idx * 0.08 + 0.5);
        });
      } else if (type === 'coin' || type === 'paid') {
        // Crisp metallic ping / fee settlement chime (1200Hz + 2400Hz harmonics)
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(1318.51, now); // E6
        osc.frequency.exponentialRampToValueAtTime(1975.53, now + 0.08); // B6

        gain.gain.setValueAtTime(0.15, now);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.35);

        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.4);
      } else if (type === 'stamp') {
        // Low-frequency tactile thud (hanko impact)
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(160, now);
        osc.frequency.exponentialRampToValueAtTime(45, now + 0.09);

        gain.gain.setValueAtTime(0.2, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.12);

        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.15);
      } else if (type === 'pop') {
        // Delicate bubble pop
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(400, now);
        osc.frequency.exponentialRampToValueAtTime(950, now + 0.05);

        gain.gain.setValueAtTime(0.08, now);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.08);

        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.1);
      }
    } catch (_) {
      // Audio is non-blocking and fails gracefully if blocked by autoplay restrictions
    }
  }

  // --- 2. Canvas Confetti (Japanese Colour Palette) ---
  const PALETTE = [
    '#FD550A', // Mandarin Orange
    '#015D47', // Forest Green
    '#E0F534', // Crest Yellow
    '#FAF9F5', // Washi White
    '#FF7E40', // Coral Orange
    '#028564'  // Pine Emerald
  ];

  function triggerWinConfetti(originX, originY, count = 55) {
    playWinSound('win');

    const canvas = document.createElement('canvas');
    canvas.style.position = 'fixed';
    canvas.style.inset = '0';
    canvas.style.width = '100vw';
    canvas.style.height = '100vh';
    canvas.style.pointerEvents = 'none';
    canvas.style.zIndex = '99999';
    document.body.appendChild(canvas);

    const ctx = canvas.getContext('2d');
    const dpr = window.devicePixelRatio || 1;
    canvas.width = window.innerWidth * dpr;
    canvas.height = window.innerHeight * dpr;
    ctx.scale(dpr, dpr);

    const startX = originX !== undefined ? originX : window.innerWidth / 2;
    const startY = originY !== undefined ? originY : window.innerHeight / 2;

    const particles = [];
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 4 + Math.random() * 8;
      particles.push({
        x: startX,
        y: startY,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 2.5,
        size: 5 + Math.random() * 5,
        color: PALETTE[Math.floor(Math.random() * PALETTE.length)],
        rotation: Math.random() * 360,
        rotationSpeed: (Math.random() - 0.5) * 16,
        alpha: 1,
        shape: Math.random() > 0.5 ? 'rect' : 'circle'
      });
    }

    let start = null;
    const duration = 1400; // ms

    function animate(timestamp) {
      if (!start) start = timestamp;
      const progress = (timestamp - start) / duration;

      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        p.x += p.vx;
        p.y += p.vy;
        p.vy += 0.28; // Gravity
        p.vx *= 0.98; // Air resistance
        p.rotation += p.rotationSpeed;
        p.alpha = Math.max(0, 1 - progress * 1.15);

        ctx.save();
        ctx.globalAlpha = p.alpha;
        ctx.translate(p.x, p.y);
        ctx.rotate((p.rotation * Math.PI) / 180);
        ctx.fillStyle = p.color;

        if (p.shape === 'rect') {
          ctx.fillRect(-p.size / 2, -p.size / 4, p.size, p.size / 2);
        } else {
          ctx.beginPath();
          ctx.arc(0, 0, p.size / 2, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      }

      if (progress < 1) {
        requestAnimationFrame(animate);
      } else {
        if (canvas.parentNode) {
          canvas.parentNode.removeChild(canvas);
        }
      }
    }

    requestAnimationFrame(animate);
  }

  // --- 3. Dynamic Numeric Odometer Roll ---
  function animateOdometer(element, startVal, endVal, prefix = '', suffix = '', duration = 800) {
    if (!element) return;
    const startTime = performance.now();
    const isCurrency = prefix.includes('₹') || element.textContent.includes('₹');

    function update(now) {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      // Ease-out expo
      const ease = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
      const current = Math.round(startVal + (endVal - startVal) * ease);

      if (isCurrency && !prefix.includes('₹')) {
        element.textContent = '₹' + current.toLocaleString('en-IN') + suffix;
      } else {
        element.textContent = prefix + current.toLocaleString('en-IN') + suffix;
      }

      if (progress < 1) {
        requestAnimationFrame(update);
      }
    }

    requestAnimationFrame(update);
  }

  // --- 4. Japanese Hanko Stamp (済 / Completed) ---
  function triggerHankoStamp(containerElement, label = '済') {
    if (!containerElement) return;
    playWinSound('stamp');

    const stamp = document.createElement('div');
    stamp.className = 'hanko-seal-stamp';
    stamp.innerHTML = `
      <div class="hanko-seal-inner">
        <span class="hanko-seal-text">${label}</span>
      </div>
    `;

    // Slight random rotation for organic artisan feel (-10deg to +10deg)
    const rot = (Math.random() * 20 - 10).toFixed(1);
    stamp.style.setProperty('--hanko-rotation', `${rot}deg`);

    containerElement.style.position = 'relative';
    containerElement.appendChild(stamp);

    // Trigger ink ring ripple
    triggerWinConfetti(
      containerElement.getBoundingClientRect().left + containerElement.offsetWidth / 2,
      containerElement.getBoundingClientRect().top + containerElement.offsetHeight / 2,
      25
    );
  }

  // --- 5. Domino Wave Cascading Checklist ---
  function triggerDominoCheck(items, onComplete) {
    if (!items || items.length === 0) return;
    let completedCount = 0;

    items.forEach((item, index) => {
      setTimeout(() => {
        if (typeof item === 'function') {
          item();
        } else if (item instanceof HTMLInputElement && item.type === 'checkbox') {
          item.checked = true;
          item.dispatchEvent(new Event('change', { bubbles: true }));
        }

        // Add pop wave class if element
        const el = item instanceof HTMLElement ? item : null;
        if (el) {
          el.classList.add('win-item-pop');
          setTimeout(() => el.classList.remove('win-item-pop'), 400);
        }

        playWinSound('pop');
        completedCount++;

        if (completedCount === items.length) {
          setTimeout(() => {
            playWinSound('win');
            if (typeof onComplete === 'function') onComplete();
          }, 120);
        }
      }, index * 45); // 45ms domino delay
    });
  }

  // Expose to window
  window.TutorTrackWin = {
    playWinSound,
    triggerWinConfetti,
    animateOdometer,
    triggerHankoStamp,
    triggerDominoCheck
  };
})(window);
