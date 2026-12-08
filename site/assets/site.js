/* Evans docs: the filter box on the Commands and Blocks pages, and a Copy
   button on every code block. Without JavaScript the box stays hidden and the
   code blocks are plain. */
(function () {
  "use strict";

  /* ——— Filter ———
     Narrows the entries, the index and the group cards to those whose name or
     text contains what was typed. Escape clears it and Enter jumps to the
     first entry left. */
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
    if (input.value) run();
  }

  /* ——— Site search ———
     The header's Search button, or "/" anywhere outside a text field, opens
     a dialog over search.json (written by the build: every page, section,
     command, block and release). Every word typed must appear in the title
     or the text; title matches rank first. Arrow keys move, Enter opens. */
  var openBtn = document.querySelector(".search-open");
  if (openBtn && window.HTMLDialogElement) {
    openBtn.hidden = false;
    var index = null, dlg = null, field, list, hits = [], active = 0;
    var esc = function (s) {
      return s.replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
    };
    var mark = function (text, words) {
      var out = esc(text);
      words.forEach(function (w) {
        if (!w) return;
        var re = new RegExp("(" + esc(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig");
        out = out.replace(re, "<mark>$1</mark>");
      });
      return out;
    };
    var snippet = function (text, words) {
      var low = text.toLowerCase(), at = -1;
      words.forEach(function (w) { var i = low.indexOf(w); if (i >= 0 && (at < 0 || i < at)) at = i; });
      if (at < 0) return text.slice(0, 110);
      var from = Math.max(0, at - 40);
      return (from ? "…" : "") + text.slice(from, from + 120) + (from + 120 < text.length ? "…" : "");
    };
    var score = function (e, q, words) {
      var t = e.t.toLowerCase(), x = e.x.toLowerCase(), s = 0;
      for (var i = 0; i < words.length; i++) {
        var w = words[i];
        if (t.indexOf(w) < 0 && x.indexOf(w) < 0) return 0;
      }
      var name = t.split("(")[0];
      if (name === q || t === q) s += 100;
      else if (t.indexOf(q) === 0) s += 70;
      else if (t.indexOf(q) >= 0) s += 50;
      words.forEach(function (w) { if (t.indexOf(w) >= 0) s += 10; });
      if (e.u.indexOf("#") < 0) s += 4;          // a whole page, over its parts
      return s + 1;
    };
    var render = function () {
      var q = field.value.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean);
      if (!index || !q) { list.innerHTML = ""; hits = []; return; }
      hits = index.map(function (e) { return { e: e, s: score(e, q, words) }; })
        .filter(function (h) { return h.s > 0; })
        .sort(function (a, b) { return b.s - a.s; })
        .slice(0, 30);
      active = 0;
      list.innerHTML = hits.length ? hits.map(function (h, i) {
        return '<li><a href="' + esc(h.e.u) + '" id="search-hit-' + i + '" role="option" aria-selected="' + (i === 0) + '">' +
          '<span class="search__title">' + mark(h.e.t, words) + '</span>' +
          '<span class="search__page">' + esc(h.e.p) + '</span>' +
          (h.e.x ? '<span class="search__text">' + mark(snippet(h.e.x, words), words) + '</span>' : "") +
          "</a></li>";
      }).join("") : '<li class="search__none">Nothing found</li>';
      field.setAttribute("aria-activedescendant", hits.length ? "search-hit-0" : "");
    };
    var move = function (d) {
      if (!hits.length) return;
      var items = list.querySelectorAll("a");
      items[active].setAttribute("aria-selected", "false");
      active = (active + d + hits.length) % hits.length;
      items[active].setAttribute("aria-selected", "true");
      items[active].scrollIntoView({ block: "nearest" });
      field.setAttribute("aria-activedescendant", items[active].id);
    };
    var build = function () {
      dlg = document.createElement("dialog");
      dlg.className = "search";
      dlg.setAttribute("aria-label", "Search the site");
      dlg.innerHTML = '<div class="search__box"><input type="search" placeholder="Commands, blocks, pages, releases" ' +
        'aria-label="Search the site" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="search-hits" />' +
        '<kbd>Esc</kbd></div><ul class="search__hits" id="search-hits" role="listbox"></ul>';
      document.body.appendChild(dlg);
      field = dlg.querySelector("input");
      list = dlg.querySelector("ul");
      field.addEventListener("input", render);
      field.addEventListener("keydown", function (e) {
        if (e.key === "ArrowDown") { move(1); e.preventDefault(); }
        else if (e.key === "ArrowUp") { move(-1); e.preventDefault(); }
        else if (e.key === "Enter" && hits.length) { list.querySelectorAll("a")[active].click(); e.preventDefault(); }
      });
      dlg.addEventListener("click", function (e) {
        if (e.target === dlg) dlg.close();                 // the backdrop
        else if (e.target.closest && e.target.closest("a")) dlg.close();
      });
      fetch("search.json").then(function (r) { return r.json(); }).then(function (d) { index = d; render(); },
        function () { list.innerHTML = '<li class="search__none">The search index did not load.</li>'; });
    };
    var open = function () {
      if (!dlg) build();
      dlg.showModal();
      field.select();
    };
    openBtn.addEventListener("click", open);
    document.addEventListener("keydown", function (e) {
      var t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); open(); }
    });
  }

  /* ——— Example plots (Commands) ———
     Each slot names an SVG the build drew from the example above it. It is
     fetched as it nears the screen and inlined, so the site's colour
     variables theme it. */
  var slots = [].slice.call(document.querySelectorAll(".ref__plot[data-plot]"));
  if (slots.length) {
    var fill = function (slot) {
      var url = slot.getAttribute("data-plot");
      slot.removeAttribute("data-plot");
      fetch(url).then(function (r) { return r.ok ? r.text() : ""; })
        .then(function (svg) { if (svg) { slot.innerHTML = svg; slot.classList.add("is-in"); } }, function () {});
    };
    if ("IntersectionObserver" in window) {
      var seen = new IntersectionObserver(function (items) {
        items.forEach(function (it) { if (it.isIntersecting) { seen.unobserve(it.target); fill(it.target); } });
      }, { rootMargin: "600px 0px" });
      slots.forEach(function (s) { seen.observe(s); });
    } else {
      slots.forEach(fill);
    }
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
