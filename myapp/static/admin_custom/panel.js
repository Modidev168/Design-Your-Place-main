(() => {
    const root = document.documentElement;
    const mobile = matchMedia('(max-width: 980px)');
    const nav = document.querySelector('#panel-nav');
    window.lucide?.createIcons({attrs: {'aria-hidden': 'true'}});
    const toggle = (selector, action) => document.querySelectorAll(selector).forEach(el => el.addEventListener('click', action));

    function nameThemeButtons() {
        const label = root.dataset.theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode';
        document.querySelectorAll('[data-theme-switch]').forEach(button => {
            button.title = label;
            if (button.querySelector('svg, i')) button.setAttribute('aria-label', label);
            else button.textContent = label;
        });
    }
    nameThemeButtons();
    window.addEventListener('panel-theme', nameThemeButtons);
    if (nav) {
        const opener = document.querySelector('.topbar [data-menu]');
        function drawer(open) {
            root.classList.toggle('mobile-open', open);
            nav.inert = mobile.matches && !open;
            opener.setAttribute('aria-expanded', String(mobile.matches ? open : !root.classList.contains('compact')));
            document.querySelectorAll('.topbar, #main').forEach(el => el.inert = open);
        }
        const groups = [...nav.querySelectorAll('details')];
        function updateNavigation() {
            const compact = !mobile.matches && localStorage.getItem('compact-panel') === 'yes';
            root.classList.toggle('compact', compact);
            drawer(false);
            groups.forEach((group, i) => {
                group.open = compact || !!group.querySelector('[aria-current]') || localStorage.getItem('menu-' + i) !== 'closed';
            });
            const current = nav.querySelector('[aria-current]');
            const list = nav.querySelector('nav');
            if (current && current.offsetTop > list.clientHeight) {
                list.scrollTop = current.offsetTop - list.clientHeight / 2;
            }
        }
        updateNavigation();
        groups.forEach((group, i) => group.querySelector('summary').addEventListener('click', () => {
            localStorage.setItem('menu-' + i, group.open ? 'closed' : 'open');
        }));
        mobile.addEventListener('change', updateNavigation);
        toggle('[data-menu]', () => {
            if (mobile.matches) {
                drawer(!root.classList.contains('mobile-open'));
                if (!nav.inert) nav.querySelector('.dismiss').focus();
                else opener.focus();
            } else {
                localStorage.setItem('compact-panel', root.classList.contains('compact') ? 'no' : 'yes');
                updateNavigation();
            }
        });
        document.addEventListener('keydown', e => {
            if (e.key === 'Escape') {
                if (root.classList.contains('mobile-open')) {
                    drawer(false);
                    opener.focus();
                }
                document.querySelectorAll('.profile-menu').forEach(menu => menu.open = false);
            }
        });
    }
    document.addEventListener('click', e => document.querySelectorAll('.profile-menu').forEach(menu => {
        if (!menu.contains(e.target)) menu.open = false;
    }));

    const period = document.querySelector('#period-form');
    if (period) {
        const refresh = () => period.querySelectorAll('[type=date]').forEach(el => {
            el.hidden = el.disabled = period.elements.period.value !== 'custom';
            el.required = !el.disabled;
        });
        period.elements.period.addEventListener('change', refresh);
        refresh();
    }
    const gridButton = document.querySelector('[data-grid-toggle]');
    if (gridButton) {
        function setGrid(grid) {
            document.querySelector('.designs').hidden = !grid;
            document.querySelector('.design-table').hidden = grid;
            gridButton.textContent = grid ? 'Table view' : 'Grid view';
        }
        setGrid(localStorage.getItem('design-layout') !== 'table');
        gridButton.addEventListener('click', () => {
            const grid = document.querySelector('.designs').hidden;
            setGrid(grid);
            localStorage.setItem('design-layout', grid ? 'grid' : 'table');
        });
    }
    document.querySelectorAll('.field-status, .badge').forEach(cell => {
        if (cell.querySelector('input, select, textarea')) return;
        const status = cell.textContent.trim().toLowerCase();
        if (/^(pending|confirmed|completed|failed|paid|canceled|cancelled|processing)$/.test(status)) {
            cell.classList.add('state', status);
        }
    });

    function dialogBox() {
        const dialog = document.createElement('dialog');
        const close = document.createElement('button');
        close.textContent = 'Close';
        close.className = 'button';
        close.onclick = () => dialog.close();
        dialog.append(close);
        dialog.addEventListener('close', () => dialog.remove());
        document.body.append(dialog);
        return dialog;
    }
    function preview(image) {
        function unavailable() {
            const fallback = document.createElement('span');
            fallback.textContent = image.alt + ' unavailable';
            image.replaceWith(fallback);
        }
        image.addEventListener('error', unavailable, {once:true});
        if (image.complete && !image.naturalWidth) return unavailable();
        image.tabIndex = 0;
        image.role = 'button';
        image.title = 'Preview image';
        image.onclick = () => {
            const dialog = dialogBox();
            dialog.setAttribute('aria-label', image.alt || 'Image preview');
            const large = new Image();
            large.src = image.src;
            large.alt = image.alt;
            if (document.fullscreenEnabled) {
                const full = document.createElement('button');
                full.className = 'button';
                full.textContent = 'Fullscreen';
                full.onclick = () => large.requestFullscreen();
                dialog.append(full);
            }
            dialog.append(large);
            dialog.showModal();
        };
        image.onkeydown = e => {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); image.click(); }
        };
    }
    document.querySelectorAll('.compare img, .field-package_images img, .field-sample_design img').forEach(preview);
    document.querySelectorAll('#content input[type=file]').forEach(field => {
        const label = field.closest('.form-row')?.querySelector('label');
        if (!field.hasAttribute('aria-label') && label?.textContent.trim()) {
            field.setAttribute('aria-label', label.textContent.trim());
        }
        let image;
        field.addEventListener('change', () => {
            if (image) { URL.revokeObjectURL(image.src); image.remove(); }
            const file = field.files[0];
            field.setCustomValidity('');
            if (file && file.size > 10 * 1024 * 1024) {
                field.setCustomValidity('Select an image up to 10 MB.');
                field.reportValidity();
                return;
            }
            if (!file || !file.type.startsWith('image/')) return;
            image = new Image();
            image.alt = 'Upload preview';
            image.className = 'upload-preview';
            image.src = URL.createObjectURL(file);
            field.after(image);
            preview(image);
        });
    });
    toggle('a.deletelink', e => {
        e.preventDefault();
        const dialog = dialogBox();
        dialog.setAttribute('aria-label', 'Review deletion');
        const text = document.createElement('p');
        text.textContent = 'Review the affected records before confirming deletion.';
        const link = document.createElement('a');
        link.className = 'button';
        link.href = e.currentTarget.href;
        link.textContent = 'Review deletion';
        dialog.append(text, link);
        dialog.showModal();
    });

    window.addEventListener('load', () => {
        document.querySelectorAll('.search-label-icon[aria-label]').forEach(icon => icon.setAttribute('role','img'));
        document.querySelectorAll('#changelist-filter li a').forEach(link => {
            if (!link.textContent.trim()) link.textContent = 'Unspecified';
        });
        const history = document.querySelector('.messages-list');
        if (history) history.scrollTop = history.scrollHeight;
    });
    document.querySelectorAll('form[method="post" i]').forEach(form => {
        form.addEventListener('submit', e => {
            if (e.defaultPrevented) return;
            if (form.matches('[aria-busy=true]')) {
                e.preventDefault();
                return;
            }
            const invalid = form.querySelector('input:invalid:not([type=hidden])');
            if (invalid && invalid.offsetWidth && !invalid.reportValidity()) {
                e.preventDefault();
                return;
            }
            // Keep the clicked submitter in the POST so Django can distinguish save actions.
            queueMicrotask(() => {
                if (!e.defaultPrevented) form.setAttribute('aria-busy','true');
            });
        });
    });
    window.addEventListener('pageshow', () => {
        document.querySelectorAll('form[aria-busy]').forEach(form => form.removeAttribute('aria-busy'));
    });
})();
