// Opening of the new top (preview.html): one timeline where each step starts
// before the last one ends. Avatar fades in, the headline rises line by line out
// of its masks, the number pills pop in, the story arrives word by word out of a
// soft blur with the company logos after it, then the video card rises.
// Also: the top bar hides while the top is in view, the video drifts a little
// on scroll, and company icons wiggle on hover. Plain Web Animations.
(() => {
  const root = document.documentElement;
  const hero = document.querySelector(".hero2");
  const show = () => root.classList.remove("is-intro");
  if (!hero) return show();
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const EASE = {
    soft: "cubic-bezier(.5, 1, .89, 1)",     // power1.out
    out: "cubic-bezier(.25, 1, .5, 1)",      // power3.out
    strong: "cubic-bezier(.22, 1, .36, 1)",  // power4.out
    back: "cubic-bezier(.34, 1.8, .64, 1)",  // back.out(2)
  };
  const play = (el, frames, o) =>
    el.animate(frames, { fill: "backwards", easing: o.easing, delay: o.at * 1000, duration: o.dur * 1000 });

  // ---- Top bar: tucked away until the headline has scrolled past
  const top = document.querySelector(".top");
  const title = hero.querySelector(".h-title");
  const tuck = () => {
    const past = title.getBoundingClientRect().bottom < 0;
    top.classList.toggle("tucked", !past && !top.classList.contains("open"));
  };
  addEventListener("scroll", tuck, { passive: true });
  tuck();

  // ---- Video card: a slow drift against the scroll
  const media = hero.querySelector(".h-media");
  const video = media && media.querySelector("video");
  if (video && !reduce) {
    let ticking = false;
    const drift = () => {
      ticking = false;
      const r = media.getBoundingClientRect();
      const p = (r.top + r.height / 2 - innerHeight / 2) / innerHeight; // -1 … 1 around the middle
      video.style.transform = `translateY(${Math.max(-1, Math.min(1, p)) * -5}%)`;
    };
    addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(drift); } }, { passive: true });
    drift();
  }

  // ---- Company icons wiggle on hover
  if (matchMedia("(hover: hover) and (pointer: fine)").matches && !reduce) {
    hero.querySelectorAll(".co").forEach((a) => {
      const icon = a.querySelector(".co-icon");
      a.addEventListener("mouseenter", () => icon.animate(
        [{ transform: "rotate(0)" }, { transform: "rotate(-14deg)" }, { transform: "rotate(10deg)" },
         { transform: "rotate(-4deg)" }, { transform: "rotate(0)" }], { duration: 500 }));
    });
  }

  if (reduce || !Element.prototype.animate) return show();

  // ---- Story: split into words; company links and serif words stay whole
  const lead = hero.querySelector(".h-lead");
  const words = [];
  const companies = [...lead.querySelectorAll(".co")];
  [...lead.childNodes].forEach((node) => {
    if (node.nodeType === Node.TEXT_NODE) {
      const frag = document.createDocumentFragment();
      node.textContent.split(/(\s+)/).forEach((part) => {
        if (!part) return;
        if (/^\s+$/.test(part)) { frag.append(part); return; }
        const s = document.createElement("span");
        s.className = "w";
        s.style.display = "inline-block";
        s.textContent = part;
        frag.append(s);
        words.push(s);
      });
      node.replaceWith(frag);
    } else if (node.nodeName === "EM" || (node.classList && node.classList.contains("nb"))) {
      node.style.display = "inline-block";
      words.push(node);
    }
  });

  const run = () => {
    const avatar = hero.querySelector(".h-avatar");
    const lines = [...hero.querySelectorAll(".h-title .ln")];
    const pills = [...hero.querySelectorAll(".h-pill")];

    play(avatar, [{ opacity: 0, transform: "scale(.9)" }, { opacity: 1, transform: "scale(1)" }],
      { at: 0, dur: 0.8, easing: EASE.soft });

    const linesAt = 0.4;
    lines.forEach((ln, i) => play(ln, [{ transform: "translateY(115%)" }, { transform: "translateY(0)" }],
      { at: linesAt + i * 0.12, dur: 1.1, easing: EASE.strong }));
    const linesEnd = linesAt + (lines.length - 1) * 0.12 + 1.1;

    const pillsAt = linesEnd - 0.55;
    pills.forEach((p, i) => play(p, [
      { opacity: 0, transform: "translateY(18px) scale(.85)" },
      { opacity: 1, transform: "translateY(0) scale(1)" },
    ], { at: pillsAt + i * 0.08, dur: 0.6, easing: EASE.back }));
    const pillsEnd = pillsAt + (pills.length - 1) * 0.08 + 0.6;

    const wordsAt = pillsEnd - 0.6;
    words.forEach((w, i) => play(w, [
      { opacity: 0, transform: "translateY(10px)", filter: "blur(4px)" },
      { opacity: 1, transform: "translateY(0)", filter: "blur(0)" },
    ], { at: wordsAt + i * 0.018, dur: 0.5, easing: EASE.out }));
    const wordsEnd = wordsAt + (words.length - 1) * 0.018 + 0.5;

    const coAt = wordsEnd - 0.7;
    companies.forEach((c, i) => play(c, [{ opacity: 0 }, { opacity: 1 }],
      { at: coAt + i * 0.15, dur: 0.6, easing: EASE.out }));
    const coEnd = coAt + (companies.length - 1) * 0.15 + 0.6;

    if (media) play(media, [
      { opacity: 0, transform: "translateY(24px) scale(.98)" },
      { opacity: 1, transform: "translateY(0) scale(1)" },
    ], { at: coEnd - 0.4, dur: 0.9, easing: EASE.out });

    show();
  };

  (document.fonts ? document.fonts.ready : Promise.resolve()).then(run, run);
})();
