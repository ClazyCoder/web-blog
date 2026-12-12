// Apply the saved preference before first paint, including under the production CSP.
try {
    document.documentElement.classList.toggle('dark', localStorage.getItem('ysg-blog-theme') !== 'light');
} catch {
    // The initial dark theme also works when storage is unavailable.
}
