/* SwarmSim AI — lightweight decorative effects. Touches no simulation state,
   telemetry, API or storage. Scoped to marketing pages (those with .hero/.page-hero). */
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const root = document.documentElement;
  const heroes = [...document.querySelectorAll(".hero,.page-hero")];

  document.addEventListener("visibilitychange", () =>
    root.classList.toggle("fx-paused", document.hidden));

  /* Radar sweep on the home hero (CSS-only animation) */
  document.querySelectorAll(".radar").forEach(r => {
    if (!r.querySelector(".radar-sweep")) {
      const s = document.createElement("i");
      s.className = "radar-sweep"; s.setAttribute("aria-hidden", "true");
      r.appendChild(s);
    }
  });

  /* Decorative drone-swarm canvas: ~10 nodes, proximity links. NOT telemetry. */
  function swarm(host) {
    const cv = document.createElement("canvas");
    cv.className = "fx-canvas"; cv.setAttribute("aria-hidden", "true");
    host.prepend(cv);
    const note = document.createElement("div");
    note.className = "fx-note"; note.textContent = "Decorative animation, not live telemetry";
    host.appendChild(note);
    const ctx = cv.getContext("2d");
    let w = 0, h = 0, raf = 0, nodes = [];
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    function size() {
      w = host.clientWidth; h = host.clientHeight;
      cv.width = w * dpr; cv.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      nodes = Array.from({ length: 10 }, (_, i) => ({
        x: Math.random() * w, y: Math.random() * h,
        vx: (Math.random() - .5) * .25, vy: (Math.random() - .5) * .25, role: i % 3 }));
    }
    const col = ["#38D9F5", "#D4AF77", "#8B5CF6"];
    function frame() {
      ctx.clearRect(0, 0, w, h);
      for (const n of nodes) {
        n.x += n.vx; n.y += n.vy;
        if (n.x < 0 || n.x > w) n.vx *= -1;
        if (n.y < 0 || n.y > h) n.vy *= -1;
      }
      const R = Math.min(260, w * .3);
      for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
        const d = Math.hypot(nodes[i].x - nodes[j].x, nodes[i].y - nodes[j].y);
        if (d < R) {
          ctx.strokeStyle = `rgba(56,217,245,${.28 * (1 - d / R)})`;
          ctx.beginPath(); ctx.moveTo(nodes[i].x, nodes[i].y); ctx.lineTo(nodes[j].x, nodes[j].y); ctx.stroke();
        }
      }
      for (const n of nodes) {
        ctx.fillStyle = col[n.role]; ctx.globalAlpha = .8;
        ctx.beginPath(); ctx.arc(n.x, n.y, 2.4, 0, 6.283); ctx.fill(); ctx.globalAlpha = 1;
      }
      raf = requestAnimationFrame(frame);
    }
    const run = () => { cancelAnimationFrame(raf); if (!document.hidden) raf = requestAnimationFrame(frame); };
    size(); run();
    addEventListener("resize", () => { size(); });
    document.addEventListener("visibilitychange", run);
  }
  if (!reduce) heroes.forEach(swarm);

  /* Scroll reveals + static-number counters (marketing pages only) */
  if (heroes.length && "IntersectionObserver" in window) {
    const targets = document.querySelectorAll(
      "main .ss-card,main .feature-card,main .workflow article,main .stat,main .section-title");
    root.classList.add("fx-ready");
    const io = new IntersectionObserver(es => es.forEach(e => {
      if (!e.isIntersecting) return;
      e.target.classList.add("fx-in"); io.unobserve(e.target);
      const n = e.target.matches(".stat") ? e.target.querySelector("strong") : null;
      if (n && !reduce) count(n);
    }), { threshold: .15 });
    targets.forEach(t => { t.classList.add("fx-reveal"); io.observe(t); });
  }
  function count(el) {
    const m = el.textContent.trim().match(/^(\d+)(.*)$/);
    if (!m) return;
    const end = +m[1], suffix = m[2], t0 = performance.now();
    (function step(t) {
      const p = Math.min((t - t0) / 900, 1);
      el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3))) + suffix;
      if (p < 1) requestAnimationFrame(step);
    })(t0);
  }
})();
