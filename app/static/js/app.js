(() => {
  const button = document.getElementById("copy-btn");
  const status = document.getElementById("copy-status");
  const input = document.getElementById("candy-link");
  if (!button || !status) return;

  const link = button.dataset.link || (input && input.value) || "";

  async function copyLink() {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(link);
      } else if (input) {
        input.focus();
        input.select();
        document.execCommand("copy");
      } else {
        throw new Error("Clipboard unavailable");
      }
      status.textContent = "Link copied — send it to your RSVPs.";
    } catch (_err) {
      status.textContent = "Could not copy automatically. Select the link and copy it.";
    }
  }

  button.addEventListener("click", copyLink);
})();
