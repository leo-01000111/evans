/* Evans docs: the filter box on the Commands and Blocks pages, the site
   search and where it lands, the example plots, and a Copy button on every
   code block. Without JavaScript the box stays hidden and the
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
      return { el: el, name: el.dataset.ref.toLowerCase(), text: el.textContent.toLowerCase() };
    });
    var cards = [].slice.call(document.querySelectorAll("main .proj-section"));
    var rows = [].map.call(document.querySelectorAll(".ref-index dd"), function (dd) {
      return { dt: dd.previousElementSibling, dd: dd, links: [].slice.call(dd.querySelectorAll("a")) };
    });
    box.hidden = false;
    var names = entries.length ? [] : [].slice.call(document.querySelectorAll(".ref-index dd a"));

    /* The help index has only names: each links to its own page. */
    var pick = function (q) {
      var shown = names.filter(function (a) {
        a.hidden = a.textContent.toLowerCase().indexOf(q) < 0;
        return !a.hidden;
      });
      rows.forEach(function (r) {
        var any = r.links.some(function (a) { return !a.hidden; });
        r.dd.hidden = !any; if (r.dt) r.dt.hidden = !any;
      });
      cards.forEach(function (card) { if (!card.querySelector(".ref-index")) card.hidden = !!q; });
      count.textContent = q ? (shown.length ? shown.length + " of " + names.length : "Nothing matches") : "";
      return shown;
    };
    var run = function () {
      var q = input.value.trim().toLowerCase(), shown = 0, hit = {};
      if (names.length) { pick(q); return; }
      entries.forEach(function (e) {
        var ok = !q || e.name.indexOf(q) >= 0 || e.text.indexOf(q) >= 0;
        e.el.hidden = !ok;
        if (ok) { shown++; hit[e.el.dataset.ref] = true; }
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
        if (names.length) {
          var q = input.value.trim().toLowerCase(), left = q ? pick(q) : [];
          var best = left.filter(function (a) { return a.textContent.toLowerCase() === q; })[0] || left[0];
          if (best) location.href = best.href;
          return;
        }
        var first = entries.filter(function (x) { return !x.el.hidden; })[0];
        if (first) { location.hash = first.el.dataset.ref; }
      }
    });
    if (input.value) run();
  }

  /* ——— Site search ———
     The header's Search button, or "/" anywhere outside a text field, opens
     a dialog over Pagefind's index (written by the build into pagefind/).
     Pagefind finds and ranks; this lists its results, a page's matching
     sections first and named ones before the rest. Arrow keys move, Enter
     opens. A section's "-title" anchor (build.py, heading_ids) is opened as
     the section itself. */
  var openBtn = document.querySelector(".search-open");
  if (openBtn && window.HTMLDialogElement) {
    openBtn.hidden = false;
    var base = new URL("..", document.currentScript.src);    // the site, from help/ too
    var engine = null, dlg = null, field, list, hits = [], active = 0;
    var esc = function (s) {
      return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
    };
    var target = function (url) { return url.replace(/-title$/, ""); };
    var tidy = function (title) { return String(title || "").replace(/\s*#\s*$/, ""); };
    var load = function () {
      if (!engine) {
        engine = import(new URL("pagefind/pagefind.js", base).href).then(function (pf) {
          return pf.options({ baseUrl: base.pathname, excerptLength: 16 }).then(function () { pf.init(); return pf; });
        });
      }
      return engine;
    };
    var flatten = function (pages, q) {
      var out = [];
      pages.forEach(function (d) {
        var section = (d.meta && d.meta.section) || "";
        var subs = (d.sub_results || []).filter(function (s) { return s.url.indexOf("#") >= 0; });
        subs.sort(function (a, b) {
          var na = tidy(a.title).toLowerCase(), nb = tidy(b.title).toLowerCase();
          var sa = na.split("(")[0] === q ? 2 : na.indexOf(q) >= 0 ? 1 : 0;
          var sb = nb.split("(")[0] === q ? 2 : nb.indexOf(q) >= 0 ? 1 : 0;
          return sb - sa;
        });
        if (!subs.length) out.push({ title: d.meta.title, section: section, url: d.url, text: d.excerpt });
        subs.slice(0, 4).forEach(function (s) {
          out.push({ title: tidy(s.title), section: section, url: target(s.url), text: s.excerpt });
        });
      });
      // Named matches from any page before the rest.
      return out.map(function (h, i) { return { h: h, i: i }; }).sort(function (a, b) {
        var ta = a.h.title.toLowerCase(), tb = b.h.title.toLowerCase();
        var sa = ta.split("(")[0] === q ? 2 : ta.indexOf(q) >= 0 ? 1 : 0;
        var sb = tb.split("(")[0] === q ? 2 : tb.indexOf(q) >= 0 ? 1 : 0;
        return sb - sa || a.i - b.i;
      }).map(function (x) { return x.h; }).slice(0, 30);
    };
    var show = function () {
      active = 0;
      list.innerHTML = hits.length ? hits.map(function (h, i) {
        return '<li><a href="' + esc(h.url) + '" id="search-hit-' + i + '" role="option" aria-selected="' + (i === 0) + '">' +
          '<span class="search__title">' + esc(h.title) + '</span>' +
          '<span class="search__page">' + esc(h.section) + '</span>' +
          (h.text ? '<span class="search__text">' + h.text + '</span>' : "") +   // Pagefind's excerpt: escaped, with <mark>
          "</a></li>";
      }).join("") : '<li class="search__none">Nothing found</li>';
      field.setAttribute("aria-activedescendant", hits.length ? "search-hit-0" : "");
    };
    var run = function () {
      var q = field.value.trim();
      if (!q) { hits = []; list.innerHTML = ""; return; }
      load().then(function (pf) { return pf.debouncedSearch(q, {}, 120); }).then(function (search) {
        if (!search) return;                                  // a newer search took over
        return Promise.all(search.results.slice(0, 12).map(function (r) { return r.data(); }))
          .then(function (pages) {
            if (field.value.trim() !== q) return;
            hits = flatten(pages, q.toLowerCase());
            show();
          });
      }).catch(function () { list.innerHTML = '<li class="search__none">The search did not load.</li>'; });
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
      field.addEventListener("input", run);
      field.addEventListener("keydown", function (e) {
        if (e.key === "ArrowDown") { move(1); e.preventDefault(); }
        else if (e.key === "ArrowUp") { move(-1); e.preventDefault(); }
        else if (e.key === "Enter" && hits.length) { list.querySelectorAll("a")[active].click(); e.preventDefault(); }
      });
      dlg.addEventListener("click", function (e) {
        if (e.target === dlg) dlg.close();                 // the backdrop
        else if (e.target.closest && e.target.closest("a")) {
          var a = e.target.closest("a");
          try { sessionStorage.setItem("evans-found", field.value.trim()); } catch (err) { /* private mode */ }
          dlg.close();
          // The same spot again: no hashchange, so land here.
          if (a.pathname === location.pathname && a.hash === location.hash) setTimeout(land, 0);
        }
      });
      load();
    };
    var open = function () {
      if (!dlg) build();
      dlg.showModal();
      field.select();
    };
    // The header's button and its copy in the pinned bar (made later, by build.py's script).
    document.addEventListener("click", function (e) {
      if (e.target.closest && e.target.closest(".search-open")) open();
    });
    document.addEventListener("keydown", function (e) {
      var t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
      if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); open(); }
    });
  }

  /* ——— Landing from a search ———
     A result opened from the search scrolls to its entry and flashes it. On
     Commands and Blocks the filter takes the query too, unless that would
     hide the entry (Pagefind matches word stems, the filter only text). */
  function land() {
    var q = null;
    try { q = sessionStorage.getItem("evans-found"); sessionStorage.removeItem("evans-found"); } catch (err) { /* private mode */ }
    if (q === null || !location.hash) return;
    var spot = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (!spot) return;
    var entry = spot.closest("article.ref") || spot.closest(".proj-section") || spot;
    var filter = document.querySelector(".ref-filter:not([hidden]) input");
    if (filter && q && entry.matches("article.ref")) {
      filter.value = q;
      filter.dispatchEvent(new Event("input"));
      if (entry.hidden) { filter.value = ""; filter.dispatchEvent(new Event("input")); }
    }
    spot.scrollIntoView({ block: "start" });
    entry.classList.remove("is-found");
    void entry.offsetWidth;                                   // restart the flash
    entry.classList.add("is-found");
  }
  land();
  window.addEventListener("hashchange", land);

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
  /* The one copy on the site: download.js's checksum button uses it too. */
  window.evansCopy = copyText;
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
