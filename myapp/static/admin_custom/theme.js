// Resolve Django's saved "auto" setting before the page is painted.
(() => {
    const root = document.documentElement;
    const system = matchMedia('(prefers-color-scheme: dark)');
    function apply(preference) {
        const mode = ['dark', 'light'].includes(preference)
            ? preference : system.matches ? 'dark' : 'light';
        if (root.dataset.theme !== mode) {
            root.dataset.theme = mode;
            window.dispatchEvent(new Event('panel-theme'));
        }
    }
    apply(root.dataset.theme);
    system.addEventListener('change', () => apply(localStorage.getItem('theme')));
    window.addEventListener('storage', event => {
        if (event.key === 'theme' || event.key === null) apply(event.newValue);
    });
    window.addEventListener('pageshow', event => {
        if (event.persisted) apply(localStorage.getItem('theme'));
    });
    document.addEventListener('click', event => {
        if (!event.target.closest('[data-theme-switch]')) return;
        const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
        apply(next);
        localStorage.setItem('theme', next);
    });
})();
