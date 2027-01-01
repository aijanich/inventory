document.querySelectorAll("form[data-save-once]").forEach(form => {
    const button = form.querySelector('button[type="submit"]');
    const label = button.textContent;
    form.addEventListener("submit", event => {
        if (button.disabled) {
            event.preventDefault();
            return;
        }
        button.disabled = true;
        button.textContent = "Saqlanmoqda…";
        form.setAttribute("aria-busy", "true");
    });
    window.addEventListener("pageshow", () => {
        button.disabled = false;
        button.textContent = label;
        form.removeAttribute("aria-busy");
    });
});
