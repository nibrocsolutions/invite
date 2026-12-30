(() => {
  async function copyText(value) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(value);
      return;
    }
    const helper = document.createElement("textarea");
    helper.value = value;
    helper.setAttribute("readonly", "");
    helper.style.position = "fixed";
    helper.style.left = "-9999px";
    document.body.appendChild(helper);
    helper.select();
    const copied = document.execCommand("copy");
    helper.remove();
    if (!copied) throw new Error("Clipboard unavailable");
  }

  function markContacted(url) {
    if (!url) return;
    fetch(url, { method: "POST", credentials: "same-origin" }).catch(() => {});
  }

  document.querySelectorAll(".copy-btn").forEach((button) => {
    button.addEventListener("click", async () => {
      const status = document.getElementById(button.dataset.status || "");
      const value = button.dataset.link || "";
      try {
        await copyText(value);
        if (status) status.textContent = button.dataset.copied || "Link copied.";
        markContacted(button.dataset.contacted);
      } catch (_err) {
        if (status) status.textContent = "Could not copy automatically. Select the text and copy it.";
      }
    });
  });

  document.querySelectorAll(".contact-link").forEach((link) => {
    link.addEventListener("click", () => {
      markContacted(link.dataset.contacted);
    });
  });
})();
