/* Old names kept so pages that still call them keep working.
   The numbers and rows are already correct in the page, so nothing here moves,
   plays a sound or changes what is on screen. */
(function (window) {
  'use strict';
  function nothing() {}
  window.TutorTrackWin = {
    playWinSound: nothing,
    triggerWinConfetti: nothing,
    triggerHankoStamp: nothing,
    animateOdometer: function (el, from, to, prefix, suffix) {
      if (el) el.textContent = (prefix || '') + Number(to).toLocaleString('en-IN') + (suffix || '');
    },
    triggerDominoCheck: function (items, onComplete) {
      (items || []).forEach(function (item) { item.checked = true; });
      if (onComplete) onComplete();
    }
  };
})(window);
