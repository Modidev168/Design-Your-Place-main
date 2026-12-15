(() => {
    const form = document.querySelector('form.login-form');
    if (!form || new URL(form.action).origin !== location.origin) return;

    // Django rotates this cookie on login, including logins from another tab.
    form.addEventListener('submit', () => {
        const field = form.elements.namedItem('csrfmiddlewaretoken');
        const current = document.cookie.match(/(?:^|;\s*)csrftoken=([a-zA-Z0-9]{32})(?:;|$)/);
        if (field && current && new URL(form.action).origin === location.origin) {
            field.value = current[1];
        }
    });

    window.addEventListener('pageshow', event => {
        if (!event.persisted) return;
        const button = form.querySelector('button[type="submit"]');
        if (button && form.classList.contains('register-form')) {
            button.disabled = false;
            button.textContent = 'Create account';
        }
    });
})();
