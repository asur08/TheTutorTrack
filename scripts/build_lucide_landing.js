#!/usr/bin/env node
// Builds static/js/vendor/lucide-landing.min.js: a tiny copy of Lucide with
// only the icons the landing page uses, so phones don't download and parse
// the full 300 KB icon set on the first page most visitors see.
//
// Run after adding an icon to templates/landing.html or base_public.html:
//   node scripts/build_lucide_landing.js
// tests/test_seo_routes.py checks that every icon on the landing page is in it.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ICONS = [
  'arrow-right', 'book-open', 'building-2', 'graduation-cap', 'send',
  'loader', 'mail', 'menu', 'users',
];

const root = path.join(__dirname, '..');
const full = fs.readFileSync(path.join(root, 'static/js/vendor/lucide.min.js'), 'utf8');
const ctx = {};
ctx.globalThis = ctx;
ctx.self = ctx;
vm.createContext(ctx);
vm.runInContext(full, ctx);
const version = (full.match(/lucide v([\d.]+)/) || [])[1] || 'unknown';

const pascal = (n) => n.replace(/(\w)(\w*)(_|-|\s*)/g, (m, a, b) => a.toUpperCase() + b.toLowerCase());
const icons = {};
for (const name of ICONS) {
  const node = ctx.lucide.icons[pascal(name)];
  if (!node) throw new Error(`Unknown Lucide icon: ${name}`);
  icons[pascal(name)] = node;
}

const out = `/**
 * @license lucide v${version} - ISC (subset built by scripts/build_lucide_landing.js)
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */
(function () {
  "use strict";
  var icons = ${JSON.stringify(icons)};
  function el(tag, attrs, children) {
    var node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs).forEach(function (k) { node.setAttribute(k, String(attrs[k])); });
    (children || []).forEach(function (c) { node.appendChild(el(c[0], c[1], c[2])); });
    return node;
  }
  function pascal(n) {
    return n.replace(/(\\w)(\\w*)(_|-|\\s*)/g, function (m, a, b) { return a.toUpperCase() + b.toLowerCase(); });
  }
  function createIcons() {
    document.querySelectorAll("[data-lucide]").forEach(function (t) {
      var name = t.getAttribute("data-lucide");
      var icon = icons[pascal(name)];
      if (!icon || !t.parentNode) return;
      var own = {};
      Array.prototype.forEach.call(t.attributes, function (a) { own[a.name] = a.value; });
      var attrs = Object.assign({}, icon[1], { "data-lucide": name }, own);
      var cls = ["lucide", "lucide-" + name].concat((own["class"] || "").split(" "))
        .map(function (c) { return c.trim(); })
        .filter(function (c, i, all) { return c && all.indexOf(c) === i; });
      attrs["class"] = cls.join(" ");
      t.parentNode.replaceChild(el(icon[0], attrs, icon[2]), t);
    });
  }
  window.lucide = { createIcons: createIcons, icons: icons };
})();
`;
fs.writeFileSync(path.join(root, 'static/js/vendor/lucide-landing.min.js'), out);
console.log(`Wrote lucide-landing.min.js with ${ICONS.length} icons (${out.length} bytes)`);
