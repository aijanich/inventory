document.querySelectorAll("form[data-save-once]").forEach(form => {
    const button = form.querySelector('button[type="submit"]');
    if (!button) return;
    const label = button.textContent;
    form.addEventListener("submit", event => {
        if (event.defaultPrevented) return;
        if (button.disabled) {
            event.preventDefault();
            return;
        }
        button.disabled = true;
        button.textContent = button.dataset.busy || "Saqlanmoqda…";
        form.setAttribute("aria-busy", "true");
    });
    window.addEventListener("pageshow", event => {
        if (!event.persisted) return;
        button.disabled = false;
        button.textContent = label;
        form.removeAttribute("aria-busy");
    });
});
