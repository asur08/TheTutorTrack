/*
 * Small page actions, wired with data- attributes.
 *
 * The site's security policy (app/__init__.py) blocks inline onclick= and
 * onsubmit= code, so confirm prompts, copy buttons and the print button used
 * to do nothing (improvement plan A5). Pages now mark elements instead:
 *
 *   <form data-confirm="Remove this teacher?">      asks before submitting
 *   <button data-copy="https://...">                 copies the text
 *   <button data-copy-from="#invite-link">           copies an input's value
 *   <button data-print>                              prints the page
 *   <input data-uppercase>                           types in capitals
 *   <button data-command-palette>                    opens the search box
 */
(function () {
  "use strict";

  document.addEventListener(
    "submit",
    function (event) {
      var form = event.target;
      if (!(form instanceof HTMLFormElement)) return;
      var message = form.getAttribute("data-confirm");
      if (message && !window.confirm(message)) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    },
    true
  );

  function copyText(text, button) {
    function done() {
      if (!button) return;
      if (button.getAttribute("data-copying") === "1") return;
      var original = button.innerHTML;
      button.setAttribute("data-copying", "1");
      button.textContent = button.getAttribute("data-copied-text") || "Copied!";
      window.setTimeout(function () {
        button.innerHTML = original;
        button.removeAttribute("data-copying");
      }, 2000);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () {
        window.prompt("Copy this:", text);
      });
    } else {
      window.prompt("Copy this:", text);
    }
  }

  document.addEventListener("click", function (event) {
    var el = event.target.closest(
      "[data-copy], [data-copy-from], [data-print], [data-command-palette]"
    );
    if (!el) return;
    if (el.hasAttribute("data-print")) {
      event.preventDefault();
      window.print();
    } else if (el.hasAttribute("data-command-palette")) {
      if (window.openCommandPalette) window.openCommandPalette();
    } else if (el.hasAttribute("data-copy-from")) {
      event.preventDefault();
      var source = document.querySelector(el.getAttribute("data-copy-from"));
      if (source) copyText(source.value || source.textContent || "", el);
    } else {
      event.preventDefault();
      copyText(el.getAttribute("data-copy") || "", el);
    }
  });

  document.addEventListener("input", function (event) {
    var input = event.target;
    if (input && input.hasAttribute && input.hasAttribute("data-uppercase")) {
      var start = input.selectionStart;
      var end = input.selectionEnd;
      input.value = input.value.toUpperCase();
      if (start !== null && input.setSelectionRange) input.setSelectionRange(start, end);
    }
  });
})();
