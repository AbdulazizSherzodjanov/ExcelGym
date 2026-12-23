(() => {
  const menu = document.querySelector('.profile-menu');
  const themeMenu = document.querySelector('.theme-menu');
  document.addEventListener('click', event => {
    if (menu && !menu.contains(event.target)) menu.open = false;
    if (themeMenu && !themeMenu.contains(event.target)) themeMenu.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (menu) {
      menu.open = false;
      menu.querySelector('summary')?.focus();
    }
    if (themeMenu) themeMenu.open = false;
  });

})();
