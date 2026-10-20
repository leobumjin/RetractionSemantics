/* Restore the previous home document when its history entry is available. */
(() => {
  'use strict';
  document.querySelectorAll('a.home-link').forEach(link => {
    link.addEventListener('click', event => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (link.target && link.target !== '_self') return;
      const navigation = window.navigation;
      if (!navigation?.currentEntry) return;
      const previous = navigation.entries().find(entry => entry.index === navigation.currentEntry.index - 1);
      if (!previous?.url || new URL(previous.url).href !== link.href) return;
      event.preventDefault();
      history.back();
    });
  });
})();
