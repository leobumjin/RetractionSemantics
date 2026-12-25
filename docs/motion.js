// The HTML shows the outcome. Play the explanation once per visit to the figure.
(() => {
  if (!('IntersectionObserver' in window)) return;
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) entry.target.classList.remove('is-playing');
      else if (entry.intersectionRatio >= 0.5) entry.target.classList.add('is-playing');
    }
  }, {threshold: [0, 0.5]});

  document.querySelectorAll('[data-motion]').forEach(figure => observer.observe(figure));
})();
