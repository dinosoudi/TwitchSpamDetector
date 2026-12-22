const options = {
  port: 5173,
  strictPort: true,
  proxy: { "/api/": "http://127.0.0.1:8000" },
};
export default { server: options, preview: options };
