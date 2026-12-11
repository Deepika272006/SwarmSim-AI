/* SwarmSim HUD motion: reveals, counters, pause when hidden. Decorative only; touches no data or controls. */
(function(){
var rm=matchMedia('(prefers-reduced-motion: reduce)').matches;
document.addEventListener('visibilitychange',function(){document.documentElement.classList.toggle('hud-hid',document.hidden)});
if(rm||!('IntersectionObserver' in window))return;
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('hud-in');io.unobserve(e.target)}})},{threshold:.12});
document.querySelectorAll('.ss-card,.feature-card,.workflow article,.stat,.notice,.insight-card').forEach(function(el){el.classList.add('hud-rv');io.observe(el)});
document.querySelectorAll('.stat strong').forEach(function(el){var raw=el.textContent.trim(),n=parseInt(raw,10);if(isNaN(n))return;var w=raw.length;
var o=new IntersectionObserver(function(e){if(e[0].isIntersecting){o.disconnect();var s=performance.now();(function f(t){var p=Math.min((t-s)/900,1);el.textContent=String(Math.round(n*p)).padStart(w,'0');if(p<1)requestAnimationFrame(f)})(s)}});o.observe(el)});
})();
