const preview = document.getElementById("thumbnail-hover");
const viewer = document.getElementById("image-viewer");
const fullImage = viewer.querySelector("img");
const title = document.getElementById("photo-title");
const hidePreview = () => { preview.hidden = true; };
window.addEventListener("scroll", hidePreview, true);
window.addEventListener("resize", hidePreview);
window.addEventListener("blur", hidePreview);
document.addEventListener("keydown", event => {
    if (event.key === "Escape") hidePreview();
});
document.querySelectorAll(".thumb-wrap").forEach(trigger => {
    const thumbnail = trigger.querySelector("img");
    trigger.addEventListener("pointerenter", event => {
        if (event.pointerType !== "mouse" || viewer.open) return;
        const rect = trigger.getBoundingClientRect();
        const gap = 12;
        const width = document.documentElement.clientWidth;
        const height = document.documentElement.clientHeight;
        const size = Math.min(rect.width * 5, width - 2 * gap, height - 2 * gap);
        const x = rect.left >= size + 2 * gap ? rect.left - size - gap : rect.right + gap;
        const y = rect.top + (rect.height - size) / 2;
        preview.src = thumbnail.src;
        preview.alt = thumbnail.alt;
        preview.style.width = size + "px";
        preview.style.left = Math.max(gap, Math.min(x, width - size - gap)) + "px";
        preview.style.top = Math.max(gap, Math.min(y, height - size - gap)) + "px";
        preview.hidden = false;
    });
    trigger.addEventListener("pointerleave", hidePreview);
    trigger.addEventListener("click", () => {
        hidePreview();
        fullImage.src = thumbnail.src;
        fullImage.alt = thumbnail.alt;
        title.textContent = thumbnail.alt;
        viewer.showModal();
    });
});
viewer.addEventListener("click", event => {
    if (event.target === viewer) viewer.close();
});
