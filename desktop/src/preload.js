const { contextBridge, ipcRenderer } = require('electron');

// Expose a safe API to the renderer
contextBridge.exposeInMainWorld('api', {
  fetchStatus: async () => {
    // The backend only provides a root health endpoint. Use it.
    const response = await fetch('http://127.0.0.1:8000/');
    return response.json();
  },
});
