"use strict";

(() => {
  const dialog = document.querySelector("[data-connection-guard]");
  const retryButton = document.querySelector("[data-connection-retry]");
  const status = document.querySelector("[data-connection-status]");
  if (!dialog || !retryButton || !status) return;

  let connectionCheck = null;

  const showDisconnected = error => {
    if (error && !dialog.open) {
      console.warn("No se pudo verificar la conexión a internet.", error);
    }
    if (!dialog.open) dialog.showModal();
  };

  const showConnected = () => {
    status.textContent = "";
    if (dialog.open) dialog.close();
  };

  const checkConnection = () => {
    if (!navigator.onLine) {
      showDisconnected();
      return Promise.resolve(false);
    }
    if (connectionCheck) return connectionCheck;

    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 5000);
    connectionCheck = fetch("/healthz", {
      cache: "no-store",
      signal: controller.signal,
    })
      .then(response => {
        if (!response.ok) {
          throw new Error(`La verificación de conexión respondió ${response.status}.`);
        }
        if (!navigator.onLine) {
          showDisconnected();
          return false;
        }
        showConnected();
        return true;
      })
      .catch(error => {
        showDisconnected(error);
        return false;
      })
      .finally(() => {
        window.clearTimeout(timeout);
        connectionCheck = null;
      });
    return connectionCheck;
  };

  dialog.addEventListener("cancel", event => event.preventDefault());
  window.addEventListener("offline", () => showDisconnected());
  window.addEventListener("online", () => {
    void checkConnection();
  });
  window.setInterval(() => {
    void checkConnection();
  }, 15000);
  retryButton.addEventListener("click", async () => {
    retryButton.disabled = true;
    status.textContent = "Comprobando conexión...";
    const connected = await checkConnection();
    retryButton.disabled = false;
    if (!connected && dialog.open) {
      status.textContent = "No se pudo conectar. Comprueba tu conexión e inténtalo de nuevo.";
    }
  });

  void checkConnection();
})();
