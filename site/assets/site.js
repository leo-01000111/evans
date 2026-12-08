/* Evans docs: the filter box on the Commands and Blocks pages, and a Copy
   button on every code block. Without JavaScript the box stays hidden and the
   code blocks are plain. */
(function () {
  "use strict";

  /* ——— Filter ———
     Narrows the entries, the index and the group cards to those whose name or
     text contains what was typed. "/" focuses the box, Escape clears it and
     Enter jumps to the first entry left. */
  var box = document.querySelector(".ref-filter");
  if (box) {
    var input = box.querySelector("input");
    var count = box.querySelector(".ref-filter__count");
    var entries = [].map.call(document.querySelectorAll("article.ref"), function (el) {
      return { el: el, name: el.id.toLowerCase(), text: el.textContent.toLowerCase() };
    });
    var cards = [].slice.call(document.querySelectorAll("main .proj-section"));
    var rows = [].map.call(document.querySelectorAll(".ref-index dd"), function (dd) {
      return { dt: dd.previousElementSibling, dd: dd, links: [].slice.call(dd.querySelectorAll("a")) };
    });
    box.hidden = false;

    var run = function () {
      var q = input.value.trim().toLowerCase(), shown = 0, hit = {};
      entries.forEach(function (e) {
        var ok = !q || e.name.indexOf(q) >= 0 || e.text.indexOf(q) >= 0;
        e.el.hidden = !ok;
        if (ok) { shown++; hit[e.el.id] = true; }
      });
      cards.forEach(function (card) {
        if (card.querySelector(".ref-index")) return;
        var refs = card.querySelectorAll("article.ref");
        card.hidden = refs.length ? ![].some.call(refs, function (a) { return !a.hidden; }) : !!q;
      });
      rows.forEach(function (r) {
        var any = false;
        r.links.forEach(function (a) {
          var ok = !!hit[decodeURIComponent(a.getAttribute("href").slice(1))];
          a.hidden = !ok; any = any || ok;
        });
        r.dd.hidden = !any; if (r.dt) r.dt.hidden = !any;
      });
      count.textContent = q ? (shown ? shown + " of " + entries.length : "Nothing matches") : "";
    };
    input.addEventListener("input", run);
    input.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && input.value) { input.value = ""; run(); e.preventDefault(); }
      if (e.key === "Enter") {
        var first = entries.filter(function (x) { return !x.el.hidden; })[0];
        if (first) { location.hash = first.el.id; }
      }
    });
    document.addEventListener("keydown", function (e) {
      var t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault(); input.focus(); input.select();
      }
    });
    if (input.value) run();
  }

  /* ——— Copy buttons ——— */
  var copyText = function (text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () { return oldCopy(text); });
    }
    return oldCopy(text);
  };
  var oldCopy = function (text) {
    return new Promise(function (ok, fail) {
      var t = document.createElement("textarea");
      t.value = text; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;left:0;opacity:0";
      document.body.appendChild(t); t.focus({ preventScroll: true }); t.select();
      try { document.execCommand("copy") ? ok() : fail(); } catch (err) { fail(err); }
      document.body.removeChild(t);
    });
  };
  [].forEach.call(document.querySelectorAll("main pre"), function (pre) {
    var wrap = document.createElement("div");
    wrap.className = "code-block";
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);
    var b = document.createElement("button");
    b.type = "button"; b.className = "code-copy"; b.textContent = "Copy";
    b.setAttribute("aria-label", "Copy this code");
    b.addEventListener("click", function () {
      copyText(pre.textContent.replace(/\n$/, "")).then(function () {
        b.textContent = "Copied"; b.classList.add("is-done");
      }, function () {
        /* No clipboard access: select the code so Ctrl+C copies it. */
        var range = document.createRange(), sel = getSelection();
        range.selectNodeContents(pre); sel.removeAllRanges(); sel.addRange(range);
        b.textContent = "Press Ctrl+C";
      });
      clearTimeout(b._t);
      b._t = setTimeout(function () { b.textContent = "Copy"; b.classList.remove("is-done"); }, 1600);
    });
    wrap.appendChild(b);
  });
})();
