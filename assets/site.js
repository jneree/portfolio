(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Top bar border once scrolled
  const top = $(".top");
  const onScroll = () => top && top.classList.toggle("scrolled", scrollY > 8);
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // Mobile menu
  const menuBtn = $(".menu-btn");
  const setMenu = (open) => {
    top.classList.toggle("open", open);
    menuBtn.setAttribute("aria-expanded", String(open));
  };
  menuBtn?.addEventListener("click", () => setMenu(!top.classList.contains("open")));
  $$(".nav a").forEach((a) => a.addEventListener("click", () => setMenu(false)));
  document.addEventListener("click", (e) => { if (!top.contains(e.target)) setMenu(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") setMenu(false); });
  matchMedia("(min-width: 901px)").addEventListener("change", (e) => { if (e.matches) setMenu(false); });

  // Highlight the current section in the nav
  const links = new Map($$(".nav a").map((a) => [a.hash.slice(1), a]));
  const spy = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      links.forEach((a) => a.classList.remove("on"));
      links.get(e.target.id)?.classList.add("on");
    });
  }, { rootMargin: "-45% 0px -50% 0px" });
  $$("[data-section]").forEach((s) => spy.observe(s));

  // Looping videos: load and play only while visible
  const loops = new IntersectionObserver((entries) => {
    entries.forEach(({ target: v, isIntersecting }) => {
      if (isIntersecting) {
        if (!v.src) v.src = v.dataset.src;
        if (!reduceMotion) v.play().catch(() => {});
      } else {
        v.pause();
      }
    });
  }, { rootMargin: "200px 0px" });
  $$("video.loop").forEach((v) => loops.observe(v));

  // Strip arrows
  $$(".strip-wrap").forEach((wrap) => {
    const strip = $(".strip", wrap);
    const prev = $(".prev", wrap);
    const next = $(".next", wrap);
    const update = () => {
      prev.disabled = strip.scrollLeft < 8;
      next.disabled = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 8;
    };
    const step = (dir) => strip.scrollBy({ left: dir * strip.clientWidth * 0.8, behavior: reduceMotion ? "auto" : "smooth" });
    prev.addEventListener("click", () => step(-1));
    next.addEventListener("click", () => step(1));
    strip.addEventListener("scroll", update, { passive: true });
    addEventListener("resize", update);
    update();
  });

  // Photo rows: arrows, a position count ("1–3 of 9"), and dragging with the mouse
  const rows = $$("[data-row]").map((row) => {
    const strip = $(".strip", row);
    const prev = $(".arrow.prev", row);
    const next = $(".arrow.next", row);
    const count = $(".row-count", row);
    const tiles = $$(".tile", strip);
    const update = () => {
      if (!strip.clientWidth) return;
      const max = strip.scrollWidth - strip.clientWidth;
      row.classList.toggle("fits", max < 8);
      prev.disabled = strip.scrollLeft < 8;
      next.disabled = strip.scrollLeft > max - 8;
      if (!count) return;
      if (max < 8) { count.textContent = count.dataset.label; return; }
      // Tiles whose middle is on screen
      const seen = tiles.map((t, i) => {
        const r = t.getBoundingClientRect();
        const mid = r.left + r.width / 2;
        return mid > 0 && mid < innerWidth ? i + 1 : 0;
      }).filter(Boolean);
      if (seen.length) {
        const a = seen[0], b = seen[seen.length - 1];
        count.textContent = (a === b ? a : `${a}–${b}`) + ` of ${tiles.length}`;
      }
    };
    const step = (dir) => strip.scrollBy({ left: dir * strip.clientWidth * 0.7, behavior: reduceMotion ? "auto" : "smooth" });
    prev.addEventListener("click", () => step(-1));
    next.addEventListener("click", () => step(1));
    strip.addEventListener("scroll", update, { passive: true });

    // Drag with the mouse; a drag must not open the photo
    let x0 = 0, s0 = 0, down = false, moved = false;
    strip.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      down = true; moved = false; x0 = e.clientX; s0 = strip.scrollLeft;
      e.preventDefault();
    });
    addEventListener("mousemove", (e) => {
      if (!down) return;
      const dx = e.clientX - x0;
      if (!moved && Math.abs(dx) < 5) return;
      moved = true;
      strip.classList.add("dragging");
      strip.scrollLeft = s0 - dx;
    });
    addEventListener("mouseup", () => {
      if (!down) return;
      down = false;
      // Let the click that follows a drag pass before photos become clickable again
      setTimeout(() => { strip.classList.remove("dragging"); moved = false; }, 0);
    });
    strip.addEventListener("click", (e) => {
      if (moved) { e.preventDefault(); e.stopPropagation(); }
    }, true);
    return update;
  });
  function refreshRows() { rows.forEach((update) => update()); }
  addEventListener("resize", refreshRows);
  addEventListener("load", refreshRows);
  refreshRows();

  // Company cards: open one at a time
  const cards = $$("[data-card]");
  const setCard = (card, open) => {
    card.toggleAttribute("data-open", open);
    $(".card-body", card).hidden = !open;
    $(".card-face", card).setAttribute("aria-expanded", String(open));
    $(".cta", card).textContent = open ? "Close" : "Open project";
    refreshRows();
  };
  cards.forEach((card) => {
    $(".card-face", card).addEventListener("click", () => {
      const open = !card.hasAttribute("data-open");
      // Closing an open card above this one makes the page much shorter. Keep this
      // card where it was on screen so the page doesn't jump, then open it.
      const before = card.getBoundingClientRect().top;
      cards.forEach((c) => { if (c !== card) setCard(c, false); });
      const shift = card.getBoundingClientRect().top - before;
      if (Math.abs(shift) > 1) window.scrollTo({ top: scrollY + shift, behavior: "instant" });
      setCard(card, open);
      if (open || card.getBoundingClientRect().top < 0) {
        card.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
      }
    });
  });

  // Company links in the story open their card
  $$('a.co[href^="#"]').forEach((a) => {
    a.addEventListener("click", (e) => {
      const card = document.getElementById(a.hash.slice(1));
      if (!card || !card.hasAttribute("data-card")) return;
      e.preventDefault();
      if (!card.hasAttribute("data-open")) $(".card-face", card).click();
      else card.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
    });
  });

  // Hint that the cards open: when the stack first comes into view, each card
  // opens a little to show the start of its story, then closes, one after the other.
  cards.forEach((card) => {
    $(".card-peek", card).addEventListener("click", () => $(".card-face", card).click());
  });
  if (cards.length > 1 && !reduceMotion) {
    const hint = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      hint.disconnect();
      if (cards.some((c) => c.hasAttribute("data-open"))) return;
      cards.forEach((card, i) => {
        setTimeout(() => card.classList.add("hint"), 250 + i * 420);
        setTimeout(() => card.classList.remove("hint"), 250 + i * 420 + 1100);
      });
    }, { rootMargin: "0px 0px -25% 0px" });
    hint.observe(cards[1]);
  }

  // Stages inside a card: all open at first, each one closes and opens on its own
  $$("[data-stage]").forEach((stage) => {
    $(".stage-head", stage).addEventListener("click", () => {
      const open = !stage.hasAttribute("data-open");
      stage.toggleAttribute("data-open", open);
      $(".stage-body", stage).hidden = !open;
      $(".stage-head", stage).setAttribute("aria-expanded", String(open));
      refreshRows();
    });
  });

  // YouTube: load the player only on click
  $$(".yt-play").forEach((b) => {
    b.addEventListener("click", () => {
      const f = document.createElement("div");
      f.className = "yt-frame";
      f.innerHTML = `<iframe src="https://www.youtube-nocookie.com/embed/${b.dataset.yt}?autoplay=1&rel=0" title="${b.getAttribute("aria-label")}" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>`;
      b.replaceWith(f);
    });
  });

  // Lightbox
  const lb = $(".lb");
  if (!lb) return;
  const stage = $(".lb-stage", lb);
  let group = [];
  let idx = 0;

  const show = (i) => {
    idx = (i + group.length) % group.length;
    const d = group[idx].dataset;
    stage.innerHTML = "";
    let el;
    if (d.lb === "vid") {
      el = document.createElement("video");
      Object.assign(el, { src: d.src, poster: d.poster, controls: true, loop: true, muted: true, playsInline: true, autoplay: true });
    } else {
      el = document.createElement("img");
      el.src = d.src;
      el.srcset = d.srcset;
      el.sizes = "100vw";
      el.width = +d.w;
      el.height = +d.h;
      el.alt = d.cap || "";
    }
    stage.append(el);
    $(".lb-t", lb).textContent = d.cap || "";
    $(".lb-n", lb).textContent = group.length > 1 ? `${idx + 1} / ${group.length}` : "";
    lb.classList.toggle("single", group.length < 2);
  };

  document.addEventListener("click", (e) => {
    const z = e.target.closest(".zoom");
    if (!z) return;
    const gallery = z.closest("[data-gallery]");
    group = gallery ? $$(".zoom", gallery) : [z];
    lb.showModal();
    show(group.indexOf(z));
  });
  $(".lb-close", lb).addEventListener("click", () => lb.close());
  $(".lb-prev", lb).addEventListener("click", () => show(idx - 1));
  $(".lb-next", lb).addEventListener("click", () => show(idx + 1));
  lb.addEventListener("click", (e) => { if (e.target === lb || e.target === stage) lb.close(); });
  lb.addEventListener("close", () => { stage.innerHTML = ""; });
  lb.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") show(idx - 1);
    if (e.key === "ArrowRight") show(idx + 1);
  });
  let x0 = null;
  lb.addEventListener("pointerdown", (e) => { x0 = e.clientX; });
  lb.addEventListener("pointerup", (e) => {
    if (x0 === null) return;
    const dx = e.clientX - x0;
    x0 = null;
    if (Math.abs(dx) > 50 && group.length > 1) show(idx + (dx < 0 ? 1 : -1));
  });
})();
